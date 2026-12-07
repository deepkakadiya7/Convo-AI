"""Public, unauthenticated customer self-service: each workspace gets its own
support page at /support/<slug>. The AI assistant answers from that
workspace's knowledge base and hands off to a human (callback) when the
customer asks for one or the escalation-risk model fires."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from .. import db, services
from ..ai import llm, sentiment
from ..models import Call, KnowledgeArticle, Organization
from ..security import RateLimiter
from .calls import CallbackIn, create_callback_for

router = APIRouter(prefix="/api/public", tags=["public"])
limiter = RateLimiter(limit=40, window_sec=300)

PROMPT = """You are {assistant}, a concise and warm customer support assistant for {company}.
Answer ONLY from the knowledge-base excerpts provided. If they don't cover it, say a human agent will help.
Reply in the customer's language/style (English or Hinglish). Max 3 sentences. Never ask for card numbers, CVV, OTP or passwords."""
HUMAN_WORDS = ("human", "real person", "agent", "call me", "callback", "call back", "insaan")


class ChatStart(BaseModel):
    customer_name: str = Field("Guest", max_length=80)
    language: str = Field("en-IN", max_length=12)


class ChatMessage(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class ChatEnd(BaseModel):
    csat: int | None = Field(None, ge=1, le=5)


class PublicCallback(BaseModel):
    name: str = Field("Customer", max_length=80)
    phone: str = Field(min_length=6, max_length=32, pattern=r"^[+0-9 ()-]{6,32}$")
    reason: str = Field("", max_length=1000)


def _throttle(request: Request) -> None:
    if not limiter.check(request.client.host if request.client else "-"):
        raise HTTPException(429, "Too many messages, please slow down")


async def _org(slug: str) -> Organization:
    async with db.SessionLocal() as s:
        org = (await s.execute(select(Organization).where(Organization.slug == slug))).scalars().first()
    if not org:
        raise HTTPException(404, "Support page not found")
    return org


async def _session(org: Organization, call_id: str) -> Call:
    try:
        call = await services.get_call(call_id, org_id=org.id)
    except services.NotFound as exc:
        raise HTTPException(404, "Conversation not found") from exc
    if call.source != "widget":
        raise HTTPException(404, "Conversation not found")
    return call


@router.get("/{slug}")
async def support_page(slug: str):
    org = await _org(slug)
    cfg = services.org_settings(org)
    return {"name": org.name, "slug": org.slug, "assistant_name": cfg["assistant_name"], "is_demo": org.is_demo}


@router.post("/{slug}/sessions", status_code=201)
async def start(slug: str, body: ChatStart, request: Request):
    _throttle(request)
    org = await _org(slug)
    cfg = services.org_settings(org)
    call = await services.start_call(org_id=org.id, agent_id=None, customer_name=body.customer_name, customer_phone=None,
                                     channel="chat", language=body.language, source="widget")
    greeting = cfg["assistant_greeting"].format(assistant=cfg["assistant_name"], company=org.name)
    turn, _ = await services.add_utterance(call.id, "ai", greeting, 0)
    return {"call_id": call.id, "messages": [services.utterance_dict(turn)]}


@router.post("/{slug}/sessions/{call_id}/messages")
async def message(slug: str, call_id: str, body: ChatMessage, request: Request):
    _throttle(request)
    org = await _org(slug)
    await _session(org, call_id)
    cfg = services.org_settings(org)
    try:
        turn, insights = await services.add_utterance(call_id, "customer", body.text)
    except services.Conflict as exc:
        raise HTTPException(409, "This conversation has ended") from exc

    risk = insights["risk"]["value"]
    articles = insights["articles"]
    lowered = turn["text"].lower()
    wants_human = bool(sentiment.escalation_signals(turn["text"])) or any(w in lowered for w in HUMAN_WORDS)
    escalate = wants_human or risk >= 60

    reply = None
    if escalate:
        reply = ("I'm sorry this has been so frustrating. I'd like a specialist to take this over: "
                 "share your number and a human agent will call you back on priority.")
    elif articles:
        top = articles[0]
        if llm.enabled():
            context = "\n\n".join(f"[{a['title']}] {a['snippet']}" for a in articles)
            system = PROMPT.format(assistant=cfg["assistant_name"], company=org.name)
            reply = await llm.chat(system, f"Knowledge base:\n{context}\n\nCustomer: {turn['text']}", max_tokens=220)
        if not reply:
            async with db.SessionLocal() as s:
                art = await s.get(KnowledgeArticle, top["id"])
                full = art.content if art and art.org_id == org.id else top["snippet"]
                if art and art.org_id == org.id:
                    art.uses += 1
                    await s.commit()
            first = ". ".join(full.split(". ")[:2]).rstrip(".") + "."
            reply = f"Here's what I found in \"{top['title']}\": {first} Did that help, or would you like a human agent?"
    else:
        reply = "I want to make sure you get the right answer. Could you share a bit more detail, or would you like a human agent to call you back?"

    ai_turn, _ = await services.add_utterance(call_id, "ai", reply)
    return {"messages": [services.utterance_dict(turn), services.utterance_dict(ai_turn)], "escalate": escalate,
            "sentiment": insights["sentiment"]["current"], "risk": risk, "intent": insights["intent"]["key"],
            "articles": [{"title": a["title"], "snippet": a["snippet"]} for a in articles]}


@router.post("/{slug}/sessions/{call_id}/callback", status_code=201)
async def request_callback(slug: str, call_id: str, body: PublicCallback, request: Request):
    _throttle(request)
    org = await _org(slug)
    await _session(org, call_id)
    await create_callback_for(org.id, CallbackIn(call_id=call_id, name=body.name, phone=body.phone, reason=body.reason or "Requested from support page"))
    return {"ok": True, "message": "Thanks! A specialist will call you back shortly."}


@router.post("/{slug}/sessions/{call_id}/end")
async def end(slug: str, call_id: str, body: ChatEnd | None = None):
    org = await _org(slug)
    call = await _session(org, call_id)
    if call.status == "live":
        call = await services.end_call(call_id, csat=body.csat if body else None)
    return {"ok": True, "summary": call.summary, "qa_score": call.qa_score}
