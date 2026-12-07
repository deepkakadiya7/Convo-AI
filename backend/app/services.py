"""Domain services shared by REST, WebSocket and the integrations API:
call lifecycle, agent presence, knowledge indexes, audit log and webhooks."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy import select

from . import db
from .ai import summarize
from .ai.intent_data import INTENTS
from .ai.knowledge import Doc, KnowledgeIndex
from .ai.pii import mask_phone
from .ai.pipeline import LiveCall, final_analysis
from .models import AuditLog, Call, KnowledgeArticle, Organization, User, Utterance, utcnow
from .realtime import call_channel, floor_channel, hub, user_channel

log = logging.getLogger("vaanidesk.services")

DEFAULT_ORG_SETTINGS = {
    "escalation_threshold": 70,
    "assistant_name": "Vaani",
    "assistant_greeting": "Hi! I'm {assistant}, the {company} virtual assistant. Tell me what's going on and I'll try to sort it out, or connect you with a person.",
    "dispositions": ["Resolved", "Follow-up required", "Escalated", "Transferred", "Callback scheduled", "No action needed"],
    "webhook_url": "",
    "webhook_secret": "",
}

_live: dict[str, LiveCall] = {}
_locks: dict[str, asyncio.Lock] = {}
_kb: dict[str, KnowledgeIndex] = {}
_tasks: set[asyncio.Task] = set()


class NotFound(LookupError):
    pass


class Conflict(RuntimeError):
    pass


def _lock(call_id: str) -> asyncio.Lock:
    return _locks.setdefault(call_id, asyncio.Lock())


def aware(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def org_settings(org: Organization | None) -> dict:
    return {**DEFAULT_ORG_SETTINGS, **((org.settings if org else None) or {})}


# --------------------------------------------------------------------------- serialisers

def user_dict(u: User) -> dict:
    return {
        "id": u.id, "name": u.name, "email": u.email, "role": u.role, "team": u.team, "languages": u.languages or [],
        "status": u.status, "active": u.active, "is_seed": u.is_seed, "must_change_password": u.must_change_password,
        "last_login_at": aware(u.last_login_at), "created_at": aware(u.created_at),
    }


def org_dict(o: Organization) -> dict:
    cfg = org_settings(o)
    return {"id": o.id, "name": o.name, "slug": o.slug, "is_demo": o.is_demo,
            "settings": {k: v for k, v in cfg.items() if k != "webhook_secret"} | {"webhook_secret_set": bool(cfg.get("webhook_secret"))}}


def call_summary(call: Call) -> dict:
    return {
        "id": call.id,
        "agent": {"id": call.agent.id, "name": call.agent.name, "team": call.agent.team} if call.agent else None,
        "customer_name": call.customer_name,
        "customer_phone": call.customer_phone,
        "channel": call.channel,
        "source": call.source,
        "language": call.language,
        "status": call.status,
        "started_at": aware(call.started_at),
        "ended_at": aware(call.ended_at),
        "duration_sec": call.duration_sec,
        "intent": call.intent,
        "intent_label": INTENTS.get(call.intent or ""),
        "sentiment_avg": call.sentiment_avg,
        "sentiment_end": call.sentiment_end,
        "sentiment_label": call.sentiment_label,
        "escalation_risk": call.escalation_risk,
        "escalated": call.escalated,
        "escalation_reason": call.escalation_reason,
        "resolved": call.resolved,
        "qa_score": call.qa_score,
        "qa_grade": call.qa_grade,
        "csat": call.csat,
        "disposition": call.disposition,
        "summary": call.summary,
        "tags": call.tags or [],
    }


_U_KEYS = ("seq", "speaker", "text", "offset_ms", "sentiment", "sentiment_label", "intent", "intent_confidence", "pii")


def utterance_dict(u: Utterance | dict) -> dict:
    if isinstance(u, dict):
        return {k: u.get(k) for k in _U_KEYS}
    return {k: getattr(u, k) for k in _U_KEYS}


def call_detail(call: Call) -> dict:
    data = call_summary(call)
    data.update({
        "sentiment_start": call.sentiment_start,
        "intent_confidence": call.intent_confidence,
        "qa": call.qa_breakdown,
        "talk_ratio": call.talk_ratio,
        "pii_redactions": call.pii_redactions,
        "action_items": call.action_items or [],
        "agent_notes": call.agent_notes,
        "csat_comment": call.csat_comment,
        "analysis_engine": call.analysis_engine,
        "utterances": [utterance_dict(u) for u in call.utterances],
    })
    return data


# --------------------------------------------------------------------------- audit + webhooks

async def audit(org_id: str, user: User | None, action: str, detail: str = "") -> None:
    async with db.SessionLocal() as s:
        s.add(AuditLog(org_id=org_id, user_id=user.id if user else None, user_name=user.name if user else "system",
                       action=action, detail=detail[:2000]))
        await s.commit()


async def _send_webhook(url: str, secret: str, event: str, payload: dict) -> None:
    body = json.dumps({"event": event, "data": payload}, default=str)
    headers = {"Content-Type": "application/json", "X-VaaniDesk-Event": event}
    if secret:
        headers["X-VaaniDesk-Signature"] = "sha256=" + hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            await client.post(url, content=body, headers=headers)
    except Exception as exc:  # noqa: BLE001 - a broken receiver must never break a call
        log.warning("webhook %s failed: %s", event, exc)


def fire_webhook(org: Organization | None, event: str, payload: dict) -> None:
    cfg = org_settings(org)
    if str(cfg.get("webhook_url", "")).startswith("https://"):
        task = asyncio.create_task(_send_webhook(cfg["webhook_url"], cfg.get("webhook_secret", ""), event, payload))
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)


# --------------------------------------------------------------------------- knowledge index (per org)

async def refresh_knowledge_index(org_id: str) -> KnowledgeIndex:
    async with db.SessionLocal() as s:
        rows = (await s.execute(select(KnowledgeArticle).where(
            KnowledgeArticle.org_id == org_id, KnowledgeArticle.status == "published"))).scalars().all()
    idx = _kb.setdefault(org_id, KnowledgeIndex())
    idx.rebuild([Doc(a.id, a.title, a.category, a.content, tuple(a.tags or [])) for a in rows])
    return idx


async def kb_for(org_id: str) -> KnowledgeIndex:
    return _kb[org_id] if org_id in _kb else await refresh_knowledge_index(org_id)


# --------------------------------------------------------------------------- presence

async def set_status(user_id: str, status: str) -> dict | None:
    async with db.SessionLocal() as s:
        user = await s.get(User, user_id)
        if not user:
            return None
        changed = user.status != status
        user.status = status
        await s.commit()
        data, org_id = user_dict(user), user.org_id
    if changed:
        await hub.broadcast(floor_channel(org_id), {"type": "agent_status", "user": data})
    return data


# --------------------------------------------------------------------------- access

def can_view(user: User, call: Call) -> bool:
    if call.org_id != user.org_id:
        return False
    return user.role in ("admin", "supervisor") or call.agent_id == user.id


async def get_call(call_id: str, user: User | None = None, org_id: str | None = None) -> Call:
    async with db.SessionLocal() as s:
        call = await s.get(Call, call_id)
    if not call or (org_id and call.org_id != org_id) or (user and not can_view(user, call)):
        raise NotFound(call_id)  # never reveal that another tenant's or agent's call exists
    return call


# --------------------------------------------------------------------------- lifecycle

async def start_call(*, org_id: str, agent_id: str | None, customer_name: str, customer_phone: str | None,
                     channel: str = "voice", language: str = "en-IN", source: str = "console") -> Call:
    async with db.SessionLocal() as s:
        if agent_id:
            agent = await s.get(User, agent_id)
            if not agent or agent.org_id != org_id:
                raise NotFound(f"agent {agent_id}")
        org = await s.get(Organization, org_id)
        call = Call(org_id=org_id, agent_id=agent_id, customer_name=(customer_name or "Customer")[:80],
                    customer_phone=mask_phone(customer_phone) if customer_phone else None,
                    channel=channel, language=language, status="live", source=source)
        s.add(call)
        await s.commit()
        call = await s.get(Call, call.id, populate_existing=True)
    _live[call.id] = LiveCall(call.id, kb=await kb_for(org_id), threshold=org_settings(org)["escalation_threshold"])
    if agent_id:
        await set_status(agent_id, "on_call")
    await hub.broadcast(floor_channel(org_id), {"type": "call_started", "call": call_summary(call)})
    return call


async def _live_state(call: Call) -> LiveCall:
    """In-memory state, rebuilt from the database after a restart."""
    if call.id in _live:
        return _live[call.id]
    async with db.SessionLocal() as s:
        org = await s.get(Organization, call.org_id)
    state = LiveCall(call.id, kb=await kb_for(call.org_id), threshold=org_settings(org)["escalation_threshold"])
    for u in call.utterances:
        state.turns.append(utterance_dict(u))
    _live[call.id] = state
    return state


async def add_utterance(call_id: str, speaker: str, text: str, offset_ms: int | None = None) -> tuple[dict, dict]:
    if speaker not in ("agent", "customer", "ai"):
        raise ValueError("speaker must be agent, customer or ai")
    if not text.strip():
        raise ValueError("text is empty")
    async with _lock(call_id):
        async with db.SessionLocal() as s:
            call = await s.get(Call, call_id)
            if not call:
                raise NotFound(call_id)
            if call.status != "live":
                raise Conflict("call has ended")
            state = await _live_state(call)
            if offset_ms is None:
                offset_ms = int((utcnow() - aware(call.started_at)).total_seconds() * 1000)
            turn = state.add(speaker, text[:4000], offset_ms)
            insights = state.insights()
            s.add(Utterance(call_id=call_id, **{k: turn[k] for k in _U_KEYS}))
            call.transcript_text = (call.transcript_text + "\n" if call.transcript_text else "") + f"{speaker}: {turn['text']}"
            call.intent = insights["intent"]["key"]
            call.sentiment_end = insights["sentiment"]["current"]
            call.sentiment_label = insights["sentiment"]["label"]
            crossed = insights["risk"]["value"] >= state.threshold > call.escalation_risk
            call.escalation_risk = state.peak_risk
            call.qa_score = insights["qa"]["score"]
            call.pii_redactions = state.pii_count
            await s.commit()
            summary = call_summary(call)
            org_id = call.org_id

    await hub.broadcast(call_channel(call_id), {"type": "utterance", "call_id": call_id, "utterance": utterance_dict(turn)})
    await hub.broadcast(call_channel(call_id), {"type": "insights", "call_id": call_id, "insights": insights})
    await hub.broadcast(floor_channel(org_id), {
        "type": "call_update", "call": summary, "last_utterance": utterance_dict(turn),
        "risk": insights["risk"], "sentiment": insights["sentiment"]["current"],
    })
    if crossed:
        who = summary["agent"]["name"] if summary["agent"] else "Virtual assistant"
        await hub.broadcast(floor_channel(org_id), {
            "type": "alert", "level": "high", "call_id": call_id,
            "title": f"Escalation risk {insights['risk']['value']} · {summary['customer_name']}",
            "message": f"{who}: {insights['risk']['reason'] or 'customer sentiment is deteriorating'}",
            "at": utcnow(),
        })
    return turn, insights


async def end_call(call_id: str, csat: int | None = None) -> Call:
    async with _lock(call_id):
        async with db.SessionLocal() as s:
            call = await s.get(Call, call_id)
            if not call:
                raise NotFound(call_id)
            if call.status != "live":
                return call
            org = await s.get(Organization, call.org_id)
            state = _live.pop(call_id, None)
            turns = state.turns if state else [utterance_dict(u) for u in call.utterances]
            result = final_analysis(turns, state.peak_risk if state else None, state.risk_reason if state else None,
                                    threshold=org_settings(org)["escalation_threshold"])
            summary, actions, engine = await summarize.summarise(turns, result["intent"], result["resolved"], result["escalated"])
            now = utcnow()
            apply_analysis(call, result)
            call.summary, call.action_items = summary, actions
            call.analysis_engine = "vaani-ml+llm" if engine == "llm" else "vaani-ml"
            call.status = "completed"
            call.ended_at = now
            call.duration_sec = max(int((now - aware(call.started_at)).total_seconds()),
                                    int((turns[-1]["offset_ms"] if turns else 0) / 1000))
            if csat:
                call.csat = csat
            await s.commit()
            call = await s.get(Call, call_id, populate_existing=True)
    _locks.pop(call_id, None)
    if call.agent_id:
        await set_status(call.agent_id, "wrap_up")
    detail = call_detail(call)
    await hub.broadcast(call_channel(call_id), {"type": "call_ended", "call": detail})
    await hub.broadcast(floor_channel(call.org_id), {"type": "call_ended", "call": call_summary(call)})
    fire_webhook(org, "call.completed", detail)
    return call


def apply_analysis(call: Call, result: dict) -> None:
    call.intent = result["intent"]
    call.intent_confidence = result["intent_confidence"]
    call.sentiment_avg = result["sentiment_avg"]
    call.sentiment_start = result["sentiment_start"]
    call.sentiment_end = result["sentiment_end"]
    call.sentiment_label = result["sentiment_label"]
    call.escalation_risk = result["escalation_risk"]
    call.escalated = result["escalated"]
    call.escalation_reason = result["escalation_reason"]
    call.resolved = result["resolved"]
    call.qa_score = result["qa"]["score"]
    call.qa_grade = result["qa"]["grade"]
    call.qa_breakdown = result["qa"]
    call.talk_ratio = result["talk_ratio"]
    call.tags = result["tags"]


async def coach_note(call_id: str, sender: User, text: str) -> dict:
    """Supervisor 'whisper': a private coaching note shown on the agent's console."""
    note = {"type": "coach_note", "call_id": call_id, "from": sender.name, "text": text[:500], "at": utcnow()}
    await hub.broadcast(call_channel(call_id), note)
    return note


async def notify_user(user_id: str, message: dict) -> None:
    await hub.broadcast(user_channel(user_id), message)


def live_ids() -> list[str]:
    return list(_live.keys())
