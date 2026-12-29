import io
import os
import shutil
import zipfile
from pathlib import Path
from typing import Any

from app.sandbox.base import resolve_safe_path

IGNORED_DIRS = {
    ".git",
    "node_modules",
    ".next",
    "__pycache__",
    ".venv",
    "venv",
    ".pytest_cache",
    "dist",
    "build",
    "playwright-report",
    "test-results",
}

MAX_FILE_READ_BYTES = 2 * 1024 * 1024  # 2MB


def list_file_tree(workspace: Path, max_depth: int = 8) -> list[dict[str, Any]]:
    workspace.mkdir(parents=True, exist_ok=True)
    root = workspace.resolve()

    def _walk(current: Path, depth: int) -> list[dict[str, Any]]:
        if depth > max_depth:
            return []
        entries: list[dict[str, Any]] = []
        try:
            children = sorted(current.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except PermissionError:
            return []
        for child in children:
            if child.name in IGNORED_DIRS:
                continue
            rel = child.relative_to(root).as_posix()
            if child.is_dir():
                entries.append(
                    {
                        "name": child.name,
                        "path": rel,
                        "type": "directory",
                        "children": _walk(child, depth + 1),
                    }
                )
            else:
                try:
                    size = child.stat().st_size
                except OSError:
                    size = 0
                entries.append(
                    {
                        "name": child.name,
                        "path": rel,
                        "type": "file",
                        "size": size,
                    }
                )
        return entries

    return _walk(root, 0)


def list_flat_files(workspace: Path, limit: int = 400) -> list[str]:
    workspace.mkdir(parents=True, exist_ok=True)
    root = workspace.resolve()
    files: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        for fn in sorted(filenames):
            full = Path(dirpath) / fn
            files.append(full.relative_to(root).as_posix())
            if len(files) >= limit:
                return files
    return files


def read_workspace_file(workspace: Path, rel_path: str) -> str:
    target = resolve_safe_path(workspace, rel_path)
    if not target.exists() or not target.is_file():
        raise FileNotFoundError(f"File not found: {rel_path}")
    if target.stat().st_size > MAX_FILE_READ_BYTES:
        raise ValueError(f"File exceeds {MAX_FILE_READ_BYTES} bytes limit")
    return target.read_text(encoding="utf-8", errors="replace")


def write_workspace_file(workspace: Path, rel_path: str, content: str) -> dict[str, Any]:
    target = resolve_safe_path(workspace, rel_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return {
        "path": target.relative_to(workspace.resolve()).as_posix(),
        "size": target.stat().st_size,
    }


def edit_workspace_file(workspace: Path, rel_path: str, target_text: str, replacement: str) -> dict[str, Any]:
    current = read_workspace_file(workspace, rel_path)
    if target_text not in current:
        raise ValueError(f"Target snippet not found in {rel_path}")
    count = current.count(target_text)
    updated = current.replace(target_text, replacement, 1)
    write_workspace_file(workspace, rel_path, updated)
    return {"path": rel_path, "occurrences_found": count, "replaced": 1}


def delete_workspace_entry(workspace: Path, rel_path: str) -> None:
    target = resolve_safe_path(workspace, rel_path)
    if target == workspace.resolve():
        raise ValueError("Cannot delete workspace root")
    if not target.exists():
        raise FileNotFoundError(f"Path not found: {rel_path}")
    if target.is_dir():
        shutil.rmtree(target)
    else:
        target.unlink()


def rename_workspace_entry(workspace: Path, old_path: str, new_path: str) -> dict[str, str]:
    src = resolve_safe_path(workspace, old_path)
    dst = resolve_safe_path(workspace, new_path)
    if not src.exists():
        raise FileNotFoundError(f"Source not found: {old_path}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    src.rename(dst)
    root = workspace.resolve()
    return {"old_path": src.relative_to(root).as_posix() if src.exists() else old_path, "new_path": dst.relative_to(root).as_posix()}


def search_workspace(workspace: Path, query: str, max_results: int = 80) -> list[dict[str, Any]]:
    if not query.strip():
        return []
    q = query.lower()
    results: list[dict[str, Any]] = []
    root = workspace.resolve()
    for rel in list_flat_files(root, limit=500):
        full = root / rel
        if full.stat().st_size > 512_000:
            continue
        try:
            text = full.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for idx, line in enumerate(text.splitlines(), start=1):
            if q in line.lower():
                results.append({"path": rel, "line": idx, "snippet": line.strip()[:220]})
                if len(results) >= max_results:
                    return results
    return results


def build_project_zip(workspace: Path) -> io.BytesIO:
    buf = io.BytesIO()
    root = workspace.resolve()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in IGNORED_DIRS]
            for fn in filenames:
                full = Path(dirpath) / fn
                arcname = full.relative_to(root).as_posix()
                zf.write(full, arcname=arcname)
    buf.seek(0)
    return buf
