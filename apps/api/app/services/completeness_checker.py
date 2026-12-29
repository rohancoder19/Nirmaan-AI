"""Real filesystem & static-analysis completeness checker for generated projects.
Never trusts AI claims — inspects actual files, imports, API routes, placeholders, and configs."""

import json
import re
from pathlib import Path
from typing import Any

from app.services.file_service import list_flat_files


PLACEHOLDER_PATTERNS: list[tuple[str, str]] = [
    (r"<!--[^>]*will be here[^>]*-->", "HTML placeholder comment ('... will be here')"),
    (r"<!--[^>]*todo[^>]*-->", "HTML TODO stub comment"),
    (r"\[your name\]", "Placeholder text '[Your Name]'"),
    (r"//\s*todo\s*:?\s*(implement|add|finish)", "Unimplemented JS/TS TODO comment"),
    (r"#\s*todo\s*:?\s*(implement|add|finish)", "Unimplemented Python TODO comment"),
    (r"throw\s+new\s+Error\(['\"]not implemented", "Unimplemented JS/TS stub error"),
    (r"raise\s+NotImplementedError", "Unimplemented Python stub"),
]


def _resolve_js_import(importer: Path, spec: str, root: Path) -> bool:
    if not spec.startswith("."):
        return True  # external npm package
    base = (importer.parent / spec).resolve()
    if not base.is_relative_to(root):
        return False
    candidates = [
        base,
        *(base.with_suffix(ext) for ext in (".js", ".jsx", ".ts", ".tsx", ".mjs", ".css", ".json")),
        *(base / f"index{ext}" for ext in (".js", ".jsx", ".ts", ".tsx")),
    ]
    return any(c.exists() and c.is_file() for c in candidates)


def extract_backend_routes(workspace: Path) -> set[str]:
    """Extracts REST path strings defined in Express (Node) and FastAPI/Flask (Python) files."""
    routes: set[str] = set()
    express_re = re.compile(r"""(?:app|router)\.(?:get|post|put|patch|delete|all)\(\s*['"](/[^'"]*)['"]""")
    py_re = re.compile(r"""@(?:app|router|bp)\.(?:get|post|put|patch|delete|route)\(\s*['"](/[^'"]*)['"]""")
    for rel in list_flat_files(workspace, limit=250):
        full = workspace / rel
        if full.suffix not in (".js", ".mjs", ".ts", ".py"):
            continue
        try:
            txt = full.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for m in express_re.findall(txt):
            routes.add(re.sub(r":[a-zA-Z0-9_]+", ":param", m))
        for m in py_re.findall(txt):
            routes.add(re.sub(r"\{[a-zA-Z0-9_]+\}|<[^>]+>", ":param", m))
    return routes


def extract_frontend_api_calls(workspace: Path) -> set[str]:
    """Extracts relative /api/... calls made via fetch() or axios in frontend files."""
    calls: set[str] = set()
    api_re = re.compile(r"""['"`](/api/[a-zA-Z0-9_/\-${}:?&=]+)['"`]""")
    for rel in list_flat_files(workspace, limit=250):
        full = workspace / rel
        if full.suffix not in (".js", ".jsx", ".ts", ".tsx", ".html"):
            continue
        if any(seg in rel.lower() for seg in ("server", "backend", "routes/", "controllers/")):
            continue
        try:
            txt = full.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for raw in api_re.findall(txt):
            clean = raw.split("?", 1)[0].rstrip("/")
            clean = re.sub(r"\$\{[^}]+\}|:[a-zA-Z0-9_]+", ":param", clean)
            calls.add(clean)
    return calls


