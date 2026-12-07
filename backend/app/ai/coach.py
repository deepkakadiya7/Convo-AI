"""Real-time agent coaching: next-best-action suggestions during a call.

Runs after every utterance. Each rule looks at the live state of the call
(latest customer turn, sentiment trajectory, risk, what the agent has and
has not done yet) and emits at most one suggestion; the knowledge base adds
article recommendations for the customer's current question or intent.
"""

from __future__ import annotations

from . import qa
from .intent_data import INTENTS
from .knowledge import KnowledgeIndex, index as _default_index

PLAYBOOK: dict[str, str] = {
    "billing_dispute": "Pull up the last two invoices, explain each line item, and raise a billing correction if a duplicate charge is confirmed.",
    "refund_request": "Check the refund status and give an exact timeline (bank credits take 5-7 working days). Share the refund reference number.",
    "payment_failure": "Confirm the UTR/transaction ID. Failed debits auto-reverse in 3-5 working days; raise a payment-reconciliation ticket if older.",
    "technical_issue": "Run basic troubleshooting (restart, update, clear cache), capture the error code, and book a technician if it persists.",
    "account_access": "Verify identity first, then trigger a password reset or unlock. Never ask for the OTP itself.",
    "cancellation": "Ask the reason for leaving and present one relevant retention offer before processing the cancellation.",
    "order_delivery": "Share live tracking status and the courier reference. Offer re-delivery or replacement for damaged/missing items.",
    "plan_change": "Compare the current plan with the two closest options and mention any annual-billing discount.",
    "complaint_feedback": "Apologise, own the issue, and log a formal complaint with a reference number. Offer a supervisor callback if asked.",
    "general_inquiry": "Answer directly and share the help-centre link for self-service next time.",
}


def _suggest(kind: str, priority: str, title: str, message: str, **extra) -> dict:
    return {"type": kind, "priority": priority, "title": title, "message": message, **extra}


def suggestions(turns: list[dict], call_intent: str | None, risk: int, pii_kinds: list[str]) -> list[dict]:
    if not turns:
        return []
    out: list[dict] = []
    agent = [t for t in turns if t["speaker"] in ("agent", "ai")]
    customer = [t for t in turns if t["speaker"] == "customer"]
    last = turns[-1]
    last_customer = customer[-1] if customer else None
    agent_texts = " ".join(t["text"] for t in agent)

    if pii_kinds:
        kinds = ", ".join(sorted(set(pii_kinds)))
        out.append(_suggest("compliance", "high", "Sensitive data redacted", f"Detected and masked {kinds}. Do not repeat it back or ask for it again."))

    if risk >= 70:
        out.append(_suggest("escalation", "high", f"High escalation risk ({risk})", "Acknowledge the frustration, state exactly what you will do and by when, and offer a supervisor callback before they ask."))
    elif risk >= 45:
        out.append(_suggest("escalation", "medium", f"Risk rising ({risk})", "Slow down, summarise the issue back to the customer, and give a concrete next step."))

    if last_customer and last_customer["sentiment"] < -0.3:
        recent_agent = [t for t in agent if t["seq"] > last_customer["seq"] - 3]
        if not any(qa.EMPATHY.search(t["text"]) for t in recent_agent):
            out.append(_suggest("empathy", "high", "Show empathy now", "Try: \"I completely understand how frustrating this is, and I'm going to sort it out for you.\""))

    if len(agent) >= 2 and call_intent in {"account_access", "billing_dispute", "refund_request", "cancellation", "payment_failure"}:
        if not qa.VERIFY.search(agent_texts):
            out.append(_suggest("process", "medium", "Verify the customer", "Confirm the registered mobile number or order ID before discussing account details."))

    if qa.HOLD_ANY.search(last["text"]) and last["speaker"] in ("agent", "ai") and not qa.HOLD_ASK.search(last["text"]):
        out.append(_suggest("process", "medium", "Ask before placing on hold", "Say: \"May I place you on a brief hold while I check this?\""))

    if len(agent) >= 4 and not qa.PARAPHRASE.search(agent_texts):
        out.append(_suggest("discovery", "low", "Confirm understanding", "Restate the issue: \"Just to confirm, the problem is ... is that right?\""))

    if last["speaker"] in ("agent", "ai") and len(last["text"].split()) > 70:
        out.append(_suggest("communication", "low", "Long monologue", "Pause and check the customer is following before continuing."))

    if qa.PROMISE.search(last["text"]) and last["speaker"] in ("agent", "ai"):
        out.append(_suggest("compliance", "high", "Avoid guarantees", "Replace guarantees with a timeline you control: \"I've raised it as priority; you'll hear back within 24 hours.\""))

    if call_intent and call_intent in PLAYBOOK:
        out.append(_suggest("next_best_action", "medium", f"Next best action: {INTENTS[call_intent]}", PLAYBOOK[call_intent], intent=call_intent))

    if len(turns) >= 8 and customer and customer[-1]["sentiment"] > 0.3 and not qa.CONFIRM_RES.search(agent_texts):
        out.append(_suggest("closing", "low", "Confirm and close", "Ask: \"Does that resolve your issue? Is there anything else I can help with?\""))

    return out[:5]


def articles(turns: list[dict], call_intent: str | None, k: int = 3, kb: KnowledgeIndex | None = None) -> list[dict]:
    customer = [t for t in turns if t["speaker"] == "customer"]
    query = " ".join(t["text"] for t in customer[-2:])
    if call_intent:
        query += " " + INTENTS.get(call_intent, "")
    return [
        {"id": d.id, "title": d.title, "category": d.category, "snippet": d.content[:220], "score": s}
        for d, s in (kb or _default_index).search(query, k=k)
    ]
