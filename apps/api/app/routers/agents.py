import asyncio
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.graph import execute_autonomous_run
from app.core.database import get_db
from app.core.events import emit_project_event
from app.core.redis_client import event_broker
from app.core.security import get_current_user
from app.models.sql_models import AgentRun, User
from app.routers.projects import get_owned_project
from app.schemas.api_schemas import AgentDebugRequest, AgentRunRequest, AgentRunResponse
from app.services import file_service

router = APIRouter(prefix="/api/projects/{project_id}/agents", tags=["agents"])


@router.post("/run", response_model=AgentRunResponse)
async def start_run(
    project_id: str,
    payload: AgentRunRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    existing = file_service.list_flat_files(Path(project.workspace_path), limit=5)
    mode = payload.mode
    if mode == "auto":
        mode = "modify" if len(existing) > 2 else "build"

    model = payload.model or project.default_model
    run = AgentRun(
        project_id=project.id,
        user_id=user.id,
        prompt=payload.prompt,
        mode=mode,
        model=model,
        status="queued",
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)

    asyncio.create_task(
        execute_autonomous_run(
            run_id=run.id,
            project_id=project.id,
            user_id=user.id,
            prompt=payload.prompt,
            mode=mode,
            model=model,
            agent_models=payload.agent_models,
            auto_preview=payload.auto_preview,
            max_debug_retries=payload.max_debug_retries,
        )
    )
    return AgentRunResponse.model_validate(run)


@router.post("/debug", response_model=AgentRunResponse)
async def trigger_debug(
    project_id: str,
    payload: AgentDebugRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    model = payload.model or project.default_model
    run = AgentRun(
        project_id=project.id,
        user_id=user.id,
        prompt=payload.error_context or "Inspect project errors and fix them automatically.",
        mode="debug",
        model=model,
        status="queued",
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)

    asyncio.create_task(
        execute_autonomous_run(
            run_id=run.id,
            project_id=project.id,
            user_id=user.id,
            prompt="Diagnose and automatically fix the reported errors.",
            mode="debug",
            model=model,
            error_context=payload.error_context,
            auto_preview=False,
        )
    )
    return AgentRunResponse.model_validate(run)


@router.post("/stop")
async def stop_run(
    project_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    res = await db.execute(
        select(AgentRun)
        .where(AgentRun.project_id == project.id, AgentRun.status.in_(["queued", "running"]))
        .order_by(desc(AgentRun.started_at))
    )
    runs = res.scalars().all()
    for r in runs:
        await event_broker.set_flag(f"cancel:{r.id}", "1")
        await emit_project_event(
            project.id,
            "run_stopping",
            {"run_id": r.id, "message": "Stop signal sent to autonomous run"},
            run_id=r.id,
            level="warning",
        )
    return {"stopped_count": len(runs)}


@router.get("/runs", response_model=list[AgentRunResponse])
async def list_runs(
    project_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await get_owned_project(db, project_id, user.id)
    res = await db.execute(
        select(AgentRun).where(AgentRun.project_id == project_id).order_by(desc(AgentRun.started_at)).limit(30)
    )
    return [AgentRunResponse.model_validate(r) for r in res.scalars().all()]


@router.get("/runs/{run_id}", response_model=AgentRunResponse)
async def get_run(
    project_id: str,
    run_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await get_owned_project(db, project_id, user.id)
    res = await db.execute(select(AgentRun).where(AgentRun.id == run_id, AgentRun.project_id == project_id))
    run = res.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return AgentRunResponse.model_validate(run)
