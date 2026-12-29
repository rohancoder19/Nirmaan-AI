import asyncio
import json
import os
import socket
import subprocess
import sys
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from app.core.events import emit_project_event
from app.sandbox.base import ExecResult, PreviewStatus, SandboxProvider, validate_command


@dataclass
class _ManagedProcess:
    process: subprocess.Popen
    port: int
    command: str
    logs: deque[str] = field(default_factory=lambda: deque(maxlen=400))
    log_task: Optional[asyncio.Task] = None


def find_free_port(preferred: Optional[int] = None) -> int:
    if preferred and 1024 <= preferred <= 65535:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", preferred)) != 0:
                return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def detect_start_command(workspace: Path, port: int) -> str:
    pkg_json = workspace / "package.json"
    if pkg_json.exists():
        try:
            data = json.loads(pkg_json.read_text(encoding="utf-8"))
            scripts = data.get("scripts", {})
            deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
            if "next" in deps and "dev" in scripts:
                return f"npm run dev -- -p {port} -H 127.0.0.1"
            if "vite" in deps and "dev" in scripts:
                return f"npm run dev -- --port {port} --host 127.0.0.1"
            if "dev" in scripts:
                return "npm run dev"
            if "start" in scripts:
                return "npm start"
        except Exception:
            pass

    for candidate in ("frontend/package.json", "web/package.json", "client/package.json"):
        sub = workspace / candidate
        if sub.exists():
            sub_dir = sub.parent.name
            try:
                data = json.loads(sub.read_text(encoding="utf-8"))
                deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
                if "vite" in deps:
                    return f"npm --prefix {sub_dir} run dev -- --port {port} --host 127.0.0.1"
                if "next" in deps:
                    return f"npm --prefix {sub_dir} run dev -- -p {port} -H 127.0.0.1"
                return f"npm --prefix {sub_dir} run dev"
            except Exception:
                pass

    if (workspace / "main.py").exists():
        content = (workspace / "main.py").read_text(encoding="utf-8", errors="ignore")
        if "fastapi" in content.lower():
            return f"python -m uvicorn main:app --host 127.0.0.1 --port {port}"
        return f"python main.py"
    if (workspace / "app.py").exists():
        return f"python app.py"
    if (workspace / "index.html").exists() or (workspace / "public" / "index.html").exists():
        target = "public" if (workspace / "public" / "index.html").exists() and not (workspace / "index.html").exists() else "."
        return f"python -m http.server {port} --bind 127.0.0.1 --directory {target}"

    return f"python -m http.server {port} --bind 127.0.0.1"


