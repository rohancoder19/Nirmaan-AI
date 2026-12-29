import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.database import init_db
from app.core.mongo import doc_store
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.redis_client import event_broker
from app.mcp.builtin_tools import mcp_registry, register_builtin_tools  # noqa: F401
from app.routers import agents, auth, deploy, files, git, mcp, preview, projects, settings as settings_router, terminal, ws

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await doc_store.connect()
    await event_broker.connect()
    register_builtin_tools()
    yield
    await doc_store.close()
    await event_broker.close()


cfg = get_settings()
app = FastAPI(
    title="Nirmaan AI API",
    version="2.0.0",
    description="Nirmaan AI (निर्माण AI) — Autonomous AI Software Development Platform · Socho. Likho. Nirmaan Karo.",
    lifespan=lifespan,
)

app.add_middleware(
    SlidingWindowRateLimiter,
    max_requests=cfg.rate_limit_per_minute,
    window_seconds=60,
    auth_max=cfg.auth_rate_limit_per_minute,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cfg.cors_origin_list,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?$" if cfg.app_env != "production" else None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(files.router)
app.include_router(agents.router)
app.include_router(terminal.router)
app.include_router(preview.router)
app.include_router(git.router)
app.include_router(deploy.router)
app.include_router(settings_router.router)
app.include_router(mcp.router)
app.include_router(ws.router)


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "service": "nirmaan-ai-api",
        "version": "2.0.0",
        "document_store": doc_store.backend_name,
        "event_broker": event_broker.backend_name,
        "sandbox_provider": cfg.sandbox_provider,
        "mcp_tools_count": len(mcp_registry.list_tools()),
        "agents_count": 14,
    }
