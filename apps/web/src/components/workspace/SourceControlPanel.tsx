"use client";

import { useCallback, useEffect, useState } from "react";
import { GitBranch, GitCommit, RefreshCw, Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiFetch } from "@/lib/api";
import type { GitCommit as GitCommitType, GitStatus } from "@/lib/types";

export function SourceControlPanel({ projectId }: { projectId: string }) {
  const [status, setStatus] = useState<GitStatus | null>(null);
  const [commits, setCommits] = useState<GitCommitType[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    const [st, lg] = await Promise.all([
      apiFetch<GitStatus>(`/api/projects/${projectId}/git/status`),
      apiFetch<{ commits: GitCommitType[] }>(`/api/projects/${projectId}/git/log?limit=12`),
    ]);
    setStatus(st);
    setCommits(lg.commits || []);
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

  return (
    <div className="h-full flex flex-col bg-[#0c0c10] text-xs">
      <div className="flex items-center justify-between px-3 py-2 border-b border-zinc-800/70">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">Source Control</span>
        <button onClick={load} className="p-1 text-zinc-400 hover:text-white cursor-pointer">
          <RefreshCw className="h-3.5 w-3.5" />
        </button>
      </div>

      <div className="p-3 border-b border-zinc-800/70 space-y-2.5">
        <div className="flex items-center gap-1.5 text-zinc-300">
          <GitBranch className="h-3.5 w-3.5 text-emerald-400" />
          <span className="font-mono">{status?.branch || "main"}</span>
        </div>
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
          <div className="text-[10px] font-semibold uppercase tracking-wider text-zinc-500 mb-2">
            Changes ({status?.files.length || 0})
          </div>
          {!status?.files.length ? (
            <p className="text-[11px] text-zinc-500">Working tree clean.</p>
          ) : (
            <div className="space-y-1">
              {status.files.map((f) => (
                <div key={f.path} className="flex items-center justify-between gap-2 rounded px-1.5 py-0.5 hover:bg-zinc-900">
                  <span className="truncate font-mono text-[11px] text-zinc-300">{f.path}</span>
                  <span className="text-[10px] font-mono text-amber-400 shrink-0">{f.status}</span>
                </div>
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
