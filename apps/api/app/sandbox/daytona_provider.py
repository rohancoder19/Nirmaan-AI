from pathlib import Path
from typing import Optional

import httpx

from app.core.config import get_settings
from app.sandbox.base import ExecResult, PreviewStatus, SandboxProvider
from app.sandbox.local import local_sandbox


class DaytonaSandboxProvider(SandboxProvider):
    """Daytona cloud development workspace provider (REST API)."""

    name = "daytona"

    def __init__(self) -> None:
        self._workspaces: dict[str, str] = {}

    async def _ensure_workspace(self, project_id: str, api_key: str, api_url: str) -> str:
        existing = self._workspaces.get(project_id)
        if existing:
            return existing
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{api_url.rstrip('/')}/sandbox",
                headers={"Authorization": f"Bearer {api_key}"},
                json={"name": f"nirmaan-{project_id[:12]}"},
            )
            resp.raise_for_status()
            ws_id = resp.json().get("id", "")
            self._workspaces[project_id] = ws_id
            return ws_id

    async def exec_command(
        self,
        project_id: str,
        workspace: Path,
        command: str,
        timeout: int = 120,
        env_overrides: Optional[dict[str, str]] = None,
    ) -> ExecResult:
        settings = get_settings()
        if not settings.daytona_api_key:
            res = await local_sandbox.exec_command(project_id, workspace, command, timeout, env_overrides)
            res.stderr = "[DAYTONA_API_KEY not configured — executed via local sandbox]\n" + res.stderr
            return res

        try:
            ws_id = await self._ensure_workspace(project_id, settings.daytona_api_key, settings.daytona_api_url)
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(
                    f"{settings.daytona_api_url.rstrip('/')}/toolbox/{ws_id}/toolbox/process/execute",
                    headers={"Authorization": f"Bearer {settings.daytona_api_key}"},
                    json={"command": command},
                )
                resp.raise_for_status()
                data = resp.json()
                return ExecResult(
                    command=command,
                    exit_code=int(data.get("exitCode", 0)),
                    stdout=str(data.get("result", ""))[-30000:],
                    stderr="",
                    provider=self.name,
                )
        except Exception as exc:
            return ExecResult(command=command, exit_code=1, stdout="", stderr=str(exc), provider=self.name)

    async def start_preview(
        self,
        project_id: str,
        workspace: Path,
        command: Optional[str] = None,
        port: Optional[int] = None,
    ) -> PreviewStatus:
        settings = get_settings()
        if not settings.daytona_api_key:
            return await local_sandbox.start_preview(project_id, workspace, command, port)
        return PreviewStatus(running=False, provider=self.name, logs=["Daytona preview URL requires active Daytona workspace port forwarding."])

    async def stop_preview(self, project_id: str) -> PreviewStatus:
        self._workspaces.pop(project_id, None)
        return await local_sandbox.stop_preview(project_id)

    async def get_preview_status(self, project_id: str) -> PreviewStatus:
        return await local_sandbox.get_preview_status(project_id)


daytona_sandbox = DaytonaSandboxProvider()
