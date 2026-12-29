# Nirmaan AI — System Architecture

Nirmaan AI is a full-stack **Autonomous AI Software Development Agent Platform** combining a VS Code-inspired browser IDE, a FastAPI multi-agent orchestrator built on LangGraph + LiteLLM + MCP, pluggable sandbox execution engines (Local, Docker, E2B, Daytona), automated Playwright testing, self-healing debug loops, Git/GitHub version control, and deployment automation.

## 1. High-Level Architecture

```mermaid
flowchart TB
    subgraph Client["Frontend (apps/web — Next.js + React + TS + Tailwind + Monaco)"]
        UI["3-Pane Autonomous IDE"]
        EXP["File Explorer / Git / MCP Panel"]
        EDT["Monaco Code Editor + Integrated Terminal"]
        CHAT["AI Agent Chat + 8-Agent Pipeline + Live Preview"]
    end

    subgraph API["Backend Orchestrator (apps/api — FastAPI + WebSocket)"]
        AUTH["Auth & Fernet API Key Vault"]
        REST["REST Routers (Projects, Files, Git, Deploy, Settings)"]
        WS["Real-Time WebSocket Event Hub"]
        MCP["MCP JSON-RPC 2.0 Server & Tool Registry"]
        LG["LangGraph 8-Agent StateGraph Orchestrator"]
        LLM["LiteLLM Multi-Provider Router"]
    end

    subgraph Providers["AI Providers"]
        OAI["OpenAI"]
        GEM["Google Gemini"]
        ANT["Anthropic Claude"]
        CUS["Ollama / Custom OpenAI-Compatible"]
    end

    subgraph Execution["Isolated Execution & Preview"]
        LOC["Local Workspace Sandbox"]
        DOC["Docker Container Sandbox"]
        E2B["E2B Cloud Sandbox"]
        DAY["Daytona Cloud Sandbox"]
        RUN["Node.js Runner Service (apps/runner)"]
        PW["Playwright Test Runner"]
    end

    subgraph Data["Data Layer"]
        PG[("PostgreSQL (SQLite local fallback)")]
        MG[("MongoDB (JSON fallback)")]
        RD[("Redis Pub/Sub & Cache (in-memory fallback)")]
        GH["Git & GitHub REST API"]
    end

    UI <--> REST
    UI <--> WS
    LG <--> MCP
    LG <--> LLM
    LLM --> OAI & GEM & ANT & CUS
    MCP --> LOC & DOC & E2B & DAY
    MCP --> PW
    MCP --> GH
    REST --> PG
    WS <--> RD
    LG --> MG
    RUN --> LOC
```

## 2. Multi-Agent LangGraph Workflow

The autonomous pipeline runs as a compiled `StateGraph` (`apps/api/app/agents/graph.py`) with persistent state, streaming events over WebSockets, and a conditional self-healing retry loop between **Testing**, **Debugging**, and **Deployment**.

```mermaid
flowchart LR
    START((Prompt)) --> P["1. Planner Agent"]
    P --> U["2. UI/UX Agent"]
    U --> D["3. Database Agent"]
    D --> B["4. Backend Agent"]
    B --> F["5. Frontend Agent"]
    F --> T["6. Testing Agent (Playwright)"]
    T -->|Pass| DEP["8. Deployment Agent"]
    T -->|"Fail (retries left)"| DBG["7. Debugging Agent"]
    DBG -->|Re-test| T
    T -->|"Fail (max retries)"| DEP
    DEP --> END((Complete))
```

| Agent | Responsibility | Core MCP Tools |
|---|---|---|
| **Planner** | Requirement analysis, tech stack choice, architecture spec, file manifest, task breakdown | `fs.list`, `fs.read`, `fs.write` |
| **UI/UX** | Design tokens, color palette, typography, responsive layout spec, accessibility guidelines | `fs.write`, `fs.read` |
| **Database** | Schema definitions (SQL/Prisma/SQLAlchemy/Mongoose), migrations, seed scripts | `fs.write`, `fs.edit`, `db.inspect` |
| **Backend** | API routes, auth, validation, env configuration, business logic services | `fs.write`, `fs.edit`, `shell.exec` |
| **Frontend** | React/Next.js/Vite/Tailwind UI components, pages, API client integration | `fs.write`, `fs.edit`, `shell.exec` |
| **Testing** | Dependency verification, build check, Playwright E2E test authoring & execution | `shell.exec`, `sandbox.start_server`, `test.playwright` |
| **Debugging** | Root-cause analysis of compiler, runtime, and Playwright errors with targeted patches | `fs.read`, `fs.edit`, `fs.search`, `shell.exec` |
| **Deployment** | Dockerfile, compose, Vercel/Render config, CI/CD workflow, final git commit | `fs.write`, `git.commit`, `deploy.prepare` |

### Iterative Modification Mode
When a user sends a follow-up prompt on an existing project, the graph enters **modification mode**: the Planner inspects existing files first, decides which agents need to act, preserves unrelated files, runs verification/tests, debugs any regressions, and updates the live preview.

## 3. Data Layer & Schema

