import asyncio
import json
import os
from pathlib import Path
from typing import Optional

from app.core.config import get_settings
from app.sandbox.base import ExecResult, PreviewStatus, SandboxProvider
from app.sandbox.local import local_sandbox

REMOTE_WORKSPACE = "/home/user/workspace"
IGNORED_DIRS = {".git", "node_modules", ".next", "__pycache__", ".venv", "venv", "dist", "build", ".pytest_cache"}


def _create_sandbox(api_key: str):
    from e2b import Sandbox

    if hasattr(Sandbox, "create"):
        try:
            # Allow public traffic so Live Preview iframes and "Open in new tab"
            # work directly without hitting E2B 403 MISSING TRAFFIC ACCESS TOKEN.
            return Sandbox.create(
                api_key=api_key,
                network={"allow_public_traffic": True},
                timeout=3600,
            )
        except TypeError:
            return Sandbox.create(api_key=api_key)
    return Sandbox(api_key=api_key)


def _sync_workspace_to_sandbox(sbx, workspace: Path) -> int:
    """Uploads local project workspace files into the E2B microVM."""
    root = workspace.resolve()
    if not root.exists():
        return 0
    entries = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORED_DIRS]
        for fn in filenames:
            full = Path(dirpath) / fn
            try:
                if full.stat().st_size > 2 * 1024 * 1024:
                    continue
                data = full.read_bytes()
            except OSError:
                continue
            rel = full.relative_to(root).as_posix()
            entries.append({"path": f"{REMOTE_WORKSPACE}/{rel}", "data": data})
    if entries:
        sbx.files.make_dir(REMOTE_WORKSPACE)
        sbx.files.write_files(entries)
    return len(entries)


def _detect_e2b_start_command(workspace: Path, port: int) -> str:
    pkg_json = workspace / "package.json"
    if pkg_json.exists():
        try:
            data = json.loads(pkg_json.read_text(encoding="utf-8"))
            scripts = data.get("scripts", {})
            deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
            install_prefix = "([ -d node_modules ] || npm install --no-audit --no-fund) && "
            if "next" in deps and "dev" in scripts:
                return f"{install_prefix}npm run dev -- -p {port} -H 0.0.0.0"
            if "vite" in deps and "dev" in scripts:
                return f"{install_prefix}npm run dev -- --port {port} --host 0.0.0.0"
            if "dev" in scripts:
                return f"{install_prefix}HOST=0.0.0.0 PORT={port} npm run dev"
            if "start" in scripts:
                return f"{install_prefix}HOST=0.0.0.0 PORT={port} npm start"
        except Exception:
            pass
    if (workspace / "main.py").exists():
        return f"python3 -m uvicorn main:app --host 0.0.0.0 --port {port}"
    return f"python3 -m http.server {port} --bind 0.0.0.0"


def _traffic_headers(sbx) -> dict[str, str]:
    token = getattr(sbx, "traffic_access_token", None)
    if token:
        return {"e2b-traffic-access-token": str(token)}
    return {}


class E2BSandboxProvider(SandboxProvider):
    """E2B Cloud microVM sandbox provider (requires E2B_API_KEY)."""

    name = "e2b"

    def __init__(self) -> None:
        self._sandboxes: dict[str, object] = {}
        self._urls: dict[str, str] = {}
        self._ports: dict[str, int] = {}
        self._cmds: dict[str, str] = {}

    def _get_api_key(self) -> str:
        return get_settings().e2b_api_key

    async def exec_command(
        self,
        project_id: str,
        workspace: Path,
        command: str,
        timeout: int = 120,
        env_overrides: Optional[dict[str, str]] = None,
    ) -> ExecResult:
        api_key = self._get_api_key()
        if not api_key:
            res = await local_sandbox.exec_command(project_id, workspace, command, timeout, env_overrides)
            res.stderr = "[E2B_API_KEY not configured — executed via local sandbox]\n" + res.stderr
            return res

        def _run() -> ExecResult:
            try:
                sbx = self._sandboxes.get(project_id)
                if sbx is None:
                    sbx = _create_sandbox(api_key)
                    self._sandboxes[project_id] = sbx
                _sync_workspace_to_sandbox(sbx, workspace)
                result = sbx.commands.run(
                    command,
                    cwd=REMOTE_WORKSPACE,
                    timeout=timeout,
                    envs=env_overrides or {},
                )
                return ExecResult(
                    command=command,
                    exit_code=int(getattr(result, "exit_code", 0)),
                    stdout=str(getattr(result, "stdout", ""))[-30000:],
                    stderr=str(getattr(result, "stderr", ""))[-30000:],
                    provider=self.name,
                )
            except Exception as exc:
                return ExecResult(command=command, exit_code=1, stdout="", stderr=str(exc), provider=self.name)

        return await asyncio.to_thread(_run)

    async def start_preview(
        self,
        project_id: str,
        workspace: Path,
        command: Optional[str] = None,
        port: Optional[int] = None,
    ) -> PreviewStatus:
        api_key = self._get_api_key()
        if not api_key:
            return await local_sandbox.start_preview(project_id, workspace, command, port)
        target_port = port or 3000
        cmd = command.strip() if command and command.strip() else _detect_e2b_start_command(workspace, target_port)

        def _start() -> PreviewStatus:
            sbx = self._sandboxes.get(project_id)
            if sbx is None:
                sbx = _create_sandbox(api_key)
                self._sandboxes[project_id] = sbx
            _sync_workspace_to_sandbox(sbx, workspace)
            sbx.commands.run(cmd, cwd=REMOTE_WORKSPACE, background=True)
            host = sbx.get_host(target_port)
            url = f"https://{host}"
            self._urls[project_id] = url
            self._ports[project_id] = target_port
            self._cmds[project_id] = cmd
            return PreviewStatus(
                running=True,
                port=target_port,
                url=url,
                command=cmd,
                provider=self.name,
                proxy_headers=_traffic_headers(sbx),
            )

        try:
            return await asyncio.to_thread(_start)
        except Exception as exc:
            return PreviewStatus(running=False, provider=self.name, logs=[str(exc)])

    async def stop_preview(self, project_id: str) -> PreviewStatus:
        sbx = self._sandboxes.pop(project_id, None)
        self._urls.pop(project_id, None)
        self._ports.pop(project_id, None)
        self._cmds.pop(project_id, None)
        if sbx is not None:
            try:
                await asyncio.to_thread(sbx.kill)
            except Exception:
                pass
        return PreviewStatus(running=False, provider=self.name)

    async def get_preview_status(self, project_id: str) -> PreviewStatus:
        url = self._urls.get(project_id)
        sbx = self._sandboxes.get(project_id)
        if url:
            return PreviewStatus(
                running=True,
                port=self._ports.get(project_id),
                url=url,
                command=self._cmds.get(project_id),
                provider=self.name,
                proxy_headers=_traffic_headers(sbx) if sbx is not None else {},
            )
        return PreviewStatus(running=False, provider=self.name)


e2b_sandbox = E2BSandboxProvider()
