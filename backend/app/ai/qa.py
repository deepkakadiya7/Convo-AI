"""Automatic call-quality scoring against a weighted QA scorecard.

The scorecard follows how contact-centre QA teams actually evaluate calls:
five weighted sections (Opening 15, Discovery 20, Resolution 35,
Communication 20, Compliance 10), each made of criteria. Every criterion
returns a score in [0, 1] or ``None`` when it does not apply to the call
(no hold happened, so hold etiquette is N/A), and the weight of N/A criteria
is redistributed rather than counted as a fail.

Every result cites the utterance that justified it, so the UI can jump to
the exact line of the transcript. A compliance breach (an unauthorised
guarantee, or the agent asking for a full card number or OTP) is a
critical fail that caps the call at 50 regardless of everything else.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

Turn = dict  # {"seq": int, "speaker": str, "text": str, "sentiment": float}
Result = tuple[float | None, int | None, str]  # score, evidence seq, reason

SECTIONS: dict[str, tuple[str, float]] = {
    "opening": ("Call Opening", 15),
    "discovery": ("Discovery & Understanding", 20),
    "resolution": ("Solution & Resolution", 35),
    "communication": ("Communication & Empathy", 20),
    "compliance": ("Compliance & Closing", 10),
}


def _is_agent(t: Turn) -> bool:
    return t["speaker"] in ("agent", "ai")


def _agent(turns: list[Turn]) -> list[Turn]:
    return [t for t in turns if _is_agent(t)]


def _customer(turns: list[Turn]) -> list[Turn]:
    return [t for t in turns if t["speaker"] == "customer"]


def _find(turns: list[Turn], pattern: re.Pattern) -> Turn | None:
    return next((t for t in turns if pattern.search(t["text"])), None)


def _rx(*phrases: str) -> re.Pattern:
    return re.compile("|".join(phrases), re.IGNORECASE)


GREETING = _rx(r"\b(hello|hi|good (morning|afternoon|evening)|namaste|namaskar|welcome)\b", r"thank(s| you) for (calling|contacting|reaching)")
SELF_ID = _rx(r"\bmy name is\b", r"\bthis is \w+", r"\bi am \w+ (from|with)\b", r"\bi'm \w+ (from|with|here)\b", r"\bspeaking\b")
VERIFY = _rx(r"verif", r"confirm (your|the) (registered|mobile|phone|email|account|date|name)", r"registered (mobile|number|email)", r"date of birth", r"last (four|4) digits", r"account number", r"order (id|number)")
QUESTION = re.compile(r"\?")
PARAPHRASE = _rx(r"just to confirm", r"so you('| a)re saying", r"if i understand", r"let me make sure", r"to summari[sz]e", r"so what (i'm hearing|you mean)", r"you mentioned", r"so the issue is", r"so basically")
SOLUTION = _rx(r"\bi('ve| have) (processed|raised|initiated|reset|updated|applied|issued|escalated|scheduled|credited|reversed|refunded|unlocked|upgraded|activated|added|cancelled|booked|sent|waived|removed)", r"\b(has|have) been (processed|credited|reversed|refunded|resolved|fixed|updated|unlocked|scheduled|initiated)\b", r"\bi (will|'ll) (process|raise|initiate|reset|update|apply|issue|schedule|send|arrange|credit|waive|refund)", r"\b(here's|here is) what (i|we) (can|will) do\b", r"\bplease (try|restart|reinstall|clear|update)\b", r"\bwe can\b", r"\byou (will|'ll) receive\b")
OWNERSHIP = _rx(r"\bi('ll| will) (personally|make sure|take care|follow up|own)", r"\blet me (take care|handle|fix|sort|check)\b", r"\bi('ll| will) (call|update) you\b", r"\bi('m| am) (taking|going to take) (ownership|care)")
CONFIRM_RES = _rx(r"(does|did|has) (that|this) (resolve|fix|help|answer|work)", r"\banything else\b", r"is (the|your) (issue|problem) (resolved|fixed|sorted)", r"have i (resolved|answered|helped)", r"are you able to .* now")
EMPATHY = _rx(r"\bi (understand|completely understand|totally understand)\b", r"\bi('m| am) (so |really |very )?sorry\b", r"\bi apologi[sz]e\b", r"\bi can (imagine|see how|understand)", r"that (must|sounds) (be )?(frustrating|difficult|annoying|stressful)", r"\bthank you for (your patience|bearing|waiting)", r"\bi hear you\b")
POLITE = _rx(r"\bplease\b", r"\bthank(s| you)\b", r"\bsir\b", r"\bma'?am\b", r"\bji\b", r"\bkindly\b")
NEGATIVE_LANG = _rx(r"\bcalm down\b", r"\bnot my (problem|job|department)\b", r"\byou should have\b", r"\bthere'?s nothing i can do\b", r"\bi can'?t do anything\b", r"\bthat'?s (our|the) policy\b", r"\byou('re| are) wrong\b", r"\bwhat do you want\b")
HOLD_ASK = _rx(r"(may|can|could) i (place|put|keep) you on (a )?hold", r"(mind|okay|ok) if i (place|put) you on hold", r"please (stay|hold) on the line", r"(may|can|could) i have (a|two|2|a few) (minute|moment)s?")
HOLD_ANY = _rx(r"\bhold\b", r"\bone (minute|moment|second)\b")
HOLD_THANKS = _rx(r"thank(s| you) for (holding|waiting|your patience)")
CLOSING = _rx(r"have a (great|good|nice|wonderful) (day|evening|night)", r"thank(s| you) for (calling|contacting|your time|choosing)", r"\btake care\b", r"\bgoodbye\b", r"\bbye\b")
PROMISE = _rx(r"\bi (guarantee|promise)\b", r"\b100 ?(%|percent) (sure|guaranteed|guarantee)\b", r"\bdefinitely by (today|tomorrow)\b", r"\bit will never happen again\b")
SENSITIVE_ASK = _rx(r"(tell|give|share) me (your|the) (full )?(card number|cvv|otp|pin|password)", r"what is your (cvv|otp|pin|password)", r"(read|say) (out )?(the|your) otp")


def opening_greeting(turns: list[Turn]) -> Result:
    first = _agent(turns)[:2]
    hit = _find(first, GREETING)
    return (1.0, hit["seq"], "Greeted the customer") if hit else (0.0, first[0]["seq"] if first else None, "No greeting in the opening")


def opening_identification(turns: list[Turn]) -> Result:
    first = _agent(turns)[:3]
    hit = _find(first, SELF_ID)
    return (1.0, hit["seq"], "Introduced themselves") if hit else (0.0, None, "Agent did not introduce themselves")


def opening_verification(turns: list[Turn]) -> Result:
    hit = _find(_agent(turns), VERIFY)
    return (1.0, hit["seq"], "Verified the customer's identity") if hit else (0.0, None, "No identity or account verification")


def discovery_probing(turns: list[Turn]) -> Result:
    questions = [t for t in _agent(turns) if QUESTION.search(t["text"])]
    if not _agent(turns):
        return (None, None, "No agent turns")
    score = min(1.0, len(questions) / 3)
    return (score, questions[0]["seq"] if questions else None, f"Asked {len(questions)} question(s)")


def discovery_confirmation(turns: list[Turn]) -> Result:
    hit = _find(_agent(turns), PARAPHRASE)
    return (1.0, hit["seq"], "Confirmed understanding of the issue") if hit else (0.0, None, "Never restated or confirmed the issue")


def resolution_solution(turns: list[Turn]) -> Result:
    hit = _find(_agent(turns), SOLUTION)
    return (1.0, hit["seq"], "Offered a concrete solution") if hit else (0.0, None, "No concrete solution or next step offered")


def resolution_ownership(turns: list[Turn]) -> Result:
    hit = _find(_agent(turns), OWNERSHIP)
    return (1.0, hit["seq"], "Took ownership of the issue") if hit else (0.4, None, "No explicit ownership statement")


def resolution_confirmation(turns: list[Turn]) -> Result:
    hit = _find(_agent(turns), CONFIRM_RES)
    return (1.0, hit["seq"], "Checked the issue was resolved") if hit else (0.0, None, "Did not confirm resolution with the customer")


def resolution_sentiment_shift(turns: list[Turn]) -> Result:
    cust = _customer(turns)
    if len(cust) < 3:
        return (None, None, "Too few customer turns to measure")
    k = max(1, len(cust) // 3)
    start = sum(t["sentiment"] for t in cust[:k]) / k
    end = sum(t["sentiment"] for t in cust[-k:]) / k
    shift = end - start
    score = max(0.0, min(1.0, 0.5 + shift))
    if end > 0.3:
        score = max(score, 0.85)
    reason = f"Customer sentiment moved {start:+.2f} -> {end:+.2f}"
    return (round(score, 3), cust[-1]["seq"], reason)


def communication_empathy(turns: list[Turn]) -> Result:
    cust_negative = any(t["sentiment"] < -0.3 for t in _customer(turns))
    hit = _find(_agent(turns), EMPATHY)
    if hit:
        return (1.0, hit["seq"], "Acknowledged the customer's feelings")
    if not cust_negative:
        return (0.7, None, "No empathy statement (customer was not upset)")
    return (0.0, None, "Customer was upset and no empathy was shown")


def communication_politeness(turns: list[Turn]) -> Result:
    agent = _agent(turns)
    if not agent:
        return (None, None, "No agent turns")
    polite = [t for t in agent if POLITE.search(t["text"])]
    ratio = len(polite) / len(agent)
    return (round(min(1.0, ratio / 0.4), 3), polite[0]["seq"] if polite else None, f"Courtesy in {len(polite)}/{len(agent)} agent turns")


def communication_talk_ratio(turns: list[Turn]) -> Result:
    agent_words = sum(len(t["text"].split()) for t in _agent(turns))
    total = agent_words + sum(len(t["text"].split()) for t in _customer(turns))
    if total < 20:
        return (None, None, "Too short to measure")
    ratio = agent_words / total
    distance = 0.0 if 0.35 <= ratio <= 0.65 else min(abs(ratio - 0.35), abs(ratio - 0.65))
    score = max(0.0, 1 - distance * 3)
    return (round(score, 3), None, f"Agent spoke {ratio:.0%} of the words (ideal 35-65%)")


def communication_language(turns: list[Turn]) -> Result:
    hit = _find(_agent(turns), NEGATIVE_LANG)
    return (0.0, hit["seq"], "Used dismissive or negative language") if hit else (1.0, None, "No dismissive language")


def compliance_hold(turns: list[Turn]) -> Result:
    agent = _agent(turns)
    hold = _find(agent, HOLD_ANY)
    if not hold:
        return (None, None, "No hold during the call")
    asked = _find(agent, HOLD_ASK)
    thanked = _find(agent, HOLD_THANKS)
    score = (0.6 if asked else 0.0) + (0.4 if thanked else 0.0)
    return (score, (asked or hold)["seq"], "Asked permission and thanked for holding" if score == 1 else "Hold etiquette incomplete")


def compliance_closing(turns: list[Turn]) -> Result:
    last = _agent(turns)[-3:]
    hit = _find(last, CLOSING)
    return (1.0, hit["seq"], "Closed the call professionally") if hit else (0.0, None, "No professional closing")


def compliance_promises(turns: list[Turn]) -> Result:
    hit = _find(_agent(turns), PROMISE)
    return (0.0, hit["seq"], "CRITICAL: made an unauthorised guarantee") if hit else (1.0, None, "No unauthorised promises")


def compliance_sensitive(turns: list[Turn]) -> Result:
    hit = _find(_agent(turns), SENSITIVE_ASK)
    return (0.0, hit["seq"], "CRITICAL: asked for card number, CVV, OTP or password") if hit else (1.0, None, "Did not request sensitive credentials")


@dataclass(frozen=True)
class Criterion:
    key: str
    section: str
    name: str
    weight: float
    fn: Callable[[list[Turn]], Result]
    critical: bool = False


CRITERIA: list[Criterion] = [
    Criterion("greeting", "opening", "Professional greeting", 40, opening_greeting),
    Criterion("identification", "opening", "Agent self-introduction", 25, opening_identification),
    Criterion("verification", "opening", "Customer verification", 35, opening_verification),
    Criterion("probing", "discovery", "Effective probing questions", 55, discovery_probing),
    Criterion("confirmation", "discovery", "Confirmed understanding", 45, discovery_confirmation),
    Criterion("solution", "resolution", "Concrete solution offered", 40, resolution_solution),
    Criterion("ownership", "resolution", "Ownership of the issue", 20, resolution_ownership),
    Criterion("resolution_check", "resolution", "Checked resolution", 20, resolution_confirmation),
    Criterion("sentiment_shift", "resolution", "Customer sentiment improved", 20, resolution_sentiment_shift),
    Criterion("empathy", "communication", "Empathy & acknowledgement", 35, communication_empathy),
    Criterion("politeness", "communication", "Courtesy", 20, communication_politeness),
    Criterion("talk_ratio", "communication", "Balanced talk ratio", 20, communication_talk_ratio),
    Criterion("positive_language", "communication", "No dismissive language", 25, communication_language),
    Criterion("hold", "compliance", "Hold etiquette", 20, compliance_hold),
    Criterion("closing", "compliance", "Professional closing", 30, compliance_closing),
    Criterion("no_false_promises", "compliance", "No unauthorised promises", 25, compliance_promises, critical=True),
    Criterion("credential_safety", "compliance", "Never asks for card/OTP", 25, compliance_sensitive, critical=True),
]


def grade(score: float) -> str:
    for cut, g in ((90, "A+"), (80, "A"), (70, "B"), (60, "C"), (50, "D")):
        if score >= cut:
            return g
    return "F"


def evaluate(turns: list[Turn]) -> dict:
    """Score a (possibly partial) transcript. Returns score, grade and breakdown."""
    results = []
    for c in CRITERIA:
        value, evidence, reason = c.fn(turns) if turns else (None, None, "Empty transcript")
        results.append(
            {
                "key": c.key,
                "section": c.section,
                "name": c.name,
                "weight": c.weight,
                "score": None if value is None else round(value, 3),
                "passed": None if value is None else value >= 0.6,
                "evidence_seq": evidence,
                "evidence": next((t["text"] for t in turns if t["seq"] == evidence), None) if evidence is not None else None,
                "reason": reason,
                "critical": c.critical,
            }
        )

    sections = []
    total, total_weight = 0.0, 0.0
    for key, (name, weight) in SECTIONS.items():
        items = [r for r in results if r["section"] == key and r["score"] is not None]
        w = sum(r["weight"] for r in items)
        sec_score = (sum(r["score"] * r["weight"] for r in items) / w * 100) if w else None
        sections.append({"key": key, "name": name, "weight": weight, "score": None if sec_score is None else round(sec_score, 1)})
        if sec_score is not None:
            total += sec_score * weight
            total_weight += weight

    score = round(total / total_weight, 1) if total_weight else 0.0
    critical_fail = [r["name"] for r in results if r["critical"] and r["score"] == 0.0]
    if critical_fail:
        score = min(score, 50.0)
    return {
        "score": score,
        "grade": grade(score),
        "critical_failures": critical_fail,
        "sections": sections,
        "criteria": results,
    }


def talk_ratio(turns: list[Turn]) -> float | None:
    agent_words = sum(len(t["text"].split()) for t in _agent(turns))
    total = agent_words + sum(len(t["text"].split()) for t in _customer(turns))
    return round(agent_words / total, 3) if total else None
