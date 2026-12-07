"""Idempotent demo seeding: agents, knowledge base and analysed call history."""

from __future__ import annotations

import logging
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from . import db
from .ai.intent_data import INTENTS
from .ai.pii import mask_phone
from .ai.pipeline import LiveCall, final_analysis
from .ai.summarize import local_summary
from .demo_data import AGENTS, CUSTOMER_NAMES, KNOWLEDGE, generate_call
from .models import Agent, Call, Callback, KnowledgeArticle, Utterance, new_id
from .services import apply_analysis

log = logging.getLogger("vaanidesk.seed")

INTENT_WEIGHTS = {
    "billing_dispute": 16, "refund_request": 14, "technical_issue": 18, "payment_failure": 10, "account_access": 8,
    "cancellation": 8, "order_delivery": 12, "plan_change": 6, "complaint_feedback": 5, "general_inquiry": 3,
}
TEAM_INTENTS = {
    "Billing": {"billing_dispute", "refund_request", "payment_failure"},
    "Technical": {"technical_issue", "account_access"},
    "Retention": {"cancellation", "plan_change", "complaint_feedback"},
    "Orders": {"order_delivery", "refund_request", "general_inquiry"},
}


async def seed(n_calls: int = 160, seed_value: int = 42) -> dict:
    async with db.SessionLocal() as s:
        if (await s.execute(select(func.count()).select_from(Agent))).scalar_one() == 0:
            for aid, name, team, langs, _ in AGENTS:
                s.add(Agent(id=aid, name=name, team=team, languages=langs))
            await s.commit()
        if (await s.execute(select(func.count()).select_from(KnowledgeArticle))).scalar_one() == 0:
            for title, cat, tags, content in KNOWLEDGE:
                s.add(KnowledgeArticle(title=title, category=cat, tags=tags, content=content, uses=0))
            await s.commit()
        existing = (await s.execute(select(func.count()).select_from(Call))).scalar_one()
        if existing:
            return {"seeded": False, "calls": existing}

    rng = random.Random(seed_value)
    now = datetime.now(timezone.utc)
    intents, weights = zip(*INTENT_WEIGHTS.items())
    calls: list[Call] = []
    for i in range(n_calls):
        intent = rng.choices(intents, weights=weights)[0]
        candidates = [a for a in AGENTS if intent in TEAM_INTENTS[a[2]]] or AGENTS
        aid, name, team, langs, skill = rng.choice(candidates)
        gen = generate_call(rng, intent, skill, name)

        state = LiveCall(new_id("call"))
        for speaker, text, offset in gen["turns"]:
            state.add(speaker, text, offset)
        result = final_analysis(state.turns)
        summary, actions = local_summary(state.turns, result["intent"], result["resolved"], result["escalated"])

        day = rng.choices(range(30), weights=[1.0 + (30 - d) / 30 for d in range(30)])[0]
        started = (now - timedelta(days=day)).replace(hour=rng.randint(9, 20), minute=rng.randint(0, 59), second=rng.randint(0, 59))
        if started > now:
            started -= timedelta(days=1)
        duration = int(state.turns[-1]["offset_ms"] / 1000) + rng.randint(5, 40)

        call = Call(
            id=state.call_id,
            agent_id=aid,
            customer_name=rng.choice(CUSTOMER_NAMES),
            customer_phone=mask_phone(f"+91 9{rng.randint(100000000, 999999999)}"),
            channel="voice" if rng.random() < 0.82 else "chat",
            language=rng.choice(langs),
            status="completed",
            started_at=started,
            ended_at=started + timedelta(seconds=duration),
            duration_sec=duration,
            summary=summary,
            action_items=actions,
            pii_redactions=state.pii_count,
            transcript_text="\n".join(f"{t['speaker']}: {t['text']}" for t in state.turns),
            analysis_engine="vaani-ml",
        )
        apply_analysis(call, result)
        if rng.random() < 0.65:  # simulated post-call survey response
            base = 3 + 1.6 * result["sentiment_end"] + (0.8 if result["resolved"] else -0.8) + rng.uniform(-0.7, 0.7)
            call.csat = int(min(5, max(1, round(base))))
        call.utterances = [
            Utterance(seq=t["seq"], speaker=t["speaker"], text=t["text"], offset_ms=t["offset_ms"], sentiment=t["sentiment"],
                      sentiment_label=t["sentiment_label"], intent=t["intent"], intent_confidence=t["intent_confidence"], pii=t["pii"],
                      created_at=started + timedelta(milliseconds=t["offset_ms"]))
            for t in state.turns
        ]
        calls.append(call)

    async with db.SessionLocal() as s:
        s.add_all(calls)
        escalated = [c for c in calls if c.escalated][:6]
        for idx, c in enumerate(escalated):
            s.add(Callback(call_id=c.id, name=c.customer_name, phone=c.customer_phone or "", priority="high",
                           reason=f"Escalated {INTENTS.get(c.intent or '', 'call')}: {c.escalation_reason or 'customer unhappy'}",
                           status="pending" if idx < 4 else "done"))
        await s.commit()
    log.info("Seeded %d demo calls", len(calls))
    return {"seeded": True, "calls": len(calls)}
