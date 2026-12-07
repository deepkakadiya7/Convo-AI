"""Calls, live operations, analytics, knowledge base and callbacks (all tenant-scoped)."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from .. import db, services
from ..ai import pipeline, qa, sentiment, transcribe
from ..ai.intent import classifier
from ..ai.intent_data import INTENTS
from ..ai.pii import mask_phone, redact
from ..demo_data import SCENARIOS
from ..models import Call, Callback, KnowledgeArticle, Organization, User
from ..realtime import floor_channel, hub
from ..security import current_user, is_manager

router = APIRouter(prefix="/api", tags=["calls"])


# --------------------------------------------------------------------------- schemas

class StartCall(BaseModel):
    customer_name: str = Field("Customer", max_length=80)
    customer_phone: str | None = Field(None, max_length=32)
    channel: str = Field("voice", pattern="^(voice|chat)$")
    language: str = Field("en-IN", max_length=12)


class UtteranceIn(BaseModel):
    speaker: str = Field(pattern="^(agent|customer|ai)$")
    text: str = Field(min_length=1, max_length=4000)
    offset_ms: int | None = None


class EndCall(BaseModel):
    csat: int | None = Field(None, ge=1, le=5)
    comment: str | None = Field(None, max_length=1000)


class WrapUp(BaseModel):
    disposition: str = Field(min_length=2, max_length=40)
    notes: str = Field("", max_length=4000)
    follow_up: bool = False


class CoachIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class ImportTranscript(BaseModel):
    transcript: str = Field(min_length=10, max_length=100_000)
    customer_name: str = Field("Imported call", max_length=80)
    language: str = "en-IN"


class AnalyzeText(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class ArticleIn(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    category: str = Field(min_length=2, max_length=40)
    content: str = Field(min_length=10, max_length=10_000)
    tags: list[str] = []
    status: str = Field("published", pattern="^(published|draft)$")


class ArticlePatch(BaseModel):
    title: str | None = Field(None, min_length=3, max_length=160)
    category: str | None = Field(None, min_length=2, max_length=40)
    content: str | None = Field(None, min_length=10, max_length=10_000)
    tags: list[str] | None = None
    status: str | None = Field(None, pattern="^(published|draft)$")


class CallbackIn(BaseModel):
    call_id: str | None = None
    name: str = Field("Customer", max_length=80)
    phone: str = Field(min_length=6, max_length=32)
    reason: str = Field("", max_length=1000)
    assigned_to: str | None = None


class CallbackPatch(BaseModel):
    status: str | None = Field(None, pattern="^(pending|scheduled|done)$")
    assigned_to: str | None = None


def _nf(exc: Exception) -> HTTPException:
    return HTTPException(404, "Call not found")


def scoped(stmt, user: User):
    stmt = stmt.where(Call.org_id == user.org_id)
    if user.role == "agent":
        stmt = stmt.where(Call.agent_id == user.id)
    return stmt


# --------------------------------------------------------------------------- reference data

@router.get("/intents")
async def intents():
    return [{"key": k, "label": v} for k, v in INTENTS.items()]


@router.get("/qa/framework")
async def qa_framework():
    return {
        "sections": [{"key": k, "name": n, "weight": w} for k, (n, w) in qa.SECTIONS.items()],
        "criteria": [{"key": c.key, "section": c.section, "name": c.name, "weight": c.weight, "critical": c.critical} for c in qa.CRITERIA],
    }


@router.get("/demo/scenarios")
async def scenarios(_: User = Depends(current_user)):
    return SCENARIOS


@router.get("/agents")
async def agents(user: User = Depends(current_user)):
    async with db.SessionLocal() as s:
        rows = (await s.execute(select(User).where(User.org_id == user.org_id, User.active.is_(True)).order_by(User.name))).scalars().all()
    return [{"id": a.id, "name": a.name, "team": a.team, "role": a.role, "status": a.status, "languages": a.languages} for a in rows]


# --------------------------------------------------------------------------- calls

@router.post("/calls", status_code=201)
async def start_call(body: StartCall, user: User = Depends(current_user)):
    call = await services.start_call(org_id=user.org_id, agent_id=user.id, source="console", **body.model_dump())
    return services.call_summary(call)


@router.get("/calls/live")
async def live_calls(user: User = Depends(current_user)):
    async with db.SessionLocal() as s:
        rows = (await s.execute(scoped(select(Call).where(Call.status == "live"), user).order_by(Call.started_at.desc()).limit(100))).scalars().unique().all()
    return [services.call_summary(c) for c in rows]


@router.get("/calls")
async def list_calls(
    user: User = Depends(current_user),
    q: str | None = Query(None, max_length=200),
    intent: str | None = None,
    sentiment_label: str | None = Query(None, alias="sentiment"),
    agent_id: str | None = None,
    channel: str | None = None,
    escalated: bool | None = None,
    resolved: bool | None = None,
    min_qa: float | None = None,
    max_qa: float | None = None,
    status: str | None = None,
    sort: str = Query("recent", pattern="^(recent|qa_asc|qa_desc|risk)$"),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    stmt = scoped(select(Call), user)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Call.transcript_text.ilike(like), Call.summary.ilike(like), Call.customer_name.ilike(like), Call.id.ilike(like)))
    for column, value in ((Call.intent, intent), (Call.sentiment_label, sentiment_label), (Call.agent_id, agent_id),
                          (Call.channel, channel), (Call.escalated, escalated), (Call.resolved, resolved), (Call.status, status)):
        if value is not None and value != "":
            stmt = stmt.where(column == value)
    if min_qa is not None:
        stmt = stmt.where(Call.qa_score >= min_qa)
    if max_qa is not None:
        stmt = stmt.where(Call.qa_score <= max_qa)
    order = {"recent": Call.started_at.desc(), "qa_asc": Call.qa_score.asc(), "qa_desc": Call.qa_score.desc(), "risk": Call.escalation_risk.desc()}[sort]
    async with db.SessionLocal() as s:
        total = (await s.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        rows = (await s.execute(stmt.order_by(order).limit(limit).offset(offset))).scalars().unique().all()
    return {"total": total, "items": [services.call_summary(c) for c in rows]}


@router.get("/calls/{call_id}")
async def get_call(call_id: str, user: User = Depends(current_user)):
    try:
        return services.call_detail(await services.get_call(call_id, user))
    except services.NotFound as exc:
        raise _nf(exc) from exc


async def _own_live_call(call_id: str, user: User) -> Call:
    try:
        call = await services.get_call(call_id, user)
    except services.NotFound as exc:
        raise _nf(exc) from exc
    if user.role == "agent" and call.agent_id != user.id:
        raise HTTPException(403, "Only the handling agent can do that")
    return call


@router.post("/calls/{call_id}/utterances")
async def add_utterance(call_id: str, body: UtteranceIn, user: User = Depends(current_user)):
    await _own_live_call(call_id, user)
    try:
        turn, insights = await services.add_utterance(call_id, body.speaker, body.text, body.offset_ms)
    except services.Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"utterance": services.utterance_dict(turn), "insights": insights}


@router.post("/calls/{call_id}/end")
async def end_call(call_id: str, body: EndCall | None = None, user: User = Depends(current_user)):
    await _own_live_call(call_id, user)
    call = await services.end_call(call_id, csat=body.csat if body else None)
    return services.call_detail(await services.get_call(call.id))


@router.post("/calls/{call_id}/wrap-up")
async def wrap_up(call_id: str, body: WrapUp, user: User = Depends(current_user)):
    call = await _own_live_call(call_id, user)
    if call.status == "live":
        raise HTTPException(409, "End the call before wrapping up")
    async with db.SessionLocal() as s:
        c = await s.get(Call, call_id)
        c.disposition, c.agent_notes = body.disposition, body.notes or None
        if body.follow_up and c.customer_phone:
            s.add(Callback(org_id=c.org_id, call_id=c.id, name=c.customer_name, phone=c.customer_phone, assigned_to=c.agent_id,
                           reason=f"Follow-up: {body.notes[:300] or c.summary or ''}", priority="high" if c.escalated else "normal"))
        await s.commit()
    if call.agent_id:
        await services.set_status(call.agent_id, "available")
    await hub.broadcast(floor_channel(user.org_id), {"type": "call_wrapped", "call_id": call_id, "disposition": body.disposition})
    return services.call_detail(await services.get_call(call_id))


@router.post("/calls/{call_id}/coach")
async def coach(call_id: str, body: CoachIn, user: User = Depends(is_manager)):
    try:
        call = await services.get_call(call_id, user)
    except services.NotFound as exc:
        raise _nf(exc) from exc
    if call.status != "live":
        raise HTTPException(409, "Call has ended")
    return await services.coach_note(call_id, user, body.text)


@router.post("/calls/import", status_code=201)
async def import_transcript(body: ImportTranscript, user: User = Depends(current_user)):
    pairs = pipeline.parse_transcript(body.transcript)
    if len(pairs) < 2:
        raise HTTPException(422, "Could not find speaker-labelled lines. Use 'Agent: ...' and 'Customer: ...'.")
    call = await services.start_call(org_id=user.org_id, agent_id=user.id, customer_name=body.customer_name,
                                     customer_phone=None, language=body.language, source="import")
    offset = 0
    for speaker, text in pairs:
        await services.add_utterance(call.id, speaker, text, offset)
        offset += int(len(text.split()) / 2.4 * 1000) + 1500
    await services.end_call(call.id)
    await services.set_status(user.id, "available")
    return services.call_detail(await services.get_call(call.id))


@router.post("/analyze")
async def analyze(body: AnalyzeText, _: User = Depends(current_user)):
    clean, pii = redact(body.text)
    s = sentiment.score(clean)
    pred = classifier.predict(clean)
    return {"redacted": clean, "pii": pii, "sentiment": s, "sentiment_label": sentiment.label(s), "intent": pred.intent,
            "intent_label": pred.label, "confidence": pred.confidence, "top": pred.top,
            "escalation_signals": [p for p, _ in sentiment.escalation_signals(clean)]}


@router.post("/transcribe")
async def transcribe_audio(file: UploadFile = File(...), language: str = Form("en-IN"), _: User = Depends(current_user)):
    audio = await file.read()
    if len(audio) > 25 * 1024 * 1024:
        raise HTTPException(413, "Audio larger than 25 MB")
    try:
        return await transcribe.transcribe(audio, file.filename or "audio.webm", file.content_type or "audio/webm", language)
    except transcribe.TranscriptionUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"Transcription provider error: {exc}") from exc


# --------------------------------------------------------------------------- analytics

async def _completed(user: User, days: int, agent_id: str | None = None) -> list[Call]:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    stmt = scoped(select(Call).where(Call.status == "completed", Call.started_at >= since), user)
    if agent_id and user.role != "agent":
        stmt = stmt.where(Call.agent_id == agent_id)
    async with db.SessionLocal() as s:
        return list((await s.execute(stmt)).scalars().unique().all())


def _pct(n: int, d: int) -> float:
    return round(n / d * 100, 1) if d else 0.0


def _avg(values) -> float | None:
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 2) if values else None


@router.get("/analytics/overview")
async def overview(user: User = Depends(current_user), days: int = Query(30, ge=1, le=365), agent_id: str | None = None):
    calls = await _completed(user, days, agent_id)
    async with db.SessionLocal() as s:
        cb = select(func.count()).select_from(Callback).where(Callback.org_id == user.org_id, Callback.status == "pending")
        if user.role == "agent":
            cb = cb.where(Callback.assigned_to == user.id)
        pending = (await s.execute(cb)).scalar_one()
        live = (await s.execute(scoped(select(func.count()).select_from(Call).where(Call.status == "live"), user))).scalar_one()
        online = (await s.execute(select(User.status, func.count()).where(User.org_id == user.org_id, User.active.is_(True)).group_by(User.status))).all()

    daily: dict[str, list[Call]] = defaultdict(list)
    for c in calls:
        daily[services.aware(c.started_at).date().isoformat()].append(c)
    today = datetime.now(timezone.utc).date()
    series = []
    for i in range(days - 1, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        items = daily.get(d, [])
        series.append({"date": d, "calls": len(items), "avg_qa": _avg([c.qa_score for c in items]),
                       "avg_sentiment": _avg([c.sentiment_avg for c in items]),
                       "escalation_rate": _pct(sum(c.escalated for c in items), len(items))})
    hours = Counter(services.aware(c.started_at).astimezone(timezone(timedelta(hours=5, minutes=30))).hour for c in calls)
    total = len(calls)
    return {
        "kpis": {
            "total_calls": total,
            "avg_qa": _avg([c.qa_score for c in calls]),
            "avg_csat": _avg([c.csat for c in calls]),
            "resolution_rate": _pct(sum(c.resolved for c in calls), total),
            "escalation_rate": _pct(sum(c.escalated for c in calls), total),
            "avg_handle_time_sec": int(sum(c.duration_sec for c in calls) / total) if total else 0,
            "compliance_flags": sum(1 for c in calls if c.qa_breakdown and c.qa_breakdown.get("critical_failures")),
            "pii_redactions": sum(c.pii_redactions for c in calls),
            "live_calls": live,
            "pending_callbacks": pending,
            "agents_by_status": {k: v for k, v in online},
        },
        "daily": series,
        "hourly": [{"hour": h, "calls": hours.get(h, 0)} for h in range(8, 22)],
        "intents": [{"key": k, "label": INTENTS.get(k, k), "count": v} for k, v in Counter(c.intent for c in calls if c.intent).most_common()],
        "sentiment": [{"label": k, "count": sum(1 for c in calls if c.sentiment_label == k)} for k in ("positive", "neutral", "negative")],
        "channels": [{"channel": k, "count": sum(1 for c in calls if c.channel == k)} for k in ("voice", "chat")],
        "languages": [{"language": k, "count": v} for k, v in Counter(c.language for c in calls).most_common()],
        "dispositions": [{"disposition": k, "count": v} for k, v in Counter(c.disposition for c in calls if c.disposition).most_common()],
    }


@router.get("/analytics/agents")
async def agent_leaderboard(user: User = Depends(is_manager), days: int = Query(30, ge=1, le=365)):
    calls = await _completed(user, days)
    async with db.SessionLocal() as s:
        agents = {a.id: a for a in (await s.execute(select(User).where(User.org_id == user.org_id))).scalars().all()}
    rows = []
    for aid, agent in agents.items():
        mine = [c for c in calls if c.agent_id == aid]
        if not mine:
            continue
        crit: dict[str, list[float]] = defaultdict(list)
        for c in mine:
            for r in (c.qa_breakdown or {}).get("criteria", []):
                if r["score"] is not None:
                    crit[r["name"]].append(r["score"])
        weakest = sorted(((n, sum(v) / len(v)) for n, v in crit.items()), key=lambda kv: kv[1])[:2]
        rows.append({
            "agent": {"id": aid, "name": agent.name, "team": agent.team, "status": agent.status},
            "calls": len(mine),
            "avg_qa": _avg([c.qa_score for c in mine]),
            "avg_csat": _avg([c.csat for c in mine]),
            "resolution_rate": _pct(sum(c.resolved for c in mine), len(mine)),
            "escalation_rate": _pct(sum(c.escalated for c in mine), len(mine)),
            "avg_handle_time_sec": int(sum(c.duration_sec for c in mine) / len(mine)),
            "coaching_focus": [{"criterion": n, "avg": round(v * 100, 1)} for n, v in weakest],
        })
    rows.sort(key=lambda r: r["avg_qa"] or 0, reverse=True)
    return rows


@router.get("/analytics/qa")
async def qa_analytics(user: User = Depends(current_user), days: int = Query(30, ge=1, le=365)):
    calls = await _completed(user, days)
    stats: dict[str, dict] = {}
    sections: dict[str, list[float]] = defaultdict(list)
    for c in calls:
        for r in (c.qa_breakdown or {}).get("criteria", []):
            st = stats.setdefault(r["key"], {"key": r["key"], "name": r["name"], "section": r["section"], "applicable": 0, "passed": 0, "critical": r["critical"]})
            if r["passed"] is not None:
                st["applicable"] += 1
                st["passed"] += int(r["passed"])
        for sec in (c.qa_breakdown or {}).get("sections", []):
            if sec["score"] is not None:
                sections[sec["key"]].append(sec["score"])
    criteria = sorted(({**v, "pass_rate": _pct(v["passed"], v["applicable"])} for v in stats.values()), key=lambda r: r["pass_rate"])
    buckets = Counter(min(9, int(c.qa_score // 10)) for c in calls if c.qa_score is not None)
    return {
        "criteria": criteria,
        "sections": [{"key": k, "name": qa.SECTIONS[k][0], "avg": _avg(v)} for k, v in sections.items()],
        "distribution": [{"range": f"{b * 10}-{b * 10 + 9}", "count": buckets.get(b, 0)} for b in range(10)],
        "escalation_reasons": [{"reason": k, "count": v} for k, v in Counter(c.escalation_reason for c in calls if c.escalated and c.escalation_reason).most_common(8)],
    }


# --------------------------------------------------------------------------- knowledge base

def _article(a: KnowledgeArticle) -> dict:
    return {"id": a.id, "title": a.title, "category": a.category, "content": a.content, "tags": a.tags or [],
            "status": a.status, "uses": a.uses, "updated_at": services.aware(a.updated_at)}


@router.get("/knowledge")
async def list_articles(user: User = Depends(current_user)):
    async with db.SessionLocal() as s:
        stmt = select(KnowledgeArticle).where(KnowledgeArticle.org_id == user.org_id)
        if user.role == "agent":
            stmt = stmt.where(KnowledgeArticle.status == "published")
        rows = (await s.execute(stmt.order_by(KnowledgeArticle.category, KnowledgeArticle.title))).scalars().all()
    return [_article(a) for a in rows]


@router.get("/knowledge/search")
async def search_articles(user: User = Depends(current_user), q: str = Query(min_length=1, max_length=300), k: int = Query(5, ge=1, le=10)):
    idx = await services.kb_for(user.org_id)
    return [{"id": d.id, "title": d.title, "category": d.category, "snippet": d.content[:240], "score": s} for d, s in idx.search(q, k=k)]


@router.post("/knowledge", status_code=201)
async def create_article(body: ArticleIn, user: User = Depends(is_manager)):
    async with db.SessionLocal() as s:
        a = KnowledgeArticle(org_id=user.org_id, **body.model_dump())
        s.add(a)
        await s.commit()
    await services.refresh_knowledge_index(user.org_id)
    await services.audit(user.org_id, user, "knowledge.created", a.title)
    return _article(a)


@router.patch("/knowledge/{article_id}")
async def update_article(article_id: str, body: ArticlePatch, user: User = Depends(is_manager)):
    async with db.SessionLocal() as s:
        a = await s.get(KnowledgeArticle, article_id)
        if not a or a.org_id != user.org_id:
            raise HTTPException(404, "Article not found")
        for k, v in body.model_dump(exclude_none=True).items():
            setattr(a, k, v)
        await s.commit()
    await services.refresh_knowledge_index(user.org_id)
    await services.audit(user.org_id, user, "knowledge.updated", a.title)
    return _article(a)


@router.delete("/knowledge/{article_id}", status_code=204)
async def delete_article(article_id: str, user: User = Depends(is_manager)):
    async with db.SessionLocal() as s:
        a = await s.get(KnowledgeArticle, article_id)
        if not a or a.org_id != user.org_id:
            raise HTTPException(404, "Article not found")
        await s.delete(a)
        await s.commit()
    await services.refresh_knowledge_index(user.org_id)
    await services.audit(user.org_id, user, "knowledge.deleted", a.title)


# --------------------------------------------------------------------------- callbacks

def _callback(c: Callback, names: dict[str, str] | None = None) -> dict:
    return {"id": c.id, "call_id": c.call_id, "name": c.name, "phone": c.phone, "reason": c.reason, "priority": c.priority,
            "status": c.status, "assigned_to": c.assigned_to, "assignee": (names or {}).get(c.assigned_to or ""),
            "created_at": services.aware(c.created_at)}


async def _names(org_id: str) -> dict[str, str]:
    async with db.SessionLocal() as s:
        return {u.id: u.name for u in (await s.execute(select(User).where(User.org_id == org_id))).scalars().all()}


@router.get("/callbacks")
async def list_callbacks(user: User = Depends(current_user), status: str | None = None):
    async with db.SessionLocal() as s:
        stmt = select(Callback).where(Callback.org_id == user.org_id).order_by(Callback.created_at.desc()).limit(200)
        if user.role == "agent":
            stmt = stmt.where(Callback.assigned_to == user.id)
        if status:
            stmt = stmt.where(Callback.status == status)
        rows = (await s.execute(stmt)).scalars().all()
    names = await _names(user.org_id)
    return [_callback(c, names) for c in rows]


async def create_callback_for(org_id: str, body: CallbackIn) -> dict:
    priority = "normal"
    async with db.SessionLocal() as s:
        if body.call_id:
            call = await s.get(Call, body.call_id)
            if not call or call.org_id != org_id:
                raise HTTPException(404, "Call not found")
            if call.escalation_risk >= 45:
                priority = "high"
        if body.assigned_to:
            assignee = await s.get(User, body.assigned_to)
            if not assignee or assignee.org_id != org_id:
                raise HTTPException(404, "Assignee not found")
        cb = Callback(org_id=org_id, call_id=body.call_id, name=body.name, phone=mask_phone(body.phone), reason=body.reason,
                      priority=priority, assigned_to=body.assigned_to)
        s.add(cb)
        await s.commit()
    data = _callback(cb, await _names(org_id))
    await hub.broadcast(floor_channel(org_id), {"type": "callback_created", "callback": data})
    if cb.assigned_to:
        await services.notify_user(cb.assigned_to, {"type": "callback_assigned", "callback": data})
    return data


@router.post("/callbacks", status_code=201)
async def create_callback(body: CallbackIn, user: User = Depends(current_user)):
    return await create_callback_for(user.org_id, body)


@router.patch("/callbacks/{callback_id}")
async def update_callback(callback_id: str, body: CallbackPatch, user: User = Depends(current_user)):
    async with db.SessionLocal() as s:
        cb = await s.get(Callback, callback_id)
        if not cb or cb.org_id != user.org_id or (user.role == "agent" and cb.assigned_to != user.id):
            raise HTTPException(404, "Callback not found")
        if body.assigned_to is not None:
            if user.role == "agent":
                raise HTTPException(403, "Only supervisors can reassign callbacks")
            assignee = await s.get(User, body.assigned_to) if body.assigned_to else None
            if body.assigned_to and (not assignee or assignee.org_id != user.org_id):
                raise HTTPException(404, "Assignee not found")
            cb.assigned_to = body.assigned_to or None
        if body.status:
            cb.status = body.status
        await s.commit()
    data = _callback(cb, await _names(user.org_id))
    await hub.broadcast(floor_channel(user.org_id), {"type": "callback_updated", "callback": data})
    if body.assigned_to:
        await services.notify_user(body.assigned_to, {"type": "callback_assigned", "callback": data})
    return data


__all__ = ["router", "create_callback_for", "CallbackIn", "Organization"]
