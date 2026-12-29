# Nirmaan AI — Setup & Deployment Guide

## 1. Local Development (Zero-Config Quick Start)

No Docker, PostgreSQL, MongoDB, or Redis server is required for local development. Nirmaan AI automatically falls back to SQLite (`./data/nirmaan.db`), JSON document logs (`./data/mongo_fallback/`), and an in-memory pub/sub event bus.

### Prerequisites
- Node.js 20+ (tested on Node 22)
- Python 3.11+ (tested on Python 3.12)
- Git

### 1.1 Configure Environment
```bash
cp .env.example .env
```
Edit `.env` and add at least one AI provider key (`OPENAI_API_KEY`, `GEMINI_API_KEY`, or `ANTHROPIC_API_KEY`) — or configure keys directly inside the app's **Settings** page after signing in.

### 1.2 Start FastAPI Backend (`apps/api`)
```bash
cd apps/api
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
API docs are available at `http://localhost:8000/docs`.

### 1.3 (Optional) Start Node.js Runner Companion (`apps/runner`)
```bash
cd apps/runner
npm install
npm run dev
```

### 1.4 Start Next.js Frontend (`apps/web`)
```bash
cd apps/web
npm install
npm run dev
```
Open `http://localhost:3000`.

### 1.5 Optional Playwright Browser Setup (for E2E Testing Agent)
```bash
python -m playwright install chromium
```

---

## 2. Production Docker Compose Deployment

Includes PostgreSQL 16, MongoDB 7, Redis 7, FastAPI backend, Node.js runner, Next.js frontend, and builds the isolated sandbox runner image.

```bash
cp .env.example .env
# Set strong SECRET_KEY, RUNNER_SECRET, and your AI provider keys
docker compose up --build -d
```

Services:
- Web IDE: `http://localhost:3000`
- FastAPI Backend: `http://localhost:8000`
- Node Runner: `http://localhost:8010`
- PostgreSQL: `localhost:5432`
- MongoDB: `localhost:27017`
- Redis: `localhost:6379`

To enable Docker-in-Docker sandbox isolation for generated apps, mount `/var/run/docker.sock` (configured in `docker-compose.yml`) and set `SANDBOX_PROVIDER=docker`.

---

## 3. Cloud Sandbox Providers (Recommended for Public Multi-Tenant Production)

- **E2B**: Set `SANDBOX_PROVIDER=e2b` and `E2B_API_KEY=...`. Each generated project runs inside an ephemeral Firecracker microVM.
- **Daytona**: Set `SANDBOX_PROVIDER=daytona`, `DAYTONA_API_KEY=...`, and optionally `DAYTONA_API_URL`.

---

## 4. Cloud Deployment Options

- **Frontend (`apps/web`)**: Deploy directly to **Vercel** with `NEXT_PUBLIC_API_URL` and `NEXT_PUBLIC_WS_URL` pointing to your API domain.
- **Backend (`apps/api`)**: Deploy `apps/api/Dockerfile` to **Google Cloud Run**, **Railway**, **Render**, or **Kubernetes**. Attach managed PostgreSQL (Supabase/RDS/Cloud SQL), MongoDB Atlas, and Redis (Upstash/Memorystore).
- **Runner (`apps/runner`)**: Deploy alongside the backend or replace with E2B/Daytona cloud sandboxes for serverless deployments.

---

## 5. Connecting External MCP Clients

Nirmaan AI exposes an MCP JSON-RPC 2.0 endpoint at `POST /api/mcp/rpc`:
- `initialize` — Handshake and capability discovery
- `tools/list` — Enumerate all workspace, sandbox, test, git, and GitHub tools
- `tools/call` — Execute a tool scoped to a `project_id`
