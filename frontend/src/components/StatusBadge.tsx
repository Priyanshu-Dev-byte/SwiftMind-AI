import type { ReadyResponse } from "../types";

interface StatusBadgeProps {
  ready: ReadyResponse | null;
  offline: boolean;
}

export function StatusBadge({ ready, offline }: StatusBadgeProps) {
  if (offline || !ready) {
    return (
      <div
        className="inline-flex items-center gap-2 rounded-full border border-red-500/30 bg-red-500/10 px-2.5 py-1 text-xs font-medium text-red-300"
        title="Backend unreachable"
      >
        <span className="h-2 w-2 rounded-full bg-red-400" />
        <span>Offline</span>
      </div>
    );
  }

  if (ready.status === "ready") {
    const chunks = ready.collection_points ?? 0;
    return (
      <div
        className="inline-flex items-center gap-2 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-xs font-medium text-emerald-300"
        title={`Qdrant: ${ready.qdrant.detail}\nOllama: ${ready.ollama.detail}`}
      >
        <span className="h-2 w-2 rounded-full bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.7)]" />
        <span>Ready</span>
        <span className="hidden text-emerald-400/80 sm:inline">· {chunks.toLocaleString()} chunks</span>
      </div>
    );
  }

  const issue = !ready.qdrant.ok ? "Qdrant" : "Ollama";
  return (
    <div
      className="inline-flex items-center gap-2 rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 text-xs font-medium text-amber-300"
      title={`Qdrant: ${ready.qdrant.detail}\nOllama: ${ready.ollama.detail}`}
    >
      <span className="h-2 w-2 animate-pulse rounded-full bg-amber-400" />
      <span>Degraded ({issue})</span>
    </div>
  );
}
