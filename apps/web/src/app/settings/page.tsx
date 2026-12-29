"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { CheckCircle2, KeyRound, Loader2, Plug, Plus, Server, Trash2 } from "lucide-react";
import { Navbar } from "@/components/layout/Navbar";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/stores/useAuthStore";
import type { ApiKeyInfo, ModelOption } from "@/lib/types";

interface McpServerItem {
  id: string;
  name: string;
  transport: string;
  endpoint: string;
  description: string;
  enabled: boolean;
}

const PROVIDER_LABELS: Record<string, { label: string; hint: string }> = {
  openai: { label: "OpenAI API", hint: "GPT-4o, GPT-4o Mini, o3-mini" },
  gemini: { label: "Google Gemini API", hint: "Gemini 2.5 Pro, Gemini 2.0 Flash" },
  anthropic: { label: "Anthropic Claude API", hint: "Claude 3.7 Sonnet, 3.5 Sonnet, Haiku" },
  litellm: { label: "LiteLLM Proxy / Custom", hint: "Any OpenAI-compatible gateway URL" },
  github: { label: "GitHub Token (PAT)", hint: "Create repos & push code (repo scope)" },
  e2b: { label: "E2B API Key", hint: "Cloud Firecracker microVM sandboxes" },
  daytona: { label: "Daytona API Key", hint: "Cloud isolated dev workspaces" },
  vercel: { label: "Vercel Token", hint: "Optional live deployment integration" },
};

