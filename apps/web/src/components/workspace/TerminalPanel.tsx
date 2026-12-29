"use client";

import { useEffect, useRef, useState } from "react";
import { Activity, AlertTriangle, Bug, Loader2, TerminalSquare, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiFetch } from "@/lib/api";
import type { AgentLogEntry } from "@/lib/types";
import { cn } from "@/lib/utils";

interface TerminalEntry {
  command: string;
  stdout: string;
  stderr: string;
  exit_code: number;
  provider?: string;
}

interface TerminalPanelProps {
  projectId: string;
  logs: AgentLogEntry[];
  onClearLogs: () => void;
  onAutoFix: (errorContext: string) => void;
}

export function TerminalPanel({ projectId, logs, onClearLogs, onAutoFix }: TerminalPanelProps) {
  const [tab, setTab] = useState<"terminal" | "logs" | "problems">("terminal");
  const [command, setCommand] = useState("");
  const [running, setRunning] = useState(false);
  const [history, setHistory] = useState<TerminalEntry[]>([]);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [history, logs, tab]);

  const errorLogs = logs.filter((l) => l.level === "error" || l.event_type === "run_failed");

  async function runCmd(e: React.FormEvent) {
    e.preventDefault();
    const cmd = command.trim();
    if (!cmd || running) return;
    setCommand("");
    setRunning(true);
    try {
      const res = await apiFetch<TerminalEntry>(`/api/projects/${projectId}/terminal/exec`, {
        method: "POST",
        body: JSON.stringify({ command: cmd }),
      });
      setHistory((prev) => [...prev, res]);
    } catch (err) {
      setHistory((prev) => [
        ...prev,
        { command: cmd, stdout: "", stderr: err instanceof Error ? err.message : String(err), exit_code: 1 },
      ]);
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="h-full flex flex-col bg-[#0b0b0f] border-t border-zinc-800/90 min-h-0">
      <div className="h-8 shrink-0 flex items-center justify-between px-2 border-b border-zinc-800/70 bg-[#0c0c10]">
        <div className="flex items-center gap-1">
          {[
            { id: "terminal" as const, label: "Terminal", icon: TerminalSquare },
            { id: "logs" as const, label: `Agent Logs (${logs.length})`, icon: Activity },
            { id: "problems" as const, label: `Problems (${errorLogs.length})`, icon: AlertTriangle },
          ].map((t) => {
            const Icon = t.icon;
            return (
              <button
                key={t.id}
                onClick={() => setTab(t.id)}
                className={cn(
                  "flex items-center gap-1.5 px-2.5 py-1 rounded text-[11px] font-medium transition-colors cursor-pointer",
                  tab === t.id ? "bg-zinc-800 text-white" : "text-zinc-400 hover:text-zinc-200"
                )}
              >
                <Icon className={cn("h-3 w-3", t.id === "problems" && errorLogs.length > 0 && "text-amber-400")} />
                {t.label}
              </button>
            );
          })}
        </div>
        <button
          onClick={() => (tab === "terminal" ? setHistory([]) : onClearLogs())}
          className="p-1 text-zinc-500 hover:text-zinc-200 cursor-pointer"
          title="Clear"
        >
          <Trash2 className="h-3 w-3" />
        </button>
      </div>

      <div ref={scrollRef} className="flex-1 overflow-y-auto p-3 font-mono text-[11px] leading-relaxed min-h-0">
        {tab === "terminal" && (
          <div className="space-y-3">
            {history.length === 0 && (
              <div className="text-zinc-500">
                Integrated sandbox shell ready. Try <span className="text-zinc-300">ls</span>,{" "}
                <span className="text-zinc-300">git status</span>, <span className="text-zinc-300">npm test</span>, or{" "}
                <span className="text-zinc-300">python --version</span>.
              </div>
            )}
            {history.map((item, idx) => (
              <div key={idx} className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="text-emerald-400">$</span>
                  <span className="text-zinc-100">{item.command}</span>
                  <span className={cn("text-[10px]", item.exit_code === 0 ? "text-emerald-500" : "text-red-400")}>
                    [{item.exit_code}]
                  </span>
                </div>
                {item.stdout && <pre className="text-zinc-300 whitespace-pre-wrap pl-4">{item.stdout}</pre>}
                {item.stderr && <pre className="text-red-300/90 whitespace-pre-wrap pl-4">{item.stderr}</pre>}
              </div>
            ))}
          </div>
        )}

        {tab === "logs" && (
          <div className="space-y-1.5">
            {logs.length === 0 ? (
              <div className="text-zinc-500">No agent events yet.</div>
            ) : (
              logs.map((l, idx) => (
                <div key={l._id || idx} className="flex items-start gap-2">
                  <span className="text-zinc-600 shrink-0">
                    {l.timestamp ? new Date(l.timestamp).toLocaleTimeString() : ""}
                  </span>
                  <span className="text-indigo-400 shrink-0 uppercase text-[10px] pt-0.5 w-20 truncate">
                    {l.agent || "system"}
                  </span>
                  <span className={cn("break-words", l.level === "error" ? "text-red-300" : "text-zinc-300")}>
                    {l.message || l.event_type}
                  </span>
                </div>
              ))
            )}
          </div>
        )}

        {tab === "problems" && (
          <div className="space-y-2">
            {errorLogs.length === 0 ? (
              <div className="text-emerald-400/80">No errors detected.</div>
            ) : (
              errorLogs.map((err, idx) => (
                <div key={idx} className="rounded border border-red-500/30 bg-red-500/5 p-2.5 flex items-start justify-between gap-3">
                  <div className="text-red-300 whitespace-pre-wrap break-words min-w-0">{err.message}</div>
                  <Button
                    size="xs"
                    variant="outline"
                    className="shrink-0"
                    onClick={() => onAutoFix(err.message)}
                  >
                    <Bug className="h-3 w-3" />
                    Auto-Fix
                  </Button>
                </div>
              ))
            )}
          </div>
        )}
      </div>

      {tab === "terminal" && (
        <form onSubmit={runCmd} className="h-8 shrink-0 flex items-center gap-2 px-3 border-t border-zinc-800/70 bg-zinc-950">
          <span className="text-emerald-400 font-mono text-xs">$</span>
          <input
            value={command}
            onChange={(e) => setCommand(e.target.value)}
            placeholder="Run command in project sandbox..."
            className="flex-1 bg-transparent font-mono text-xs text-zinc-100 placeholder:text-zinc-600 focus:outline-none"
          />
          {running && <Loader2 className="h-3 w-3 animate-spin text-indigo-400" />}
        </form>
      )}
    </div>
  );
}
