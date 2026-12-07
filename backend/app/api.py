"""REST API."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from . import db, services
from .ai import llm, pipeline, qa, sentiment, transcribe
from .ai.intent import classifier
from .ai.intent_data import INTENTS
from .ai.knowledge import index
from .ai.pii import mask_phone
from .config import settings
from .demo_data import SCENARIOS
from .models import Agent, Call, Callback, KnowledgeArticle, utcnow
from .realtime import SUPERVISOR, hub

router = APIRouter(prefix="/api")


# --------------------------------------------------------------------------- schemas

class StartCall(BaseModel):
    agent_id: str | None = None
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


class ImportTranscript(BaseModel):
    transcript: str = Field(min_length=10, max_length=100_000)
    agent_id: str | None = None
    customer_name: str = "Imported call"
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
    category: str | None = None
    content: str | None = Field(None, min_length=10, max_length=10_000)
    tags: list[str] | None = None
    status: str | None = Field(None, pattern="^(published|draft)$")


class CallbackIn(BaseModel):
    call_id: str | None = None
    name: str = Field("Customer", max_length=80)
    phone: str = Field(min_length=6, max_length=32)
    reason: str = Field("", max_length=1000)


class CallbackPatch(BaseModel):
    status: str = Field(pattern="^(pending|scheduled|done)$")


class ChatMessage(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class ChatStart(BaseModel):
    customer_name: str = Field("Guest", max_length=80)
    language: str = "en-IN"


def _not_found(exc: Exception) -> HTTPException:
    return HTTPException(404, f"Not found: {exc}")


# --------------------------------------------------------------------------- meta

@router.get("/health")
async def health():
    db_ok = True
    try:
        async with db.SessionLocal() as s:
            await s.execute(select(1))
    except Exception:  # noqa: BLE001
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "version": settings.version,
        "database": {"ok": db_ok, "dialect": db.engine.dialect.name},
        "ai": {
            "intent_model": {"type": "tfidf(word+char)+logreg", "classes": len(INTENTS), "trained_on": classifier.trained_on},
            "sentiment_model": "vader+domain/hinglish lexicon",
            "knowledge_articles_indexed": len(index),
            "llm": settings.llm_model if llm.enabled() else None,
            "speech_to_text": transcribe.providers() or ["browser (Web Speech API)"],
        },
        "live_calls": len(services.live_ids()),
        "time": utcnow(),
    }


@router.get("/agents")
async def agents():
    async with db.SessionLocal() as s:
        rows = (await s.execute(select(Agent).order_by(Agent.name))).scalars().all()
    return [{"id": a.id, "name": a.name, "team": a.team, "languages": a.languages} for a in rows]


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
async def scenarios():
    return SCENARIOS


# --------------------------------------------------------------------------- calls

@router.post("/calls", status_code=201)
async def start_call(body: StartCall):
    try:
        call = await services.start_call(**body.model_dump())
    except services.NotFound as exc:
        raise _not_found(exc) from exc
    return services.call_summary(call)


@router.get("/calls/live")
async def live_calls():
    async with db.SessionLocal() as s:
        rows = (await s.execute(select(Call).where(Call.status == "live").order_by(Call.started_at.desc()).limit(50))).scalars().unique().all()
    return [services.call_summary(c) for c in rows]


@router.get("/calls")
async def list_calls(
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
    stmt = select(Call)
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
async def get_call(call_id: str):
    try:
        return services.call_detail(await services.get_call(call_id))
    except services.NotFound as exc:
        raise _not_found(exc) from exc


@router.post("/calls/{call_id}/utterances")
async def add_utterance(call_id: str, body: UtteranceIn):
    try:
        turn, insights = await services.add_utterance(call_id, body.speaker, body.text, body.offset_ms)
    except services.NotFound as exc:
        raise _not_found(exc) from exc
    except services.Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"utterance": services.utterance_dict(turn), "insights": insights}


@router.post("/calls/{call_id}/end")
async def end_call(call_id: str, body: EndCall | None = None):
    try:
        call = await services.end_call(call_id, csat=body.csat if body else None)
    except services.NotFound as exc:
        raise _not_found(exc) from exc
    if body and body.comment:
        async with db.SessionLocal() as s:
            c = await s.get(Call, call_id)
            c.csat_comment = body.comment
            await s.commit()
    return services.call_detail(await services.get_call(call.id))


@router.post("/calls/import", status_code=201)
async def import_transcript(body: ImportTranscript):
    """Analyse a recorded call transcript (batch ingestion path)."""
    pairs = pipeline.parse_transcript(body.transcript)
    if len(pairs) < 2:
        raise HTTPException(422, "Could not find speaker-labelled lines. Use 'Agent: ...' and 'Customer: ...'.")
    try:
        call = await services.start_call(agent_id=body.agent_id, customer_name=body.customer_name, customer_phone=None,
                                         channel="voice", language=body.language)
    except services.NotFound as exc:
        raise _not_found(exc) from exc
    offset = 0
    for speaker, text in pairs:
        await services.add_utterance(call.id, speaker, text, offset)
        offset += int(len(text.split()) / 2.6 * 1000) + 1200
    await services.end_call(call.id)
    return services.call_detail(await services.get_call(call.id))


@router.post("/analyze")
async def analyze(body: AnalyzeText):
    """Stateless single-utterance analysis (useful for integrations and demos)."""
    from .ai.pii import redact

    clean, pii = redact(body.text)
    s = sentiment.score(clean)
    pred = classifier.predict(clean)
    return {
        "redacted": clean, "pii": pii, "sentiment": s, "sentiment_label": sentiment.label(s),
        "intent": pred.intent, "intent_label": pred.label, "confidence": pred.confidence, "top": pred.top,
        "escalation_signals": [p for p, _ in sentiment.escalation_signals(clean)],
    }


@router.post("/transcribe")
async def transcribe_audio(file: UploadFile = File(...), language: str = Form("en-IN")):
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

async def _completed_since(days: int) -> list[Call]:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    async with db.SessionLocal() as s:
        stmt = select(Call).where(Call.status == "completed", Call.started_at >= since)
        return list((await s.execute(stmt)).scalars().unique().all())


def _pct(n: int, d: int) -> float:
    return round(n / d * 100, 1) if d else 0.0


def _avg(values: list[float]) -> float | None:
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 2) if values else None


@router.get("/analytics/overview")
async def overview(days: int = Query(30, ge=1, le=365)):
    calls = await _completed_since(days)
    async with db.SessionLocal() as s:
        pending = (await s.execute(select(func.count()).select_from(Callback).where(Callback.status == "pending"))).scalar_one()
        live = (await s.execute(select(func.count()).select_from(Call).where(Call.status == "live"))).scalar_one()

    daily: dict[str, list[Call]] = defaultdict(list)
    for c in calls:
        daily[services._aware(c.started_at).date().isoformat()].append(c)
    today = datetime.now(timezone.utc).date()
    series = []
    for i in range(days - 1, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        items = daily.get(d, [])
        series.append({
            "date": d,
            "calls": len(items),
            "avg_qa": _avg([c.qa_score for c in items]),
            "avg_sentiment": _avg([c.sentiment_avg for c in items]),
            "escalation_rate": _pct(sum(c.escalated for c in items), len(items)),
        })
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
        },
        "daily": series,
        "intents": [{"key": k, "label": INTENTS.get(k, k), "count": v} for k, v in Counter(c.intent for c in calls if c.intent).most_common()],
        "sentiment": [{"label": k, "count": sum(1 for c in calls if c.sentiment_label == k)} for k in ("positive", "neutral", "negative")],
        "channels": [{"channel": k, "count": sum(1 for c in calls if c.channel == k)} for k in ("voice", "chat")],
        "languages": [{"language": k, "count": v} for k, v in Counter(c.language for c in calls).most_common()],
    }


@router.get("/analytics/agents")
async def agent_leaderboard(days: int = Query(30, ge=1, le=365)):
    calls = await _completed_since(days)
    async with db.SessionLocal() as s:
        agents = {a.id: a for a in (await s.execute(select(Agent))).scalars().all()}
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
            "agent": {"id": aid, "name": agent.name, "team": agent.team},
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
async def qa_analytics(days: int = Query(30, ge=1, le=365)):
    calls = await _completed_since(days)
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
    criteria = [{**v, "pass_rate": _pct(v["passed"], v["applicable"])} for v in stats.values()]
    criteria.sort(key=lambda r: r["pass_rate"])
    buckets = Counter()
    for c in calls:
        if c.qa_score is not None:
            buckets[min(9, int(c.qa_score // 10))] += 1
    return {
        "criteria": criteria,
        "sections": [{"key": k, "name": qa.SECTIONS[k][0], "avg": _avg(v)} for k, v in sections.items()],
        "distribution": [{"range": f"{b * 10}-{b * 10 + 9}", "count": buckets.get(b, 0)} for b in range(10)],
        "escalation_reasons": [{"reason": k, "count": v} for k, v in Counter(c.escalation_reason for c in calls if c.escalated and c.escalation_reason).most_common(8)],
    }


# --------------------------------------------------------------------------- knowledge base

def _article(a: KnowledgeArticle) -> dict:
    return {"id": a.id, "title": a.title, "category": a.category, "content": a.content, "tags": a.tags or [],
            "status": a.status, "uses": a.uses, "updated_at": services._aware(a.updated_at)}


@router.get("/knowledge")
async def list_articles():
    async with db.SessionLocal() as s:
        rows = (await s.execute(select(KnowledgeArticle).order_by(KnowledgeArticle.category, KnowledgeArticle.title))).scalars().all()
    return [_article(a) for a in rows]


@router.get("/knowledge/search")
async def search_articles(q: str = Query(min_length=1, max_length=300), k: int = Query(5, ge=1, le=10)):
    return [{"id": d.id, "title": d.title, "category": d.category, "snippet": d.content[:240], "score": s} for d, s in index.search(q, k=k)]


@router.post("/knowledge", status_code=201)
async def create_article(body: ArticleIn):
    async with db.SessionLocal() as s:
        a = KnowledgeArticle(**body.model_dump())
        s.add(a)
        await s.commit()
    await services.refresh_knowledge_index()
    return _article(a)


@router.patch("/knowledge/{article_id}")
async def update_article(article_id: str, body: ArticlePatch):
    async with db.SessionLocal() as s:
        a = await s.get(KnowledgeArticle, article_id)
        if not a:
            raise HTTPException(404, "Article not found")
        for k, v in body.model_dump(exclude_none=True).items():
            setattr(a, k, v)
        await s.commit()
    await services.refresh_knowledge_index()
    return _article(a)


@router.delete("/knowledge/{article_id}", status_code=204)
async def delete_article(article_id: str):
    async with db.SessionLocal() as s:
        a = await s.get(KnowledgeArticle, article_id)
        if not a:
            raise HTTPException(404, "Article not found")
        await s.delete(a)
        await s.commit()
    await services.refresh_knowledge_index()


# --------------------------------------------------------------------------- callbacks

def _callback(c: Callback) -> dict:
    return {"id": c.id, "call_id": c.call_id, "name": c.name, "phone": c.phone, "reason": c.reason,
            "priority": c.priority, "status": c.status, "created_at": services._aware(c.created_at)}


@router.get("/callbacks")
async def list_callbacks(status: str | None = None):
    async with db.SessionLocal() as s:
        stmt = select(Callback).order_by(Callback.created_at.desc()).limit(100)
        if status:
            stmt = stmt.where(Callback.status == status)
        rows = (await s.execute(stmt)).scalars().all()
    return [_callback(c) for c in rows]


@router.post("/callbacks", status_code=201)
async def create_callback(body: CallbackIn):
    priority = "normal"
    async with db.SessionLocal() as s:
        if body.call_id:
            call = await s.get(Call, body.call_id)
            if not call:
                raise HTTPException(404, "Call not found")
            if call.escalation_risk >= 45:
                priority = "high"
        cb = Callback(call_id=body.call_id, name=body.name, phone=mask_phone(body.phone), reason=body.reason, priority=priority)
        s.add(cb)
        await s.commit()
    data = _callback(cb)
    await hub.broadcast(SUPERVISOR, {"type": "callback_created", "callback": data})
    return data


@router.patch("/callbacks/{callback_id}")
async def update_callback(callback_id: str, body: CallbackPatch):
    async with db.SessionLocal() as s:
        cb = await s.get(Callback, callback_id)
        if not cb:
            raise HTTPException(404, "Callback not found")
        cb.status = body.status
        await s.commit()
    data = _callback(cb)
    await hub.broadcast(SUPERVISOR, {"type": "callback_updated", "callback": data})
    return data


# --------------------------------------------------------------------------- self-service assistant

GREETING = "Hi! I'm Vaani, the VaaniTel virtual assistant. Tell me what's going on and I'll try to sort it out, or connect you with a person."
ASSIST_PROMPT = """You are Vaani, a concise and warm customer support assistant for VaaniTel, an Indian telecom and e-commerce company.
Answer ONLY from the knowledge-base excerpts provided. If they don't cover it, say a human agent will help.
Reply in the customer's language/style (English or Hinglish). Max 3 sentences. Never ask for card numbers, CVV, OTP or passwords."""


