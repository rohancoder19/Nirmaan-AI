from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, EmailStr, Field


# --- Auth ---
class RegisterRequest(BaseModel):
    email: EmailStr
    username: str = Field(min_length=2, max_length=60)
    password: str = Field(min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: str
    email: str
    username: str
    role: str
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# --- Projects ---
class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = ""
    prompt: str = ""
    tech_stack: str = "auto"
    default_model: Optional[str] = None
    sandbox_provider: Optional[str] = None


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = None
    default_model: Optional[str] = None
    sandbox_provider: Optional[str] = None
    tech_stack: Optional[str] = None


class AgentRunResponse(BaseModel):
    id: str
    project_id: str
    prompt: str
    mode: str
    model: str
    status: str
    current_agent: Optional[str] = None
    selected_agents_json: Optional[str] = None
    iteration: int
    debug_retries: int
    tokens_used: int = 0
    token_budget: int = 200000
    summary: Optional[str] = None
    error_message: Optional[str] = None
    started_at: datetime
    finished_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class MemoryUpsertRequest(BaseModel):
    category: str = Field(min_length=1, max_length=48)
    key: str = Field(min_length=1, max_length=120)
    value: str = Field(min_length=1)


class ApprovalDecisionRequest(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")


class GitBranchCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    checkout: bool = True


class GitCloneRequest(BaseModel):
    repo_url: str = Field(min_length=1)


class GitHubPRRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = ""
    head: str = "main"
    base: str = "main"


class ProjectResponse(BaseModel):
    id: str
    name: str
    slug: str
    description: str
    prompt: str
    tech_stack: str
    status: str
    default_model: str
    sandbox_provider: str
    preview_url: Optional[str] = None
    preview_port: Optional[int] = None
    github_repo_url: Optional[str] = None
    plan_json: Optional[str] = None
    design_json: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    latest_run: Optional[AgentRunResponse] = None

    model_config = {"from_attributes": True}


# --- Files ---
class FileWriteRequest(BaseModel):
    path: str
    content: str


class FileRenameRequest(BaseModel):
    old_path: str
    new_path: str


# --- Agents ---
class AgentRunRequest(BaseModel):
    prompt: str = Field(min_length=1)
    mode: str = "auto"  # auto|build|modify|debug|test|review|security|deploy
    model: Optional[str] = None
    agent_models: Optional[dict[str, str]] = None
    auto_preview: bool = True
    max_debug_retries: Optional[int] = None
    token_budget: Optional[int] = None


class AgentDebugRequest(BaseModel):
    error_context: str = ""
    model: Optional[str] = None


# --- Terminal & Preview ---
class TerminalExecRequest(BaseModel):
    command: str = Field(min_length=1)
    timeout: Optional[int] = None


class PreviewStartRequest(BaseModel):
    command: Optional[str] = None
    port: Optional[int] = None


# --- Git & GitHub ---
class GitCommitRequest(BaseModel):
    message: str = Field(min_length=1, max_length=200)


class GitHubCreateRepoRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = ""
    private: bool = True
    push_now: bool = True


class GitHubPushRequest(BaseModel):
    remote_url: Optional[str] = None
    branch: str = "main"
    commit_message: Optional[str] = None


# --- Deployment ---
class DeployRequest(BaseModel):
    provider: str = "docker"  # docker|vercel|railway|render|static
    custom_domain: Optional[str] = None


# --- Settings ---
class ApiKeyUpsertRequest(BaseModel):
    provider: str
    api_key: str = Field(min_length=1)
    api_base: Optional[str] = None


class McpServerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    transport: str = "http"
    endpoint: str = Field(min_length=1)
    description: str = ""
    enabled: bool = True


class JsonRpcRequest(BaseModel):
    jsonrpc: str = "2.0"
    id: Any = 1
    method: str
    params: Optional[dict[str, Any]] = None
