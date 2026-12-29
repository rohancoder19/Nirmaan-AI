"use client";

import { CheckCircle2, Circle, Loader2, XCircle } from "lucide-react";
import { cn } from "@/lib/utils";

const PIPELINE = [
  { id: "orchestrator", label: "Orchestrator" },
  { id: "requirements", label: "Reqs" },
  { id: "planner", label: "Planner" },
  { id: "architecture", label: "Arch" },
  { id: "ui_ux", label: "UI/UX" },
  { id: "database", label: "DB" },
  { id: "backend", label: "Backend" },
  { id: "api_integration", label: "API Int" },
  { id: "frontend", label: "Frontend" },
  { id: "testing", label: "Testing" },
  { id: "debugging", label: "Debug" },
  { id: "security_audit", label: "Security" },
  { id: "code_review", label: "Review" },
  { id: "deployment", label: "Deploy" },
];

export type AgentNodeStatus = "idle" | "selected" | "running" | "completed" | "failed";

export function AgentPipeline({
  statuses,
  selectedAgents,
  tokensUsed = 0,
  tokenBudget = 200000,
}: {
  statuses: Record<string, AgentNodeStatus>;
  selectedAgents?: string[];
  tokensUsed?: number;
  tokenBudget?: number;
}) {
  const selectedSet = new Set(selectedAgents || []);
  const pct = Math.min(100, Math.round((tokensUsed / Math.max(tokenBudget, 1)) * 100));

  return (
    <div className="px-3 py-2 border-b border-zinc-800/80 bg-zinc-950/60 space-y-1.5">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
          14-Agent Dynamic Orchestrator
        </span>
        <span className="text-[10px] font-mono text-zinc-500">
          {tokensUsed > 0 ? `${tokensUsed.toLocaleString()} / ${Math.round(tokenBudget / 1000)}k tok` : "auto-routing"}
        </span>
      </div>
      {tokensUsed > 0 && (
        <div className="h-1 w-full rounded-full bg-zinc-800 overflow-hidden">
          <div
            className={cn("h-full transition-all", pct > 85 ? "bg-amber-400" : "bg-indigo-500")}
            style={{ width: `${pct}%` }}
          />
        </div>
      )}
      <div className="grid grid-cols-5 gap-1">
        {PIPELINE.map((step) => {
          const raw = statuses[step.id];
          const st: AgentNodeStatus =
            raw || (selectedSet.has(step.id) ? "selected" : "idle");
          return (
            <div
              key={step.id}
              title={step.label}
              className={cn(
                "flex items-center gap-1 rounded px-1 py-0.5 border text-[9px] font-medium transition-colors",
                st === "running" && "border-indigo-500/60 bg-indigo-500/20 text-indigo-200",
                st === "completed" && "border-emerald-500/35 bg-emerald-500/10 text-emerald-300",
                st === "failed" && "border-red-500/40 bg-red-500/10 text-red-300",
                st === "selected" && "border-cyan-500/30 bg-cyan-500/10 text-cyan-200/90",
                st === "idle" && "border-zinc-800/60 bg-zinc-900/30 text-zinc-600"
              )}
            >
              {st === "running" && <Loader2 className="h-2 w-2 animate-spin shrink-0" />}
              {st === "completed" && <CheckCircle2 className="h-2 w-2 shrink-0" />}
              {st === "failed" && <XCircle className="h-2 w-2 shrink-0" />}
              {(st === "idle" || st === "selected") && <Circle className="h-2 w-2 shrink-0" />}
              <span className="truncate">{step.label}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