class LocalSandboxProvider(SandboxProvider):
    """Zero-config isolated workspace subprocess sandbox with live preview lifecycle."""

    name = "local"

    def __init__(self) -> None:
        self._processes: dict[str, _ManagedProcess] = {}

    async def exec_command(
        self,
        project_id: str,
        workspace: Path,
        command: str,
        timeout: int = 120,
        env_overrides: Optional[dict[str, str]] = None,
    ) -> ExecResult:
        ok, reason = validate_command(command)
        if not ok:
            return ExecResult(command=command, exit_code=126, stdout="", stderr=reason, provider=self.name)

        workspace.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env["CI"] = "true"
        env["FORCE_COLOR"] = "0"
        if env_overrides:
            env.update(env_overrides)

        def _run() -> ExecResult:
            try:
                proc = subprocess.run(
                    command,
                    cwd=str(workspace),
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    env=env,
                    encoding="utf-8",
                    errors="replace",
                )
                return ExecResult(
                    command=command,
                    exit_code=proc.returncode,
                    stdout=proc.stdout[-30000:],
                    stderr=proc.stderr[-30000:],
                    timed_out=False,
                    provider=self.name,
                )
            except subprocess.TimeoutExpired as exc:
                out = (exc.stdout or "") if isinstance(exc.stdout, str) else (exc.stdout.decode("utf-8", "replace") if exc.stdout else "")
                err = (exc.stderr or "") if isinstance(exc.stderr, str) else (exc.stderr.decode("utf-8", "replace") if exc.stderr else "")
                return ExecResult(
                    command=command,
                    exit_code=124,
                    stdout=out[-15000:],
                    stderr=(err + f"\nCommand timed out after {timeout}s.")[-15000:],
                    timed_out=True,
                    provider=self.name,
                )
            except Exception as exc:
                return ExecResult(
                    command=command,
                    exit_code=1,
                    stdout="",
                    stderr=str(exc),
                    provider=self.name,
                )

        result = await asyncio.to_thread(_run)
        await emit_project_event(
            project_id,
            "terminal_output",
            {
                "command": command,
                "exit_code": result.exit_code,
                "stdout": result.stdout[:4000],
                "stderr": result.stderr[:4000],
                "message": f"$ {command} (exit {result.exit_code})",
            },
            level="error" if result.exit_code != 0 else "info",
            persist=True,
        )
        return result

    async def start_preview(
        self,
        project_id: str,
        workspace: Path,
        command: Optional[str] = None,
        port: Optional[int] = None,
    ) -> PreviewStatus:
        await self.stop_preview(project_id)
        workspace.mkdir(parents=True, exist_ok=True)
        chosen_port = find_free_port(port)
        cmd = command.strip() if command and command.strip() else detect_start_command(workspace, chosen_port)

        ok, reason = validate_command(cmd)
        if not ok:
            return PreviewStatus(running=False, provider=self.name, logs=[reason])

        env = os.environ.copy()
        env["PORT"] = str(chosen_port)
        env["HOST"] = "127.0.0.1"
        env["BROWSER"] = "none"

        creationflags = 0
        if sys.platform == "win32":
            creationflags = subprocess.CREATE_NEW_PROCESS_GROUP

        proc = subprocess.Popen(
            cmd,
            cwd=str(workspace),
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            creationflags=creationflags,
        )

        managed = _ManagedProcess(process=proc, port=chosen_port, command=cmd)
        self._processes[project_id] = managed

        async def _pump_logs() -> None:
            assert proc.stdout is not None
            loop = asyncio.get_running_loop()
            while True:
                line = await loop.run_in_executor(None, proc.stdout.readline)
                if not line:
                    break
                text = line.rstrip()
                managed.logs.append(text)
                await emit_project_event(
                    project_id,
                    "preview_log",
                    {"line": text, "message": text},
                    persist=False,
                )

        managed.log_task = asyncio.create_task(_pump_logs())

        # Wait briefly for port to bind (or process to exit)
        for _ in range(25):
            if proc.poll() is not None:
                break
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                if s.connect_ex(("127.0.0.1", chosen_port)) == 0:
                    break
            await asyncio.sleep(0.2)

        status = await self.get_preview_status(project_id)
        await emit_project_event(
            project_id,
            "preview_status",
            {
                "running": status.running,
                "port": status.port,
                "url": status.url,
                "command": status.command,
                "message": f"Preview {'running on ' + str(status.url) if status.running else 'exited'}",
            },
            persist=True,
        )
        return status

    async def stop_preview(self, project_id: str) -> PreviewStatus:
        managed = self._processes.pop(project_id, None)
        if not managed:
            return PreviewStatus(running=False, provider=self.name)
        proc = managed.process
        if proc.poll() is None:
            try:
                if sys.platform == "win32":
                    subprocess.run(
                        ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                        capture_output=True,
                        timeout=5,
                    )
                else:
                    proc.terminate()
                    proc.wait(timeout=3)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        if managed.log_task:
            managed.log_task.cancel()
        status = PreviewStatus(running=False, provider=self.name, logs=list(managed.logs)[-50:])
        await emit_project_event(
            project_id,
            "preview_status",
            {"running": False, "message": "Preview server stopped"},
            persist=False,
        )
        return status

    async def get_preview_status(self, project_id: str) -> PreviewStatus:
        managed = self._processes.get(project_id)
        if not managed:
            return PreviewStatus(running=False, provider=self.name)
        running = managed.process.poll() is None
        url = f"http://127.0.0.1:{managed.port}" if running else None
        return PreviewStatus(
            running=running,
            port=managed.port,
            url=url,
            command=managed.command,
            pid=managed.process.pid,
            provider=self.name,
            logs=list(managed.logs)[-100:],
        )


local_sandbox = LocalSandboxProvider()
