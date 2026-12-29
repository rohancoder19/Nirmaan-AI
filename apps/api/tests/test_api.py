import sys
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

API_DIR = Path(__file__).resolve().parents[1]
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from app.main import app  # noqa: E402
from app.core.database import init_db  # noqa: E402


@pytest.mark.asyncio
async def test_health_and_end_to_end_workspace():
    await init_db()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Health
        r = await client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"
        assert r.json()["mcp_tools_count"] >= 10

        # 2. Register or login
        email = "smoke-test@nirmaan.ai"
        r = await client.post("/api/auth/register", json={"email": email, "username": "Smoke Tester", "password": "password123"})
        if r.status_code == 400:
            r = await client.post("/api/auth/login", json={"email": email, "password": "password123"})
        assert r.status_code in (200, 201)
        token = r.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 3. Create project
        r = await client.post(
            "/api/projects",
            headers=headers,
            json={"name": "Smoke App", "description": "Test workspace", "prompt": "Build a static landing page"},
        )
        assert r.status_code == 201
        project_id = r.json()["id"]

        # 4. Write & read file
        html = "<!doctype html><html><head><title>Smoke</title></head><body><h1>Hello Nirmaan</h1></body></html>"
        r = await client.put(f"/api/projects/{project_id}/files/content", headers=headers, json={"path": "index.html", "content": html})
        assert r.status_code == 200

        r = await client.get(f"/api/projects/{project_id}/files/content?path=index.html", headers=headers)
        assert r.status_code == 200
        assert "Hello Nirmaan" in r.json()["content"]

        # 5. Path traversal blocked
        r = await client.get(f"/api/projects/{project_id}/files/content?path=../../etc/passwd", headers=headers)
        assert r.status_code == 400

        # 6. Terminal command execution
        r = await client.post(f"/api/projects/{project_id}/terminal/exec", headers=headers, json={"command": "echo nirmaan-ok"})
        assert r.status_code == 200
        assert "nirmaan-ok" in r.json()["stdout"]

        # 7. MCP JSON-RPC tools/list and tools/call
        r = await client.post("/api/mcp/rpc", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        assert r.status_code == 200
        assert len(r.json()["result"]["tools"]) >= 10

        r = await client.post(
            "/api/mcp/rpc",
            headers=headers,
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "fs.list", "project_id": project_id, "arguments": {}}},
        )
        assert r.status_code == 200
        assert r.json()["result"]["isError"] is False

        # 8. Git status & commit
        r = await client.post(f"/api/projects/{project_id}/git/commit", headers=headers, json={"message": "feat: add index.html"})
        assert r.status_code == 200

        # 9. Deploy prepare
        r = await client.post(f"/api/projects/{project_id}/deploy/prepare", headers=headers, json={"provider": "docker"})
        assert r.status_code == 200
        assert "Dockerfile" in r.json()["written_files"]

        # 10. Download ZIP
        r = await client.get(f"/api/projects/{project_id}/download", headers=headers)
        assert r.status_code == 200
        assert r.headers["content-type"] == "application/zip"

        # 11. Cleanup
        r = await client.delete(f"/api/projects/{project_id}", headers=headers)
        assert r.status_code == 204
