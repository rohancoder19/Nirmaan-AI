import asyncio
import shutil
import subprocess
from pathlib import Path
from typing import Optional

from app.core.config import get_settings
from app.sandbox.base import ExecResult, PreviewStatus, SandboxProvider, validate_command
from app.sandbox.local import find_free_port, local_sandbox


class DockerSandboxProvider(SandboxProvider):
    """Isolated Docker container sandbox for production execution with CPU/memory caps."""

    name = "docker"

    def __init__(self) -> None:
        self._containers: dict[str, tuple[str, int, str]] = {}

    def is_available(self) -> bool:
        return shutil.which("docker") is not None

    async def exec_command(
        self,
        project_id: str,
        workspace: Path,
        command: str,
        timeout: int = 120,
        env_overrides: Optional[dict[str, str]] = None,
    ) -> ExecResult:
        if not self.is_available():
            res = await local_sandbox.exec_command(project_id, workspace, command, timeout, env_overrides)
            res.stderr = "[docker unavailable on host — executed via local sandbox]\n" + res.stderr
            return res

        ok, reason = validate_command(command)
        if not ok:
            return ExecResult(command=command, exit_code=126, stdout="", stderr=reason, provider=self.name)

        settings = get_settings()
        docker_cmd = [
            "docker", "run", "--rm",
            "--memory=1g", "--cpus=1.0",
            "--pids-limit=256",
            "-v", f"{workspace.resolve()}:/workspace",
            "-w", "/workspace",
        ]
        if env_overrides:
            for k, v in env_overrides.items():
                docker_cmd.extend(["-e", f"{k}={v}"])
        docker_cmd.extend([settings.docker_sandbox_image, "sh", "-lc", command])

        def _run() -> ExecResult:
            try:
                proc = subprocess.run(
                    docker_cmd, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace"
                )
                return ExecResult(
                    command=command,
                    exit_code=proc.returncode,
                    stdout=proc.stdout[-30000:],
                    stderr=proc.stderr[-30000:],
                    provider=self.name,
                )
            except subprocess.TimeoutExpired:
                return ExecResult(command=command, exit_code=124, stdout="", stderr=f"Docker timeout ({timeout}s)", timed_out=True, provider=self.name)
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
        if not self.is_available():
            return await local_sandbox.start_preview(project_id, workspace, command, port)
        await self.stop_preview(project_id)
        settings = get_settings()
        host_port = find_free_port(port)
        cname = f"nirmaan-preview-{project_id[:12]}"
        run_cmd = command or "npm run dev -- --host 0.0.0.0 --port 3000"
        docker_cmd = [
            "docker", "run", "-d", "--rm",
            "--name", cname,
            "--memory=1g", "--cpus=1.0",
            "-p", f"127.0.0.1:{host_port}:3000",
            "-v", f"{workspace.resolve()}:/workspace",
            "-w", "/workspace",
            settings.docker_sandbox_image,
            "sh", "-lc", run_cmd,
        ]
        proc = await asyncio.to_thread(subprocess.run, docker_cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            return PreviewStatus(running=False, provider=self.name, logs=[proc.stderr])
        self._containers[project_id] = (cname, host_port, run_cmd)
        return PreviewStatus(running=True, port=host_port, url=f"http://127.0.0.1:{host_port}", command=run_cmd, provider=self.name)

    async def stop_preview(self, project_id: str) -> PreviewStatus:
        info = self._containers.pop(project_id, None)
        if info and self.is_available():
            await asyncio.to_thread(subprocess.run, ["docker", "stop", info[0]], capture_output=True)
        return await local_sandbox.stop_preview(project_id)

    async def get_preview_status(self, project_id: str) -> PreviewStatus:
        info = self._containers.get(project_id)
        if not info:
            return await local_sandbox.get_preview_status(project_id)
        cname, host_port, run_cmd = info
        return PreviewStatus(running=True, port=host_port, url=f"http://127.0.0.1:{host_port}", command=run_cmd, provider=self.name)


docker_sandbox = DockerSandboxProvider()
