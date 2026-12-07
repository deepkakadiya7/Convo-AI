"""Call lifecycle: start, stream utterances, end. Shared by REST and WebSocket."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from sqlalchemy import select

from . import db
from .ai import summarize
from .ai.intent_data import INTENTS
from .ai.knowledge import Doc, index
from .ai.pii import mask_phone
from .ai.pipeline import LiveCall, final_analysis
from .config import settings
from .models import Agent, Call, KnowledgeArticle, Utterance, utcnow
from .realtime import SUPERVISOR, call_channel, hub

_live: dict[str, LiveCall] = {}
_locks: dict[str, asyncio.Lock] = {}


class NotFound(LookupError):
    pass


class Conflict(RuntimeError):
    pass


def _lock(call_id: str) -> asyncio.Lock:
    return _locks.setdefault(call_id, asyncio.Lock())


def _aware(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


# --------------------------------------------------------------------------- serialisers

def call_summary(call: Call) -> dict:
    return {
        "id": call.id,
        "agent": {"id": call.agent.id, "name": call.agent.name, "team": call.agent.team} if call.agent else None,
        "customer_name": call.customer_name,
        "customer_phone": call.customer_phone,
        "channel": call.channel,
        "language": call.language,
        "status": call.status,
        "started_at": _aware(call.started_at),
        "ended_at": _aware(call.ended_at),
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
        "summary": call.summary,
        "tags": call.tags or [],
    }


def utterance_dict(u: Utterance | dict) -> dict:
    if isinstance(u, dict):
        return {k: u.get(k) for k in ("seq", "speaker", "text", "offset_ms", "sentiment", "sentiment_label", "intent", "intent_confidence", "pii")}
    return {
        "seq": u.seq, "speaker": u.speaker, "text": u.text, "offset_ms": u.offset_ms,
        "sentiment": u.sentiment, "sentiment_label": u.sentiment_label, "intent": u.intent,
        "intent_confidence": u.intent_confidence, "pii": u.pii,
    }


def call_detail(call: Call) -> dict:
    data = call_summary(call)
    data.update(
        {
            "sentiment_start": call.sentiment_start,
            "intent_confidence": call.intent_confidence,
            "qa": call.qa_breakdown,
            "talk_ratio": call.talk_ratio,
            "pii_redactions": call.pii_redactions,
            "action_items": call.action_items or [],
            "csat_comment": call.csat_comment,
            "analysis_engine": call.analysis_engine,
            "utterances": [utterance_dict(u) for u in call.utterances],
        }
    )
    return data


# --------------------------------------------------------------------------- knowledge index

async def refresh_knowledge_index() -> None:
    async with db.SessionLocal() as s:
        rows = (await s.execute(select(KnowledgeArticle).where(KnowledgeArticle.status == "published"))).scalars().all()
    index.rebuild([Doc(a.id, a.title, a.category, a.content, tuple(a.tags or [])) for a in rows])


# --------------------------------------------------------------------------- lifecycle

async def get_call(call_id: str) -> Call:
    async with db.SessionLocal() as s:
        call = await s.get(Call, call_id)
        if not call:
            raise NotFound(call_id)
        return call


async def start_call(*, agent_id: str | None, customer_name: str, customer_phone: str | None,
                     channel: str = "voice", language: str = "en-IN") -> Call:
    async with db.SessionLocal() as s:
        if agent_id and not await s.get(Agent, agent_id):
            raise NotFound(f"agent {agent_id}")
        call = Call(
            agent_id=agent_id,
            customer_name=customer_name or "Customer",
            customer_phone=mask_phone(customer_phone) if customer_phone else None,
            channel=channel,
            language=language,
            status="live",
        )
        s.add(call)
        await s.commit()
        call = await s.get(Call, call.id, populate_existing=True)
    _live[call.id] = LiveCall(call.id)
    await hub.broadcast(SUPERVISOR, {"type": "call_started", "call": call_summary(call)})
    return call


async def _live_state(call_id: str) -> LiveCall:
    """Return in-memory state, rebuilding it from the database after a restart."""
    if call_id in _live:
        return _live[call_id]
    async with db.SessionLocal() as s:
        call = await s.get(Call, call_id)
        if not call:
            raise NotFound(call_id)
        if call.status != "live":
            raise Conflict("call has ended")
        state = LiveCall(call_id)
        for u in call.utterances:
            state.turns.append(utterance_dict(u))
    _live[call_id] = state
    return state


async def add_utterance(call_id: str, speaker: str, text: str, offset_ms: int | None = None) -> tuple[dict, dict]:
    if speaker not in ("agent", "customer", "ai"):
        raise ValueError("speaker must be agent, customer or ai")
    if not text.strip():
        raise ValueError("text is empty")
    async with _lock(call_id):
        state = await _live_state(call_id)
        async with db.SessionLocal() as s:
            call = await s.get(Call, call_id)
            if offset_ms is None:
                offset_ms = int((utcnow() - _aware(call.started_at)).total_seconds() * 1000)
            turn = state.add(speaker, text[:4000], offset_ms)
            insights = state.insights()
            s.add(Utterance(call_id=call_id, **{k: turn[k] for k in (
                "seq", "speaker", "text", "offset_ms", "sentiment", "sentiment_label", "intent", "intent_confidence", "pii")}))
            call.transcript_text = (call.transcript_text + "\n" if call.transcript_text else "") + f"{speaker}: {turn['text']}"
            call.intent = insights["intent"]["key"]
            call.sentiment_end = insights["sentiment"]["current"]
            call.sentiment_label = insights["sentiment"]["label"]
            crossed = insights["risk"]["value"] >= settings.escalation_threshold > call.escalation_risk
            call.escalation_risk = state.peak_risk
            call.qa_score = insights["qa"]["score"]
            call.pii_redactions = state.pii_count
            await s.commit()
            summary = call_summary(call)

    channel = call_channel(call_id)
    await hub.broadcast(channel, {"type": "utterance", "call_id": call_id, "utterance": utterance_dict(turn)})
    await hub.broadcast(channel, {"type": "insights", "call_id": call_id, "insights": insights})
    await hub.broadcast(SUPERVISOR, {
        "type": "call_update",
        "call": summary,
        "last_utterance": utterance_dict(turn),
        "risk": insights["risk"],
        "sentiment": insights["sentiment"]["current"],
    })
    if crossed:
        await hub.broadcast(SUPERVISOR, {
            "type": "alert", "level": "high", "call_id": call_id,
            "title": f"Escalation risk {insights['risk']['value']} on call with {summary['customer_name']}",
            "message": insights["risk"]["reason"] or "Customer sentiment is deteriorating",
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
            state = _live.pop(call_id, None)
            turns = state.turns if state else [utterance_dict(u) for u in call.utterances]
            result = final_analysis(turns, state.peak_risk if state else None, state.risk_reason if state else None)
            summary, actions, engine = await summarize.summarise(turns, result["intent"], result["resolved"], result["escalated"])
            now = utcnow()
            apply_analysis(call, result)
            call.summary, call.action_items = summary, actions
            call.analysis_engine = "vaani-ml+llm" if engine == "llm" else "vaani-ml"
            call.status = "completed"
            call.ended_at = now
            call.duration_sec = max(int((now - _aware(call.started_at)).total_seconds()),
                                    int((turns[-1]["offset_ms"] if turns else 0) / 1000))
            if csat:
                call.csat = csat
            await s.commit()
            call = await s.get(Call, call.id, populate_existing=True)
    _locks.pop(call_id, None)
    await hub.broadcast(call_channel(call_id), {"type": "call_ended", "call": call_detail(call)})
    await hub.broadcast(SUPERVISOR, {"type": "call_ended", "call": call_summary(call)})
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


def live_ids() -> list[str]:
    return list(_live.keys())
