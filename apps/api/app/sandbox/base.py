import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


DANGEROUS_PATTERNS = [
    r"\brm\s+-rf\s+/\s*$",
    r"\brm\s+-rf\s+/\*",
    r"\brm\s+-rf\s+~",
    r"\bformat\s+[a-zA-Z]:",
    r"\bmkfs\.",
    r"\bshutdown\b",
    r"\breboot\b",
    r"\bpoweroff\b",
    r":\(\)\s*\{\s*:\|\:&\s*\}\s*;:",
    r"\bdd\s+if=/dev/(zero|random|urandom)\s+of=/dev/",
    r"\bRemove-Item\s+.*-Recurse\s+[a-zA-Z]:\\\s*$",
    r"\bcurl\s+.*\|\s*(sh|bash)\b",
    r"\bwget\s+.*\|\s*(sh|bash)\b",
    r"\bnc\s+-e\s+/bin/(sh|bash)\b",
    r"\bchmod\s+777\s+/\b",
]

SENSITIVE_COMMAND_PATTERNS = [
    r"\bgit\s+push\s+--force\b",
    r"\bgit\s+reset\s+--hard\b",
    r"\brm\s+-rf\s+",
    r"\bdocker\s+system\s+prune\b",
    r"\bdrop\s+table\b",
    r"\bdrop\s+database\b",
]


def requires_human_approval(command: str) -> tuple[bool, str]:
    stripped = command.strip()
    for pat in SENSITIVE_COMMAND_PATTERNS:
        if re.search(pat, stripped, flags=re.IGNORECASE):
            return True, f"Potentially destructive operation detected ({pat})"
    return False, ""


def validate_command(command: str) -> tuple[bool, str]:
    stripped = command.strip()
    if not stripped:
        return False, "Empty command"
    for pat in DANGEROUS_PATTERNS:
        if re.search(pat, stripped, flags=re.IGNORECASE):
            return False, f"Command blocked by sandbox safety policy ({pat})"
    return True, ""


def resolve_safe_path(workspace_root: Path, rel_path: str) -> Path:
    root = workspace_root.resolve()
    cleaned = rel_path.replace("\\", "/").lstrip("/")
    if not cleaned or cleaned == ".":
        return root
    target = (root / cleaned).resolve()
    if target != root and not target.is_relative_to(root):
        raise ValueError(f"Path escapes project workspace: {rel_path}")
    return target


@dataclass
class ExecResult:
    command: str
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False
    provider: str = "local"


@dataclass
class PreviewStatus:
    running: bool
    port: Optional[int] = None
    url: Optional[str] = None
    command: Optional[str] = None
    pid: Optional[int] = None
    provider: str = "local"
    logs: list[str] = field(default_factory=list)
    proxy_headers: dict[str, str] = field(default_factory=dict)


class SandboxProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def exec_command(
        self,
        project_id: str,
        workspace: Path,
        command: str,
        timeout: int = 120,
        env_overrides: Optional[dict[str, str]] = None,
    ) -> ExecResult:
        raise NotImplementedError

    @abstractmethod
    async def start_preview(
        self,
        project_id: str,
        workspace: Path,
        command: Optional[str] = None,
        port: Optional[int] = None,
    ) -> PreviewStatus:
        raise NotImplementedError

    @abstractmethod
    async def stop_preview(self, project_id: str) -> PreviewStatus:
        raise NotImplementedError

    @abstractmethod
    async def get_preview_status(self, project_id: str) -> PreviewStatus:
        raise NotImplementedError
