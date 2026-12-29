"use client";

import { useState } from "react";
import {
  ExternalLink,
  Monitor,
  Play,
  RefreshCw,
  Smartphone,
  Square,
  Tablet,
  Globe,
  Loader2,
  Terminal,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { API_URL } from "@/lib/api";
import type { PreviewStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

interface PreviewPanelProps {
  preview: PreviewStatus;
  busy: boolean;
  refreshToken?: number;
  onStart: () => void;
  onStop: () => void;
}

export function PreviewPanel({ preview, busy, refreshToken = 0, onStart, onStop }: PreviewPanelProps) {
  const [viewport, setViewport] = useState<"desktop" | "tablet" | "mobile">("desktop");
  const [reloadKey, setReloadKey] = useState(0);
  const [showConsole, setShowConsole] = useState(false);

  const iframeSrc = preview.running
    ? preview.proxy_url
      ? `${API_URL}${preview.proxy_url}`
      : preview.url || ""
    : "";

  const widthClass =
    viewport === "mobile" ? "w-[375px] max-w-full" : viewport === "tablet" ? "w-[768px] max-w-full" : "w-full";

  return (
    <div className="h-full flex flex-col bg-[#0b0b0f] min-h-0">
      <div className="h-9 shrink-0 flex items-center justify-between gap-2 px-2 border-b border-zinc-800/80 bg-[#0c0c10]">
        <div className="flex items-center gap-1 min-w-0 flex-1">
          <div className="flex items-center gap-1.5 rounded bg-zinc-950 border border-zinc-800 px-2 py-1 text-[11px] text-zinc-400 font-mono truncate flex-1">
            <Globe className={cn("h-3 w-3 shrink-0", preview.running ? "text-emerald-400" : "text-zinc-600")} />
            <span className="truncate">{preview.running ? preview.url : "Preview stopped"}</span>
          </div>
          {preview.running && (
            <>
              <button
                onClick={() => setReloadKey((k) => k + 1)}
                title="Reload preview"
                className="p-1 rounded text-zinc-400 hover:bg-zinc-800 hover:text-white cursor-pointer"
              >
                <RefreshCw className="h-3.5 w-3.5" />
              </button>
              {preview.url && (
                <a
                  href={preview.url}
                  target="_blank"
                  rel="noreferrer"
                  title="Open in new tab"
                  className="p-1 rounded text-zinc-400 hover:bg-zinc-800 hover:text-white"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                </a>
              )}
            </>
          )}
        </div>

        <div className="flex items-center gap-0.5 border border-zinc-800 rounded p-0.5 bg-zinc-950">
          {[
            { id: "desktop" as const, icon: Monitor },
            { id: "tablet" as const, icon: Tablet },
            { id: "mobile" as const, icon: Smartphone },
          ].map((v) => {
            const Icon = v.icon;
            return (
              <button
                key={v.id}
                onClick={() => setViewport(v.id)}
                className={cn(
                  "p-1 rounded cursor-pointer",
                  viewport === v.id ? "bg-zinc-800 text-white" : "text-zinc-500 hover:text-zinc-300"
                )}
              >
                <Icon className="h-3 w-3" />
              </button>
            );
          })}
        </div>

        <button
          onClick={() => setShowConsole((c) => !c)}
          title="Toggle server console logs"
          className={cn(
            "p-1.5 rounded border text-zinc-400 cursor-pointer",
            showConsole ? "border-indigo-500/40 bg-indigo-500/15 text-indigo-300" : "border-zinc-800 hover:text-white"
          )}
        >
          <Terminal className="h-3 w-3" />
        </button>

        <Button
          size="xs"
          variant={preview.running ? "secondary" : "success"}
          onClick={preview.running ? onStop : onStart}
          disabled={busy}
        >
          {busy ? <Loader2 className="h-3 w-3 animate-spin" /> : preview.running ? <Square className="h-3 w-3" /> : <Play className="h-3 w-3" />}
        </Button>
      </div>

      <div className="flex-1 min-h-0 flex flex-col">
        <div className="flex-1 min-h-0 flex items-center justify-center bg-zinc-950/80 overflow-auto p-2">
          {preview.running && iframeSrc ? (
            <iframe
              key={`${reloadKey}-${refreshToken}`}
              src={iframeSrc}
              title="Live Application Preview"
              className={cn("h-full bg-white rounded-md border border-zinc-800 shadow-xl transition-all", widthClass)}
              sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-modals"
            />
          ) : (
            <div className="text-center space-y-3 px-6">
              <Globe className="h-9 w-9 text-zinc-700 mx-auto" />
              <div>
                <p className="text-xs font-medium text-zinc-300">Live Preview Offline</p>
                <p className="text-[11px] text-zinc-500 mt-1">
                  Start the sandbox preview server to interact with your running application here.
                </p>
              </div>
              <Button size="sm" variant="success" onClick={onStart} disabled={busy}>
                {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
                Start Dev Server
              </Button>
              {preview.logs?.length > 0 && (
                <pre className="mt-4 max-h-40 w-full max-w-md mx-auto overflow-auto rounded-lg border border-zinc-800 bg-zinc-950 p-2.5 text-left text-[10px] font-mono text-zinc-400 whitespace-pre-wrap">
                  {preview.logs.slice(-20).join("\n")}
                </pre>
              )}
            </div>
          )}
        </div>

        {showConsole && (
          <div className="h-32 shrink-0 border-t border-zinc-800 bg-zinc-950 p-2 overflow-y-auto font-mono text-[10px] text-zinc-400">
            <div className="text-zinc-500 mb-1 uppercase tracking-wider text-[9px]">Preview Server Console</div>
            {preview.logs?.length ? (
              preview.logs.slice(-40).map((line, i) => (
                <div key={i} className="whitespace-pre-wrap break-words">{line}</div>
              ))
            ) : (
              <div className="text-zinc-600">No console logs yet.</div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