export default function SettingsPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [keys, setKeys] = useState<ApiKeyInfo[]>([]);
  const [models, setModels] = useState<ModelOption[]>([]);
  const [infra, setInfra] = useState<Record<string, string>>({});
  const [mcpServers, setMcpServers] = useState<McpServerItem[]>([]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [bases, setBases] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState<string>("");

  const [newMcpName, setNewMcpName] = useState("");
  const [newMcpEndpoint, setNewMcpEndpoint] = useState("");
  const [newMcpTransport, setNewMcpTransport] = useState("http");

  const loadAll = useCallback(async () => {
    if (!user) return;
    const [kRes, mRes, mcpRes] = await Promise.all([
      apiFetch<{ keys: ApiKeyInfo[] }>("/api/settings/keys"),
      apiFetch<{ models: ModelOption[]; infra: Record<string, string> }>("/api/settings/models"),
      apiFetch<{ servers: McpServerItem[] }>("/api/settings/mcp-servers"),
    ]);
    setKeys(kRes.keys);
    setModels(mRes.models);
    setInfra(mRes.infra || {});
    setMcpServers(mcpRes.servers);
  }, [user]);

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace("/auth");
      return;
    }
    loadAll();
  }, [authLoading, user, loadAll, router]);

  async function saveKey(provider: string) {
    const val = (drafts[provider] || "").trim();
    if (!val) return;
    setSaving(provider);
    try {
      await apiFetch("/api/settings/keys", {
        method: "PUT",
        body: JSON.stringify({ provider, api_key: val, api_base: bases[provider] || undefined }),
      });
      setDrafts((d) => ({ ...d, [provider]: "" }));
      setSavedNotice(`Saved ${provider} key securely (encrypted at rest).`);
      await loadAll();
    } finally {
      setSaving(null);
    }
  }

  async function removeKey(provider: string) {
    await apiFetch(`/api/settings/keys/${provider}`, { method: "DELETE" });
    await loadAll();
  }

  async function addMcpServer(e: React.FormEvent) {
    e.preventDefault();
    if (!newMcpName.trim() || !newMcpEndpoint.trim()) return;
    await apiFetch("/api/settings/mcp-servers", {
      method: "POST",
      body: JSON.stringify({
        name: newMcpName.trim(),
        endpoint: newMcpEndpoint.trim(),
        transport: newMcpTransport,
      }),
    });
    setNewMcpName("");
    setNewMcpEndpoint("");
    await loadAll();
  }

  async function deleteMcp(id: string) {
    await apiFetch(`/api/settings/mcp-servers/${id}`, { method: "DELETE" });
    await loadAll();
  }

  return (
    <div className="min-h-screen bg-[#09090b] text-zinc-100 flex flex-col">
      <Navbar />
      <main className="mx-auto w-full max-w-5xl px-4 sm:px-6 py-8 space-y-8">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">Settings & Configuration</h1>
          <p className="text-sm text-zinc-400 mt-1">
            API keys are encrypted with Fernet AES-128 before storage and are never returned in plaintext.
          </p>
        </div>

        {savedNotice && (
          <div className="flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-300">
            <CheckCircle2 className="h-4 w-4" />
            {savedNotice}
          </div>
        )}

        {/* Active Infrastructure */}
        <Card className="p-5">
          <div className="flex items-center gap-2 mb-3">
            <Server className="h-4 w-4 text-cyan-400" />
            <h2 className="text-sm font-semibold text-white">Runtime Infrastructure Status</h2>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
            <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">
              <div className="text-zinc-500">Relational DB</div>
              <div className="mt-1 font-mono text-zinc-200">{infra.database || "loading..."}</div>
            </div>
            <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">
              <div className="text-zinc-500">Document Store (Logs/Chat)</div>
              <div className="mt-1 font-mono text-zinc-200">{infra.document_store || "loading..."}</div>
            </div>
            <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">
              <div className="text-zinc-500">Event Broker (Pub/Sub)</div>
              <div className="mt-1 font-mono text-zinc-200">{infra.event_broker || "loading..."}</div>
            </div>
          </div>
        </Card>

        {/* Encrypted API Keys Vault */}
        <Card className="p-5">
          <div className="flex items-center gap-2 mb-4">
            <KeyRound className="h-4 w-4 text-indigo-400" />
            <h2 className="text-sm font-semibold text-white">API Keys Vault</h2>
          </div>
          <div className="space-y-4">
            {keys.map((k) => {
              const meta = PROVIDER_LABELS[k.provider] || { label: k.provider, hint: "" };
              return (
                <div key={k.provider} className="rounded-xl border border-zinc-800/90 bg-zinc-950/60 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
                    <div>
                      <div className="text-sm font-medium text-white">{meta.label}</div>
                      <div className="text-[11px] text-zinc-500">{meta.hint}</div>
                    </div>
                    <Badge className={k.configured ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300" : ""}>
                      {k.configured ? `Configured (${k.source}: ${k.key_hint})` : "Not configured"}
                    </Badge>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Input
                      type="password"
                      value={drafts[k.provider] || ""}
                      onChange={(e) => setDrafts((d) => ({ ...d, [k.provider]: e.target.value }))}
                      placeholder={k.configured ? "Enter new key to rotate..." : `Paste ${meta.label} key...`}
                      className="flex-1 min-w-[200px]"
                    />
                    {k.provider === "litellm" && (
                      <Input
                        value={bases[k.provider] || k.api_base || ""}
                        onChange={(e) => setBases((b) => ({ ...b, [k.provider]: e.target.value }))}
                        placeholder="https://proxy.example.com"
                        className="w-60"
                      />
                    )}
                    <Button
                      size="sm"
                      disabled={saving === k.provider || !(drafts[k.provider] || "").trim()}
                      onClick={() => saveKey(k.provider)}
                    >
                      {saving === k.provider && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                      Save
                    </Button>
                    {k.source === "vault" && (
                      <Button size="sm" variant="outline" onClick={() => removeKey(k.provider)}>
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </Card>

        {/* Supported Models Catalog */}
        <Card className="p-5">
          <h2 className="text-sm font-semibold text-white mb-3">Supported AI Models (via LiteLLM)</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
            {models.map((m) => (
              <div key={m.id} className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-zinc-100">{m.label}</span>
                  <Badge className="text-[10px] capitalize">{m.tier}</Badge>
                </div>
                <div className="mt-1 font-mono text-[11px] text-zinc-500">{m.id}</div>
              </div>
            ))}
          </div>
        </Card>

        {/* External MCP Servers */}
        <Card className="p-5">
          <div className="flex items-center gap-2 mb-3">
            <Plug className="h-4 w-4 text-violet-400" />
            <h2 className="text-sm font-semibold text-white">External MCP Servers</h2>
          </div>
          <p className="text-xs text-zinc-400 mb-4">
            Built-in MCP endpoint exposed at <code className="text-indigo-300 font-mono">POST /api/mcp/rpc</code>. Register external MCP servers below.
          </p>
          <form onSubmit={addMcpServer} className="flex flex-wrap gap-2 mb-4">
            <Input
              value={newMcpName}
              onChange={(e) => setNewMcpName(e.target.value)}
              placeholder="Server name (e.g. github-mcp)"
              className="w-48"
            />
            <select
              value={newMcpTransport}
              onChange={(e) => setNewMcpTransport(e.target.value)}
              className="h-9 rounded-lg border border-zinc-800 bg-zinc-950 px-3 text-xs text-zinc-200"
            >
              <option value="http">HTTP</option>
              <option value="sse">SSE</option>
              <option value="stdio">stdio</option>
            </select>
            <Input
              value={newMcpEndpoint}
              onChange={(e) => setNewMcpEndpoint(e.target.value)}
              placeholder="https://mcp.example.com/rpc"
              className="flex-1 min-w-[200px]"
            />
            <Button type="submit" size="sm">
              <Plus className="h-3.5 w-3.5" />
              Add
            </Button>
          </form>
          {mcpServers.length === 0 ? (
            <p className="text-xs text-zinc-500">No external MCP servers registered yet.</p>
          ) : (
            <div className="space-y-2">
              {mcpServers.map((s) => (
                <div key={s.id} className="flex items-center justify-between rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-xs">
                  <div>
                    <span className="font-medium text-white">{s.name}</span>
                    <span className="ml-2 text-zinc-500 font-mono">{s.transport} · {s.endpoint}</span>
                  </div>
                  <Button variant="ghost" size="icon" onClick={() => deleteMcp(s.id)}>
                    <Trash2 className="h-3.5 w-3.5 text-zinc-400 hover:text-red-400" />
                  </Button>
                </div>
              ))}
            </div>
          )}
        </Card>
      </main>
    </div>
  );
}
