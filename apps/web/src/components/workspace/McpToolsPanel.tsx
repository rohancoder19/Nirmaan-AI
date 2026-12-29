"use client";

import { useEffect, useState } from "react";
import { Plug, Wrench } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { McpToolSchema } from "@/lib/types";

export function McpToolsPanel() {
  const [tools, setTools] = useState<McpToolSchema[]>([]);

  useEffect(() => {
    apiFetch<{ tools: McpToolSchema[] }>("/api/mcp/tools")
      .then((res) => setTools(res.tools || []))
      .catch(() => {});
  }, []);

  return (
    <div className="h-full flex flex-col bg-[#0c0c10] text-xs">
      <div className="flex items-center gap-2 px-3 py-2 border-b border-zinc-800/70">
        <Plug className="h-3.5 w-3.5 text-violet-400" />
        <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
          MCP Tools ({tools.length})
        </span>
      </div>
      <div className="flex-1 overflow-y-auto p-2.5 space-y-2">
        {tools.map((tool) => (
          <div key={tool.name} className="rounded-lg border border-zinc-800/80 bg-zinc-950/60 p-2.5">
            <div className="flex items-center gap-1.5 font-mono text-[11px] text-indigo-300 font-medium">
              <Wrench className="h-3 w-3" />
              {tool.name}
            </div>
            <p className="mt-1 text-[11px] text-zinc-400 leading-relaxed">{tool.description}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
