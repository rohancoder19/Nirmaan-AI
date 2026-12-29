"use client";

import { useState } from "react";
import {
  ChevronDown,
  ChevronRight,
  FileCode2,
  FileJson,
  FileText,
  FilePlus,
  Folder,
  FolderOpen,
  FolderPlus,
  RefreshCw,
  Search,
  Trash2,
} from "lucide-react";
import type { FileNode } from "@/lib/types";
import { cn } from "@/lib/utils";

interface FileExplorerProps {
  tree: FileNode[];
  activePath: string | null;
  dirtyPaths: Set<string>;
  gitStatuses?: Record<string, string>;
  onSelectFile: (path: string) => void;
  onCreateFile: (path: string) => Promise<void>;
  onCreateFolder?: (path: string) => Promise<void>;
  onDeleteFile: (path: string) => Promise<void>;
  onRefresh: () => void;
}

function FileIcon({ name }: { name: string }) {
  const ext = name.split(".").pop()?.toLowerCase() || "";
  if (ext === "json") return <FileJson className="h-3.5 w-3.5 text-amber-400 shrink-0" />;
  if (["ts", "tsx", "js", "jsx", "py", "html", "css", "sql"].includes(ext))
    return <FileCode2 className="h-3.5 w-3.5 text-sky-400 shrink-0" />;
  return <FileText className="h-3.5 w-3.5 text-zinc-400 shrink-0" />;
}

export function FileExplorer({
  tree,
  activePath,
  dirtyPaths,
  gitStatuses = {},
  onSelectFile,
  onCreateFile,
  onCreateFolder,
  onDeleteFile,
  onRefresh,
}: FileExplorerProps) {
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [filter, setFilter] = useState("");
  const [creatingMode, setCreatingMode] = useState<"file" | "folder" | null>(null);
  const [newPath, setNewPath] = useState("");

  function toggle(path: string) {
    setExpanded((e) => ({ ...e, [path]: e[path] === undefined ? false : !e[path] }));
  }

  async function submitNew(e: React.FormEvent) {
    e.preventDefault();
    if (!newPath.trim()) return;
    if (creatingMode === "folder" && onCreateFolder) {
      await onCreateFolder(newPath.trim());
    } else {
      await onCreateFile(newPath.trim());
    }
    setNewPath("");
    setCreatingMode(null);
  }

  function renderNode(node: FileNode, depth: number) {
    if (filter && node.type === "file" && !node.path.toLowerCase().includes(filter.toLowerCase())) {
      return null;
    }
    const isDir = node.type === "directory";
    const isOpen = expanded[node.path] !== false;
    const isActive = activePath === node.path;
    const isDirty = dirtyPaths.has(node.path);
    const gitCode = gitStatuses[node.path];

    if (isDir) {
      return (
        <div key={node.path}>
          <button
            type="button"
            onClick={() => toggle(node.path)}
            className="w-full flex items-center gap-1.5 py-1 pr-2 text-left text-xs text-zinc-300 hover:bg-zinc-800/60 transition-colors cursor-pointer"
            style={{ paddingLeft: `${8 + depth * 12}px` }}
          >
            {isOpen ? (
              <ChevronDown className="h-3 w-3 text-zinc-500 shrink-0" />
            ) : (
              <ChevronRight className="h-3 w-3 text-zinc-500 shrink-0" />
            )}
            {isOpen ? (
              <FolderOpen className="h-3.5 w-3.5 text-indigo-400/90 shrink-0" />
            ) : (
              <Folder className="h-3.5 w-3.5 text-indigo-400/70 shrink-0" />
            )}
            <span className="truncate">{node.name}</span>
          </button>
          {isOpen && node.children?.map((child) => renderNode(child, depth + 1))}
        </div>
      );
    }

    return (
      <div
        key={node.path}
        className={cn(
          "group flex items-center justify-between pr-1.5 text-xs transition-colors",
          isActive ? "bg-indigo-500/15 text-indigo-200 border-l-2 border-indigo-400" : "text-zinc-300 hover:bg-zinc-800/50"
        )}
      >
        <button
          type="button"
          onClick={() => onSelectFile(node.path)}
          className="flex-1 flex items-center gap-1.5 py-1 text-left min-w-0 cursor-pointer"
          style={{ paddingLeft: `${16 + depth * 12}px` }}
        >
          <FileIcon name={node.name} />
          <span className="truncate">{node.name}</span>
          {isDirty && <span className="h-1.5 w-1.5 rounded-full bg-amber-400 shrink-0 ml-1" />}
          {gitCode && (
            <span className="ml-auto mr-1 text-[9px] font-mono text-amber-400 shrink-0">{gitCode}</span>
          )}
        </button>
        <button
          type="button"
          title="Delete file"
          onClick={(e) => {
            e.stopPropagation();
            if (confirm(`Delete ${node.path}?`)) onDeleteFile(node.path);
          }}
          className="opacity-0 group-hover:opacity-100 p-0.5 text-zinc-500 hover:text-red-400 cursor-pointer"
        >
          <Trash2 className="h-3 w-3" />
        </button>
      </div>
    );
  }

  return (
    <div className="h-full flex flex-col bg-[#0c0c10]">
      <div className="flex items-center justify-between px-3 py-2 border-b border-zinc-800/70">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">Explorer</span>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setCreatingMode((v) => (v === "file" ? null : "file"))}
            title="New file"
            className="p-1 rounded text-zinc-400 hover:bg-zinc-800 hover:text-white cursor-pointer"
          >
            <FilePlus className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => setCreatingMode((v) => (v === "folder" ? null : "folder"))}
            title="New folder"
            className="p-1 rounded text-zinc-400 hover:bg-zinc-800 hover:text-white cursor-pointer"
          >
            <FolderPlus className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={onRefresh}
            title="Refresh explorer"
            className="p-1 rounded text-zinc-400 hover:bg-zinc-800 hover:text-white cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      <div className="p-2 border-b border-zinc-800/60 space-y-2">
        <div className="relative">
          <Search className="h-3 w-3 text-zinc-500 absolute left-2 top-1/2 -translate-y-1/2" />
          <input
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Filter files..."
            className="w-full h-7 rounded bg-zinc-950 border border-zinc-800 pl-7 pr-2 text-[11px] text-zinc-200 placeholder:text-zinc-500 focus:outline-none focus:border-indigo-500/60"
          />
        </div>
        {creatingMode && (
          <form onSubmit={submitNew} className="flex gap-1">
            <input
              autoFocus
              value={newPath}
              onChange={(e) => setNewPath(e.target.value)}
              placeholder={creatingMode === "folder" ? "src/components" : "src/App.tsx"}
              className="flex-1 h-7 rounded bg-zinc-950 border border-indigo-500/50 px-2 text-[11px] text-zinc-100 focus:outline-none"
            />
            <button type="submit" className="px-2 rounded bg-indigo-600 text-[11px] text-white cursor-pointer">
              Add
            </button>
          </form>
        )}
      </div>

      <div className="flex-1 overflow-y-auto py-1">
        {tree.length === 0 ? (
          <p className="px-3 py-6 text-xs text-zinc-500 text-center">No files yet. Send a prompt to generate code.</p>
        ) : (
          tree.map((node) => renderNode(node, 0))
        )}
      </div>
    </div>
  );
}
