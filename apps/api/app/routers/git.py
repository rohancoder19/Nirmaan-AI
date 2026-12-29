from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.llm.provider import resolve_user_secrets
from app.models.sql_models import User
from app.routers.projects import get_owned_project
from app.schemas.api_schemas import (
    GitBranchCreateRequest,
    GitCloneRequest,
    GitCommitRequest,
    GitHubCreateRepoRequest,
    GitHubPRRequest,
    GitHubPushRequest,
)
from app.services import git_service, memory_service

router = APIRouter(prefix="/api/projects/{project_id}/git", tags=["git"])


@router.get("/status")
async def status(project_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    project = await get_owned_project(db, project_id, user.id)
    return await git_service.get_git_status(Path(project.workspace_path))


@router.get("/diff")
async def diff(
    project_id: str,
    path: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    return {"diff": await git_service.get_git_diff(Path(project.workspace_path), path)}


@router.get("/log")
async def log(
    project_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    return {"commits": await git_service.get_git_log(Path(project.workspace_path), limit)}


@router.post("/commit")
async def commit(
    project_id: str,
    payload: GitCommitRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    return await git_service.commit_all(Path(project.workspace_path), payload.message)


@router.post("/github/create-repo")
async def github_create_repo(
    project_id: str,
    payload: GitHubCreateRepoRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    secrets = await resolve_user_secrets(db, user.id)
    token = secrets.get("github", {}).get("api_key", "")
    try:
        repo = await git_service.create_github_repo(token, payload.name, payload.description, payload.private)
        project.github_repo_url = repo["html_url"]
        await db.commit()
        push_res = None
        if payload.push_now and repo.get("clone_url"):
            push_res = await git_service.push_to_github(
                Path(project.workspace_path),
                token,
                remote_url=repo["clone_url"],
                branch="main",
                commit_message="feat: initial commit from Nirmaan AI",
            )
        return {"repo": repo, "push": push_res}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/github/push")
async def github_push(
    project_id: str,
    payload: GitHubPushRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    secrets = await resolve_user_secrets(db, user.id)
    token = secrets.get("github", {}).get("api_key", "")
    try:
        res = await git_service.push_to_github(
            Path(project.workspace_path),
            token,
            remote_url=payload.remote_url,
            branch=payload.branch,
            commit_message=payload.commit_message,
        )
        if res.get("remote_url"):
            project.github_repo_url = res["remote_url"].removesuffix(".git")
            await db.commit()
        return res
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/branches")
async def branches(project_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    project = await get_owned_project(db, project_id, user.id)
    return await git_service.list_branches(Path(project.workspace_path))


@router.post("/branches")
async def create_branch(
    project_id: str,
    payload: GitBranchCreateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    return await git_service.create_or_checkout_branch(Path(project.workspace_path), payload.name, payload.checkout)


@router.get("/history")
async def file_history(
    project_id: str,
    path: str = Query(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    return {"path": path, "commits": await git_service.get_file_history(Path(project.workspace_path), path)}


@router.post("/github/clone")
async def github_clone(
    project_id: str,
    payload: GitCloneRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    secrets = await resolve_user_secrets(db, user.id)
    token = secrets.get("github", {}).get("api_key", "")
    try:
        res = await git_service.clone_into_workspace(Path(project.workspace_path), payload.repo_url, token)
        project.github_repo_url = payload.repo_url.removesuffix(".git")
        await db.commit()
        await memory_service.record_audit(db, action="github_clone", user_id=user.id, project_id=project.id, details=payload.repo_url)
        return res
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/github/pr")
async def github_pr(
    project_id: str,
    payload: GitHubPRRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    project = await get_owned_project(db, project_id, user.id)
    if not project.github_repo_url or "github.com/" not in project.github_repo_url:
        raise HTTPException(status_code=400, detail="Project is not linked to a GitHub repository yet.")
    repo_full = project.github_repo_url.split("github.com/", 1)[1].strip("/").removesuffix(".git")
    secrets = await resolve_user_secrets(db, user.id)
    token = secrets.get("github", {}).get("api_key", "")
    try:
        res = await git_service.create_github_pr(token, repo_full, payload.title, payload.body, payload.head, payload.base)
        await memory_service.record_audit(db, action="github_pr_created", user_id=user.id, project_id=project.id, details=res.get("html_url", ""))
        return res
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
