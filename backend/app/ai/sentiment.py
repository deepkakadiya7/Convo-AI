"""Sentiment and escalation-risk scoring.

Sentiment uses VADER, a rule-based model tuned for short conversational
text, extended with support-domain and Hinglish terms that callers in India
actually use. Escalation risk is a separate model on top: it looks at the
customer's sentiment *trajectory*, explicit escalation phrases and repeat
contact signals, because a calm "I want to speak to your manager" is a bigger
risk than an angry word on its own.
"""

from __future__ import annotations

import re
from functools import lru_cache

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

DOMAIN_LEXICON = {
    # support domain
    "refund": 0.0, "cancel": -0.6, "charged": -0.8, "overcharged": -2.2, "twice": -0.6,
    "unresolved": -2.0, "pending": -0.6, "delayed": -1.4, "broken": -1.8, "useless": -2.6,
    "pathetic": -3.0, "ridiculous": -2.4, "scam": -3.0, "fraud": -3.0, "waiting": -0.8,
    "escalate": -1.2, "complaint": -1.6, "sorted": 1.8, "resolved": 2.0, "fixed": 1.6,
    "appreciate": 2.0, "helpful": 2.2, "quick": 1.0, "smooth": 1.4,
    # Hinglish / Hindi in Latin script
    "bekar": -2.5, "bakwas": -3.0, "ghatiya": -3.0, "pareshan": -2.0, "gussa": -2.2,
    "accha": 1.5, "badhiya": 2.2, "dhanyavad": 2.0, "shukriya": 2.0, "theek": 0.8,
}

ESCALATION_PHRASES = {
    "manager": 18, "supervisor": 18, "senior": 10, "escalate": 16, "complaint": 14,
    "consumer court": 30, "consumer forum": 30, "lawyer": 28, "legal": 20, "social media": 16,
    "twitter": 14, "cancel my": 16, "close my account": 18, "switch to": 12,
    "worst": 12, "never again": 16, "third time": 16, "again and again": 14,
    "nobody helps": 14, "no one helps": 14, "waste of time": 14, "fed up": 14,
}

_label_cut = 0.05


@lru_cache(maxsize=1)
def _analyzer() -> SentimentIntensityAnalyzer:
    analyzer = SentimentIntensityAnalyzer()
    analyzer.lexicon.update(DOMAIN_LEXICON)
    return analyzer


# Multi-word complaints that a word-level lexicon reads as neutral ("my
# internet is down") or even positive ("Fine, I already gave it").
PHRASE_ADJUSTMENTS = {
    "not working": -0.4, "is down": -0.35, "been down": -0.4, "went down": -0.3, "no network": -0.3,
    "third time": -0.35, "second time": -0.25, "again and again": -0.3, "already gave": -0.3,
    "already told": -0.3, "still not": -0.35, "still hasn't": -0.35, "still haven't": -0.35,
    "not received": -0.3, "hasn't arrived": -0.3, "not arrived": -0.3, "no refund": -0.3,
    "charged twice": -0.35, "keeps crashing": -0.35, "keeps failing": -0.35, "nahi aaya": -0.3,
    "nahi ho raha": -0.3, "kat gaya": -0.3, "waiting since": -0.25, "fed up": -0.45,
    "speak to your manager": -0.3, "talk to your manager": -0.3, "consumer court": -0.4, "nobody helps": -0.3,
    "no one helps": -0.3, "waste of time": -0.35, "cancel my account": -0.25, "take this to": -0.2,
}


def score(text: str) -> float:
    """Compound sentiment in [-1, 1]: VADER plus support-domain phrase cues."""
    if not text.strip():
        return 0.0
    compound = _analyzer().polarity_scores(text)["compound"]
    lowered = text.lower()
    adjust = sum(v for phrase, v in PHRASE_ADJUSTMENTS.items() if phrase in lowered)
    return round(max(-1.0, min(1.0, compound + max(adjust, -0.7))), 4)


def label(value: float) -> str:
    if value >= _label_cut:
        return "positive"
    if value <= -_label_cut:
        return "negative"
    return "neutral"


def escalation_signals(text: str) -> list[tuple[str, int]]:
    t = text.lower()
    return [(p, w) for p, w in ESCALATION_PHRASES.items() if p in t]


def escalation_risk(customer_turns: list[tuple[str, float]]) -> tuple[int, str | None]:
    """Risk 0-100 from the customer's turns so far, plus the main driver.

    ``customer_turns`` is a list of (text, sentiment) in order.
    """
    if not customer_turns:
        return 0, None
    recent = customer_turns[-4:]
    recent_avg = sum(s for _, s in recent) / len(recent)
    risk = max(0.0, -recent_avg) * 50  # up to 50 from current mood

    if len(customer_turns) >= 3:
        first = sum(s for _, s in customer_turns[:2]) / 2
        trend = recent_avg - first
        if trend < -0.2:
            risk += min(20, -trend * 25)  # getting worse during the call

    reason: str | None = "negative sentiment" if recent_avg < -0.3 else None
    best_phrase, best_weight = None, 0
    for text, _ in customer_turns:
        for phrase, weight in escalation_signals(text):
            risk += weight
            if weight > best_weight:
                best_phrase, best_weight = phrase, weight
    for text, _ in recent:
        shouting = sum(1 for w in re.findall(r"[A-Za-z]{3,}", text) if w.isupper())
        risk += min(8, shouting * 3 + text.count("!") * 2)
    if best_phrase:
        reason = f"asked for {best_phrase}" if best_phrase in {"manager", "supervisor", "senior"} else f"mentioned '{best_phrase}'"
    return int(min(100, round(risk))), reason
