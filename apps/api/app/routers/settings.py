from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.prompts import AGENT_METADATA
from app.core.config import get_settings
from app.core.database import get_db
from app.core.mongo import doc_store
from app.core.redis_client import event_broker
from app.core.security import encrypt_secret, get_current_user, mask_secret
from app.llm.provider import MODEL_CATALOG
from app.models.sql_models import ApiKey, McpServer, User
from app.schemas.api_schemas import ApiKeyUpsertRequest, McpServerCreate
from app.services import blueprints

router = APIRouter(prefix="/api/settings", tags=["settings"])

SUPPORTED_PROVIDERS = ["openai", "gemini", "anthropic", "groq", "litellm", "github", "e2b", "daytona", "vercel"]


@router.get("/models")
async def get_models():
    settings = get_settings()
    return {
        "default_model": settings.default_model,
        "models": MODEL_CATALOG,
        "agents": [{"id": k, **v} for k, v in AGENT_METADATA.items()],
        "sandbox_providers": [
            {"id": "local", "label": "Local Workspace Sandbox", "available": True},
            {"id": "docker", "label": "Docker Isolated Container", "available": True},
            {"id": "e2b", "label": "E2B Cloud microVM", "available": bool(settings.e2b_api_key)},
            {"id": "daytona", "label": "Daytona Cloud Workspace", "available": bool(settings.daytona_api_key)},
        ],
        "infra": {
            "database": "postgresql" if "postgres" in settings.database_url else "sqlite_fallback",
            "document_store": doc_store.backend_name,
            "event_broker": event_broker.backend_name,
        },
    }


@router.get("/blueprints")
async def get_blueprints():
    return {"blueprints": blueprints.list_blueprints()}


@router.get("/keys")
async def list_api_keys(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    settings = get_settings()
    env_presence = {
        "openai": bool(settings.openai_api_key),
        "gemini": bool(settings.gemini_api_key),
        "anthropic": bool(settings.anthropic_api_key),
        "groq": bool(settings.groq_api_key),
        "litellm": bool(settings.litellm_api_key),
        "github": bool(settings.github_token),
        "e2b": bool(settings.e2b_api_key),
        "daytona": bool(settings.daytona_api_key),
        "vercel": bool(settings.vercel_token),
    }
    res = await db.execute(select(ApiKey).where(ApiKey.user_id == user.id))
    stored = {k.provider: k for k in res.scalars().all()}

    items = []
    for p in SUPPORTED_PROVIDERS:
        row = stored.get(p)
        items.append(
            {
                "provider": p,
                "configured": bool(row) or env_presence.get(p, False),
                "source": "vault" if row else ("env" if env_presence.get(p) else "none"),
                "key_hint": row.key_hint if row else ("env••••" if env_presence.get(p) else ""),
                "api_base": row.api_base if row else None,
                "updated_at": row.updated_at.isoformat() if row else None,
            }
        )
    return {"keys": items}


@router.put("/keys")
async def upsert_api_key(
    payload: ApiKeyUpsertRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    provider = payload.provider.lower().strip()
    if provider not in SUPPORTED_PROVIDERS:
        raise HTTPException(status_code=400, detail=f"Unsupported provider: {provider}")
    res = await db.execute(select(ApiKey).where(ApiKey.user_id == user.id, ApiKey.provider == provider))
    row = res.scalar_one_or_none()
    encrypted = encrypt_secret(payload.api_key.strip())
    hint = mask_secret(payload.api_key.strip())
    if row:
        row.encrypted_key = encrypted
        row.key_hint = hint
        row.api_base = payload.api_base
    else:
        row = ApiKey(
            user_id=user.id,
            provider=provider,
            encrypted_key=encrypted,
            key_hint=hint,
            api_base=payload.api_base,
        )
        db.add(row)
    await db.commit()
    return {"provider": provider, "configured": True, "key_hint": hint}


@router.delete("/keys/{provider}")
async def delete_api_key(
    provider: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(ApiKey).where(ApiKey.user_id == user.id, ApiKey.provider == provider.lower()))
    row = res.scalar_one_or_none()
    if row:
        await db.delete(row)
        await db.commit()
    return {"provider": provider, "deleted": bool(row)}


@router.get("/mcp-servers")
async def list_mcp_servers(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(McpServer).where(McpServer.user_id == user.id))
    return {
        "servers": [
            {
                "id": s.id,
                "name": s.name,
                "transport": s.transport,
                "endpoint": s.endpoint,
                "description": s.description,
                "enabled": s.enabled,
            }
            for s in res.scalars().all()
        ]
    }


@router.post("/mcp-servers")
async def create_mcp_server(
    payload: McpServerCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    s = McpServer(
        user_id=user.id,
        name=payload.name.strip(),
        transport=payload.transport,
        endpoint=payload.endpoint.strip(),
        description=payload.description.strip(),
        enabled=payload.enabled,
    )
    db.add(s)
    await db.commit()
    await db.refresh(s)
    return {
        "id": s.id,
        "name": s.name,
        "transport": s.transport,
        "endpoint": s.endpoint,
        "description": s.description,
        "enabled": s.enabled,
    }


@router.delete("/mcp-servers/{server_id}")
async def delete_mcp_server(
    server_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(McpServer).where(McpServer.id == server_id, McpServer.user_id == user.id))
    s = res.scalar_one_or_none()
    if not s:
        raise HTTPException(status_code=404, detail="MCP server not found")
    await db.delete(s)
    await db.commit()
    return {"deleted": server_id}
