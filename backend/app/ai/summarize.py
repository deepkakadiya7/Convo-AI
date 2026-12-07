"""Post-call summaries and action items.

The local summariser is extractive: it picks the customer's problem
statement (highest-confidence intent turn), the agent's resolution step and
any commitments ("I will...", "you'll receive..."), then fills a fixed
structure a supervisor can read in ten seconds. With an LLM configured the
same structure is produced abstractively.
"""

from __future__ import annotations

import re

from . import llm
from .intent import classifier
from .intent_data import INTENTS
from .qa import PROMISE, SOLUTION

COMMITMENT = re.compile(
    r"\b(i('ll| will)|we('ll| will)|you('ll| will) (receive|get|see)|within \d+|by (today|tomorrow|monday|tuesday|wednesday|thursday|friday))\b",
    re.IGNORECASE,
)


def _sentence(text: str, limit: int = 160) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "..."


def local_summary(turns: list[dict], intent: str | None, resolved: bool, escalated: bool) -> tuple[str, list[str]]:
    customer = [t for t in turns if t["speaker"] == "customer"]
    agent = [t for t in turns if t["speaker"] in ("agent", "ai")]

    problem = None
    best = 0.0
    for t in customer[:6]:
        p = classifier.predict(t["text"])
        if p.intent and p.confidence > best:
            best, problem = p.confidence, t["text"]
    solution = next((t["text"] for t in agent if SOLUTION.search(t["text"])), None)

    topic = INTENTS.get(intent or "", "a general query").lower()
    parts = [f"Customer contacted support about {topic}."]
    if problem:
        parts.append(f'They said: "{_sentence(problem)}"')
    if solution:
        parts.append(f'Agent response: "{_sentence(solution)}"')
    if escalated:
        parts.append("The call was flagged for escalation.")
    parts.append("Outcome: resolved on the call." if resolved else "Outcome: not confirmed as resolved; follow-up needed.")

    actions: list[str] = []
    for t in agent:
        if COMMITMENT.search(t["text"]) and not PROMISE.search(t["text"]) and len(actions) < 4:
            actions.append(_sentence(t["text"], 120))
    if not resolved and not actions:
        actions.append("Follow up with the customer to confirm the issue is resolved.")
    return " ".join(parts), actions


SUMMARY_PROMPT = """You summarise customer support calls for a team manager who has ten seconds.
Be specific: amounts, dates, what was promised. Do not grade the agent.
Return JSON: {"summary": "2-3 sentences", "action_items": ["short imperative items, max 4"]}"""


async def summarise(turns: list[dict], intent: str | None, resolved: bool, escalated: bool) -> tuple[str, list[str], str]:
    """Returns (summary, action_items, engine)."""
    if llm.enabled() and turns:
        transcript = "\n".join(f"{t['speaker'].upper()}: {t['text']}" for t in turns)[-12000:]
        data = llm.parse_json(await llm.chat(SUMMARY_PROMPT, transcript, json_mode=True))
        if data and isinstance(data.get("summary"), str):
            items = [str(a) for a in data.get("action_items", []) if a][:4]
            return data["summary"], items, "llm"
    summary, items = local_summary(turns, intent, resolved, escalated)
    return summary, items, "local"
