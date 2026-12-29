"use client";

import { useCallback, useEffect, useState } from "react";
import { GitBranch, GitCommit, RefreshCw, Check, GitCompare, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiFetch } from "@/lib/api";
import type { GitCommit as GitCommitType, GitStatus } from "@/lib/types";

interface SourceControlPanelProps {
  projectId: string;
  onOpenDiff: (filePath?: string) => void;
}

export function SourceControlPanel({ projectId, onOpenDiff }: SourceControlPanelProps) {
  const [status, setStatus] = useState<GitStatus | null>(null);
  const [commits, setCommits] = useState<GitCommitType[]>([]);
  const [branches, setBranches] = useState<string[]>([]);
  const [message, setMessage] = useState("");
  const [newBranch, setNewBranch] = useState("");
  const [showBranchInput, setShowBranchInput] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    const [st, lg, br] = await Promise.all([
      apiFetch<GitStatus>(`/api/projects/${projectId}/git/status`),
      apiFetch<{ commits: GitCommitType[] }>(`/api/projects/${projectId}/git/log?limit=12`),
      apiFetch<{ current: string; branches: string[] }>(`/api/projects/${projectId}/git/branches`),
    ]);
    setStatus(st);
    setCommits(lg.commits || []);
    setBranches(br.branches || []);
  }, [projectId]);

  useEffect(() => {
    load();
  }, [load]);

  async function handleCommit(e: React.FormEvent) {
    e.preventDefault();
    if (!message.trim()) return;
    setBusy(true);
    setNotice("");
    try {
      const res = await apiFetch<{ committed: boolean; message?: string }>(`/api/projects/${projectId}/git/commit`, {
        method: "POST",
        body: JSON.stringify({ message: message.trim() }),
      });
      setMessage("");
      setNotice(res.committed ? "Changes committed." : res.message || "Nothing to commit.");
      await load();
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateBranch(e: React.FormEvent) {
    e.preventDefault();
    if (!newBranch.trim()) return;
    await apiFetch(`/api/projects/${projectId}/git/branches`, {
      method: "POST",
      body: JSON.stringify({ name: newBranch.trim(), checkout: true }),
    });
    setNewBranch("");
    setShowBranchInput(false);
    setNotice(`Switched to branch ${newBranch.trim()}`);
    await load();
  }

  return (
    <div className="h-full flex flex-col bg-[#0c0c10] text-xs">
      <div className="flex items-center justify-between px-3 py-2 border-b border-zinc-800/70">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">Source Control</span>
        <div className="flex items-center gap-1">
          <button onClick={() => onOpenDiff()} title="View working tree diff" className="p-1 text-zinc-400 hover:text-white cursor-pointer">
            <GitCompare className="h-3.5 w-3.5" />
          </button>
          <button onClick={load} title="Refresh Git" className="p-1 text-zinc-400 hover:text-white cursor-pointer">
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      <div className="p-3 border-b border-zinc-800/70 space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 text-zinc-300 min-w-0">
            <GitBranch className="h-3.5 w-3.5 text-emerald-400 shrink-0" />
            <span className="font-mono truncate">{status?.branch || "main"}</span>
            <span className="text-[10px] text-zinc-500">({branches.length || 1})</span>
          </div>
          <button
            onClick={() => setShowBranchInput((v) => !v)}
            title="New branch"
            className="p-1 rounded text-zinc-400 hover:bg-zinc-800 hover:text-white cursor-pointer"
          >
            <Plus className="h-3 w-3" />
          </button>
        </div>

        {showBranchInput && (
          <form onSubmit={handleCreateBranch} className="flex gap-1">
            <input
              autoFocus
              value={newBranch}
              onChange={(e) => setNewBranch(e.target.value)}
              placeholder="feat/new-branch"
              className="flex-1 h-7 rounded bg-zinc-950 border border-indigo-500/50 px-2 text-[11px] font-mono text-zinc-100 focus:outline-none"
            />
            <button type="submit" className="px-2 rounded bg-indigo-600 text-[10px] text-white cursor-pointer">
              Create
            </button>
          </form>
        )}

        <form onSubmit={handleCommit} className="space-y-2">
          <input
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder="Commit message..."
            className="w-full h-8 rounded bg-zinc-950 border border-zinc-800 px-2.5 text-xs text-zinc-100 placeholder:text-zinc-500 focus:outline-none focus:border-indigo-500"
          />
          <Button type="submit" size="xs" className="w-full" disabled={busy || !message.trim()}>
            <Check className="h-3 w-3" />
            Commit All Changes
          </Button>
        </form>
        {notice && <p className="text-[11px] text-emerald-400">{notice}</p>}
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-4">
        <div>
          <div className="flex items-center justify-between mb-2">
            <span className="text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
              Changes ({status?.files.length || 0})
            </span>
            {status?.files.length ? (
              <button onClick={() => onOpenDiff()} className="text-[10px] text-indigo-400 hover:text-indigo-300 cursor-pointer">
                View Diff
              </button>
            ) : null}
          </div>
          {!status?.files.length ? (
            <p className="text-[11px] text-zinc-500">Working tree clean.</p>
          ) : (
            <div className="space-y-1">
              {status.files.map((f) => (
                <button
                  key={f.path}
                  onClick={() => onOpenDiff(f.path)}
                  className="w-full flex items-center justify-between gap-2 rounded px-1.5 py-0.5 hover:bg-zinc-900 cursor-pointer text-left"
                >
                  <span className="truncate font-mono text-[11px] text-zinc-300">{f.path}</span>
                  <span className="text-[10px] font-mono text-amber-400 shrink-0">{f.status}</span>
                </button>
              ))}
            </div>
          )}
        </div>

        <div>
          <div className="text-[10px] font-semibold uppercase tracking-wider text-zinc-500 mb-2">Recent Commits</div>
          <div className="space-y-2">
            {commits.map((c) => (
              <div key={c.sha} className="rounded border border-zinc-800/70 bg-zinc-950/60 p-2">
                <div className="flex items-center gap-1.5 text-zinc-200">
                  <GitCommit className="h-3 w-3 text-indigo-400 shrink-0" />
                  <span className="truncate">{c.message}</span>
                </div>
                <div className="mt-1 flex justify-between text-[10px] text-zinc-500 font-mono">
                  <span>{c.short_sha}</span>
                  <span>{c.author}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
