"use client";

import { useRef } from "react";
import dynamic from "next/dynamic";
import { X, FileCode2, Wand2, GitCompare } from "lucide-react";
import { getLanguageForFile, cn } from "@/lib/utils";

const MonacoEditor = dynamic(() => import("@monaco-editor/react"), { ssr: false });

interface CodeEditorProps {
  openTabs: string[];
  activePath: string | null;
  contents: Record<string, string>;
  dirtyPaths: Set<string>;
  diffText?: string | null;
  onCloseDiff?: () => void;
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
  diffText,
  onCloseDiff,
  onSelectTab,
  onCloseTab,
  onChangeContent,
  onSave,
}: CodeEditorProps) {
  const editorRef = useRef<{ getAction?: (id: string) => { run: () => void } | null | undefined } | null>(null);
  const activeValue = activePath ? contents[activePath] ?? "" : "";

  function handleFormat() {
    editorRef.current?.getAction?.("editor.action.formatDocument")?.run();
  }

  return (
    <div className="h-full flex flex-col bg-[#09090b] min-h-0">
      {/* Tabs */}
      <div className="h-9 shrink-0 flex items-center justify-between bg-[#0c0c10] border-b border-zinc-800/80">
        <div className="flex items-center h-full overflow-x-auto min-w-0">
          {diffText !== null && diffText !== undefined && (
            <div className="h-full flex items-center gap-1.5 px-3 border-r border-zinc-800/70 bg-[#09090b] text-amber-300 text-xs border-t-2 border-t-amber-400 shrink-0">
              <GitCompare className="h-3.5 w-3.5" />
              <span>Git Diff</span>
              <button
                type="button"
                onClick={onCloseDiff}
                className="p-0.5 rounded hover:bg-zinc-800 text-zinc-400 hover:text-white cursor-pointer"
              >
                <X className="h-3 w-3" />
              </button>
            </div>
          )}
          {openTabs.length === 0 && !diffText ? (
            <div className="px-3 text-[11px] text-zinc-500">No files open</div>
          ) : (
            openTabs.map((path) => {
              const name = path.split("/").pop() || path;
              const active = path === activePath && !diffText;
              const dirty = dirtyPaths.has(path);
              return (
                <div
                  key={path}
                  onClick={() => {
                    onCloseDiff?.();
                    onSelectTab(path);
                  }}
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

        {activePath && !diffText && (
          <button
            type="button"
            onClick={handleFormat}
            title="Format Document"
            className="flex items-center gap-1 px-2.5 h-full text-[11px] text-zinc-400 hover:text-white hover:bg-zinc-900 border-l border-zinc-800/70 shrink-0 cursor-pointer"
          >
            <Wand2 className="h-3 w-3" />
            <span className="hidden lg:inline">Format</span>
          </button>
        )}
      </div>

      {/* Editor Body */}
      <div className="flex-1 min-h-0">
        {diffText !== null && diffText !== undefined ? (
          <MonacoEditor
            height="100%"
            language="diff"
            theme="vs-dark"
            value={diffText || "No uncommitted changes in working tree."}
            options={{
              readOnly: true,
              fontSize: 12,
              fontFamily: "var(--font-jetbrains), JetBrains Mono, monospace",
              minimap: { enabled: false },
              scrollBeyondLastLine: false,
              automaticLayout: true,
            }}
          />
        ) : !activePath ? (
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
              editorRef.current = editor;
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
