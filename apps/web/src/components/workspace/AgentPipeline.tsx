"use client";

import { CheckCircle2, Circle, Loader2, XCircle } from "lucide-react";
import { cn } from "@/lib/utils";

const PIPELINE = [
  { id: "planner", label: "Planner" },
  { id: "ui_ux", label: "UI/UX" },
  { id: "database", label: "DB" },
  { id: "backend", label: "Backend" },
  { id: "frontend", label: "Frontend" },
  { id: "testing", label: "Testing" },
  { id: "debugging", label: "Debug" },
  { id: "deployment", label: "Deploy" },
];

export type AgentNodeStatus = "idle" | "running" | "completed" | "failed";

export function AgentPipeline({ statuses }: { statuses: Record<string, AgentNodeStatus> }) {
  return (
    <div className="px-3 py-2 border-b border-zinc-800/80 bg-zinc-950/60">
      <div className="flex items-center justify-between mb-1.5">
        <span className="text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
          8-Agent LangGraph Pipeline
        </span>
      </div>
      <div className="grid grid-cols-4 gap-1">
        {PIPELINE.map((step) => {
          const st = statuses[step.id] || "idle";
          return (
            <div
              key={step.id}
              className={cn(
                "flex items-center gap-1 rounded px-1.5 py-1 border text-[10px] font-medium transition-colors",
                st === "running" && "border-indigo-500/50 bg-indigo-500/15 text-indigo-200",
                st === "completed" && "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
                st === "failed" && "border-red-500/40 bg-red-500/10 text-red-300",
                st === "idle" && "border-zinc-800/70 bg-zinc-900/40 text-zinc-500"
              )}
            >
              {st === "running" && <Loader2 className="h-2.5 w-2.5 animate-spin shrink-0" />}
              {st === "completed" && <CheckCircle2 className="h-2.5 w-2.5 shrink-0" />}
              {st === "failed" && <XCircle className="h-2.5 w-2.5 shrink-0" />}
              {st === "idle" && <Circle className="h-2.5 w-2.5 shrink-0" />}
              <span className="truncate">{step.label}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