@router.post("/assistant/sessions", status_code=201)
async def assistant_start(body: ChatStart):
    call = await services.start_call(agent_id=None, customer_name=body.customer_name, customer_phone=None, channel="chat", language=body.language)
    turn, _ = await services.add_utterance(call.id, "ai", GREETING, 0)
    return {"call_id": call.id, "messages": [services.utterance_dict(turn)]}


@router.post("/assistant/{call_id}/messages")
async def assistant_message(call_id: str, body: ChatMessage):
    try:
        turn, insights = await services.add_utterance(call_id, "customer", body.text)
    except services.NotFound as exc:
        raise _not_found(exc) from exc
    except services.Conflict as exc:
        raise HTTPException(409, str(exc)) from exc

    risk = insights["risk"]["value"]
    articles = insights["articles"]
    wants_human = bool(sentiment.escalation_signals(turn["text"])) or any(
        w in turn["text"].lower() for w in ("human", "real person", "agent", "call me", "callback"))
    escalate = wants_human or risk >= 60

    reply = None
    if escalate:
        reply = ("I'm sorry this has been so frustrating. I'd like a specialist to take this over: "
                 "share your number and a human agent will call you back on priority.")
    elif articles:
        top = articles[0]
        if llm.enabled():
            context = "\n\n".join(f"[{a['title']}] {a['snippet']}" for a in articles)
            reply = await llm.chat(ASSIST_PROMPT, f"Knowledge base:\n{context}\n\nCustomer: {turn['text']}", max_tokens=220)
        if not reply:
            async with db.SessionLocal() as s:
                art = await s.get(KnowledgeArticle, top["id"])
                full = art.content if art else top["snippet"]
                if art:
                    art.uses += 1
                    await s.commit()
            first = ". ".join(full.split(". ")[:2]).rstrip(".") + "."
            reply = f"Here's what I found in \"{top['title']}\": {first} Did that help, or would you like a human agent?"
    else:
        reply = "I want to make sure you get the right answer. Could you share a bit more detail, or would you like a human agent to call you back?"

    ai_turn, _ = await services.add_utterance(call_id, "ai", reply)
    return {
        "messages": [services.utterance_dict(turn), services.utterance_dict(ai_turn)],
        "escalate": escalate,
        "sentiment": insights["sentiment"]["current"],
        "risk": risk,
        "intent": insights["intent"]["key"],
        "articles": articles,
    }


@router.post("/assistant/{call_id}/end")
async def assistant_end(call_id: str, body: EndCall | None = None):
    return await end_call(call_id, body)
