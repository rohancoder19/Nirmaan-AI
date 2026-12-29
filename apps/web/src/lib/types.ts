export interface User {
  id: string;
  email: string;
  username: string;
  role: string;
  created_at: string;
}

export interface AgentRun {
  id: string;
  project_id: string;
  prompt: string;
  mode: string;
  model: string;
  status: "queued" | "running" | "completed" | "failed" | "stopped";
  current_agent?: string | null;
  iteration: number;
  debug_retries: number;
  summary?: string | null;
  error_message?: string | null;
  started_at: string;
  finished_at?: string | null;
}

export interface Project {
  id: string;
  name: string;
  slug: string;
  description: string;
  prompt: string;
  tech_stack: string;
  status: string;
  default_model: string;
  sandbox_provider: string;
  preview_url?: string | null;
  preview_port?: number | null;
  github_repo_url?: string | null;
  plan_json?: string | null;
  design_json?: string | null;
  created_at: string;
  updated_at: string;
  latest_run?: AgentRun | null;
}

export interface FileNode {
  name: string;
  path: string;
  type: "file" | "directory";
  size?: number;
  children?: FileNode[];
}

export interface ChatMessage {
  _id?: string;
  run_id?: string | null;
  role: "user" | "assistant" | "system";
  agent?: string | null;
  content: string;
  timestamp: string;
}

export interface AgentLogEntry {
  _id?: string;
  run_id?: string | null;
  agent?: string;
  event_type: string;
  level: string;
  message: string;
  payload?: Record<string, unknown>;
  timestamp: string;
}

export interface ModelOption {
  id: string;
  provider: string;
  label: string;
  tier: string;
  supports_tools: boolean;
}

export interface AgentMeta {
  id: string;
  label: string;
  role: string;
}

export interface ApiKeyInfo {
  provider: string;
  configured: boolean;
  source: "vault" | "env" | "none";
  key_hint: string;
  api_base?: string | null;
  updated_at?: string | null;
}

export interface GitStatus {
  is_repo: boolean;
  branch: string;
  files: { status: string; path: string }[];
  remote_url: string | null;
  clean: boolean;
}

export interface GitCommit {
  sha: string;
  short_sha: string;
  author: string;
  date: string;
  message: string;
}

export interface PreviewStatus {
  running: boolean;
  port?: number | null;
  url?: string | null;
  proxy_url?: string | null;
  command?: string | null;
  provider?: string;
  logs: string[];
}

export interface McpToolSchema {
  name: string;
  description: string;
  inputSchema: Record<string, unknown>;
}
