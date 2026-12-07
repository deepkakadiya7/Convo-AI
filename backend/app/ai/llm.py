"""Optional LLM layer (any OpenAI-compatible endpoint; Groq by default).

Everything in VaaniDesk works without it: the ML models and rules produce
summaries, answers and scores on their own. When ``GROQ_API_KEY`` is set,
summaries and self-service answers are upgraded to LLM output. Any LLM
failure falls back silently to the local result, so a provider outage never
breaks a live call.
"""

from __future__ import annotations

import json
import logging
import re

import httpx

from ..config import settings

log = logging.getLogger("vaanidesk.llm")


def enabled() -> bool:
    return settings.llm_enabled


async def chat(system: str, user: str, *, json_mode: bool = False, max_tokens: int = 600) -> str | None:
    if not enabled():
        return None
    payload: dict = {
        "model": settings.llm_model,
        "temperature": 0.2,
        "max_tokens": max_tokens,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(
                f"{settings.llm_base_url}/chat/completions",
                json=payload,
                headers={"Authorization": f"Bearer {settings.groq_api_key}"},
            )
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
    except Exception as exc:  # noqa: BLE001 - any failure means "use the local result"
        log.warning("LLM call failed, using local fallback: %s", exc)
        return None


def parse_json(text: str | None) -> dict | None:
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                return None
    return None
