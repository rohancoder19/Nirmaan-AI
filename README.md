<p align="center">
  <img src="apps/web/public/nirmaan-logo.jpg" alt="Nirmaan AI" width="160" />
</p>

# Nirmaan AI (निर्माण AI) — Autonomous AI Software Development Agent Platform

> *"Socho. Likho. Nirmaan Karo."*

An end-to-end, full-stack **Autonomous AI Software Development Agent Platform** inspired by Google Antigravity, Cursor, OpenAI Codex, Lovable, and Bolt.new. Describe any website, web app, API, or software project in natural language and watch an 8-agent LangGraph team plan, design, code, execute, test, debug, and prepare it for deployment inside a browser IDE.

## Highlights

- **8 Specialized AI Agents (LangGraph + LiteLLM + MCP)**:
  1. **Planner Agent** — Requirements analysis, tech stack selection, architecture spec (`docs/PLAN.md`).
  2. **UI/UX Agent** — Color system, typography, responsive layout & accessibility spec (`docs/DESIGN.md`).
  3. **Database Agent** — Schemas, ORM models, migrations, and seed scripts.
  4. **Backend Agent** — APIs, authentication, validation, and database integration.
  5. **Frontend Agent** — Complete, responsive UI code and components.
  6. **Testing Agent** — Build checks, Python syntax/pytest, and **Playwright** headless smoke tests.
  7. **Debugging Agent** — Autonomous root-cause analysis and self-healing retry loop.
  8. **Deployment Agent** — Dockerfile, compose, Vercel/Railway/Render configs, CI workflow & Git commit.
- **3-Section Dark IDE Workspace**:
  - **Left**: File Explorer (CRUD + filter), Source Control (Git status/diff/commit/log), MCP Tools Inspector.
  - **Center**: Multi-tab **Monaco Editor** (`Ctrl/Cmd+S` save) + **Integrated Terminal**, Agent Logs & Problems (with **Auto-Fix with AI**).
  - **Right**: **AI Agent Chat** with live 8-agent LangGraph pipeline visualizer + **Live Application Preview** with desktop/tablet/mobile viewport toggles.
- **Pluggable Sandboxes**: Local isolated workspace subprocess (works out of the box), **Docker**, **E2B Cloud microVMs**, and **Daytona**.
- **Model Context Protocol (MCP)**: Built-in MCP tool registry (16 tools) + JSON-RPC 2.0 server at `POST /api/mcp/rpc` + external MCP server management.
- **Git & GitHub APIs**: Local Git init/status/diff/commit/log + GitHub repo creation & push.
- **Multi-Model & Security**: OpenAI, Google Gemini, Anthropic Claude, LiteLLM proxy & Ollama support, JWT auth, Fernet-encrypted API key vault, strict workspace path-traversal checks.
- **Zero-Config Local Dev + Production Stack**: PostgreSQL (SQLite fallback), MongoDB (JSONL fallback), Redis (in-memory pub/sub fallback).

## Documentation

- [System Architecture, Schema & API Reference](docs/ARCHITECTURE.md)
- [Setup & Deployment Guide](docs/DEPLOYMENT.md)

## Quick Start

### 1. Environment
```bash
cp .env.example .env
# Add OPENAI_API_KEY, GEMINI_API_KEY, or ANTHROPIC_API_KEY (or save in Settings UI)
```

### 2. Backend (`apps/api` — FastAPI)
```bash
cd apps/api
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
Health check: `http://localhost:8000/api/health` · Swagger UI: `http://localhost:8000/docs`

### 3. Optional Node.js Runner Companion (`apps/runner`)
```bash
cd apps/runner
npm install
npm run dev
```

### 4. Frontend (`apps/web` — Next.js + Monaco)
```bash
cd apps/web
npm install
npm run dev
```
Open `http://localhost:3000`.

### 5. Run Full Stack with Docker Compose
```bash
docker compose up --build
```

## Verification Tests
```bash
npm run test:api
```
