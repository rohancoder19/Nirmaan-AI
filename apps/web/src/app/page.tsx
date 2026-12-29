"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  ArrowRight,
  Bot,
  Bug,
  Code2,
  Database,
  Layers,
  Loader2,
  Palette,
  Rocket,
  Server,
  Sparkles,
  TestTube2,
  TerminalSquare,
  GitBranch,
  Cpu,
} from "lucide-react";
import { Navbar } from "@/components/layout/Navbar";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { apiFetch } from "@/lib/api";
import { useAuth } from "@/stores/useAuthStore";
import type { ModelOption, Project } from "@/lib/types";
import { cn, formatRelativeTime, STATUS_COLORS } from "@/lib/utils";

const TEMPLATES = [
  {
    title: "SaaS Analytics Dashboard",
    stack: "React + Tailwind + Chart UI",
    prompt:
      "Build a modern dark-mode SaaS analytics dashboard with KPI cards, interactive revenue & user growth charts, sortable customer table, filters, and responsive sidebar navigation.",
  },
  {
    title: "Full-Stack Task Manager",
    stack: "FastAPI + SQLite + Web UI",
    prompt:
      "Create a full-stack Kanban task manager with FastAPI REST API, SQLite database persistence, user-friendly drag-or-move status columns, priorities, due dates, search, and clean dark UI.",
  },
  {
    title: "AI Startup Landing Page",
    stack: "HTML + Tailwind + Animations",
    prompt:
      "Design and build a sleek landing page for an AI developer tools startup featuring hero section, interactive code preview, pricing toggle, feature grid, testimonials, and FAQ accordion.",
  },
  {
    title: "REST API Microservice",
    stack: "Python + FastAPI + Pytest",
    prompt:
      "Build a production-ready FastAPI inventory & orders REST API with Pydantic validation, SQLAlchemy models, CRUD endpoints, health checks, Dockerfile, and pytest unit tests.",
  },
];

const AGENTS = [
  { name: "Planner", desc: "Architecture & file tree", icon: Layers, color: "text-indigo-400" },
  { name: "UI/UX", desc: "Design system & responsive", icon: Palette, color: "text-pink-400" },
  { name: "Database", desc: "Schemas & migrations", icon: Database, color: "text-amber-400" },
  { name: "Backend", desc: "APIs, auth & services", icon: Server, color: "text-cyan-400" },
  { name: "Frontend", desc: "Components & pages", icon: Code2, color: "text-sky-400" },
  { name: "Testing", desc: "Build & Playwright E2E", icon: TestTube2, color: "text-violet-400" },
  { name: "Debugging", desc: "Auto-diagnosis & fixing", icon: Bug, color: "text-orange-400" },
  { name: "Deployment", desc: "Docker, CI/CD & release", icon: Rocket, color: "text-emerald-400" },
];

