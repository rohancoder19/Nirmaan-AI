from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.events import emit_project_event
from app.core.security import get_current_user
from app.models.sql_models import User
from app.routers.projects import get_owned_project
from app.schemas.api_schemas import FileRenameRequest, FileWriteRequest
from app.sandbox.base import resolve_safe_path
from app.sandbox.e2b_provider import e2b_sandbox
from app.services import file_service

router = APIRouter(prefix="/api/projects/{project_id}/files", tags=["files"])


@router.post("/mkdir")
async def make_dir(
    project_id: str,
    path: str = Query(..., min_length=1),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    try:
        target = resolve_safe_path(Path(project.workspace_path), path)
        target.mkdir(parents=True, exist_ok=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    await emit_project_event(
        project.id,
        "file_changed",
        {"action": "mkdir", "path": path, "message": f"Created folder {path}"},
        persist=False,
    )
    return {"created": path}


@router.get("/tree")
async def get_tree(
    project_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    return {"tree": file_service.list_file_tree(Path(project.workspace_path))}


@router.get("/content")
async def get_content(
    project_id: str,
    path: str = Query(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    try:
        content = file_service.read_workspace_file(Path(project.workspace_path), path)
        return {"path": path, "content": content}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("/content")
async def put_content(
    project_id: str,
    payload: FileWriteRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    try:
        info = file_service.write_workspace_file(Path(project.workspace_path), payload.path, payload.content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if project.sandbox_provider == "e2b":
        await e2b_sandbox.sync_single_file(project.id, Path(project.workspace_path), info["path"])
    await emit_project_event(
        project.id,
        "file_changed",
        {"action": "write", "path": info["path"], "size": info["size"], "message": f"Saved {info['path']}"},
        persist=False,
    )
    return info


@router.delete("")
async def delete_entry(
    project_id: str,
    path: str = Query(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    try:
        file_service.delete_workspace_entry(Path(project.workspace_path), path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    await emit_project_event(
        project.id,
        "file_changed",
        {"action": "delete", "path": path, "message": f"Deleted {path}"},
        persist=False,
    )
    return {"deleted": path}


@router.post("/rename")
async def rename_entry(
    project_id: str,
    payload: FileRenameRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    try:
        info = file_service.rename_workspace_entry(Path(project.workspace_path), payload.old_path, payload.new_path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    await emit_project_event(
        project.id,
        "file_changed",
        {"action": "rename", "old_path": payload.old_path, "new_path": info["new_path"], "message": f"Renamed to {info['new_path']}"},
        persist=False,
    )
    return info


@router.get("/search")
async def search(
    project_id: str,
    q: str = Query(min_length=1),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    return {"results": file_service.search_workspace(Path(project.workspace_path), q)}
