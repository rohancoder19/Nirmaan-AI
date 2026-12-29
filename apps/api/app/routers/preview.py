from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.sql_models import Project, User
from app.routers.projects import get_owned_project
from app.sandbox.factory import get_sandbox_provider
from app.schemas.api_schemas import PreviewStartRequest

router = APIRouter(prefix="/api/projects/{project_id}/preview", tags=["preview"])


@router.get("/status")
async def preview_status(
    project_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    provider = get_sandbox_provider(project.sandbox_provider)
    st = await provider.get_preview_status(project.id)
    return {
        "running": st.running,
        "port": st.port,
        "url": st.url,
        "proxy_url": f"/api/projects/{project.id}/preview/proxy/" if st.running else None,
        "command": st.command,
        "pid": st.pid,
        "provider": st.provider,
        "logs": st.logs,
    }


@router.post("/start")
async def start_preview(
    project_id: str,
    payload: PreviewStartRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    provider = get_sandbox_provider(project.sandbox_provider)
    st = await provider.start_preview(
        project.id,
        Path(project.workspace_path),
        command=payload.command,
        port=payload.port,
    )
    project.preview_url = st.url
    project.preview_port = st.port
    await db.commit()
    return {
        "running": st.running,
        "port": st.port,
        "url": st.url,
        "proxy_url": f"/api/projects/{project.id}/preview/proxy/" if st.running else None,
        "command": st.command,
        "provider": st.provider,
        "logs": st.logs,
    }


@router.post("/stop")
async def stop_preview(
    project_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    provider = get_sandbox_provider(project.sandbox_provider)
    st = await provider.stop_preview(project.id)
    project.preview_url = None
    project.preview_port = None
    await db.commit()
    return {"running": st.running, "logs": st.logs}


@router.api_route("/proxy/{full_path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
async def proxy_preview(project_id: str, full_path: str, request: Request, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(Project).where(Project.id == project_id))
    project = res.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    provider = get_sandbox_provider(project.sandbox_provider)
    st = await provider.get_preview_status(project.id)
    if not st.running or not st.url:
        raise HTTPException(status_code=503, detail="Preview server is not running")

    target_url = f"{st.url.rstrip('/')}/{full_path}"
    if request.url.query:
        target_url += f"?{request.url.query}"

    body = await request.body()
    headers = {k: v for k, v in request.headers.items() if k.lower() not in ("host", "content-length")}
    if st.proxy_headers:
        headers.update(st.proxy_headers)
    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        upstream = await client.request(request.method, target_url, content=body or None, headers=headers)

    excluded = {"content-encoding", "transfer-encoding", "content-length", "x-frame-options", "content-security-policy"}
    resp_headers = {k: v for k, v in upstream.headers.items() if k.lower() not in excluded}
    return Response(content=upstream.content, status_code=upstream.status_code, headers=resp_headers)