export default function HomePage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [prompt, setPrompt] = useState("");
  const [projectName, setProjectName] = useState("");
  const [models, setModels] = useState<ModelOption[]>([]);
  const [selectedModel, setSelectedModel] = useState("openai/gpt-4o-mini");
  const [sandbox, setSandbox] = useState("local");
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");
  const [recentProjects, setRecentProjects] = useState<Project[]>([]);

  useEffect(() => {
    apiFetch<{ default_model: string; models: ModelOption[] }>("/api/settings/models")
      .then((res) => {
        setModels(res.models || []);
        if (res.default_model) setSelectedModel(res.default_model);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!user) return;
    apiFetch<Project[]>("/api/projects")
      .then((list) => setRecentProjects(list.slice(0, 4)))
      .catch(() => {});
  }, [user]);

  async function handleLaunch(e?: React.FormEvent) {
    e?.preventDefault();
    setError("");
    const trimmed = prompt.trim();
    if (!trimmed) {
      setError("Describe what you want to build first.");
      return;
    }
    if (!user) {
      if (typeof window !== "undefined") {
        window.sessionStorage.setItem("pending_prompt", trimmed);
      }
      router.push("/auth");
      return;
    }
    setCreating(true);
    try {
      const derivedName =
        projectName.trim() ||
        trimmed
          .split(/\s+/)
          .slice(0, 4)
          .join(" ")
          .replace(/[^a-zA-Z0-9\s-]/g, "");
      const proj = await apiFetch<Project>("/api/projects", {
        method: "POST",
        body: JSON.stringify({
          name: derivedName || "New AI Project",
          description: trimmed.slice(0, 180),
          prompt: trimmed,
          default_model: selectedModel,
          sandbox_provider: sandbox,
        }),
      });
      await apiFetch(`/api/projects/${proj.id}/agents/run`, {
        method: "POST",
        body: JSON.stringify({
          prompt: trimmed,
          mode: "build",
          model: selectedModel,
          auto_preview: true,
        }),
      });
      router.push(`/projects/${proj.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create project");
      setCreating(false);
    }
  }

  return (
    <div className="min-h-screen bg-[#09090b] text-zinc-100 flex flex-col">
      <Navbar />

      <main className="relative flex-1 overflow-hidden">
        {/* Subtle ambient gradient glow */}
        <div className="pointer-events-none absolute inset-x-0 -top-40 h-[520px] bg-[radial-gradient(ellipse_at_top,_rgba(99,102,241,0.18),_rgba(139,92,246,0.06)_45%,_transparent_72%)]" />

        <div className="relative mx-auto max-w-5xl px-4 sm:px-6 pt-16 pb-20">
          <div className="flex flex-col items-center text-center">
            <Badge className="mb-5 border-indigo-500/30 bg-indigo-500/10 text-indigo-300 px-3 py-1">
              <Sparkles className="h-3 w-3" />
              8-Agent LangGraph Orchestrator · MCP · Playwright · Docker/E2B/Daytona
            </Badge>
            <h1 className="text-4xl sm:text-6xl font-semibold tracking-tight text-white max-w-3xl leading-[1.1]">
              Describe it. Watch your{" "}
              <span className="bg-gradient-to-r from-indigo-400 via-violet-400 to-cyan-400 bg-clip-text text-transparent">
                autonomous AI team
              </span>{" "}
              ship it.
            </h1>
            <p className="mt-4 text-base sm:text-lg text-zinc-400 max-w-2xl">
              Nirmaan AI plans architecture, designs responsive UI, writes full-stack code, executes commands in isolated sandboxes, runs Playwright tests, self-heals bugs, and prepares deployments.
            </p>
          </div>

          {/* Prompt Composer */}
          <form
            onSubmit={handleLaunch}
            className="mt-10 rounded-2xl border border-zinc-800 bg-[#0e0e12]/90 shadow-2xl shadow-black/60 backdrop-blur-xl overflow-hidden focus-within:border-indigo-500/50 transition-colors"
          >
            <div className="px-4 pt-3 pb-1 flex items-center gap-3 border-b border-zinc-800/70">
              <Bot className="h-4 w-4 text-indigo-400 shrink-0" />
              <input
                type="text"
                value={projectName}
                onChange={(e) => setProjectName(e.target.value)}
                placeholder="Project name (optional — auto-generated from prompt)"
                className="w-full bg-transparent text-xs text-zinc-200 placeholder:text-zinc-500 focus:outline-none py-1.5"
              />
            </div>
            <textarea
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              rows={4}
              placeholder="Describe the website, web app, API, or software project you want Nirmaan AI to build..."
              className="w-full resize-none bg-transparent px-4 py-4 text-sm sm:text-base text-zinc-100 placeholder:text-zinc-500 focus:outline-none"
            />
            {error && <p className="px-4 pb-2 text-xs text-red-400">{error}</p>}
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-zinc-800/70 bg-zinc-950/60 px-4 py-3">
              <div className="flex flex-wrap items-center gap-2">
                <select
                  value={selectedModel}
                  onChange={(e) => setSelectedModel(e.target.value)}
                  className="h-8 rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 text-xs text-zinc-200 focus:outline-none focus:ring-1 focus:ring-indigo-500"
                >
                  {models.length === 0 && <option value="openai/gpt-4o-mini">GPT-4o Mini</option>}
                  {models.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.label} ({m.provider})
                    </option>
                  ))}
                </select>
                <select
                  value={sandbox}
                  onChange={(e) => setSandbox(e.target.value)}
                  className="h-8 rounded-lg border border-zinc-800 bg-zinc-900 px-2.5 text-xs text-zinc-200 focus:outline-none focus:ring-1 focus:ring-indigo-500"
                >
                  <option value="local">Local Sandbox</option>
                  <option value="docker">Docker Container</option>
                  <option value="e2b">E2B Cloud microVM</option>
                  <option value="daytona">Daytona Workspace</option>
                </select>
                <Link
                  href="/settings"
                  className="text-[11px] text-zinc-500 hover:text-zinc-300 transition-colors px-1.5"
                >
                  Configure keys
                </Link>
              </div>
              <Button type="submit" disabled={creating || authLoading}>
                {creating ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Launching agents...
                  </>
                ) : (
                  <>
                    Build Project
                    <ArrowRight className="h-4 w-4" />
                  </>
                )}
              </Button>
            </div>
          </form>

          {/* Quick-Start Templates */}
          <div className="mt-6 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {TEMPLATES.map((tpl) => (
              <button
                key={tpl.title}
                onClick={() => {
                  setProjectName(tpl.title);
                  setPrompt(tpl.prompt);
                }}
                className="group text-left rounded-xl border border-zinc-800/80 bg-[#0e0e12]/70 p-3.5 hover:border-indigo-500/40 hover:bg-zinc-900/80 transition-all cursor-pointer"
              >
                <div className="text-xs font-medium text-zinc-100 group-hover:text-white">{tpl.title}</div>
                <div className="mt-1 text-[11px] text-zinc-500">{tpl.stack}</div>
              </button>
            ))}
          </div>

          {/* Recent Projects */}
          {user && recentProjects.length > 0 && (
            <section className="mt-14">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-sm font-semibold text-zinc-200">Recent Projects</h2>
                <Link href="/dashboard" className="text-xs text-indigo-400 hover:text-indigo-300">
                  View all →
                </Link>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {recentProjects.map((proj) => (
                  <Link
                    key={proj.id}
                    href={`/projects/${proj.id}`}
                    className="rounded-xl border border-zinc-800 bg-[#0e0e12] p-4 hover:border-zinc-700 transition-colors flex flex-col justify-between gap-3"
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-medium text-white truncate">{proj.name}</span>
                        <span className={cn("rounded-full border px-2 py-0.5 text-[10px] font-medium capitalize", STATUS_COLORS[proj.status] || STATUS_COLORS.idle)}>
                          {proj.status}
                        </span>
                      </div>
                      <p className="mt-1.5 text-xs text-zinc-400 line-clamp-2">{proj.description || proj.prompt || "Empty workspace"}</p>
                    </div>
                    <div className="flex items-center justify-between text-[11px] text-zinc-500">
                      <span className="font-mono truncate">{proj.default_model}</span>
                      <span>{formatRelativeTime(proj.updated_at)}</span>
                    </div>
                  </Link>
                ))}
              </div>
            </section>
          )}

          {/* 8-Agent Architecture Showcase */}
          <section className="mt-16">
            <div className="flex items-center gap-2 mb-4">
              <Cpu className="h-4 w-4 text-indigo-400" />
              <h2 className="text-sm font-semibold text-zinc-200">Specialized Multi-Agent Pipeline</h2>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              {AGENTS.map((a) => {
                const Icon = a.icon;
                return (
                  <div key={a.name} className="rounded-xl border border-zinc-800/80 bg-[#0e0e12]/80 p-3.5">
                    <div className="flex items-center gap-2">
                      <Icon className={cn("h-4 w-4", a.color)} />
                      <span className="text-xs font-medium text-zinc-100">{a.name} Agent</span>
                    </div>
                    <p className="mt-1 text-[11px] text-zinc-500">{a.desc}</p>
                  </div>
                );
              })}
            </div>
            <div className="mt-4 grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs text-zinc-400">
              <div className="flex items-center gap-2 rounded-lg border border-zinc-800/70 bg-zinc-950/60 px-3 py-2.5">
                <TerminalSquare className="h-4 w-4 text-cyan-400 shrink-0" />
                <span>Monaco Editor + Integrated Terminal + Live Preview</span>
              </div>
              <div className="flex items-center gap-2 rounded-lg border border-zinc-800/70 bg-zinc-950/60 px-3 py-2.5">
                <GitBranch className="h-4 w-4 text-emerald-400 shrink-0" />
                <span>Git Version Control + GitHub Repo Creation & Push</span>
              </div>
              <div className="flex items-center gap-2 rounded-lg border border-zinc-800/70 bg-zinc-950/60 px-3 py-2.5">
                <Sparkles className="h-4 w-4 text-violet-400 shrink-0" />
                <span>MCP JSON-RPC Tool Server + Encrypted API Key Vault</span>
              </div>
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}
