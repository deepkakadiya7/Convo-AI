"""PII redaction applied to every utterance before it is stored or broadcast.

Covers the identifiers that show up on Indian support calls: card numbers
(Luhn-checked so order IDs are not caught), Aadhaar, PAN, phone numbers,
e-mail addresses, UPI IDs and spoken OTPs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Redaction:
    kind: str
    start: int
    end: int


def _luhn_ok(digits: str) -> bool:
    total, parity = 0, len(digits) % 2
    for i, ch in enumerate(digits):
        d = int(ch)
        if i % 2 == parity:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


_CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
_AADHAAR = re.compile(r"\b[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}\b")
_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_UPI = re.compile(r"\b[\w.-]{2,}@(?:ok\w+|ybl|paytm|upi|ibl|axl|apl)\b", re.IGNORECASE)
_PHONE = re.compile(r"(?<!\d)(?:\+?91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)")
_OTP = re.compile(r"\b(otp|one[- ]time password|pin|cvv)(\s+(?:is|was|:))?\s*(\d{3,6})\b", re.IGNORECASE)


def redact(text: str) -> tuple[str, list[str]]:
    """Return the redacted text and the list of PII kinds removed."""
    found: list[str] = []

    def card(m: re.Match) -> str:
        digits = re.sub(r"\D", "", m.group(0))
        if 13 <= len(digits) <= 19 and _luhn_ok(digits):
            found.append("card")
            return "[CARD]"
        return m.group(0)

    text = _CARD.sub(card, text)

    def otp(m: re.Match) -> str:
        found.append("otp")
        return f"{m.group(1)}{m.group(2) or ''} [OTP]"

    text = _OTP.sub(otp, text)

    for kind, pattern, token in (
        ("upi", _UPI, "[UPI]"),
        ("email", _EMAIL, "[EMAIL]"),
        ("aadhaar", _AADHAAR, "[AADHAAR]"),
        ("pan", _PAN, "[PAN]"),
        ("phone", _PHONE, "[PHONE]"),
    ):
        text, n = pattern.subn(token, text)
        found.extend([kind] * n)
    return text, found


def mask_phone(phone: str) -> str:
    """'+91 9876543210' -> '+91 98******10'."""
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 6:
        return phone
    cc = ""
    if len(digits) > 10:
        cc, digits = "+" + digits[:-10], digits[-10:]
    masked = digits[:2] + "*" * (len(digits) - 4) + digits[-2:]
    return f"{cc} {masked}".strip()
