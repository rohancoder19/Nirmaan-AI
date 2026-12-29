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
from datetime import datetime, timezone
from app.models.sql_models import AgentRun, ApprovalRequest, User
from app.routers.projects import get_owned_project
from app.schemas.api_schemas import AgentDebugRequest, AgentRunRequest, AgentRunResponse, ApprovalDecisionRequest
from app.services import file_service, memory_service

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
            token_budget=payload.token_budget,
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


@router.post("/resume/{run_id}", response_model=AgentRunResponse)
async def resume_run(
    project_id: str,
    run_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    res = await db.execute(select(AgentRun).where(AgentRun.id == run_id, AgentRun.project_id == project_id))
    prev = res.scalar_one_or_none()
    if not prev:
        raise HTTPException(status_code=404, detail="Run not found")
    run = AgentRun(
        project_id=project.id,
        user_id=user.id,
        prompt=f"Resume and complete previous task:\n{prev.prompt}",
        mode="modify" if prev.mode in ("build", "auto") else prev.mode,
        model=prev.model,
        status="queued",
        token_budget=prev.token_budget,
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)
    asyncio.create_task(
        execute_autonomous_run(
            run_id=run.id,
            project_id=project.id,
            user_id=user.id,
            prompt=run.prompt,
            mode=run.mode,
            model=run.model,
            error_context=prev.error_message or "",
            token_budget=run.token_budget,
        )
    )
    return AgentRunResponse.model_validate(run)


@router.get("/approvals")
async def list_approvals(
    project_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await get_owned_project(db, project_id, user.id)
    res = await db.execute(
        select(ApprovalRequest)
        .where(ApprovalRequest.project_id == project_id)
        .order_by(desc(ApprovalRequest.created_at))
        .limit(30)
    )
    return [
        {
            "id": a.id,
            "run_id": a.run_id,
            "agent": a.agent,
            "action_type": a.action_type,
            "title": a.title,
            "details": a.details,
            "status": a.status,
            "created_at": a.created_at.isoformat(),
        }
        for a in res.scalars().all()
    ]


@router.post("/approvals/{approval_id}")
async def decide_approval(
    project_id: str,
    approval_id: str,
    payload: ApprovalDecisionRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await get_owned_project(db, project_id, user.id)
    res = await db.execute(
        select(ApprovalRequest).where(ApprovalRequest.id == approval_id, ApprovalRequest.project_id == project_id)
    )
    row = res.scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Approval request not found")
    row.status = payload.decision
    row.decided_at = datetime.now(timezone.utc)
    await db.commit()
    await memory_service.record_audit(
        db,
        action=f"approval_{payload.decision}",
        user_id=user.id,
        project_id=project_id,
        details=f"{row.title}",
    )
    await emit_project_event(
        project_id,
        "approval_decided",
        {"approval_id": row.id, "decision": row.status, "message": f"Approval {row.status}: {row.title}"},
        run_id=row.run_id,
    )
    return {"id": row.id, "status": row.status}
