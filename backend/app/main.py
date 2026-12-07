"""VaaniDesk: real-time AI call-support and call-quality platform."""

from __future__ import annotations

import json
import logging
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from . import db, services
from .ai import transcribe
from .ai.intent import classifier
from .ai import llm
from .config import settings
from .models import Organization
from .realtime import call_channel, floor_channel, hub, user_channel
from .routes import admin, auth, calls, ingest, public
from .security import user_from_token

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("vaanidesk")


class _RedactTokens(logging.Filter):
    """Keep session tokens (passed as ?token= on WebSocket URLs) out of server logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        if "token=" in msg:
            record.msg, record.args = re.sub(r"token=[^\s&\"]+", "token=[redacted]", msg), ()
        return True


for _name in ("uvicorn.access", "uvicorn.error"):
    logging.getLogger(_name).addFilter(_RedactTokens())


async def _ensure_secret_key() -> None:
    if os.getenv("SECRET_KEY"):
        return
    import secrets

    from .models import AppSecret

    async with db.SessionLocal() as s:
        row = await s.get(AppSecret, "jwt_signing_key")
        if not row:
            row = AppSecret(key="jwt_signing_key", value=secrets.token_urlsafe(48))
            s.add(row)
            await s.commit()
        object.__setattr__(settings, "secret_key", row.value)
    log.info("Using the signing key stored in the database (set SECRET_KEY to override)")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.create_all()
    await _ensure_secret_key()
    classifier.warm()
    if settings.demo_mode:
        from .seed import seed_demo

        log.info("Demo workspace: %s", await seed_demo(settings.seed_calls))
    async with db.SessionLocal() as s:
        org_ids = (await s.execute(select(Organization.id))).scalars().all()
    for org_id in org_ids:
        await services.refresh_knowledge_index(org_id)
    yield
    await db.engine.dispose()


app = FastAPI(title="VaaniDesk API", version=settings.version, lifespan=lifespan,
              description="Real-time AI call support: live transcription, sentiment, intent, QA scoring, agent assist and supervisor monitoring.")
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"],
                   allow_credentials="*" not in settings.cors_origins)
for module in (auth, admin, calls, public, ingest):
    app.include_router(module.router)


@app.get("/api/health", tags=["meta"])
async def health():
    return {"status": "ok", "version": settings.version, "demo_mode": settings.demo_mode, "llm": llm.enabled(),
            "transcription": transcribe.providers(), "live_calls": len(services.live_ids())}


def _dump(message: dict) -> dict:
    return json.loads(json.dumps(message, default=str))


@app.websocket("/ws/calls/{call_id}")
async def call_socket(ws: WebSocket, call_id: str):
    """One live call. Auth: ?token=<JWT>.

    Agent (handling the call) -> {"type":"utterance","speaker":"agent|customer","text":...} | {"type":"end","csat":n}
    Supervisor/admin          -> {"type":"coach","text":...}   (whisper shown only on the agent console)
    Server -> client          snapshot | utterance | insights | coach_note | alert | call_ended | error
    """
    await ws.accept()
    user = await user_from_token(ws.query_params.get("token"))
    if not user:
        await ws.send_json({"type": "error", "message": "unauthorized"})
        await ws.close(code=4401)
        return
    try:
        call = await services.get_call(call_id, user)
    except services.NotFound:
        await ws.send_json({"type": "error", "message": "call not found"})
        await ws.close(code=4404)
        return
    is_handler = call.agent_id == user.id
    is_manager = user.role in ("admin", "supervisor")
    channel = call_channel(call_id)
    await hub.join(channel, ws)
    await ws.send_json(_dump({"type": "snapshot", "call": services.call_detail(call), "role": "agent" if is_handler else "observer"}))
    try:
        while True:
            msg = await ws.receive_json()
            kind = msg.get("type") if isinstance(msg, dict) else None
            try:
                if kind == "ping":
                    await ws.send_json({"type": "pong"})
                elif kind == "utterance" and (is_handler or is_manager):
                    await services.add_utterance(call_id, str(msg.get("speaker", "")), str(msg.get("text", ""))[:4000])
                elif kind == "end" and (is_handler or is_manager):
                    csat = msg.get("csat")
                    await services.end_call(call_id, csat=csat if isinstance(csat, int) and 1 <= csat <= 5 else None)
                elif kind == "coach" and is_manager:
                    text = str(msg.get("text", "")).strip()
                    if text:
                        await services.coach_note(call_id, user, text)
                else:
                    await ws.send_json({"type": "error", "message": f"not allowed: {kind!r}"})
            except (ValueError, services.Conflict) as exc:
                await ws.send_json({"type": "error", "message": str(exc)})
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        await hub.leave(channel, ws)


@app.websocket("/ws/events")
async def events_socket(ws: WebSocket):
    """Per-user event feed. Managers also receive the whole floor of their workspace.
    Presence: an agent with no open tab is shown offline."""
    await ws.accept()
    user = await user_from_token(ws.query_params.get("token"))
    if not user:
        await ws.send_json({"type": "error", "message": "unauthorized"})
        await ws.close(code=4401)
        return
    channels = [user_channel(user.id)]
    if user.role in ("admin", "supervisor"):
        channels.append(floor_channel(user.org_id))
    for ch in channels:
        await hub.join(ch, ws)
    hub.presence[user.id] += 1
    if hub.presence[user.id] == 1 and user.status == "offline":
        await services.set_status(user.id, "available")
    await ws.send_json({"type": "hello", "user_id": user.id})
    try:
        while True:
            msg = await ws.receive_text()
            if msg == "ping" or '"ping"' in msg:
                await ws.send_text('{"type":"pong"}')
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        for ch in channels:
            await hub.leave(ch, ws)
        hub.presence[user.id] -= 1
        if hub.presence[user.id] <= 0:
            hub.presence.pop(user.id, None)
            current = await user_from_token(ws.query_params.get("token"))
            if current and current.status != "on_call":
                await services.set_status(user.id, "offline")


# --------------------------------------------------------------------------- single-page app (same-origin deploys)
static_dir = Path(settings.static_dir) if settings.static_dir else Path(__file__).resolve().parents[2] / "web" / "dist"
if static_dir.is_dir():
    app.mount("/assets", StaticFiles(directory=static_dir / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        if path.startswith(("api/", "ws/")):
            from fastapi import HTTPException

            raise HTTPException(404, "Not found")
        candidate = (static_dir / path).resolve()
        if path and candidate.is_file() and static_dir.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(static_dir / "index.html")
