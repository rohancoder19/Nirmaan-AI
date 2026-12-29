from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.sql_models import User
from app.routers.projects import get_owned_project
from app.sandbox.factory import get_sandbox_provider
from app.schemas.api_schemas import TerminalExecRequest

router = APIRouter(prefix="/api/projects/{project_id}/terminal", tags=["terminal"])


@router.post("/exec")
async def exec_command(
    project_id: str,
    payload: TerminalExecRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    settings = get_settings()
    provider = get_sandbox_provider(project.sandbox_provider)
    res = await provider.exec_command(
        project.id,
        Path(project.workspace_path),
        payload.command,
        timeout=payload.timeout or settings.command_timeout_seconds,
    )
    return {
        "command": res.command,
        "exit_code": res.exit_code,
        "stdout": res.stdout,
        "stderr": res.stderr,
        "timed_out": res.timed_out,
        "provider": res.provider,
    }
