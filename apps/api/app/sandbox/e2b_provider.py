import asyncio
import json
import os
import time
from pathlib import Path
from typing import Optional

from app.core.config import get_settings
from app.sandbox.base import ExecResult, PreviewStatus, SandboxProvider
from app.sandbox.local import local_sandbox

REMOTE_WORKSPACE = "/home/user/workspace"
PREVIEW_LOG = "/tmp/nirmaan_preview.log"
IGNORED_DIRS = {".git", "node_modules", ".next", "__pycache__", ".venv", "venv", "dist", "build", ".pytest_cache"}


def _create_sandbox(api_key: str):
    from e2b import Sandbox

    try:
        return Sandbox.create(
            api_key=api_key,
            network={"allow_public_traffic": True},
            timeout=3600,
        )
    except TypeError:
        return Sandbox.create(api_key=api_key)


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
            # Allow E2B *.e2b.app reverse-proxy Host header inside Vite 5.4+/6+ without touching local files
            if rel in ("vite.config.js", "vite.config.ts", "vite.config.mjs"):
                try:
                    txt = data.decode("utf-8")
                    if "allowedHosts" not in txt:
                        if "server:" in txt and "{" in txt.split("server:", 1)[1]:
                            txt = txt.replace("server: {", "server: {\n    allowedHosts: true,", 1)
                        elif "defineConfig({" in txt:
                            txt = txt.replace("defineConfig({", "defineConfig({\n  server: { allowedHosts: true },", 1)
                        data = txt.encode("utf-8")
                except UnicodeDecodeError:
                    pass
            entries.append({"path": f"{REMOTE_WORKSPACE}/{rel}", "data": data})
    if entries:
        sbx.files.make_dir(REMOTE_WORKSPACE)
        sbx.files.write_files(entries)
    return len(entries)


