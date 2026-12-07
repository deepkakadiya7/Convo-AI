"""Organization bootstrap and the idempotent demo workspace.

The demo workspace ("VaaniTel", a fictional telecom) gets an admin, a
supervisor, eight agents, a knowledge base and ~160 call transcripts. The
transcripts are generated; every score on them is computed by the real
analysis pipeline.
"""

from __future__ import annotations

import logging
import os
import random
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from . import db
from .ai.intent_data import INTENTS
from .ai.pii import mask_phone
from .ai.pipeline import LiveCall, final_analysis
from .ai.summarize import local_summary
from .demo_data import AGENTS, CUSTOMER_NAMES, KNOWLEDGE, generate_call
from .models import Call, Callback, KnowledgeArticle, Organization, User, Utterance, new_id
from .security import hash_password
from .services import DEFAULT_ORG_SETTINGS, apply_analysis

log = logging.getLogger("vaanidesk.seed")

DEMO_SLUG = "vaanitel"
DEMO_PASSWORD = os.getenv("DEMO_PASSWORD", "Demo@2026")
DEMO_USERS = {
    "admin": ("usr_demo_admin", "Aarti Desai", "admin@vaanitel.demo", "Operations"),
    "supervisor": ("usr_demo_sup", "Rohit Kapoor", "supervisor@vaanitel.demo", "Floor"),
    "agent": ("ag_priya", None, None, None),  # Priya, the first seeded agent
}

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


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "workspace"


async def unique_slug(name: str) -> str:
    base = slugify(name)
    async with db.SessionLocal() as s:
        slug, n = base, 1
        while (await s.execute(select(Organization.id).where(Organization.slug == slug))).first():
            n += 1
            slug = f"{base}-{n}"
    return slug


async def seed_starter_kb(org_id: str, company: str) -> None:
    """New workspaces start with a template knowledge base they can edit."""
    async with db.SessionLocal() as s:
        for title, cat, tags, content in KNOWLEDGE:
            s.add(KnowledgeArticle(org_id=org_id, title=title, category=cat, tags=tags,
                                   content=content.replace("VaaniTel", company)))
        await s.commit()


async def seed_demo(n_calls: int = 160, seed_value: int = 42) -> dict:
    async with db.SessionLocal() as s:
        org = (await s.execute(select(Organization).where(Organization.slug == DEMO_SLUG))).scalars().first()
        if not org:
            org = Organization(id="org_vaanitel", name="VaaniTel", slug=DEMO_SLUG, is_demo=True, settings=dict(DEFAULT_ORG_SETTINGS))
            s.add(org)
            pw = hash_password(DEMO_PASSWORD)
            for role in ("admin", "supervisor"):
                uid, name, email, team = DEMO_USERS[role]
                s.add(User(id=uid, org_id=org.id, name=name, email=email, password_hash=pw, role=role, team=team,
                           languages=["en-IN", "hi-IN"], is_seed=True))
            for aid, name, team, langs, _ in AGENTS:
                s.add(User(id=aid, org_id=org.id, name=name, email=f"{name.split()[0].lower()}@vaanitel.demo",
                           password_hash=pw, role="agent", team=team, languages=langs, is_seed=True))
            await s.commit()
            await seed_starter_kb(org.id, "VaaniTel")
        org_id = org.id
        existing = (await s.execute(select(func.count()).select_from(Call).where(Call.org_id == org_id))).scalar_one()
        if existing:
            return {"seeded": False, "calls": existing}

    rng = random.Random(seed_value)
    now = datetime.now(timezone.utc)
    intents, weights = zip(*INTENT_WEIGHTS.items())
    calls: list[Call] = []
    for _ in range(n_calls):
        intent = rng.choices(intents, weights=weights)[0]
        candidates = [a for a in AGENTS if intent in TEAM_INTENTS[a[2]]] or AGENTS
        aid, name, _team, langs, skill = rng.choice(candidates)
        gen = generate_call(rng, intent, skill, name)

        state = LiveCall(new_id("call"))
        for speaker, text, offset in gen["turns"]:
            state.add(speaker, text, offset)
        result = final_analysis(state.turns)
        summary, actions = local_summary(state.turns, result["intent"], result["resolved"], result["escalated"])

        day = rng.choices(range(30), weights=[1.0 + (30 - d) / 30 for d in range(30)])[0]
        started = (now - timedelta(days=day)).replace(hour=rng.randint(3, 15), minute=rng.randint(0, 59), second=rng.randint(0, 59))
        if started > now:
            started -= timedelta(days=1)
        duration = int(state.turns[-1]["offset_ms"] / 1000) + rng.randint(5, 40)

        call = Call(
            id=state.call_id, org_id=org_id, agent_id=aid, source="seed",
            customer_name=rng.choice(CUSTOMER_NAMES),
            customer_phone=mask_phone(f"+91 9{rng.randint(100000000, 999999999)}"),
            channel="voice" if rng.random() < 0.82 else "chat",
            language=rng.choice(langs), status="completed",
            started_at=started, ended_at=started + timedelta(seconds=duration), duration_sec=duration,
            summary=summary, action_items=actions, pii_redactions=state.pii_count,
            transcript_text="\n".join(f"{t['speaker']}: {t['text']}" for t in state.turns),
        )
        apply_analysis(call, result)
        call.disposition = "Escalated" if result["escalated"] else "Resolved" if result["resolved"] else "Follow-up required"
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
        for idx, c in enumerate([c for c in calls if c.escalated][:6]):
            s.add(Callback(org_id=org_id, call_id=c.id, name=c.customer_name, phone=c.customer_phone or "", priority="high",
                           assigned_to=c.agent_id,
                           reason=f"Escalated {INTENTS.get(c.intent or '', 'call')}: {c.escalation_reason or 'customer unhappy'}",
                           status="pending" if idx < 4 else "done"))
        await s.commit()
    log.info("Seeded %d demo calls", len(calls))
    return {"seeded": True, "calls": len(calls)}
