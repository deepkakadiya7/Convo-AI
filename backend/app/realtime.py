"""WebSocket fan-out hub with per-tenant channels and presence tracking.

Channels:
  * ``call:<id>``     - everyone on one call: the agent console and any
                        supervisor listening in. Utterances, insights, coaching notes.
  * ``floor:<org>``   - supervisors/admins of one organization: call started /
                        updated / ended, escalation alerts, agent status, callbacks.
  * ``user:<id>``     - one user's private feed (callbacks assigned to them,
                        supervisor messages), joined by every signed-in tab.

Single process by design (one Render instance). To scale out, replace
``broadcast`` with Redis pub/sub; channel names stay the same.
"""

from __future__ import annotations

import asyncio
import json
from collections import defaultdict

from fastapi import WebSocket


class Hub:
    def __init__(self) -> None:
        self._channels: dict[str, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()
        self.presence: dict[str, int] = defaultdict(int)  # user_id -> open event sockets

    async def join(self, channel: str, ws: WebSocket) -> None:
        async with self._lock:
            self._channels[channel].add(ws)

    async def leave(self, channel: str, ws: WebSocket) -> None:
        async with self._lock:
            self._channels[channel].discard(ws)
            if not self._channels[channel]:
                self._channels.pop(channel, None)

    def count(self, channel: str) -> int:
        return len(self._channels.get(channel, ()))

    async def broadcast(self, channel: str, message: dict) -> None:
        targets = list(self._channels.get(channel, ()))
        if not targets:
            return
        data = json.dumps(message, default=str)
        dead = []
        for ws in targets:
            try:
                await ws.send_text(data)
            except Exception:  # noqa: BLE001 - one closed socket must not break the rest
                dead.append(ws)
        for ws in dead:
            await self.leave(channel, ws)


hub = Hub()


def call_channel(call_id: str) -> str:
    return f"call:{call_id}"


def floor_channel(org_id: str) -> str:
    return f"floor:{org_id}"


def user_channel(user_id: str) -> str:
    return f"user:{user_id}"
