"use client";

import { useState } from "react";
import { Github, Loader2, X, ExternalLink } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiFetch } from "@/lib/api";

interface GitHubModalProps {
  projectId: string;
  defaultName: string;
  existingRepoUrl?: string | null;
  onClose: () => void;
  onUpdated: (repoUrl: string) => void;
}

export function GitHubModal({ projectId, defaultName, existingRepoUrl, onClose, onUpdated }: GitHubModalProps) {
  const [mode, setMode] = useState<"create" | "push">(existingRepoUrl ? "push" : "create");
  const [repoName, setRepoName] = useState(defaultName);
  const [description, setDescription] = useState("Built with Nirmaan AI");
  const [isPrivate, setIsPrivate] = useState(true);
  const [remoteUrl, setRemoteUrl] = useState(existingRepoUrl ? `${existingRepoUrl}.git` : "");
  const [commitMsg, setCommitMsg] = useState("chore: update from Nirmaan AI");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setSuccess("");
    setBusy(true);
    try {
      if (mode === "create") {
        const res = await apiFetch<{ repo: { html_url: string } }>(`/api/projects/${projectId}/git/github/create-repo`, {
          method: "POST",
          body: JSON.stringify({ name: repoName.trim(), description, private: isPrivate, push_now: true }),
        });
        setSuccess(`Created & pushed to ${res.repo.html_url}`);
        onUpdated(res.repo.html_url);
      } else {
        const res = await apiFetch<{ remote_url: string }>(`/api/projects/${projectId}/git/github/push`, {
          method: "POST",
          body: JSON.stringify({ remote_url: remoteUrl.trim() || undefined, branch: "main", commit_message: commitMsg }),
        });
        setSuccess(`Pushed cleanly to ${res.remote_url}`);
        onUpdated(res.remote_url.replace(/\.git$/, ""));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "GitHub operation failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
      <div className="w-full max-w-md rounded-2xl border border-zinc-800 bg-[#0e0e12] p-5 shadow-2xl">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2 text-white font-semibold text-sm">
            <Github className="h-4 w-4" />
            GitHub Integration
          </div>
          <button onClick={onClose} className="p-1 text-zinc-400 hover:text-white cursor-pointer">
            <X className="h-4 w-4" />
          </button>
        </div>

        {existingRepoUrl && (
          <a
            href={existingRepoUrl}
            target="_blank"
            rel="noreferrer"
            className="mb-4 flex items-center justify-between rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2 text-xs text-indigo-300 hover:border-indigo-500/40"
          >
            <span className="truncate">{existingRepoUrl}</span>
            <ExternalLink className="h-3.5 w-3.5 shrink-0 ml-2" />
          </a>
        )}

        <div className="flex rounded-lg bg-zinc-950 p-1 border border-zinc-800 mb-4">
          <button
            type="button"
            onClick={() => setMode("create")}
            className={`flex-1 py-1 text-xs rounded-md cursor-pointer ${mode === "create" ? "bg-zinc-800 text-white" : "text-zinc-400"}`}
          >
            Create New Repo
          </button>
          <button
            type="button"
            onClick={() => setMode("push")}
            className={`flex-1 py-1 text-xs rounded-md cursor-pointer ${mode === "push" ? "bg-zinc-800 text-white" : "text-zinc-400"}`}
          >
            Push Existing
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3">
          {mode === "create" ? (
            <>
              <div>
                <label className="text-xs text-zinc-400 block mb-1">Repository Name</label>
                <Input value={repoName} onChange={(e) => setRepoName(e.target.value)} required />
              </div>
              <div>
                <label className="text-xs text-zinc-400 block mb-1">Description</label>
                <Input value={description} onChange={(e) => setDescription(e.target.value)} />
              </div>
              <label className="flex items-center gap-2 text-xs text-zinc-300 cursor-pointer">
                <input type="checkbox" checked={isPrivate} onChange={(e) => setIsPrivate(e.target.checked)} />
                Private repository
              </label>
            </>
          ) : (
            <>
              <div>
                <label className="text-xs text-zinc-400 block mb-1">Remote HTTPS URL</label>
                <Input value={remoteUrl} onChange={(e) => setRemoteUrl(e.target.value)} placeholder="https://github.com/user/repo.git" />
              </div>
              <div>
                <label className="text-xs text-zinc-400 block mb-1">Commit Message</label>
                <Input value={commitMsg} onChange={(e) => setCommitMsg(e.target.value)} />
              </div>
            </>
          )}

          {error && <p className="text-xs text-red-400">{error}</p>}
          {success && <p className="text-xs text-emerald-400">{success}</p>}

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="ghost" size="sm" onClick={onClose}>
              Close
            </Button>
            <Button type="submit" size="sm" disabled={busy}>
              {busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              {mode === "create" ? "Create & Push" : "Push to GitHub"}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
