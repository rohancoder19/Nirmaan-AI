import json
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.events import emit_project_event
from app.core.security import get_current_user
from app.models.sql_models import Deployment, User
from app.routers.projects import get_owned_project
from app.sandbox.factory import get_sandbox_provider
from app.schemas.api_schemas import DeployRequest
from app.services import deploy_service

router = APIRouter(prefix="/api/projects/{project_id}/deploy", tags=["deploy"])


@router.get("/deployments")
async def list_deployments(
    project_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await get_owned_project(db, project_id, user.id)
    res = await db.execute(
        select(Deployment).where(Deployment.project_id == project_id).order_by(desc(Deployment.created_at)).limit(20)
    )
    items = res.scalars().all()
    return [
        {
            "id": d.id,
            "project_id": d.project_id,
            "provider": d.provider,
            "status": d.status,
            "url": d.url,
            "config": json.loads(d.config_json) if d.config_json else None,
            "logs": d.logs,
            "created_at": d.created_at.isoformat(),
        }
        for d in items
    ]


@router.post("/prepare")
async def prepare_deployment(
    project_id: str,
    payload: DeployRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    cfg = await deploy_service.prepare_deployment_configs(
        Path(project.workspace_path),
        project.name,
        provider=payload.provider,
    )
    await emit_project_event(
        project.id,
        "file_changed",
        {"action": "deploy_prepare", "files": cfg["written_files"], "message": f"Prepared {payload.provider} deployment configs"},
        persist=True,
    )
    return cfg


@router.post("")
async def trigger_deploy(
    project_id: str,
    payload: DeployRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    workspace = Path(project.workspace_path)
    cfg = await deploy_service.prepare_deployment_configs(workspace, project.name, provider=payload.provider)
    logs = [f"Detected stack: {cfg['stack']}", f"Generated files: {', '.join(cfg['written_files'])}"]
    dep_status = "prepared"
    url = project.preview_url

    if payload.provider == "docker":
        sandbox = get_sandbox_provider("docker")
        build_res = await sandbox.exec_command(
            project.id,
            workspace,
            f"docker build -t {project.slug}:latest .",
            timeout=180,
        )
        if build_res.exit_code == 0:
            dep_status = "deployed"
            logs.append("Docker image built successfully.")
        else:
            dep_status = "prepared"
            logs.append("Docker build skipped or unavailable on host; Dockerfile & compose configs are ready.")
            if build_res.stderr:
                logs.append(build_res.stderr[:500])
    else:
        logs.append(f"Configuration ready for {payload.provider}. Connect your {payload.provider} token or push to GitHub to publish live.")

    dep = Deployment(
        project_id=project.id,
        provider=payload.provider,
        status=dep_status,
        url=url,
        config_json=json.dumps(cfg),
        logs="\n".join(logs),
    )
    db.add(dep)
    await db.commit()
    await db.refresh(dep)

    return {
        "id": dep.id,
        "provider": dep.provider,
        "status": dep.status,
        "url": dep.url,
        "config": cfg,
        "logs": dep.logs,
        "created_at": dep.created_at.isoformat(),
    }