def check_project_completeness(
    workspace: Path,
    project_spec: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Runs real filesystem & static analysis checks returning structured defects."""
    root = workspace.resolve()
    files = list_flat_files(root, limit=300)
    file_set = {f.replace("\\", "/") for f in files}
    defects: list[dict[str, str]] = []
    warnings: list[str] = []

    # 1. Check required files from structured Project Specification file_manifest
    manifest_missing: list[str] = []
    if project_spec and isinstance(project_spec.get("file_manifest"), list):
        for entry in project_spec["file_manifest"]:
            raw_path = entry.get("path") if isinstance(entry, dict) else str(entry)
            rel = str(raw_path).replace("\\", "/").lstrip("./").lstrip("/")
            if rel and rel not in file_set and not (root / rel).exists():
                manifest_missing.append(rel)
                defects.append({"kind": "missing_manifest_file", "path": rel, "message": f"Required file from project manifest is missing: {rel}"})

    # 2. Check broken relative imports, local HTML assets, empty files, and placeholder stubs
    broken_imports: list[str] = []
    stubs_found: list[str] = []
    empty_files: list[str] = []

    import_re = re.compile(r"""(?:import\s+(?:[^'"]+from\s+)?|require\(\s*|export\s+\*\s+from\s+)['"](\.[^'"]+)['"]""")
    asset_re = re.compile(r"""(?:src|href)=["'](?!https?://|//|#|data:|mailto:)([^"'?#]+)["']""", flags=re.IGNORECASE)

    for rel in files:
        if rel.startswith(("docs/", ".github/", ".nirmaan/")) or rel.endswith((".md", ".lock", ".png", ".jpg", ".svg", ".ico", ".json", ".yml", ".yaml", ".env.example")):
            continue
        full = root / rel
        try:
            text = full.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue

        if full.suffix in (".js", ".jsx", ".ts", ".tsx", ".py", ".html", ".css") and len(text.strip()) == 0:
            empty_files.append(rel)
            defects.append({"kind": "empty_file", "path": rel, "message": f"Source file is empty: {rel}"})
            continue

        # Placeholder/stub detection
        for pat, desc in PLACEHOLDER_PATTERNS:
            if re.search(pat, text, flags=re.IGNORECASE):
                stubs_found.append(f"{rel}: {desc}")
                defects.append({"kind": "placeholder_stub", "path": rel, "message": f"{rel}: {desc}"})
                break

        # JS/TS/JSX relative imports
        if full.suffix in (".js", ".jsx", ".ts", ".tsx", ".mjs"):
            for spec in import_re.findall(text):
                if not _resolve_js_import(full, spec, root):
                    msg = f"{rel} imports missing module '{spec}'"
                    broken_imports.append(msg)
                    defects.append({"kind": "broken_import", "path": rel, "message": msg})

        # HTML local assets & completeness
        if rel == "index.html":
            low = text.lower()
            if "<html" not in low and "<!doctype" not in low:
                defects.append({"kind": "invalid_html", "path": rel, "message": "index.html is missing <!DOCTYPE html> or <html> tag."})
            if not (root / "package.json").exists() and len(text.strip()) < 900:
                defects.append({"kind": "thin_html", "path": rel, "message": f"index.html is too minimal ({len(text.strip())} chars). Build complete styled sections."})
            if "cdn.tailwindcss.com" in low and not re.search(r"<body[^>]+class\s*=", text, flags=re.IGNORECASE):
                defects.append({"kind": "unstyled_body", "path": rel, "message": "<body> has no Tailwind classes while Tailwind CDN is loaded."})
            for asset in asset_re.findall(text):
                clean = asset.lstrip("/")
                if clean and not clean.startswith("src/") and not (root / clean).exists():
                    defects.append({"kind": "missing_asset", "path": rel, "message": f"index.html references missing file '{clean}'."})

    # 3. Frontend <-> Backend API route consistency check
    backend_routes = extract_backend_routes(root)
    frontend_calls = extract_frontend_api_calls(root)
    api_mismatches: list[str] = []
    if backend_routes and frontend_calls:
        norm_backend = set(backend_routes)
        # Express mounted routers often expose /api/<resource>
        for r in list(backend_routes):
            if not r.startswith("/api"):
                norm_backend.add(f"/api{r}")
        for call in sorted(frontend_calls):
            if call in norm_backend:
                continue
            # Also match base prefix (e.g. /api/students matching /api/students/:param)
            if any(call == b or b.startswith(call + "/") or call.startswith(b + "/") for b in norm_backend):
                continue
            api_mismatches.append(call)
            warnings.append(f"Frontend calls '{call}' but no matching backend route was statically detected.")

    # 4. Dependency / config check
    has_root_pkg = (root / "package.json").exists()
    has_sub_pkg = any((root / p / "package.json").exists() for p in ("frontend", "client", "web", "backend", "server", "api"))
    has_py = any(f.endswith(".py") for f in files)
    if has_py and not (root / "requirements.txt").exists() and not (root / "pyproject.toml").exists():
        warnings.append("Python files found without requirements.txt or pyproject.toml.")
    if has_root_pkg:
        try:
            json.loads((root / "package.json").read_text(encoding="utf-8"))
        except Exception as exc:
            defects.append({"kind": "invalid_json", "path": "package.json", "message": f"Invalid package.json: {exc}"})

    passed = len(defects) == 0
    summary_lines = [d["message"] for d in defects[:20]]
    if warnings:
        summary_lines.extend([f"[warning] {w}" for w in warnings[:10]])

    return {
        "passed": passed,
        "total_files": len(files),
        "manifest_missing": manifest_missing,
        "broken_imports": broken_imports,
        "stubs_found": stubs_found,
        "empty_files": empty_files,
        "api_mismatches": api_mismatches,
        "backend_routes_found": sorted(backend_routes)[:30],
        "frontend_api_calls_found": sorted(frontend_calls)[:30],
        "has_package_json": has_root_pkg or has_sub_pkg,
        "has_python": has_py,
        "defects": defects,
        "warnings": warnings,
        "error_summary": "\n".join(summary_lines),
    }
