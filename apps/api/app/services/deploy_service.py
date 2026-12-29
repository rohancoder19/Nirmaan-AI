import json
from pathlib import Path
from typing import Any

from app.services.file_service import write_workspace_file


def detect_stack(workspace: Path) -> str:
    pkg = workspace / "package.json"
    if pkg.exists():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8"))
            deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
            if "next" in deps:
                return "nextjs"
            if "vite" in deps:
                return "vite-react"
            if "express" in deps:
                return "node-express"
            return "node"
        except Exception:
            return "node"
    if (workspace / "requirements.txt").exists() or (workspace / "main.py").exists():
        return "python-fastapi"
    return "static"


async def prepare_deployment_configs(workspace: Path, project_name: str, provider: str = "docker") -> dict[str, Any]:
    stack = detect_stack(workspace)
    written_files: list[str] = []

    if stack in ("nextjs", "vite-react", "node", "node-express"):
        dockerfile = """FROM node:22-alpine AS base
WORKDIR /app
COPY package*.json ./
RUN npm ci || npm install
COPY . .
RUN npm run build || true
EXPOSE 3000
CMD ["npm", "start"]
"""
        if stack == "vite-react":
            dockerfile = """FROM node:22-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci || npm install
COPY . .
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
"""
    elif stack == "python-fastapi":
        dockerfile = """FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
"""
    else:
        dockerfile = """FROM nginx:alpine
COPY . /usr/share/nginx/html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
"""

    write_workspace_file(workspace, "Dockerfile", dockerfile)
    written_files.append("Dockerfile")

    port = 8000 if stack == "python-fastapi" else (80 if stack in ("static", "vite-react") else 3000)
    compose = f"""services:
  app:
    build: .
    container_name: {project_name.lower().replace(' ', '-')[:40]}
    ports:
      - "{port}:{port}"
    env_file:
      - .env
    restart: unless-stopped
"""
    write_workspace_file(workspace, "docker-compose.yml", compose)
    written_files.append("docker-compose.yml")

    if provider == "vercel" or stack in ("nextjs", "vite-react", "static"):
        vercel_cfg = {
            "version": 2,
            "name": project_name.lower().replace(" ", "-")[:40],
        }
        if stack == "vite-react":
            vercel_cfg["buildCommand"] = "npm run build"
            vercel_cfg["outputDirectory"] = "dist"
        write_workspace_file(workspace, "vercel.json", json.dumps(vercel_cfg, indent=2))
        written_files.append("vercel.json")

    if provider == "railway":
        railway_cfg = {
            "$schema": "https://railway.app/railway.schema.json",
            "build": {"builder": "DOCKERFILE", "dockerfilePath": "Dockerfile"},
            "deploy": {"restartPolicyType": "ON_FAILURE"},
        }
        write_workspace_file(workspace, "railway.json", json.dumps(railway_cfg, indent=2))
        written_files.append("railway.json")

    if provider == "render":
        render_yaml = f"""services:
  - type: web
    name: {project_name.lower().replace(' ', '-')[:40]}
    env: docker
    plan: free
    healthCheckPath: /
"""
        write_workspace_file(workspace, "render.yaml", render_yaml)
        written_files.append("render.yaml")

    ci_workflow = """name: CI
on: [push, pull_request]
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
"""
    if stack in ("nextjs", "vite-react", "node", "node-express"):
        ci_workflow += """      - uses: actions/setup-node@v4
        with:
          node-version: 22
      - run: npm install
      - run: npm run build --if-present
"""
    elif stack == "python-fastapi":
        ci_workflow += """      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - run: pip install -r requirements.txt
      - run: python -m compileall -q .
"""
    write_workspace_file(workspace, ".github/workflows/ci.yml", ci_workflow)
    written_files.append(".github/workflows/ci.yml")

    return {"stack": stack, "provider": provider, "written_files": written_files, "port": port}
