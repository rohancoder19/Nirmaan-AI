"""Real filesystem, static completeness, build, API CRUD, and Playwright E2E test runner."""

import json
from pathlib import Path
from typing import Any

import httpx

from app.sandbox.factory import get_sandbox_provider
from app.services.completeness_checker import check_project_completeness


async def run_api_smoke_checks(base_url: str, project_spec: dict[str, Any] | None = None) -> dict[str, Any]:
    """Probes live backend API endpoints (GET /api/health + safe GET endpoints from spec)."""
    results: list[dict[str, Any]] = []
    errors: list[str] = []
    contracts = (project_spec or {}).get("api_contracts") or []
    get_paths = ["/api/health"]
    for c in contracts:
        if isinstance(c, dict) and str(c.get("method", "")).upper() == "GET":
            p = str(c.get("path", ""))
            if p and ":" not in p and "{" not in p and p not in get_paths:
                get_paths.append(p)

    async with httpx.AsyncClient(timeout=8.0) as client:
        for path in get_paths[:6]:
            url = f"{base_url.rstrip('/')}{path}"
            try:
                resp = await client.get(url)
                ok = 200 <= resp.status_code < 400
                results.append({"endpoint": path, "status": resp.status_code, "passed": ok})
                if not ok and path != "/api/health":
                    errors.append(f"API GET {path} returned HTTP {resp.status_code}")
            except Exception as exc:
                results.append({"endpoint": path, "status": 0, "passed": False, "error": str(exc)[:180]})
                if path == "/api/health":
                    errors.append(f"Backend health endpoint unreachable ({url}): {exc}")

    return {"passed": len(errors) == 0, "endpoints": results, "errors": errors}


