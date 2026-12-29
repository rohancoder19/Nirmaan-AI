"use client";

import Link from "next/link";
import {
  ArrowLeft,
  Download,
  Github,
  Play,
  Rocket,
  Save,
  Square,
  Loader2,
  Cpu,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import type { ModelOption, Project } from "@/lib/types";
import { cn, STATUS_COLORS } from "@/lib/utils";

interface WorkspaceHeaderProps {
  project: Project;
  models: ModelOption[];
  selectedModel: string;
  onModelChange: (model: string) => void;
  previewRunning: boolean;
  previewBusy: boolean;
  onTogglePreview: () => void;
  agentRunning: boolean;
  onStopAgents: () => void;
  dirtyCount: number;
  onSaveActive: () => void;
  onDownload: () => void;
  onOpenGitHub: () => void;
  onOpenDeploy: () => void;
  wsConnected: boolean;
}

export function WorkspaceHeader({
  project,
  models,
  selectedModel,
  onModelChange,
  previewRunning,
  previewBusy,
  onTogglePreview,
  agentRunning,
  onStopAgents,
  dirtyCount,
  onSaveActive,
  onDownload,
  onOpenGitHub,
  onOpenDeploy,
  wsConnected,
}: WorkspaceHeaderProps) {
  return (
    <header className="h-12 shrink-0 border-b border-zinc-800/90 bg-[#0c0c10] px-3 flex items-center justify-between gap-2">
      <div className="flex items-center gap-2.5 min-w-0">
        <Link
          href="/dashboard"
          className="flex items-center justify-center h-7 w-7 rounded-md text-zinc-400 hover:bg-zinc-800 hover:text-white transition-colors"
          title="Back to Projects"
        >
          <ArrowLeft className="h-4 w-4" />
        </Link>
        <div className="flex items-center gap-2 min-w-0">
          <div className="h-6 w-6 rounded-md bg-gradient-to-br from-indigo-500 to-cyan-500 flex items-center justify-center shrink-0">
            <Cpu className="h-3.5 w-3.5 text-white" />
          </div>
          <span className="text-sm font-semibold text-white truncate max-w-[180px]">{project.name}</span>
          <span className={cn("rounded-full border px-2 py-0.5 text-[10px] font-medium capitalize shrink-0", STATUS_COLORS[project.status] || STATUS_COLORS.idle)}>
            {agentRunning ? "building" : project.status}
          </span>
          <span
            title={wsConnected ? "Real-time stream connected" : "Reconnecting stream..."}
            className={cn("h-1.5 w-1.5 rounded-full shrink-0", wsConnected ? "bg-emerald-400" : "bg-amber-400 animate-pulse")}
          />
        </div>
      </div>

      <div className="flex items-center gap-1.5">
        <select
          value={selectedModel}
          onChange={(e) => onModelChange(e.target.value)}
          className="hidden md:block h-7 rounded-md border border-zinc-800 bg-zinc-950 px-2 text-[11px] text-zinc-200 focus:outline-none focus:ring-1 focus:ring-indigo-500"
        >
          {models.length === 0 && <option value={selectedModel}>{selectedModel}</option>}
          {models.map((m) => (
            <option key={m.id} value={m.id}>
              {m.label}
            </option>
          ))}
        </select>

        {agentRunning && (
          <Button size="xs" variant="destructive" onClick={onStopAgents}>
            <Square className="h-3 w-3 fill-current" />
            Stop
          </Button>
        )}

        <Button size="xs" variant="ghost" onClick={onSaveActive} disabled={dirtyCount === 0} title="Save active file (Ctrl+S)">
          <Save className="h-3.5 w-3.5" />
          <span className="hidden lg:inline">{dirtyCount > 0 ? `Save (${dirtyCount})` : "Saved"}</span>
        </Button>

        <Button
          size="xs"
          variant={previewRunning ? "secondary" : "success"}
          onClick={onTogglePreview}
          disabled={previewBusy}
        >
          {previewBusy ? (
            <Loader2 className="h-3 w-3 animate-spin" />
          ) : previewRunning ? (
            <Square className="h-3 w-3 fill-current" />
          ) : (
            <Play className="h-3 w-3 fill-current" />
          )}
          <span className="hidden sm:inline">{previewRunning ? "Stop Preview" : "Run Preview"}</span>
        </Button>

        <Button size="xs" variant="outline" onClick={onOpenGitHub} title="GitHub integration">
          <Github className="h-3.5 w-3.5" />
          <span className="hidden lg:inline">GitHub</span>
        </Button>

        <Button size="xs" variant="outline" onClick={onDownload} title="Download project ZIP">
          <Download className="h-3.5 w-3.5" />
        </Button>

        <Button size="xs" onClick={onOpenDeploy}>
          <Rocket className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Deploy</span>
        </Button>
      </div>
    </header>
  );
}
