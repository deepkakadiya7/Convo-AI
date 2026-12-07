"""The analysis pipeline: per-utterance (real time) and per-call (final).

    utterance -> PII redaction -> sentiment -> intent -> live metrics
              -> live QA scorecard -> coaching + knowledge suggestions

    call end  -> call intent -> full QA scorecard -> resolution/escalation
              -> summary + action items
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..config import settings
from . import coach, qa, sentiment
from .intent import classifier
from .pii import redact

TRANSFER = re.compile(r"(transfer(ring)? (you|the call)|connect(ing)? you (to|with) (my|a) (supervisor|manager|senior))", re.IGNORECASE)
CUSTOMER_RESOLVED = re.compile(r"\b(that (works|helps|solves|fixed)|it('s| is) (working|fixed|resolved|sorted)|problem solved|perfect|great,? thanks|thank you so much|that's all|all good|got it,? thanks)\b", re.IGNORECASE)


@dataclass
class LiveCall:
    """In-memory state of one call while it is in progress."""

    call_id: str
    turns: list[dict] = field(default_factory=list)
    peak_risk: int = 0
    risk_reason: str | None = None
    pii_count: int = 0
    kb: object | None = None  # the organization's KnowledgeIndex
    threshold: int = 70

    def next_seq(self) -> int:
        return len(self.turns)

    def add(self, speaker: str, text: str, offset_ms: int = 0) -> dict:
        """Analyse one utterance and append it. Returns the stored utterance."""
        clean, pii = redact(text.strip())
        s = sentiment.score(clean)
        pred = classifier.predict(clean) if speaker == "customer" else None
        turn = {
            "seq": self.next_seq(),
            "speaker": speaker,
            "text": clean,
            "offset_ms": offset_ms,
            "sentiment": s,
            "sentiment_label": sentiment.label(s),
            "intent": pred.intent if pred else None,
            "intent_confidence": round(pred.confidence, 4) if pred and pred.intent else None,
            "pii": pii or None,
        }
        self.turns.append(turn)
        self.pii_count += len(pii)
        return turn

    def customer_turns(self) -> list[dict]:
        return [t for t in self.turns if t["speaker"] == "customer"]

    def insights(self) -> dict:
        """Everything the agent console shows after the latest utterance."""
        cust = self.customer_turns()
        risk, reason = sentiment.escalation_risk([(t["text"], t["sentiment"]) for t in cust])
        if risk >= self.peak_risk:
            self.peak_risk, self.risk_reason = risk, reason or self.risk_reason
        call_intent = classifier.predict_call([t["text"] for t in cust]) if cust else None
        intent_key = call_intent.intent if call_intent and call_intent.confidence > 0 else None
        live_qa = qa.evaluate(self.turns)
        last = self.turns[-1] if self.turns else None
        recent = cust[-3:]
        return {
            "call_id": self.call_id,
            "turns": len(self.turns),
            "sentiment": {
                "current": round(sum(t["sentiment"] for t in recent) / len(recent), 3) if recent else 0.0,
                "label": sentiment.label(sum(t["sentiment"] for t in recent) / len(recent)) if recent else "neutral",
                "timeline": [{"seq": t["seq"], "value": t["sentiment"]} for t in cust],
            },
            "risk": {"value": risk, "peak": self.peak_risk, "reason": reason},
            "intent": {
                "key": intent_key,
                "confidence": call_intent.confidence if call_intent else 0.0,
                "top": call_intent.top if call_intent else [],
            },
            "qa": {
                "score": live_qa["score"],
                "grade": live_qa["grade"],
                "checklist": [
                    {"key": c["key"], "name": c["name"], "passed": c["passed"], "section": c["section"]}
                    for c in live_qa["criteria"]
                ],
                "critical_failures": live_qa["critical_failures"],
            },
            "talk_ratio": qa.talk_ratio(self.turns),
            "suggestions": coach.suggestions(self.turns, intent_key, risk, (last or {}).get("pii") or []),
            "articles": coach.articles(self.turns, intent_key, kb=self.kb),  # type: ignore[arg-type]
        }


def final_analysis(turns: list[dict], peak_risk: int | None = None, risk_reason: str | None = None, threshold: int | None = None) -> dict:
    """Synchronous part of the end-of-call analysis (no LLM)."""
    cust = [t for t in turns if t["speaker"] == "customer"]
    agent = [t for t in turns if t["speaker"] in ("agent", "ai")]
    call_intent = classifier.predict_call([t["text"] for t in cust])

    if peak_risk is None:
        peak_risk, risk_reason = 0, None
        for i in range(1, len(cust) + 1):
            r, why = sentiment.escalation_risk([(t["text"], t["sentiment"]) for t in cust[:i]])
            if r >= peak_risk:
                peak_risk, risk_reason = r, why or risk_reason

    scorecard = qa.evaluate(turns)
    k = max(1, len(cust) // 3) if cust else 1
    s_start = sum(t["sentiment"] for t in cust[:k]) / k if cust else 0.0
    s_end = sum(t["sentiment"] for t in cust[-k:]) / k if cust else 0.0
    s_avg = sum(t["sentiment"] for t in cust) / len(cust) if cust else 0.0

    transferred = any(TRANSFER.search(t["text"]) for t in agent)
    escalated = transferred or peak_risk >= (threshold or settings.escalation_threshold)
    customer_happy = any(CUSTOMER_RESOLVED.search(t["text"]) for t in cust[-3:])
    solution = next((c for c in scorecard["criteria"] if c["key"] == "solution"), {}).get("score") or 0
    resolved = (customer_happy or s_end > 0.25) and solution >= 0.6 and not transferred

    tags = []
    if escalated:
        tags.append("escalated")
    if scorecard["critical_failures"]:
        tags.append("compliance-risk")
    if any(t.get("pii") for t in turns):
        tags.append("pii-redacted")
    if s_end - s_start > 0.4:
        tags.append("turnaround")
    if scorecard["score"] >= 85:
        tags.append("exemplary")

    return {
        "intent": call_intent.intent,
        "intent_confidence": call_intent.confidence,
        "sentiment_avg": round(s_avg, 4),
        "sentiment_start": round(s_start, 4),
        "sentiment_end": round(s_end, 4),
        "sentiment_label": sentiment.label(s_end),
        "escalation_risk": int(peak_risk),
        "escalated": escalated,
        "escalation_reason": ("transferred to supervisor" if transferred else risk_reason) if escalated else None,
        "resolved": resolved,
        "qa": scorecard,
        "talk_ratio": qa.talk_ratio(turns),
        "tags": tags,
    }


def parse_transcript(raw: str) -> list[tuple[str, str]]:
    """Parse 'Agent: ...' / 'Customer: ...' lines into (speaker, text) pairs.

    Accepts common labels (Agent/Rep/Support/A, Customer/Caller/Client/C) and
    joins continuation lines to the previous speaker.
    """
    speakers = {
        "agent": "agent", "rep": "agent", "support": "agent", "a": "agent", "executive": "agent",
        "customer": "customer", "caller": "customer", "client": "customer", "c": "customer", "user": "customer",
    }
    out: list[tuple[str, str]] = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        m = re.match(r"^\[?[\d:.\s]*\]?\s*([A-Za-z ]{1,20})\s*[:\-]\s*(.+)$", line)
        if m and m.group(1).strip().lower() in speakers:
            out.append((speakers[m.group(1).strip().lower()], m.group(2).strip()))
        elif out:
            out[-1] = (out[-1][0], out[-1][1] + " " + line)
    return out
