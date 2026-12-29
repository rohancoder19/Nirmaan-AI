import asyncio
import json

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.core.redis_client import event_broker
from app.core.security import decode_access_token

router = APIRouter(tags=["ws"])


@router.websocket("/ws/projects/{project_id}")
async def project_events_ws(
    websocket: WebSocket,
    project_id: str,
    token: str = Query(default=""),
):
    if token:
        payload = decode_access_token(token)
        if not payload:
            await websocket.close(code=4401)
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
