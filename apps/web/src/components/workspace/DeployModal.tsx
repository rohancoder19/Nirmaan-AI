"use client";

import { useState } from "react";
import { Loader2, Rocket, X, CheckCircle2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiFetch } from "@/lib/api";

interface DeployModalProps {
  projectId: string;
  onClose: () => void;
  onFilesChanged: () => void;
}

const TARGETS = [
  { id: "docker", label: "Docker / Compose", desc: "Dockerfile + docker-compose.yml + GitHub Actions CI" },
  { id: "vercel", label: "Vercel", desc: "vercel.json + Dockerfile + CI workflow" },
  { id: "railway", label: "Railway", desc: "railway.json + Dockerfile + CI workflow" },
  { id: "render", label: "Render", desc: "render.yaml Blueprint + Dockerfile + CI" },
];

export function DeployModal({ projectId, onClose, onFilesChanged }: DeployModalProps) {
  const [provider, setProvider] = useState("docker");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ status: string; logs: string } | null>(null);
  const [error, setError] = useState("");

  async function handleDeploy() {
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const res = await apiFetch<{ status: string; logs: string }>(`/api/projects/${projectId}/deploy`, {
        method: "POST",
        body: JSON.stringify({ provider }),
      });
      setResult(res);
      onFilesChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Deployment failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
      <div className="w-full max-w-md rounded-2xl border border-zinc-800 bg-[#0e0e12] p-5 shadow-2xl">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2 text-white font-semibold text-sm">
            <Rocket className="h-4 w-4 text-indigo-400" />
            Deploy Project
          </div>
          <button onClick={onClose} className="p-1 text-zinc-400 hover:text-white cursor-pointer">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-2 mb-4">
          {TARGETS.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setProvider(t.id)}
              className={`w-full text-left rounded-xl border p-3 transition-colors cursor-pointer ${
                provider === t.id
                  ? "border-indigo-500/60 bg-indigo-500/10"
                  : "border-zinc-800 bg-zinc-950/60 hover:border-zinc-700"
              }`}
            >
              <div className="text-xs font-medium text-white">{t.label}</div>
              <div className="text-[11px] text-zinc-400 mt-0.5">{t.desc}</div>
            </button>
          ))}
        </div>

        {error && <p className="text-xs text-red-400 mb-3">{error}</p>}
        {result && (
          <div className="mb-3 rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-200 space-y-1.5">
            <div className="flex items-center gap-1.5 font-medium">
              <CheckCircle2 className="h-3.5 w-3.5" />
              Status: {result.status}
            </div>
            <pre className="text-[10px] font-mono text-zinc-300 whitespace-pre-wrap">{result.logs}</pre>
          </div>
        )}

        <div className="flex justify-end gap-2">
          <Button variant="ghost" size="sm" onClick={onClose}>
            Close
          </Button>
          <Button size="sm" onClick={handleDeploy} disabled={busy}>
            {busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            Generate & Deploy
          </Button>
        </div>
      </div>
    </div>
  );
}
