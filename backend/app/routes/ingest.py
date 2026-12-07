"""Machine-to-machine ingest API for telephony / CCaaS integrations.

Authenticate with an ``X-API-Key`` created by a workspace admin. A dialer or
contact-centre platform streams speaker-labelled transcript segments and
receives live insights back; completed calls get the full QA analysis and
fire the workspace's ``call.completed`` webhook.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from .. import db, services
from ..models import Organization, User
from ..security import org_from_api_key

router = APIRouter(prefix="/api/v1", tags=["integrations"])


class IngestStart(BaseModel):
    agent_email: str | None = Field(None, max_length=200)
    customer_name: str = Field("Customer", max_length=80)
    customer_phone: str | None = Field(None, max_length=32)
    channel: str = Field("voice", pattern="^(voice|chat)$")
    language: str = Field("en-IN", max_length=12)
    external_id: str | None = Field(None, max_length=80)


class Segment(BaseModel):
    speaker: str = Field(pattern="^(agent|customer)$")
    text: str = Field(min_length=1, max_length=4000)
    offset_ms: int | None = Field(None, ge=0)


class Segments(BaseModel):
    segments: list[Segment] = Field(min_length=1, max_length=50)


class IngestEnd(BaseModel):
    csat: int | None = Field(None, ge=1, le=5)


@router.post("/calls", status_code=201)
async def start(body: IngestStart, org: Organization = Depends(org_from_api_key)):
    agent_id = None
    if body.agent_email:
        async with db.SessionLocal() as s:
            agent = (await s.execute(select(User).where(User.org_id == org.id, func.lower(User.email) == body.agent_email.lower()))).scalars().first()
        if not agent:
            raise HTTPException(404, "No user with that agent_email in this workspace")
        agent_id = agent.id
    call = await services.start_call(org_id=org.id, agent_id=agent_id, customer_name=body.customer_name, customer_phone=body.customer_phone,
                                     channel=body.channel, language=body.language, source="api")
    return {"call_id": call.id, "status": call.status}


async def _call(call_id: str, org: Organization):
    try:
        return await services.get_call(call_id, org_id=org.id)
    except services.NotFound as exc:
        raise HTTPException(404, "Call not found") from exc


@router.post("/calls/{call_id}/segments")
async def segments(call_id: str, body: Segments, org: Organization = Depends(org_from_api_key)):
    await _call(call_id, org)
    insights = None
    try:
        for seg in body.segments:
            _, insights = await services.add_utterance(call_id, seg.speaker, seg.text, seg.offset_ms)
    except services.Conflict as exc:
        raise HTTPException(409, "Call has ended") from exc
    return {"accepted": len(body.segments), "insights": insights}


@router.post("/calls/{call_id}/end")
async def end(call_id: str, body: IngestEnd | None = None, org: Organization = Depends(org_from_api_key)):
    call = await _call(call_id, org)
    if call.status == "live":
        call = await services.end_call(call_id, csat=body.csat if body else None)
    return services.call_detail(await services.get_call(call.id))


@router.get("/calls/{call_id}")
async def get(call_id: str, org: Organization = Depends(org_from_api_key)):
    return services.call_detail(await _call(call_id, org))
