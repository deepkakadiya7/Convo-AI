"""VaaniDesk: real-time AI call-support and call-quality platform."""

from __future__ import annotations

import json
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import db, services
from .ai.intent import classifier
from .api import router
from .config import settings
from .realtime import SUPERVISOR, call_channel, hub

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("vaanidesk")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.create_all()
    classifier.warm()
    if settings.seed_demo:
        from .seed import seed

        result = await seed(settings.seed_calls)
        log.info("Demo data: %s", result)
    await services.refresh_knowledge_index()
    yield
    await db.engine.dispose()


app = FastAPI(title="VaaniDesk API", version=settings.version, lifespan=lifespan,
              description="Real-time AI call support: live transcription, sentiment, intent, QA scoring and agent assist.")
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"],
                   allow_credentials="*" not in settings.cors_origins)
app.include_router(router)


@app.websocket("/ws/calls/{call_id}")
async def call_socket(ws: WebSocket, call_id: str):
    """Bidirectional call stream.

    Client -> server: {"type": "utterance", "speaker": "agent|customer", "text": "..."}
                      {"type": "end", "csat": 5?}
    Server -> client: utterance | insights | call_ended | error
    """
    await ws.accept()
    try:
        call = await services.get_call(call_id)
    except services.NotFound:
        await ws.send_json({"type": "error", "message": "call not found"})
        await ws.close(code=4404)
        return
    channel = call_channel(call_id)
    await hub.join(channel, ws)
    await ws.send_json(json.loads(json.dumps({"type": "snapshot", "call": services.call_detail(call)}, default=str)))
    try:
        while True:
            msg = await ws.receive_json()
            kind = msg.get("type")
            try:
                if kind == "utterance":
                    await services.add_utterance(call_id, str(msg.get("speaker", "")), str(msg.get("text", ""))[:4000])
                elif kind == "end":
                    csat = msg.get("csat")
                    await services.end_call(call_id, csat=int(csat) if isinstance(csat, int) and 1 <= csat <= 5 else None)
                elif kind == "ping":
                    await ws.send_json({"type": "pong"})
                else:
                    await ws.send_json({"type": "error", "message": f"unknown message type {kind!r}"})
            except (ValueError, services.Conflict) as exc:
                await ws.send_json({"type": "error", "message": str(exc)})
    except WebSocketDisconnect:
        pass
    finally:
        await hub.leave(channel, ws)


@app.websocket("/ws/supervisor")
async def supervisor_socket(ws: WebSocket):
    await ws.accept()
    await hub.join(SUPERVISOR, ws)
    try:
        while True:
            msg = await ws.receive_text()
            if msg == "ping":
                await ws.send_text('{"type":"pong"}')
    except WebSocketDisconnect:
        pass
    finally:
        await hub.leave(SUPERVISOR, ws)


# --------------------------------------------------------------------------- single-page app
static_dir = Path(settings.static_dir) if settings.static_dir else Path(__file__).resolve().parents[2] / "web" / "dist"
if static_dir.is_dir():
    app.mount("/assets", StaticFiles(directory=static_dir / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        candidate = (static_dir / path).resolve()
        if path and candidate.is_file() and static_dir.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(static_dir / "index.html")
