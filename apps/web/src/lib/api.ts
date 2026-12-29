export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
export const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000";

const TOKEN_KEY = "nirmaan_access_token";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) window.localStorage.setItem(TOKEN_KEY, token);
  else window.localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T = unknown>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(init.headers || {});
  if (!headers.has("Content-Type") && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const resp = await fetch(`${API_URL}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });

  if (!resp.ok) {
    let detail = resp.statusText;
    try {
      const json = await resp.json();
      detail = json.detail || json.error || JSON.stringify(json);
    } catch {
      try {
        detail = await resp.text();
      } catch {}
    }
    throw new ApiError(detail || `HTTP ${resp.status}`, resp.status);
  }
  if (resp.status === 204) return undefined as T;
  return (await resp.json()) as T;
}

export async function downloadProjectZip(projectId: string, slug: string): Promise<void> {
  const token = getToken();
  const resp = await fetch(`${API_URL}/api/projects/${projectId}/download`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!resp.ok) throw new ApiError("Failed to download project archive", resp.status);
  const blob = await resp.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${slug}.zip`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export function connectProjectWs(
  projectId: string,
  onEvent: (event: { type: string; agent?: string; level?: string; data?: Record<string, unknown>; timestamp?: string; run_id?: string }) => void
): WebSocket | null {
  if (typeof window === "undefined") return null;
  const token = getToken() || "";
  const ws = new WebSocket(`${WS_URL}/ws/projects/${projectId}?token=${encodeURIComponent(token)}`);
  ws.onmessage = (evt) => {
    try {
      const parsed = JSON.parse(evt.data);
      if (parsed.type === "ping") return;
      onEvent(parsed);
    } catch {}
  };
  return ws;
}
