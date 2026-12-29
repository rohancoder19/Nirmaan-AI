import json
from pathlib import Path
from typing import Any

from app.sandbox.factory import get_sandbox_provider


async def run_automated_checks(
    project_id: str,
    workspace: Path,
    preview_url: str | None = None,
    sandbox_provider: str = "local",
) -> dict[str, Any]:
    """Runs stack-appropriate verification: build/syntax checks, pytest, and Playwright E2E if available."""
    provider = get_sandbox_provider(sandbox_provider)
    checks: list[dict[str, Any]] = []
    errors: list[str] = []

    # 1. Node/JS/TS project build check
    pkg_json = workspace / "package.json"
    if pkg_json.exists():
        try:
            data = json.loads(pkg_json.read_text(encoding="utf-8"))
            scripts = data.get("scripts", {})
            if "build" in scripts:
                res = await provider.exec_command(project_id, workspace, "npm run build", timeout=120)
                ok = res.exit_code == 0
                checks.append({"name": "npm run build", "passed": ok, "exit_code": res.exit_code, "output": (res.stdout + "\n" + res.stderr)[-2500:]})
                if not ok:
                    errors.append(f"Build failed:\n{(res.stderr or res.stdout)[-2000:]}")
            elif "test" in scripts:
                res = await provider.exec_command(project_id, workspace, "npm test -- --watchAll=false", timeout=90)
                ok = res.exit_code == 0
                checks.append({"name": "npm test", "passed": ok, "exit_code": res.exit_code, "output": (res.stdout + "\n" + res.stderr)[-2500:]})
                if not ok:
                    errors.append(f"Tests failed:\n{(res.stderr or res.stdout)[-2000:]}")
        except Exception as exc:
            errors.append(f"package.json validation error: {exc}")

    # 2. Python syntax & pytest check
    py_files = [p for p in workspace.rglob("*.py") if ".venv" not in p.parts and "node_modules" not in p.parts]
    if py_files:
        res = await provider.exec_command(
            project_id,
            workspace,
            'python -m compileall -q .',
            timeout=60,
        )
        ok = res.exit_code == 0
        checks.append({"name": "python compileall", "passed": ok, "exit_code": res.exit_code, "output": (res.stdout + "\n" + res.stderr)[-2000:]})
        if not ok:
            errors.append(f"Python syntax error:\n{(res.stderr or res.stdout)[-2000:]}")

        has_tests = any(p.name.startswith("test_") or p.name.endswith("_test.py") for p in py_files)
        if has_tests:
            res = await provider.exec_command(project_id, workspace, "python -m pytest -q", timeout=90)
            ok = res.exit_code == 0
            checks.append({"name": "pytest", "passed": ok, "exit_code": res.exit_code, "output": (res.stdout + "\n" + res.stderr)[-2500:]})
            if not ok:
                errors.append(f"Pytest failed:\n{(res.stderr or res.stdout)[-2000:]}")

    # 3. Playwright smoke check against running preview URL (if provided)
    if preview_url:
        pw_res = await run_playwright_smoke(project_id, workspace, preview_url, sandbox_provider)
        checks.append(pw_res)
        if not pw_res["passed"]:
            errors.append(f"Playwright check failed:\n{pw_res['output']}")

    # 4. Basic HTML check if static project
    if not checks and (workspace / "index.html").exists():
        html = (workspace / "index.html").read_text(encoding="utf-8", errors="replace")
        has_root = "<html" in html.lower() or "<!doctype" in html.lower()
        checks.append({"name": "static index.html check", "passed": has_root, "exit_code": 0 if has_root else 1, "output": "Valid HTML structure detected." if has_root else "Missing <!DOCTYPE html> or <html> tag."})
        if not has_root:
            errors.append("index.html is missing <!DOCTYPE html> or <html> tag.")

    passed = len(errors) == 0
    return {
        "passed": passed,
        "checks": checks,
        "errors": errors,
        "error_summary": "\n\n".join(errors),
    }


async def run_playwright_smoke(
    project_id: str,
    workspace: Path,
    url: str,
    sandbox_provider: str = "local",
) -> dict[str, Any]:
    """Executes a headless Playwright smoke test capturing console errors, page errors, and HTTP status."""
    script = f"""
import json, sys
try:
    from playwright.sync_api import sync_playwright
except Exception as e:
    print(json.dumps({{"skipped": True, "reason": f"Playwright not installed: {{e}}"}}))
    sys.exit(0)

errors = []
console_errors = []
with sync_playwright() as p:
    try:
        browser = p.chromium.launch(headless=True)
    except Exception as e:
        print(json.dumps({{"skipped": True, "reason": f"Chromium not installed (run playwright install chromium): {{e}}"}}))
        sys.exit(0)
    page = browser.new_page()
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
    resp = page.goto({url!r}, wait_until="networkidle", timeout=20000)
    status = resp.status if resp else 0
    title = page.title()
    body_len = len((page.inner_text("body") or "").strip())
    browser.close()
    ok = (200 <= status < 400) and len(errors) == 0 and body_len > 0
    print(json.dumps({{
        "passed": ok,
        "status": status,
        "title": title,
        "body_length": body_len,
        "page_errors": errors,
        "console_errors": console_errors[:10]
    }}))
    sys.exit(0 if ok else 1)
"""
    provider = get_sandbox_provider(sandbox_provider)
    res = await provider.exec_command(
        project_id,
        workspace,
        f'python -c "{script.replace(chr(34), chr(92) + chr(34))}"',
        timeout=45,
    )
    try:
        parsed = json.loads((res.stdout or "").strip().splitlines()[-1])
        if parsed.get("skipped"):
            return {
                "name": "playwright smoke",
                "passed": True,
                "skipped": True,
                "exit_code": 0,
                "output": parsed.get("reason", "Skipped"),
            }
        return {
            "name": "playwright smoke",
            "passed": bool(parsed.get("passed")),
            "exit_code": res.exit_code,
            "output": json.dumps(parsed, indent=2),
        }
    except Exception:
        return {
            "name": "playwright smoke",
            "passed": res.exit_code == 0,
            "exit_code": res.exit_code,
            "output": (res.stdout + "\n" + res.stderr)[-2000:],
        }
