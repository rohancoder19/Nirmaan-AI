"use client";

import { useEffect, useRef, useState } from "react";
import { Bot, Send, Square, User as UserIcon, Sparkles, Bug, TestTube2, Rocket } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AgentPipeline, type AgentNodeStatus } from "./AgentPipeline";
import type { ChatMessage } from "@/lib/types";
import { cn } from "@/lib/utils";

interface AgentChatPanelProps {
  messages: ChatMessage[];
  agentStatuses: Record<string, AgentNodeStatus>;
  running: boolean;
  onSendPrompt: (prompt: string, mode?: string) => void;
  onStop: () => void;
}

export function AgentChatPanel({
  messages,
  agentStatuses,
  running,
  onSendPrompt,
  onStop,
}: AgentChatPanelProps) {
  const [draft, setDraft] = useState("");
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, running]);

  function submit(e?: React.FormEvent) {
    e?.preventDefault();
    const text = draft.trim();
    if (!text || running) return;
    setDraft("");
    onSendPrompt(text, "auto");
  }

  return (
    <div className="h-full flex flex-col bg-[#0c0c10] min-h-0">
      <AgentPipeline statuses={agentStatuses} />

      <div className="flex-1 overflow-y-auto p-3 space-y-3 min-h-0">
        {messages.length === 0 ? (
          <div className="py-10 text-center space-y-3">
            <div className="h-10 w-10 mx-auto rounded-xl bg-indigo-500/10 border border-indigo-500/30 flex items-center justify-center">
              <Sparkles className="h-5 w-5 text-indigo-400" />
            </div>
            <div>
              <p className="text-xs font-medium text-zinc-200">Autonomous Agent Ready</p>
              <p className="text-[11px] text-zinc-500 mt-1 px-4">
                Describe a feature, new app, or modification. Agents will plan, code, test, debug, and update your preview.
              </p>
            </div>
          </div>
        ) : (
          messages.map((m, idx) => {
            const isUser = m.role === "user";
            return (
              <div
                key={m._id || idx}
                className={cn(
                  "rounded-xl p-3 text-xs leading-relaxed border",
                  isUser
                    ? "bg-indigo-500/10 border-indigo-500/25 text-zinc-100 ml-5"
                    : "bg-zinc-950/80 border-zinc-800/80 text-zinc-300 mr-2"
                )}
              >
                <div className="flex items-center gap-1.5 mb-1.5 text-[10px] font-medium text-zinc-400">
                  {isUser ? (
                    <>
                      <UserIcon className="h-3 w-3 text-indigo-400" />
                      <span>You</span>
                    </>
                  ) : (
                    <>
                      <Bot className="h-3 w-3 text-cyan-400" />
                      <span className="capitalize">{m.agent || "Nirmaan Agent"}</span>
                    </>
                  )}
                </div>
                <div className="whitespace-pre-wrap break-words">{m.content}</div>
              </div>
            );
          })
        )}
        <div ref={endRef} />
      </div>

      {/* Quick Agent Actions */}
      <div className="px-3 py-1.5 border-t border-zinc-800/60 flex items-center gap-1.5 overflow-x-auto">
        <button
          type="button"
          disabled={running}
          onClick={() => onSendPrompt("Run automated build, syntax, and Playwright smoke tests.", "test")}
          className="flex items-center gap-1 rounded-md border border-zinc-800 bg-zinc-900/70 px-2 py-1 text-[10px] text-zinc-300 hover:bg-zinc-800 whitespace-nowrap disabled:opacity-40 cursor-pointer"
        >
          <TestTube2 className="h-3 w-3 text-violet-400" />
          Test
        </button>
        <button
          type="button"
          disabled={running}
          onClick={() => onSendPrompt("Inspect project for errors or bugs and fix them.", "debug")}
          className="flex items-center gap-1 rounded-md border border-zinc-800 bg-zinc-900/70 px-2 py-1 text-[10px] text-zinc-300 hover:bg-zinc-800 whitespace-nowrap disabled:opacity-40 cursor-pointer"
        >
          <Bug className="h-3 w-3 text-amber-400" />
          Auto-Debug
        </button>
        <button
          type="button"
          disabled={running}
          onClick={() => onSendPrompt("Prepare Dockerfile, compose, CI workflow, and commit.", "deploy")}
          className="flex items-center gap-1 rounded-md border border-zinc-800 bg-zinc-900/70 px-2 py-1 text-[10px] text-zinc-300 hover:bg-zinc-800 whitespace-nowrap disabled:opacity-40 cursor-pointer"
        >
          <Rocket className="h-3 w-3 text-emerald-400" />
          Prepare Deploy
        </button>
      </div>

      {/* Composer */}
      <form onSubmit={submit} className="p-2.5 border-t border-zinc-800/80 bg-zinc-950/70">
        <div className="flex flex-col gap-2 rounded-xl border border-zinc-800 bg-[#0c0c10] p-2 focus-within:border-indigo-500/60">
          <textarea
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
                e.preventDefault();
                submit();
              }
            }}
            rows={2}
            placeholder="Ask Nirmaan to build or modify anything... (Ctrl+Enter)"
            className="w-full resize-none bg-transparent text-xs text-zinc-100 placeholder:text-zinc-500 focus:outline-none"
          />
          <div className="flex items-center justify-between">
            <span className="text-[10px] text-zinc-500">
              {running ? "Agents executing..." : "Ctrl+Enter to send"}
            </span>
            {running ? (
              <Button type="button" size="xs" variant="destructive" onClick={onStop}>
                <Square className="h-3 w-3 fill-current" />
                Stop
              </Button>
            ) : (
              <Button type="submit" size="xs" disabled={!draft.trim()}>
                <Send className="h-3 w-3" />
                Send
              </Button>
            )}
          </div>
        </div>
      </form>
    </div>
  );
}
