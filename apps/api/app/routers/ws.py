import asyncio
import json

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.redis_client import event_broker
from app.core.security import decode_access_token
from app.models.sql_models import Project

router = APIRouter(tags=["ws"])


@router.websocket("/ws/projects/{project_id}")
async def project_events_ws(
    websocket: WebSocket,
    project_id: str,
    token: str = Query(default=""),
):
    settings = get_settings()
    if settings.require_ws_auth and not token:
        await websocket.close(code=4401, reason="Authentication token required")
        return

    if token:
        payload = decode_access_token(token)
        if not payload or not payload.get("sub"):
            await websocket.close(code=4401, reason="Invalid or expired token")
            return
        async with AsyncSessionLocal() as db:
            res = await db.execute(
                select(Project.id).where(Project.id == project_id, Project.owner_id == payload["sub"])
            )
            if not res.scalar_one_or_none():
                await websocket.close(code=4403, reason="Access denied to project stream")
                return

    await websocket.accept()
    channel = f"events:{project_id}"
    queue = event_broker.subscribe_local(channel)
    try:
        await websocket.send_json({"type": "connected", "project_id": project_id})
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=25.0)
                await websocket.send_text(json.dumps(event, default=str))
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "ping"})
    except WebSocketDisconnect:
        pass
    finally:
        event_broker.unsubscribe_local(channel, queue)
