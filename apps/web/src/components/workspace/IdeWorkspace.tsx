"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Bot,
  FolderTree,
  GitBranch,
  Globe,
  Loader2,
  Plug,
} from "lucide-react";
import { apiFetch, connectProjectWs, downloadProjectZip } from "@/lib/api";
import { useAuth } from "@/stores/useAuthStore";
import type {
  AgentLogEntry,
  ChatMessage,
  FileNode,
  GitStatus,
  ModelOption,
  PreviewStatus,
  Project,
} from "@/lib/types";
import { cn } from "@/lib/utils";
import { WorkspaceHeader } from "./WorkspaceHeader";
import { FileExplorer } from "./FileExplorer";
import { SourceControlPanel } from "./SourceControlPanel";
import { McpToolsPanel } from "./McpToolsPanel";
import { CodeEditor } from "./CodeEditor";
import { TerminalPanel } from "./TerminalPanel";
import { AgentChatPanel, type PendingApproval } from "./AgentChatPanel";
import type { AgentNodeStatus } from "./AgentPipeline";
import { PreviewPanel } from "./PreviewPanel";
import { GitHubModal } from "./GitHubModal";
import { DeployModal } from "./DeployModal";

export function IdeWorkspace({ projectId }: { projectId: string }) {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();

  const [project, setProject] = useState<Project | null>(null);
  const [models, setModels] = useState<ModelOption[]>([]);
  const [selectedModel, setSelectedModel] = useState("gemini/gemini-2.5-flash");

  const [leftTab, setLeftTab] = useState<"files" | "git" | "mcp">("files");
  const [rightTab, setRightTab] = useState<"chat" | "preview">("chat");

  const [tree, setTree] = useState<FileNode[]>([]);
  const [gitFileStatuses, setGitFileStatuses] = useState<Record<string, string>>({});
  const [openTabs, setOpenTabs] = useState<string[]>([]);
  const [activePath, setActivePath] = useState<string | null>(null);
  const [contents, setContents] = useState<Record<string, string>>({});
  const [dirtyPaths, setDirtyPaths] = useState<Set<string>>(new Set());
  const [diffText, setDiffText] = useState<string | null>(null);

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [logs, setLogs] = useState<AgentLogEntry[]>([]);
  const [agentStatuses, setAgentStatuses] = useState<Record<string, AgentNodeStatus>>({});
  const [selectedAgents, setSelectedAgents] = useState<string[]>([]);
  const [tokensUsed, setTokensUsed] = useState(0);
  const [tokenBudget, setTokenBudget] = useState(200000);
  const [approvals, setApprovals] = useState<PendingApproval[]>([]);
  const [agentRunning, setAgentRunning] = useState(false);

  const [preview, setPreview] = useState<PreviewStatus>({ running: false, logs: [] });
  const [previewBusy, setPreviewBusy] = useState(false);
  const [previewRefreshToken, setPreviewRefreshToken] = useState(0);
  const [wsConnected, setWsConnected] = useState(false);

  const [showGitHub, setShowGitHub] = useState(false);
  const [showDeploy, setShowDeploy] = useState(false);
  const [loading, setLoading] = useState(true);

  const refreshTree = useCallback(async () => {
    const [res, git] = await Promise.all([
      apiFetch<{ tree: FileNode[] }>(`/api/projects/${projectId}/files/tree`),
      apiFetch<GitStatus>(`/api/projects/${projectId}/git/status`).catch(() => null),
    ]);
    setTree(res.tree || []);
    if (git) {
      const map: Record<string, string> = {};
      for (const f of git.files) map[f.path] = f.status;
      setGitFileStatuses(map);
    }
  }, [projectId]);

  const refreshPreview = useCallback(async () => {
    const st = await apiFetch<PreviewStatus>(`/api/projects/${projectId}/preview/status`);
    setPreview(st);
  }, [projectId]);

  const refreshMessages = useCallback(async () => {
    const list = await apiFetch<ChatMessage[]>(`/api/projects/${projectId}/messages`);
    setMessages(list || []);
  }, [projectId]);

  const openFile = useCallback(
    async (path: string) => {
      setDiffText(null);
      setActivePath(path);
      setOpenTabs((prev) => (prev.includes(path) ? prev : [...prev, path]));
      try {
        const res = await apiFetch<{ content: string }>(
          `/api/projects/${projectId}/files/content?path=${encodeURIComponent(path)}`
        );
        setContents((prev) => ({ ...prev, [path]: res.content }));
      } catch {}
    },
    [projectId]
  );

  const handleOpenDiff = useCallback(
    async (filePath?: string) => {
      const q = filePath ? `?path=${encodeURIComponent(filePath)}` : "";
      const res = await apiFetch<{ diff: string }>(`/api/projects/${projectId}/git/diff${q}`);
      setDiffText(res.diff ?? "");
    },
    [projectId]
  );

  // Initial load
  useEffect(() => {
    if (authLoading) return;
    if (!user) {
      router.replace("/auth");
      return;
    }
    let mounted = true;
    (async () => {
      try {
        const [proj, mRes, tRes, gitRes, msgRes, logRes, pvRes, apRes] = await Promise.all([
          apiFetch<Project>(`/api/projects/${projectId}`),
          apiFetch<{ models: ModelOption[] }>("/api/settings/models"),
          apiFetch<{ tree: FileNode[] }>(`/api/projects/${projectId}/files/tree`),
          apiFetch<GitStatus>(`/api/projects/${projectId}/git/status`).catch(() => null),
          apiFetch<ChatMessage[]>(`/api/projects/${projectId}/messages`),
          apiFetch<AgentLogEntry[]>(`/api/projects/${projectId}/logs`),
          apiFetch<PreviewStatus>(`/api/projects/${projectId}/preview/status`),
          apiFetch<PendingApproval[]>(`/api/projects/${projectId}/agents/approvals`).catch(() => []),
        ]);
        if (!mounted) return;
        setProject(proj);
        setSelectedModel(proj.default_model);
        setModels(mRes.models || []);
        setTree(tRes.tree || []);
        if (gitRes) {
          const map: Record<string, string> = {};
          for (const f of gitRes.files) map[f.path] = f.status;
          setGitFileStatuses(map);
        }
        setMessages(msgRes || []);
        setLogs(logRes || []);
        setPreview(pvRes);
        setApprovals(apRes || []);
        if (proj.latest_run && ["queued", "running"].includes(proj.latest_run.status)) {
          setAgentRunning(true);
        }
        const firstFile = tRes.tree?.find((n) => n.type === "file");
        if (firstFile) openFile(firstFile.path);
      } catch {
        router.replace("/dashboard");
      } finally {
        if (mounted) setLoading(false);
      }
    })();
    return () => {
      mounted = false;
    };
  }, [authLoading, user, projectId, router, openFile]);

  // Real-time WebSocket stream
  useEffect(() => {
    if (!user || !projectId) return;
    const ws = connectProjectWs(projectId, (evt) => {
      if (evt.type === "connected") {
        setWsConnected(true);
        return;
      }
      const data = evt.data || {};
      const msgText = String(data.message || data.summary || "");

      if (msgText) {
        setLogs((prev) => [
          ...prev.slice(-299),
          {
            agent: evt.agent,
            event_type: evt.type,
            level: evt.level || "info",
            message: msgText,
            payload: data,
            timestamp: evt.timestamp || new Date().toISOString(),
          },
        ]);
      }

      if (evt.type === "run_started") {
        setAgentRunning(true);
        setAgentStatuses({});
        setSelectedAgents([]);
        setTokensUsed(0);
        if (data.token_budget) setTokenBudget(Number(data.token_budget));
        refreshMessages();
      } else if (evt.type === "orchestrator_plan" && Array.isArray(data.selected_agents)) {
        setSelectedAgents(data.selected_agents.map(String));
      } else if (evt.type === "agent_start" && data.agent) {
        setAgentStatuses((s) => ({ ...s, [String(data.agent)]: "running" }));
      } else if (evt.type === "agent_complete" && data.agent) {
        const st = data.status === "failed" ? "failed" : "completed";
        setAgentStatuses((s) => ({ ...s, [String(data.agent)]: st }));
        if (data.tokens_used) setTokensUsed((t) => t + Number(data.tokens_used));
      } else if (evt.type === "approval_required" && data.approval_id) {
        setApprovals((prev) => [
          {
            id: String(data.approval_id),
            agent: String(data.agent || "agent"),
            title: String(data.title || "Approval required"),
            details: String(data.details || ""),
            status: "pending",
          },
          ...prev,
        ]);
        setRightTab("chat");
      } else if (evt.type === "approval_decided" && data.approval_id) {
        setApprovals((prev) =>
          prev.map((a) =>
            a.id === String(data.approval_id)
              ? { ...a, status: (data.decision as "approved" | "rejected") || "approved" }
              : a
          )
        );
      } else if (evt.type === "file_changed") {
        refreshTree();
        setPreviewRefreshToken((k) => k + 1);
        if (data.path && String(data.path) === activePath && data.action !== "delete" && data.action !== "mkdir") {
          openFile(String(data.path));
        }
      } else if (evt.type === "preview_status") {
        refreshPreview();
        if (data.running) setRightTab("preview");
      } else if (evt.type === "run_completed" || evt.type === "run_failed") {
        setAgentRunning(false);
        if (data.tokens_used) setTokensUsed(Number(data.tokens_used));
        refreshTree();
        refreshMessages();
        refreshPreview();
        const nextStatus =
          evt.type === "run_failed"
            ? "failed"
            : String(data.status || "partially_completed");
        setProject((p) => (p ? { ...p, status: nextStatus } : p));
      }
    });

    if (ws) {
      ws.onclose = () => setWsConnected(false);
      ws.onerror = () => setWsConnected(false);
    }
    return () => {
      ws?.close();
    };
  }, [user, projectId, refreshTree, refreshMessages, refreshPreview, activePath, openFile]);

  const handleSave = useCallback(
    async (path: string) => {
      const content = contents[path];
      if (content === undefined) return;
      await apiFetch(`/api/projects/${projectId}/files/content`, {
        method: "PUT",
        body: JSON.stringify({ path, content }),
      });
      setDirtyPaths((prev) => {
        const next = new Set(prev);
        next.delete(path);
        return next;
      });
      refreshTree();
    },
    [projectId, contents, refreshTree]
  );

  async function handleCreateFile(path: string) {
    await apiFetch(`/api/projects/${projectId}/files/content`, {
      method: "PUT",
      body: JSON.stringify({ path, content: "" }),
    });
    await refreshTree();
    await openFile(path);
  }

  async function handleCreateFolder(path: string) {
    await apiFetch(`/api/projects/${projectId}/files/mkdir?path=${encodeURIComponent(path)}`, { method: "POST" });
    await refreshTree();
  }

  async function handleDeleteFile(path: string) {
    await apiFetch(`/api/projects/${projectId}/files?path=${encodeURIComponent(path)}`, { method: "DELETE" });
    setOpenTabs((prev) => prev.filter((p) => p !== path));
    if (activePath === path) setActivePath(null);
    await refreshTree();
  }

  async function handleDecideApproval(id: string, decision: "approved" | "rejected") {
    await apiFetch(`/api/projects/${projectId}/agents/approvals/${id}`, {
      method: "POST",
      body: JSON.stringify({ decision }),
    });
    setApprovals((prev) => prev.map((a) => (a.id === id ? { ...a, status: decision } : a)));
  }

  async function handleSendPrompt(prompt: string, mode = "auto") {
    setMessages((prev) => [...prev, { role: "user", content: prompt, timestamp: new Date().toISOString() }]);
    setAgentRunning(true);
    setAgentStatuses({});
    setSelectedAgents([]);
    try {
      await apiFetch(`/api/projects/${projectId}/agents/run`, {
        method: "POST",
        body: JSON.stringify({ prompt, mode, model: selectedModel, auto_preview: true }),
      });
    } catch (err) {
      setAgentRunning(false);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          agent: "system",
          content: err instanceof Error ? err.message : "Failed to start run",
          timestamp: new Date().toISOString(),
        },
      ]);
    }
  }

  async function handleAutoFix(errorContext: string) {
    setAgentRunning(true);
    setRightTab("chat");
    setAgentStatuses((s) => ({ ...s, debugging: "running" }));
    await apiFetch(`/api/projects/${projectId}/agents/debug`, {
      method: "POST",
      body: JSON.stringify({ error_context: errorContext, model: selectedModel }),
    });
  }

  async function handleStopAgents() {
    await apiFetch(`/api/projects/${projectId}/agents/stop`, { method: "POST" });
  }

  async function handleStartPreview() {
    setPreviewBusy(true);
    try {
      const st = await apiFetch<PreviewStatus>(`/api/projects/${projectId}/preview/start`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      setPreview(st);
      setRightTab("preview");
    } finally {
      setPreviewBusy(false);
    }
  }

  async function handleStopPreview() {
    setPreviewBusy(true);
    try {
      await apiFetch(`/api/projects/${projectId}/preview/stop`, { method: "POST" });
      await refreshPreview();
    } finally {
      setPreviewBusy(false);
    }
  }

  async function handleModelChange(model: string) {
    setSelectedModel(model);
    await apiFetch(`/api/projects/${projectId}`, {
      method: "PATCH",
      body: JSON.stringify({ default_model: model }),
    });
  }

  if (loading || !project) {
    return (
      <div className="h-screen bg-[#09090b] flex items-center justify-center text-zinc-400">
        <Loader2 className="h-5 w-5 animate-spin mr-2 text-indigo-400" />
        Loading Nirmaan AI (निर्माण AI) IDE...
      </div>
    );
  }

  return (
    <div className="h-screen w-screen overflow-hidden flex flex-col bg-[#09090b] text-zinc-100">
      <WorkspaceHeader
        project={project}
        models={models}
        selectedModel={selectedModel}
        onModelChange={handleModelChange}
        previewRunning={preview.running}
        previewBusy={previewBusy}
        onTogglePreview={preview.running ? handleStopPreview : handleStartPreview}
        agentRunning={agentRunning}
        onStopAgents={handleStopAgents}
        dirtyCount={dirtyPaths.size}
        onSaveActive={() => activePath && handleSave(activePath)}
        onDownload={() => downloadProjectZip(project.id, project.slug)}
        onOpenGitHub={() => setShowGitHub(true)}
        onOpenDeploy={() => setShowDeploy(true)}
        wsConnected={wsConnected}
      />

      <div className="flex-1 min-h-0 flex overflow-hidden">
        {/* LEFT SECTION */}
        <aside className="w-[260px] shrink-0 hidden md:flex border-r border-zinc-800/90 min-h-0">
          <div className="w-10 shrink-0 border-r border-zinc-800/80 bg-[#0a0a0e] flex flex-col items-center py-2 gap-1.5">
            {[
              { id: "files" as const, icon: FolderTree, title: "File Explorer" },
              { id: "git" as const, icon: GitBranch, title: "Source Control" },
              { id: "mcp" as const, icon: Plug, title: "MCP Tools" },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  title={item.title}
                  onClick={() => setLeftTab(item.id)}
                  className={cn(
                    "h-8 w-8 rounded-md flex items-center justify-center transition-colors cursor-pointer",
                    leftTab === item.id
                      ? "bg-indigo-500/15 text-indigo-300 border border-indigo-500/30"
                      : "text-zinc-500 hover:text-zinc-200 hover:bg-zinc-900"
                  )}
                >
                  <Icon className="h-4 w-4" />
                </button>
              );
            })}
          </div>
          <div className="flex-1 min-w-0 min-h-0">
            {leftTab === "files" && (
              <FileExplorer
                tree={tree}
                activePath={activePath}
                dirtyPaths={dirtyPaths}
                gitStatuses={gitFileStatuses}
                onSelectFile={openFile}
                onCreateFile={handleCreateFile}
                onCreateFolder={handleCreateFolder}
                onDeleteFile={handleDeleteFile}
                onRefresh={refreshTree}
              />
            )}
            {leftTab === "git" && <SourceControlPanel projectId={projectId} onOpenDiff={handleOpenDiff} />}
            {leftTab === "mcp" && <McpToolsPanel />}
          </div>
        </aside>

        {/* CENTER SECTION */}
        <section className="flex-1 min-w-0 flex flex-col min-h-0">
          <div className="flex-[65] min-h-0">
            <CodeEditor
              openTabs={openTabs}
              activePath={activePath}
              contents={contents}
              dirtyPaths={dirtyPaths}
              diffText={diffText}
              onCloseDiff={() => setDiffText(null)}
              onSelectTab={(p) => setActivePath(p)}
              onCloseTab={(p) => {
                setOpenTabs((prev) => {
                  const next = prev.filter((x) => x !== p);
                  if (activePath === p) setActivePath(next[next.length - 1] || null);
                  return next;
                });
              }}
              onChangeContent={(p, v) => {
                setContents((prev) => ({ ...prev, [p]: v }));
                setDirtyPaths((prev) => new Set(prev).add(p));
              }}
              onSave={handleSave}
            />
          </div>
          <div className="flex-[35] min-h-[160px]">
            <TerminalPanel
              projectId={projectId}
              logs={logs}
              onClearLogs={() => setLogs([])}
              onAutoFix={handleAutoFix}
            />
          </div>
        </section>

        {/* RIGHT SECTION */}
        <aside className="w-[390px] xl:w-[440px] shrink-0 border-l border-zinc-800/90 flex flex-col min-h-0">
          <div className="h-9 shrink-0 flex items-center gap-1 px-2 border-b border-zinc-800/80 bg-[#0c0c10]">
            <button
              onClick={() => setRightTab("chat")}
              className={cn(
                "flex-1 h-7 flex items-center justify-center gap-1.5 rounded text-xs font-medium transition-colors cursor-pointer",
                rightTab === "chat" ? "bg-zinc-800 text-white" : "text-zinc-400 hover:text-zinc-200"
              )}
            >
              <Bot className="h-3.5 w-3.5 text-indigo-400" />
              AI Agents (14)
            </button>
            <button
              onClick={() => setRightTab("preview")}
              className={cn(
                "flex-1 h-7 flex items-center justify-center gap-1.5 rounded text-xs font-medium transition-colors cursor-pointer",
                rightTab === "preview" ? "bg-zinc-800 text-white" : "text-zinc-400 hover:text-zinc-200"
              )}
            >
              <Globe className={cn("h-3.5 w-3.5", preview.running ? "text-emerald-400" : "text-zinc-500")} />
              Live Preview
            </button>
          </div>
          <div className="flex-1 min-h-0">
            {rightTab === "chat" ? (
              <AgentChatPanel
                messages={messages}
                agentStatuses={agentStatuses}
                selectedAgents={selectedAgents}
                tokensUsed={tokensUsed}
                tokenBudget={tokenBudget}
                approvals={approvals}
                onDecideApproval={handleDecideApproval}
                running={agentRunning}
                onSendPrompt={handleSendPrompt}
                onStop={handleStopAgents}
              />
            ) : (
              <PreviewPanel
                preview={preview}
                busy={previewBusy}
                refreshToken={previewRefreshToken}
                onStart={handleStartPreview}
                onStop={handleStopPreview}
              />
            )}
          </div>
        </aside>
      </div>

      {showGitHub && (
        <GitHubModal
          projectId={project.id}
          defaultName={project.slug}
          existingRepoUrl={project.github_repo_url}
          onClose={() => setShowGitHub(false)}
          onUpdated={(url) => setProject((p) => (p ? { ...p, github_repo_url: url } : p))}
        />
      )}

      {showDeploy && (
        <DeployModal
          projectId={project.id}
          onClose={() => setShowDeploy(false)}
          onFilesChanged={refreshTree}
        />
      )}
    </div>
  );
}