### Primary Relational Database (PostgreSQL / SQLAlchemy Async; SQLite fallback)
- **`users`**: `id`, `email`, `username`, `password_hash`, `role`, `created_at`
- **`projects`**: `id`, `owner_id`, `name`, `slug`, `description`, `prompt`, `tech_stack`, `status`, `default_model`, `sandbox_provider`, `workspace_path`, `preview_url`, `preview_port`, `github_repo_url`, `plan_json`, `design_json`, `created_at`, `updated_at`
- **`agent_runs`**: `id`, `project_id`, `user_id`, `prompt`, `mode`, `model`, `status`, `current_agent`, `iteration`, `debug_retries`, `summary`, `error_message`, `started_at`, `finished_at`
- **`api_keys`**: `id`, `user_id`, `provider`, `encrypted_key`, `key_hint`, `api_base`, `updated_at`
- **`deployments`**: `id`, `project_id`, `provider`, `status`, `url`, `config_json`, `logs`, `created_at`
- **`mcp_servers`**: `id`, `user_id`, `name`, `transport`, `endpoint`, `description`, `enabled`, `created_at`

### Document Store (MongoDB; local JSON fallback)
- **`agent_logs`**: High-volume structured execution events (`run_id`, `project_id`, `agent`, `event_type`, `level`, `message`, `payload`, `timestamp`)
- **`chat_messages`**: Full multi-turn conversation history (`project_id`, `role`, `agent`, `content`, `tool_calls`, `timestamp`)

### Redis (in-memory fallback)
- Pub/sub channel `events:{project_id}` broadcasting live agent transitions, tool calls, terminal output, file changes, and preview state to connected WebSocket clients.
- Short-lived run cancellation flags `cancel:{run_id}` and preview port registry.

## 4. API Endpoints

### Auth (`/api/auth`)
- `POST /api/auth/register` — Create user account & return JWT
- `POST /api/auth/login` — Authenticate & return JWT
- `GET /api/auth/me` — Current authenticated user profile

### Projects (`/api/projects`)
- `GET /api/projects` — List user's projects (search/filter)
- `POST /api/projects` — Create project & initialize workspace + git repo
- `GET /api/projects/{id}` — Get project metadata, plan, design spec, latest runs
- `PATCH /api/projects/{id}` — Update name, model, sandbox provider, description
- `DELETE /api/projects/{id}` — Stop preview, remove workspace & delete project
- `GET /api/projects/{id}/download` — Download full project source as `.zip`
- `GET /api/projects/{id}/messages` — Get AI chat history
- `GET /api/projects/{id}/logs` — Get agent execution logs

### Files (`/api/projects/{id}/files`)
- `GET /tree` — Recursive file tree with metadata
- `GET /content?path=...` — Read file content
- `PUT /content` — Create or update file content
- `DELETE ?path=...` — Delete file or directory
- `POST /rename` — Rename or move file/directory
- `GET /search?q=...` — Full-text code search

### Autonomous Agents (`/api/projects/{id}/agents`)
- `POST /run` — Start autonomous build or follow-up modification run
- `POST /stop` — Signal active run to stop gracefully
- `POST /debug` — Trigger targeted Debugging Agent run with error context
- `GET /runs` — List run history for the project
- `GET /runs/{run_id}` — Detailed run state & summary

### Terminal & Sandbox (`/api/projects/{id}/terminal`, `/api/projects/{id}/preview`)
- `POST /terminal/exec` — Execute shell command inside project sandbox
- `GET /preview/status` — Current preview server status, port, URL, tail logs
- `POST /preview/start` — Auto-detect stack or run custom start command
- `POST /preview/stop` — Stop running preview server
- `ALL /preview/proxy/{path}` — Reverse-proxy generated app into IDE iframe

### Git & GitHub (`/api/projects/{id}/git`)
- `GET /status` — Local git status, branch, modified files
- `GET /diff` — Working tree diff
- `GET /log` — Commit history
- `POST /commit` — Stage & commit changes
- `POST /github/create-repo` — Create repository via GitHub REST API
- `POST /github/push` — Push current branch to GitHub

### Deploy (`/api/projects/{id}/deploy`)
- `GET /deployments` — Deployment history
- `POST /prepare` — Generate Dockerfile, compose, Vercel, Render configs
- `POST /deploy` — Trigger deployment (local Docker build / config bundle / Vercel / GitHub Pages metadata)

### Settings & MCP (`/api/settings`, `/api/mcp`)
- `GET /settings/models` — Catalog of supported models & providers
- `GET /settings/keys` — List configured providers (masked hints only)
- `PUT /settings/keys` — Encrypt & save provider API key
- `DELETE /settings/keys/{provider}` — Remove stored API key
- `GET /settings/mcp-servers` — List external MCP servers
- `POST /settings/mcp-servers` — Register external MCP server
- `DELETE /settings/mcp-servers/{id}` — Remove external MCP server
- `GET /mcp/tools` — List all built-in MCP tool schemas
- `POST /mcp/rpc` — MCP JSON-RPC 2.0 endpoint (`initialize`, `tools/list`, `tools/call`)

### Real-Time WebSocket
- `WS /ws/projects/{id}` — Multiplexed stream for agent transitions, tool calls, file mutations, chat deltas, terminal output, and preview logs.

## 5. Security Architecture
- **Fernet Encrypted Vault**: API keys are encrypted at rest with a key derived from `SECRET_KEY` (SHA-256 + base64) and never serialized back in plaintext.
- **Path Traversal Prevention**: Every filesystem, search, git, and ZIP operation validates `target.resolve().is_relative_to(workspace_root.resolve())`.
- **Command Guardrails**: Terminal & agent shell execution blocks catastrophic host-level patterns while allowing normal dev workflows (`npm`, `pip`, `pytest`, `playwright`, `git`, `node`, `python`, etc.).
- **Isolated Sandboxes**: Production deployments run generated code inside Docker containers, E2B cloud microVMs, or Daytona workspaces with strict resource caps.
