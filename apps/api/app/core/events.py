from datetime import datetime, timezone
from typing import Any, Optional

from app.core.mongo import doc_store
from app.core.redis_client import event_broker


async def emit_project_event(
    project_id: str,
    event_type: str,
    data: dict[str, Any],
    *,
    run_id: Optional[str] = None,
    agent: Optional[str] = None,
    level: str = "info",
    persist: bool = True,
) -> dict[str, Any]:
    event = {
        "type": event_type,
        "project_id": project_id,
        "run_id": run_id,
        "agent": agent,
        "level": level,
        "data": data,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    if persist:
        try:
            await doc_store.append(
                "agent_logs",
                project_id,
                {
                    "run_id": run_id,
                    "agent": agent or "system",
                    "event_type": event_type,
                    "level": level,
                    "message": data.get("message") or data.get("summary") or "",
                    "payload": data,
                    "timestamp": event["timestamp"],
                },
            )
        except Exception:
            pass
    await event_broker.publish(f"events:{project_id}", event)
    return event