async def run_automated_checks(
    project_id: str,
    workspace: Path,
    preview_url: str | None = None,
    sandbox_provider: str = "local",
    project_spec: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Runs real completeness, build, syntax, pytest, API smoke, and Playwright E2E checks."""
    provider = get_sandbox_provider(sandbox_provider)
    checks: list[dict[str, Any]] = []
    errors: list[str] = []

    # 1. Real filesystem & static completeness check against project_spec file_manifest
    completeness = check_project_completeness(workspace, project_spec)
    checks.append({
        "name": "file completeness & static analysis",
        "passed": bool(completeness["passed"]),
        "exit_code": 0 if completeness["passed"] else 1,
        "output": completeness["error_summary"] or f"Verified {completeness['total_files']} files: zero stubs, zero broken imports.",
    })
    if not completeness["passed"]:
        errors.append("File completeness defects:\n" + completeness["error_summary"])

    # 2. Node/JS/TS build checks (supports root AND frontend/backend monorepos)
    pkg_locations = [workspace / "package.json", workspace / "frontend" / "package.json", workspace / "client" / "package.json", workspace / "backend" / "package.json", workspace / "server" / "package.json"]
    for pkg_json in pkg_locations:
        if not pkg_json.exists():
            continue
        rel_dir = pkg_json.parent.relative_to(workspace).as_posix()
        prefix_cmd = "" if rel_dir == "." else f"npm --prefix {rel_dir} "
        npm_bin = prefix_cmd if prefix_cmd else "npm "
        label_suffix = "" if rel_dir == "." else f" ({rel_dir})"
        try:
            data = json.loads(pkg_json.read_text(encoding="utf-8"))
            scripts = data.get("scripts", {})
            # Ensure deps installed before building
            if not (pkg_json.parent / "node_modules").exists() and (data.get("dependencies") or data.get("devDependencies")):
                inst_cmd = f"{npm_bin}install --no-audit --no-fund --legacy-peer-deps"
                res_inst = await provider.exec_command(project_id, workspace, inst_cmd, timeout=180)
                if res_inst.exit_code != 0:
                    checks.append({"name": f"npm install{label_suffix}", "passed": False, "exit_code": res_inst.exit_code, "output": (res_inst.stderr or res_inst.stdout)[-2000:]})
                    errors.append(f"npm install failed{label_suffix}:\n{(res_inst.stderr or res_inst.stdout)[-1500:]}")
                    continue

            if "build" in scripts:
                res = await provider.exec_command(project_id, workspace, f"{npm_bin}run build", timeout=120)
                ok = res.exit_code == 0
                checks.append({
                    "name": f"npm run build{label_suffix}",
                    "passed": ok,
                    "exit_code": res.exit_code,
                    "output": (res.stdout + "\n" + res.stderr)[-2500:],
                })
                if not ok:
                    errors.append(f"Build failed{label_suffix}:\n{(res.stderr or res.stdout)[-2000:]}")
        except Exception as exc:
            errors.append(f"package.json validation error{label_suffix}: {exc}")

    # 3. Python syntax & pytest check
    py_files = [p for p in workspace.rglob("*.py") if ".venv" not in p.parts and "node_modules" not in p.parts]
    if py_files:
        res = await provider.exec_command(project_id, workspace, "python -m compileall -q .", timeout=60)
        ok = res.exit_code == 0
        checks.append({
            "name": "python compileall",
            "passed": ok,
            "exit_code": res.exit_code,
            "output": (res.stdout + "\n" + res.stderr)[-2000:],
        })
        if not ok:
            errors.append(f"Python syntax error:\n{(res.stderr or res.stdout)[-2000:]}")

        has_tests = any(p.name.startswith("test_") or p.name.endswith("_test.py") for p in py_files)
        if has_tests:
            res = await provider.exec_command(project_id, workspace, "python -m pytest -q", timeout=90)
            ok = res.exit_code == 0
            checks.append({
                "name": "pytest",
                "passed": ok,
                "exit_code": res.exit_code,
                "output": (res.stdout + "\n" + res.stderr)[-2500:],
            })
            if not ok:
                errors.append(f"Pytest failed:\n{(res.stderr or res.stdout)[-2500:]}")

    # 4. Live API smoke checks when preview URL is running and spec has api_contracts
    api_checks_passed = True
    if preview_url and (project_spec or {}).get("api_contracts"):
        api_res = await run_api_smoke_checks(preview_url, project_spec)
        api_checks_passed = bool(api_res["passed"])
        checks.append({
            "name": "api endpoint smoke check",
            "passed": api_checks_passed,
            "exit_code": 0 if api_checks_passed else 1,
            "output": json.dumps(api_res["endpoints"], indent=2),
        })
        if not api_checks_passed:
            errors.extend(api_res["errors"])

    # 5. Deep Playwright check against running preview URL
    if preview_url:
        pw_res = await run_playwright_deep_check(project_id, workspace, preview_url, sandbox_provider)
        checks.append(pw_res)
        if not pw_res["passed"]:
            errors.append(f"Playwright deep check failed:\n{pw_res['output']}")

    critical_failed = any((not c["passed"]) and (not c.get("skipped")) for c in checks)
    return {
        "passed": len(errors) == 0 and not critical_failed,
        "completeness": completeness,
        "api_checks_passed": api_checks_passed,
        "checks": checks,
        "errors": errors,
        "error_summary": "\n\n".join(errors),
    }


async def run_playwright_deep_check(
    project_id: str,
    workspace: Path,
    url: str,
    sandbox_provider: str = "local",
) -> dict[str, Any]:
    """Deep Playwright verification: console/page errors, failed network requests,
    desktop & mobile horizontal overflow check, interactive elements count, and screenshots."""
    screenshots_dir = workspace / ".nirmaan" / "screenshots"
    screenshots_dir.mkdir(parents=True, exist_ok=True)
    desktop_shot = (screenshots_dir / "desktop.png").as_posix()
    mobile_shot = (screenshots_dir / "mobile.png").as_posix()

    script = f"""
import json, sys
try:
    from playwright.sync_api import sync_playwright
except Exception as e:
    print(json.dumps({{"skipped": True, "reason": f"Playwright not installed: {{e}}"}}))
    sys.exit(0)

page_errors = []
console_errors = []
failed_requests = []

with sync_playwright() as p:
    try:
        browser = p.chromium.launch(headless=True)
    except Exception as e:
        print(json.dumps({{"skipped": True, "reason": f"Chromium not installed (run playwright install chromium): {{e}}"}}))
        sys.exit(0)

    context = browser.new_context(viewport={{"width": 1280, "height": 720}})
    page = context.new_page()
    page.on("pageerror", lambda err: page_errors.append(str(err)))
    page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
    page.on("response", lambda r: failed_requests.append({{"url": r.url, "status": r.status}}) if r.status >= 400 else None)

    resp = page.goto({url!r}, wait_until="networkidle", timeout=25000)
    status = resp.status if resp else 0
    title = page.title()
    body_text = (page.inner_text("body") or "").strip()
    body_len = len(body_text)
    desktop_overflow = page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth + 2")
    buttons_count = page.locator("button").count()
    links_count = page.locator("a").count()
    try:
        page.screenshot(path={desktop_shot!r}, full_page=False)
    except Exception:
        pass

    page.set_viewport_size({{"width": 390, "height": 844}})
    page.wait_for_timeout(300)
    mobile_overflow = page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth + 2")
    try:
        page.screenshot(path={mobile_shot!r}, full_page=False)
    except Exception:
        pass

    browser.close()
    ok = (200 <= status < 400) and len(page_errors) == 0 and body_len > 0 and len(failed_requests) == 0
    print(json.dumps({{
        "passed": ok,
        "status": status,
        "title": title,
        "body_length": body_len,
        "buttons_count": buttons_count,
        "links_count": links_count,
        "desktop_overflow": bool(desktop_overflow),
        "mobile_overflow": bool(mobile_overflow),
        "page_errors": page_errors[:10],
        "console_errors": console_errors[:10],
        "failed_requests": failed_requests[:10],
    }}))
    sys.exit(0 if ok else 1)
"""
    provider = get_sandbox_provider(sandbox_provider)
    res = await provider.exec_command(
        project_id,
        workspace,
        f'python -c "{script.replace(chr(34), chr(92) + chr(34))}"',
        timeout=60,
    )
    try:
        parsed = json.loads((res.stdout or "").strip().splitlines()[-1])
        if parsed.get("skipped"):
            return {
                "name": "playwright deep check",
                "passed": True,
                "skipped": True,
                "exit_code": 0,
                "output": parsed.get("reason", "Skipped"),
            }
        return {
            "name": "playwright deep check",
            "passed": bool(parsed.get("passed")),
            "exit_code": res.exit_code,
            "details": parsed,
            "output": json.dumps(parsed, indent=2),
        }
    except Exception:
        return {
            "name": "playwright deep check",
            "passed": res.exit_code == 0,
            "exit_code": res.exit_code,
            "output": (res.stdout + "\n" + res.stderr)[-2000:],
        }