def _detect_e2b_commands(workspace: Path, port: int) -> tuple[Optional[str], str]:
    """Returns (install_command_or_None, dev_server_start_command)."""
    pkg_json = workspace / "package.json"
    if pkg_json.exists():
        try:
            data = json.loads(pkg_json.read_text(encoding="utf-8"))
            scripts = data.get("scripts", {})
            deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
            install = "[ -d node_modules ] || npm install --no-audit --no-fund --legacy-peer-deps"
            if "next" in deps and "dev" in scripts:
                return install, f"npm run dev -- -p {port} -H 0.0.0.0"
            if "vite" in deps and "dev" in scripts:
                return install, f"npx vite --host 0.0.0.0 --port {port} --strictPort"
            if "dev" in scripts:
                return install, f"HOST=0.0.0.0 PORT={port} npm run dev"
            if "start" in scripts:
                return install, f"HOST=0.0.0.0 PORT={port} npm start"
        except Exception:
            pass
    if (workspace / "main.py").exists():
        install = "[ -f requirements.txt ] && pip install -q -r requirements.txt || true"
        return install, f"python3 -m uvicorn main:app --host 0.0.0.0 --port {port}"
    return None, f"python3 -m http.server {port} --bind 0.0.0.0"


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
        self._logs: dict[str, list[str]] = {}

    def _get_api_key(self) -> str:
        return get_settings().e2b_api_key

    def _read_remote_logs(self, sbx) -> list[str]:
        try:
            r = sbx.commands.run(f"tail -n 60 {PREVIEW_LOG} 2>/dev/null || true", timeout=10)
            lines = (r.stdout or "").splitlines()
            return [line for line in lines if line.strip()]
        except Exception:
            return []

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
                exit_code = getattr(exc, "exit_code", None)
                if exit_code is not None:
                    return ExecResult(
                        command=command,
                        exit_code=int(exit_code),
                        stdout=str(getattr(exc, "stdout", ""))[-30000:],
                        stderr=str(getattr(exc, "stderr", "") or str(exc))[-30000:],
                        provider=self.name,
                    )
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
        auto_install, auto_cmd = _detect_e2b_commands(workspace, target_port)
        cmd = command.strip() if command and command.strip() else auto_cmd
        install_cmd = None if (command and command.strip()) else auto_install

        def _start() -> PreviewStatus:
            logs: list[str] = []
            sbx = self._sandboxes.get(project_id)
            if sbx is None:
                sbx = _create_sandbox(api_key)
                self._sandboxes[project_id] = sbx

            synced = _sync_workspace_to_sandbox(sbx, workspace)
            logs.append(f"Synced {synced} workspace files to {REMOTE_WORKSPACE}")

            # 1. Install dependencies synchronously so errors are immediately visible
            if install_cmd:
                logs.append(f"Installing dependencies: {install_cmd}")
                try:
                    inst = sbx.commands.run(install_cmd, cwd=REMOTE_WORKSPACE, timeout=180)
                    if inst.stdout:
                        logs.extend(inst.stdout.splitlines()[-15:])
                    if inst.stderr:
                        logs.extend(inst.stderr.splitlines()[-15:])
                    if int(getattr(inst, "exit_code", 0)) != 0:
                        self._logs[project_id] = logs
                        return PreviewStatus(running=False, port=target_port, command=cmd, provider=self.name, logs=logs)
                except Exception as exc:
                    logs.append(f"Dependency install failed: {exc}")
                    self._logs[project_id] = logs
                    return PreviewStatus(running=False, port=target_port, command=cmd, provider=self.name, logs=logs)

            # 2. Clear old preview log (ignore if nothing running on port)
            try:
                sbx.commands.run(
                    f"fuser -k {target_port}/tcp 2>/dev/null || true; rm -f {PREVIEW_LOG}",
                    timeout=10,
                )
            except Exception:
                pass

            # 3. Start dev server in background logging stdout+stderr
            launch = f"nohup sh -lc {json.dumps(cmd)} > {PREVIEW_LOG} 2>&1 < /dev/null &"
            sbx.commands.run(launch, cwd=REMOTE_WORKSPACE, timeout=15)
            logs.append(f"Launched: {cmd}")

            # 4. Wait until port actually accepts TCP connections (up to ~18s)
            ready = False
            for _ in range(18):
                try:
                    chk = sbx.commands.run(
                        f"python3 -c \"import socket; s=socket.socket(); print('OPEN' if s.connect_ex(('127.0.0.1',{target_port}))==0 else 'CLOSED')\"",
                        timeout=5,
                    )
                    if "OPEN" in (chk.stdout or ""):
                        ready = True
                        break
                except Exception:
                    pass
                time.sleep(1.0)

            tail = self._read_remote_logs(sbx)
            logs.extend(tail)
            self._logs[project_id] = logs[-80:]

            host = sbx.get_host(target_port)
            url = f"https://{host}"
            if ready:
                self._urls[project_id] = url
                self._ports[project_id] = target_port
                self._cmds[project_id] = cmd
            else:
                self._urls.pop(project_id, None)
                logs.append(f"Timed out waiting for port {target_port} to open. Check console logs above.")
                self._logs[project_id] = logs[-80:]

            return PreviewStatus(
                running=ready,
                port=target_port,
                url=url if ready else None,
                command=cmd,
                provider=self.name,
                logs=self._logs[project_id],
                proxy_headers=_traffic_headers(sbx),
            )

        try:
            return await asyncio.to_thread(_start)
        except Exception as exc:
            self._logs[project_id] = [str(exc)]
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
        return PreviewStatus(running=False, provider=self.name, logs=self._logs.get(project_id, []))

    async def get_preview_status(self, project_id: str) -> PreviewStatus:
        url = self._urls.get(project_id)
        sbx = self._sandboxes.get(project_id)
        logs = self._logs.get(project_id, [])
        if sbx is not None and url:
            remote_tail = await asyncio.to_thread(self._read_remote_logs, sbx)
            if remote_tail:
                logs = remote_tail
                self._logs[project_id] = logs
        if url:
            return PreviewStatus(
                running=True,
                port=self._ports.get(project_id),
                url=url,
                command=self._cmds.get(project_id),
                provider=self.name,
                logs=logs,
                proxy_headers=_traffic_headers(sbx) if sbx is not None else {},
            )
        return PreviewStatus(running=False, provider=self.name, logs=logs)

    async def sync_single_file(self, project_id: str, workspace: Path, rel_path: str) -> None:
        """Hot-syncs a single edited file into an already-running E2B sandbox."""
        sbx = self._sandboxes.get(project_id)
        if sbx is None:
            return
        full = workspace / rel_path
        if not full.exists() or not full.is_file():
            return
        try:
            data = full.read_bytes()
            if rel_path in ("vite.config.js", "vite.config.ts", "vite.config.mjs"):
                txt = data.decode("utf-8", errors="ignore")
                if "allowedHosts" not in txt and "defineConfig({" in txt:
                    txt = txt.replace("defineConfig({", "defineConfig({\n  server: { allowedHosts: true },", 1)
                    data = txt.encode("utf-8")
            await asyncio.to_thread(sbx.files.write, f"{REMOTE_WORKSPACE}/{rel_path.replace(chr(92), '/')}", data)
        except Exception:
            pass


e2b_sandbox = E2BSandboxProvider()
