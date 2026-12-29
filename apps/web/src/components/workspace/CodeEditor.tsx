"use client";

import dynamic from "next/dynamic";
import { X, FileCode2 } from "lucide-react";
import { getLanguageForFile, cn } from "@/lib/utils";

const MonacoEditor = dynamic(() => import("@monaco-editor/react"), { ssr: false });

interface CodeEditorProps {
  openTabs: string[];
  activePath: string | null;
  contents: Record<string, string>;
  dirtyPaths: Set<string>;
  onSelectTab: (path: string) => void;
  onCloseTab: (path: string) => void;
  onChangeContent: (path: string, value: string) => void;
  onSave: (path: string) => void;
}

export function CodeEditor({
  openTabs,
  activePath,
  contents,
  dirtyPaths,
  onSelectTab,
  onCloseTab,
  onChangeContent,
  onSave,
}: CodeEditorProps) {
  const activeValue = activePath ? contents[activePath] ?? "" : "";

  return (
    <div className="h-full flex flex-col bg-[#09090b] min-h-0">
      {/* Tabs */}
      <div className="h-9 shrink-0 flex items-center bg-[#0c0c10] border-b border-zinc-800/80 overflow-x-auto">
        {openTabs.length === 0 ? (
          <div className="px-3 text-[11px] text-zinc-500">No files open</div>
        ) : (
          openTabs.map((path) => {
            const name = path.split("/").pop() || path;
            const active = path === activePath;
            const dirty = dirtyPaths.has(path);
            return (
              <div
                key={path}
                onClick={() => onSelectTab(path)}
                className={cn(
                  "h-full flex items-center gap-1.5 px-3 border-r border-zinc-800/70 text-xs shrink-0 cursor-pointer transition-colors",
                  active ? "bg-[#09090b] text-white border-t-2 border-t-indigo-500" : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200"
                )}
              >
                <span className="max-w-[140px] truncate">{name}</span>
                {dirty && <span className="h-1.5 w-1.5 rounded-full bg-amber-400" />}
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    onCloseTab(path);
                  }}
                  className="p-0.5 rounded hover:bg-zinc-800 text-zinc-500 hover:text-white cursor-pointer"
                >
                  <X className="h-3 w-3" />
                </button>
              </div>
            );
          })
        )}
      </div>

      {/* Editor Body */}
      <div className="flex-1 min-h-0">
        {!activePath ? (
          <div className="h-full flex flex-col items-center justify-center text-zinc-500 gap-2">
            <FileCode2 className="h-10 w-10 text-zinc-700" />
            <p className="text-xs">Select a file from the explorer to view or edit in Monaco Editor</p>
          </div>
        ) : (
          <MonacoEditor
            height="100%"
            language={getLanguageForFile(activePath)}
            theme="vs-dark"
            value={activeValue}
            onChange={(val) => onChangeContent(activePath, val ?? "")}
            onMount={(editor, monaco) => {
              editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS, () => {
                onSave(activePath);
              });
            }}
            options={{
              fontSize: 13,
              fontFamily: "var(--font-jetbrains), JetBrains Mono, monospace",
              minimap: { enabled: false },
              scrollBeyondLastLine: false,
              automaticLayout: true,
              tabSize: 2,
              wordWrap: "on",
              padding: { top: 10 },
              smoothScrolling: true,
            }}
          />
        )}
      </div>
    </div>
  );
}
