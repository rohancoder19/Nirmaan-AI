import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function getLanguageForFile(path: string): string {
  const ext = path.split(".").pop()?.toLowerCase() || "";
  const map: Record<string, string> = {
    ts: "typescript",
    tsx: "typescript",
    js: "javascript",
    jsx: "javascript",
    mjs: "javascript",
    cjs: "javascript",
    py: "python",
    json: "json",
    html: "html",
    htm: "html",
    css: "css",
    scss: "scss",
    md: "markdown",
    yml: "yaml",
    yaml: "yaml",
    sql: "sql",
    sh: "shell",
    bash: "shell",
    xml: "xml",
    svg: "xml",
    toml: "ini",
    env: "ini",
    dockerfile: "dockerfile",
    prisma: "graphql",
    rs: "rust",
    go: "go",
    java: "java",
    kt: "kotlin",
    dart: "dart",
  };
  if (path.toLowerCase().endsWith("dockerfile")) return "dockerfile";
  return map[ext] || "plaintext";
}

export function formatRelativeTime(iso: string): string {
  const date = new Date(iso);
  const diffSec = Math.floor((Date.now() - date.getTime()) / 1000);
  if (diffSec < 60) return "just now";
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDay = Math.floor(diffHr / 24);
  if (diffDay < 30) return `${diffDay}d ago`;
  return date.toLocaleDateString();
}

export function formatBytes(bytes?: number): string {
  if (!bytes) return "";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export const STATUS_COLORS: Record<string, string> = {
  idle: "bg-zinc-800 text-zinc-300 border-zinc-700",
  queued: "bg-amber-500/10 text-amber-300 border-amber-500/30",
  planning: "bg-indigo-500/10 text-indigo-300 border-indigo-500/30",
  generating: "bg-sky-500/10 text-sky-300 border-sky-500/30",
  installing: "bg-cyan-500/10 text-cyan-300 border-cyan-500/30",
  building: "bg-sky-500/10 text-sky-300 border-sky-500/30",
  running: "bg-sky-500/10 text-sky-300 border-sky-500/30",
  testing: "bg-violet-500/10 text-violet-300 border-violet-500/30",
  debugging: "bg-amber-500/10 text-amber-300 border-amber-500/30",
  ready: "bg-emerald-500/10 text-emerald-300 border-emerald-500/30",
  completed: "bg-emerald-500/10 text-emerald-300 border-emerald-500/30",
  partially_completed: "bg-amber-500/10 text-amber-300 border-amber-500/30",
  error: "bg-red-500/10 text-red-300 border-red-500/30",
  failed: "bg-red-500/10 text-red-300 border-red-500/30",
  stopped: "bg-zinc-800 text-zinc-400 border-zinc-700",
  cancelled: "bg-zinc-800 text-zinc-400 border-zinc-700",
};
