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
    """Runs stack-appropriate verification: build/syntax, pytest, and deep Playwright E2E."""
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
                res = await provider.exec_command(
                    project_id,
                    workspace,
                    "npm run build",
                    timeout=120,
                )
                ok = res.exit_code == 0
                checks.append({
                    "name": "npm run build",
                    "passed": ok,
                    "exit_code": res.exit_code,
                    "output": (res.stdout + "\n" + res.stderr)[-2500:],
                })
                if not ok:
                    errors.append(f"Build failed:\n{(res.stderr or res.stdout)[-2000:]}")
            elif "test" in scripts:
                res = await provider.exec_command(project_id, workspace, "npm test -- --watchAll=false", timeout=90)
                ok = res.exit_code == 0
                checks.append({
                    "name": "npm test",
                    "passed": ok,
                    "exit_code": res.exit_code,
                    "output": (res.stdout + "\n" + res.stderr)[-2500:],
                })
                if not ok:
                    errors.append(f"Tests failed:\n{(res.stderr or res.stdout)[-2000:]}")
        except Exception as exc:
            errors.append(f"package.json validation error: {exc}")

    # 2. Python syntax & pytest check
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

    # 3. Deep Playwright check against running preview URL
    if preview_url:
        pw_res = await run_playwright_deep_check(project_id, workspace, preview_url, sandbox_provider)
        checks.append(pw_res)
        if not pw_res["passed"]:
            errors.append(f"Playwright deep check failed:\n{pw_res['output']}")

    # 4. Always validate static HTML completeness, stubs, styling, and local asset references
    if not pkg_json.exists() and (workspace / "index.html").exists():
        import re
        html = (workspace / "index.html").read_text(encoding="utf-8", errors="replace")
        html_lower = html.lower()
        issues: list[str] = []
        if "<html" not in html_lower and "<!doctype" not in html_lower:
            issues.append("index.html is missing <!DOCTYPE html> or <html> tag.")
        stub_patterns = [
            (r"<!--[^>]*will be here[^>]*-->", "Placeholder comment found (e.g. '<!-- ... will be here -->'). Write the complete HTML markup."),
            (r"\[your name\]", "Placeholder '[Your Name]' found. Replace with realistic content."),
            (r"<!--[^>]*todo[^>]*-->", "TODO stub comment found in index.html. Replace with complete working HTML."),
        ]
        for pat, msg in stub_patterns:
            if re.search(pat, html, flags=re.IGNORECASE):
                issues.append(msg)
        if len(html.strip()) < 900:
            issues.append(f"index.html is too minimal ({len(html.strip())} chars). Build complete, responsive, richly styled sections.")
        if "cdn.tailwindcss.com" in html_lower and not re.search(r"<body[^>]+class\s*=", html, flags=re.IGNORECASE):
            issues.append("<body> has no Tailwind classes. Style the body background, font, and text color completely.")
        for asset in re.findall(r'(?:src|href)=["\'](?!https?://|//|#|data:|mailto:)([^"\'?#]+)["\']', html, flags=re.IGNORECASE):
            clean = asset.lstrip("/")
            if clean and not (workspace / clean).exists():
                issues.append(f"Referenced local file '{clean}' is missing from workspace.")
        ok = len(issues) == 0
        checks.append({
            "name": "static html completeness check",
            "passed": ok,
            "exit_code": 0 if ok else 1,
            "output": "Complete HTML structure, styling, and local assets verified." if ok else "\n".join(issues),
        })
        if not ok:
            errors.extend(issues)

    return {
        "passed": len(errors) == 0,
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
    desktop & mobile horizontal overflow check, interactive link count, and screenshots."""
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

    # Mobile responsive check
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
