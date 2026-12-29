"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Download,
  ExternalLink,
  FolderOpen,
  Loader2,
  Plus,
  Search,
  Trash2,
} from "lucide-react";
import { Navbar } from "@/components/layout/Navbar";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { apiFetch, downloadProjectZip } from "@/lib/api";
import { useAuth } from "@/stores/useAuthStore";
import type { Project } from "@/lib/types";
import { cn, formatRelativeTime, STATUS_COLORS } from "@/lib/utils";

export default function DashboardPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState("");
  const [prompt, setPrompt] = useState("");
  const [creating, setCreating] = useState(false);

  const fetchProjects = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (query.trim()) params.set("q", query.trim());
      if (statusFilter !== "all") params.set("status", statusFilter);
      const list = await apiFetch<Project[]>(`/api/projects?${params.toString()}`);
      setProjects(list);
    } finally {
      setLoading(false);
    }
  }, [user, query, statusFilter]);

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace("/auth");
      return;
    }
    fetchProjects();
  }, [authLoading, user, fetchProjects, router]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setCreating(true);
    try {
      const proj = await apiFetch<Project>("/api/projects", {
        method: "POST",
        body: JSON.stringify({
          name: name.trim(),
          description: prompt.trim().slice(0, 180),
          prompt: prompt.trim(),
        }),
      });
      setShowCreate(false);
      setName("");
      setPrompt("");
      router.push(`/projects/${proj.id}`);
    } finally {
      setCreating(false);
    }
  }

  async function handleDelete(id: string) {
    if (!confirm("Delete this project and its workspace files?")) return;
    await apiFetch(`/api/projects/${id}`, { method: "DELETE" });
    setProjects((prev) => prev.filter((p) => p.id !== id));
  }

  return (
    <div className="min-h-screen bg-[#09090b] text-zinc-100 flex flex-col">
      <Navbar />
      <main className="mx-auto w-full max-w-7xl px-4 sm:px-6 py-8">
        <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-white">Projects</h1>
            <p className="text-sm text-zinc-400 mt-0.5">
              Manage your autonomous software workspaces, run history, and deployments.
            </p>
          </div>
          <Button onClick={() => setShowCreate(true)}>
            <Plus className="h-4 w-4" />
            New Project
          </Button>
        </div>

        {/* Create Modal */}
        {showCreate && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
            <div className="w-full max-w-lg rounded-2xl border border-zinc-800 bg-[#0e0e12] p-6 shadow-2xl">
              <h2 className="text-base font-semibold text-white">Create New Project</h2>
              <form onSubmit={handleCreate} className="mt-4 space-y-4">
                <div>
                  <label className="text-xs text-zinc-400 mb-1.5 block">Project Name</label>
                  <Input
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="My Full-Stack App"
                    required
                  />
                </div>
                <div>
                  <label className="text-xs text-zinc-400 mb-1.5 block">Initial Description / Prompt (optional)</label>
                  <Textarea
                    rows={4}
                    value={prompt}
                    onChange={(e) => setPrompt(e.target.value)}
                    placeholder="Describe what you want the agents to build once inside the IDE..."
                  />
                </div>
                <div className="flex justify-end gap-2">
                  <Button type="button" variant="ghost" onClick={() => setShowCreate(false)}>
                    Cancel
                  </Button>
                  <Button type="submit" disabled={creating}>
                    {creating && <Loader2 className="h-4 w-4 animate-spin" />}
                    Create & Open IDE
                  </Button>
                </div>
              </form>
            </div>
          </div>
        )}

        {/* Filter Bar */}
        <div className="flex flex-wrap items-center gap-3 mb-6">
          <div className="relative flex-1 min-w-[220px] max-w-sm">
            <Search className="h-4 w-4 text-zinc-500 absolute left-3 top-1/2 -translate-y-1/2" />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search projects..."
              className="pl-9"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="h-9 rounded-lg border border-zinc-800 bg-zinc-950 px-3 text-xs text-zinc-200 focus:outline-none focus:ring-1 focus:ring-indigo-500"
          >
            <option value="all">All statuses</option>
            <option value="idle">Idle</option>
            <option value="building">Building</option>
            <option value="ready">Ready</option>
            <option value="error">Error</option>
          </select>
        </div>

        {loading ? (
          <div className="flex items-center justify-center py-24 text-zinc-500">
            <Loader2 className="h-5 w-5 animate-spin mr-2" />
            Loading projects...
          </div>
        ) : projects.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-zinc-800 bg-[#0e0e12]/50 py-20 text-center">
            <FolderOpen className="h-8 w-8 text-zinc-600 mx-auto mb-3" />
            <p className="text-sm font-medium text-zinc-300">No projects yet</p>
            <p className="text-xs text-zinc-500 mt-1">Create a new project or launch from the Studio prompt composer.</p>
            <Button className="mt-5" onClick={() => setShowCreate(true)}>
              <Plus className="h-4 w-4" />
              Create first project
            </Button>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {projects.map((p) => (
              <div
                key={p.id}
                className="rounded-xl border border-zinc-800 bg-[#0e0e12] p-5 flex flex-col justify-between gap-4 hover:border-zinc-700 transition-colors"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <Link href={`/projects/${p.id}`} className="text-base font-medium text-white hover:text-indigo-300 truncate">
                      {p.name}
                    </Link>
                    <span className={cn("rounded-full border px-2 py-0.5 text-[10px] font-medium capitalize shrink-0", STATUS_COLORS[p.status] || STATUS_COLORS.idle)}>
                      {p.status}
                    </span>
                  </div>
                  <p className="mt-2 text-xs text-zinc-400 line-clamp-2">
                    {p.description || p.prompt || "Empty workspace ready for autonomous build."}
                  </p>
                  <div className="mt-3 flex flex-wrap gap-1.5 text-[10px] text-zinc-400 font-mono">
                    <span className="rounded bg-zinc-900 border border-zinc-800 px-2 py-0.5">{p.default_model}</span>
                    <span className="rounded bg-zinc-900 border border-zinc-800 px-2 py-0.5">{p.sandbox_provider}</span>
                  </div>
                </div>

                <div className="flex items-center justify-between pt-3 border-t border-zinc-800/80">
                  <span className="text-[11px] text-zinc-500">{formatRelativeTime(p.updated_at)}</span>
                  <div className="flex items-center gap-1">
                    <Button
                      variant="ghost"
                      size="icon"
                      title="Download ZIP"
                      onClick={() => downloadProjectZip(p.id, p.slug)}
                    >
                      <Download className="h-3.5 w-3.5" />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      title="Delete project"
                      onClick={() => handleDelete(p.id)}
                      className="hover:text-red-400"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                    <Link href={`/projects/${p.id}`}>
                      <Button size="xs">
                        Open IDE
                        <ExternalLink className="h-3 w-3" />
                      </Button>
                    </Link>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
