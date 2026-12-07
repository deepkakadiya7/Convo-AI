"""WebSocket fan-out hub.

Two kinds of channels:
  * ``call:<id>``  - everyone watching one call (the agent console and any
                     supervisor listening in) gets each utterance and the
                     refreshed insights.
  * ``supervisor`` - the floor-wide feed: calls starting/ending, live risk
                     and sentiment for every active call, alerts, callbacks.

Single-process by design (one Render instance). To scale horizontally, swap
``broadcast`` for Redis pub/sub; the channel names stay the same.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections import defaultdict

from fastapi import WebSocket

log = logging.getLogger("vaanidesk.realtime")

SUPERVISOR = "supervisor"


class Hub:
    def __init__(self) -> None:
        self._channels: dict[str, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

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
            except Exception:  # noqa: BLE001 - a closed socket must not break the others
                dead.append(ws)
        for ws in dead:
            await self.leave(channel, ws)


hub = Hub()


def call_channel(call_id: str) -> str:
    return f"call:{call_id}"
