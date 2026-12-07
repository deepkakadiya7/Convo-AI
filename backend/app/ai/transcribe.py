"""Server-side speech-to-text for uploaded audio chunks or recordings.

Routing:
  * Indian languages (hi, gu, ta, te, kn, ml, mr, bn, pa, od) -> Sarvam AI
    (``saaras:v3``) when ``SARVAM_API_KEY`` is set.
  * Everything else, or when Sarvam is not configured -> Whisper
    (``whisper-large-v3-turbo`` on Groq) when ``GROQ_API_KEY`` is set.

In the browser, live calls use the Web Speech API for zero-latency streaming
captions; this endpoint is for recorded calls and for higher-accuracy
transcription when a key is configured.
"""

from __future__ import annotations

import httpx

from ..config import settings

INDIAN = {"hi", "gu", "ta", "te", "kn", "ml", "mr", "bn", "pa", "od", "or"}


class TranscriptionUnavailable(RuntimeError):
    pass


def providers() -> list[str]:
    out = []
    if settings.sarvam_api_key:
        out.append(f"sarvam:{settings.sarvam_model}")
    if settings.groq_api_key:
        out.append(f"whisper:{settings.stt_model}")
    return out


async def transcribe(audio: bytes, filename: str, content_type: str, language: str = "en-IN") -> dict:
    base = language.split("-")[0].lower()
    if settings.sarvam_api_key and (base in INDIAN or not settings.groq_api_key):
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.post(
                "https://api.sarvam.ai/speech-to-text",
                headers={"api-subscription-key": settings.sarvam_api_key},
                data={"model": settings.sarvam_model, "language_code": language if "-" in language else "unknown"},
                files={"file": (filename, audio, content_type)},
            )
            r.raise_for_status()
            body = r.json()
            return {"text": body.get("transcript", ""), "language": body.get("language_code", language), "provider": "sarvam"}
    if settings.groq_api_key:
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.post(
                f"{settings.llm_base_url}/audio/transcriptions",
                headers={"Authorization": f"Bearer {settings.groq_api_key}"},
                data={"model": settings.stt_model, "language": base, "response_format": "json"},
                files={"file": (filename, audio, content_type)},
            )
            r.raise_for_status()
            return {"text": r.json().get("text", ""), "language": language, "provider": "whisper"}
    raise TranscriptionUnavailable(
        "No speech-to-text provider configured. Set SARVAM_API_KEY or GROQ_API_KEY; "
        "live calls use in-browser speech recognition meanwhile."
    )
