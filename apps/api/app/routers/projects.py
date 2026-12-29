import re
import shutil
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.mongo import doc_store
from app.core.security import get_current_user
from app.models.sql_models import AgentRun, AuditLog, Project, User
from app.sandbox.factory import get_sandbox_provider
from app.schemas.api_schemas import AgentRunResponse, MemoryUpsertRequest, ProjectCreate, ProjectResponse, ProjectUpdate
from app.services import file_service, git_service, memory_service

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", name.strip().lower()).strip("-")
    return s[:60] or "project"


async def get_owned_project(db: AsyncSession, project_id: str, user_id: str) -> Project:
    result = await db.execute(select(Project).where(Project.id == project_id, Project.owner_id == user_id))
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.get("", response_model=list[ProjectResponse])
async def list_projects(
    q: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Project).where(Project.owner_id == user.id).order_by(desc(Project.updated_at))
    if status_filter and status_filter != "all":
        stmt = stmt.where(Project.status == status_filter)
    result = await db.execute(stmt)
    projects = result.scalars().all()
    if q:
        ql = q.lower()
        projects = [p for p in projects if ql in p.name.lower() or ql in p.description.lower() or ql in p.prompt.lower()]

    responses: list[ProjectResponse] = []
    for p in projects:
        run_res = await db.execute(
            select(AgentRun).where(AgentRun.project_id == p.id).order_by(desc(AgentRun.started_at)).limit(1)
        )
        latest = run_res.scalar_one_or_none()
        dto = ProjectResponse.model_validate(p)
        if latest:
            dto.latest_run = AgentRunResponse.model_validate(latest)
        responses.append(dto)
    return responses


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: ProjectCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    project_id = str(uuid.uuid4())
    slug = f"{_slugify(payload.name)}-{project_id[:6]}"
    workspace = settings.workspaces_path / slug
    workspace.mkdir(parents=True, exist_ok=True)

    # Seed clean starter README so file explorer and git work immediately
    file_service.write_workspace_file(
        workspace,
        "README.md",
        f"# {payload.name}\n\n{payload.description or payload.prompt or 'Autonomous project created with Nirmaan AI.'}\n",
    )
    await git_service.init_repo(workspace)
    await git_service.commit_all(workspace, "chore: initialize project workspace")

    project = Project(
        id=project_id,
        owner_id=user.id,
        name=payload.name.strip(),
        slug=slug,
        description=payload.description.strip(),
        prompt=payload.prompt.strip(),
        tech_stack=payload.tech_stack,
        default_model=payload.default_model or settings.default_model,
        sandbox_provider=payload.sandbox_provider or settings.sandbox_provider,
        workspace_path=str(workspace),
        status="idle",
    )
    db.add(project)
    await db.commit()
    await db.refresh(project)
    return ProjectResponse.model_validate(project)


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    run_res = await db.execute(
        select(AgentRun).where(AgentRun.project_id == project.id).order_by(desc(AgentRun.started_at)).limit(1)
    )
    latest = run_res.scalar_one_or_none()
    dto = ProjectResponse.model_validate(project)
    if latest:
        dto.latest_run = AgentRunResponse.model_validate(latest)
    return dto


@router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: str,
    payload: ProjectUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    for field, val in payload.model_dump(exclude_unset=True).items():
        if val is not None:
            setattr(project, field, val)
    await db.commit()
    await db.refresh(project)
    return ProjectResponse.model_validate(project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    provider = get_sandbox_provider(project.sandbox_provider)
    await provider.stop_preview(project.id)
    if project.workspace_path and Path(project.workspace_path).exists():
        shutil.rmtree(project.workspace_path, ignore_errors=True)
    await doc_store.delete_project_docs("agent_logs", project.id)
    await doc_store.delete_project_docs("chat_messages", project.id)
    await db.delete(project)
    await db.commit()


@router.get("/{project_id}/download")
async def download_project(
    project_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    buf = file_service.build_project_zip(Path(project.workspace_path))
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{project.slug}.zip"'},
    )


@router.get("/{project_id}/messages")
async def get_messages(
    project_id: str,
    limit: int = Query(default=200, ge=1, le=1000),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await get_owned_project(db, project_id, user.id)
    return await doc_store.list_by_project("chat_messages", project_id, limit=limit)


@router.get("/{project_id}/logs")
async def get_logs(
    project_id: str,
    limit: int = Query(default=300, ge=1, le=1000),
    run_id: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await get_owned_project(db, project_id, user.id)
    return await doc_store.list_by_project("agent_logs", project_id, limit=limit, run_id=run_id)


@router.get("/{project_id}/memory")
async def get_project_memory(
    project_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await get_owned_project(db, project_id, user.id)
    items = await memory_service.list_memory(db, project_id, limit=80)
    return {
        "memory": [
            {
                "id": m.id,
                "category": m.category,
                "key": m.key,
                "value": m.value,
                "updated_at": m.updated_at.isoformat(),
            }
            for m in items
        ]
    }


@router.put("/{project_id}/memory")
async def put_project_memory(
    project_id: str,
    payload: MemoryUpsertRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await get_owned_project(db, project_id, user.id)
    row = await memory_service.upsert_memory(db, project_id, payload.category, payload.key, payload.value)
    return {"id": row.id, "category": row.category, "key": row.key, "value": row.value}


@router.get("/{project_id}/screenshots/{kind}")
async def get_screenshot(
    project_id: str,
    kind: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if kind not in ("desktop", "mobile"):
        raise HTTPException(status_code=400, detail="Screenshot kind must be 'desktop' or 'mobile'")
    project = await get_owned_project(db, project_id, user.id)
    img = Path(project.workspace_path) / ".nirmaan" / "screenshots" / f"{kind}.png"
    if not img.exists():
        raise HTTPException(status_code=404, detail="Screenshot not captured yet")
    return FileResponse(img, media_type="image/png")


@router.get("/{project_id}/audit")
async def get_project_audit(
    project_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await get_owned_project(db, project_id, user.id)
    res = await db.execute(
        select(AuditLog).where(AuditLog.project_id == project_id).order_by(desc(AuditLog.created_at)).limit(50)
    )
    return {
        "events": [
            {"id": a.id, "action": a.action, "details": a.details, "created_at": a.created_at.isoformat()}
            for a in res.scalars().all()
        ]
    }
