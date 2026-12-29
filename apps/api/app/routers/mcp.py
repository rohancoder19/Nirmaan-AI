import json
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.llm.provider import resolve_user_secrets
from app.mcp.builtin_tools import mcp_registry
from app.mcp.registry import ToolContext
from app.models.sql_models import User
from app.routers.projects import get_owned_project
from app.schemas.api_schemas import JsonRpcRequest

router = APIRouter(prefix="/api/mcp", tags=["mcp"])


@router.get("/tools")
async def list_tools():
    return {
        "protocol": "mcp",
        "version": "2024-11-05",
        "tools": mcp_registry.list_tools(),
    }


@router.post("/rpc")
async def handle_mcp_rpc(
    payload: JsonRpcRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    method = payload.method
    params = payload.params or {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": payload.id,
            "result": {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "nirmaan-ai-mcp", "version": "1.0.0"},
                "capabilities": {"tools": {"listChanged": False}},
            },
        }

    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": payload.id,
            "result": {"tools": mcp_registry.list_tools()},
        }

    if method == "tools/call":
        tool_name = params.get("name", "")
        arguments = params.get("arguments") or {}
        project_id = params.get("project_id") or arguments.pop("project_id", None)
        if not project_id:
            return {
                "jsonrpc": "2.0",
                "id": payload.id,
                "error": {"code": -32602, "message": "project_id is required for tools/call"},
            }
        project = await get_owned_project(db, str(project_id), user.id)
        secrets = await resolve_user_secrets(db, user.id)
        ctx = ToolContext(
            project_id=project.id,
            workspace=Path(project.workspace_path),
            sandbox_provider=project.sandbox_provider,
            github_token=secrets.get("github", {}).get("api_key", ""),
        )
        outcome = await mcp_registry.invoke(tool_name, ctx, arguments)
        return {
            "jsonrpc": "2.0",
            "id": payload.id,
            "result": {
                "content": [{"type": "text", "text": json.dumps(outcome, default=str)}],
                "isError": not outcome.get("ok", False),
            },
        }

    return {
        "jsonrpc": "2.0",
        "id": payload.id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }
