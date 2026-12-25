import { useEffect, useRef, type KeyboardEvent } from "react";
import { ArrowUp, Loader2 } from "lucide-react";
import type { LLMProviderChoice } from "../types";

interface ComposerProps {
  value: string;
  onChange: (value: string) => void;
  onSend: () => void;
  loading: boolean;
  provider: LLMProviderChoice;
  onProviderChange: (provider: LLMProviderChoice) => void;
}

export function Composer({
  value,
  onChange,
  onSend,
  loading,
  provider,
  onProviderChange,
}: ComposerProps) {
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [value]);

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (!loading && value.trim().length >= 2) {
        onSend();
      }
    }
  };

  return (
    <div className="border-t border-zinc-800/80 bg-zinc-950/95 px-3 py-3 backdrop-blur-sm sm:px-6">
      <div className="mx-auto max-w-4xl">
        <div className="rounded-2xl border border-zinc-700/80 bg-zinc-900/90 p-2 shadow-lg transition focus-within:border-[#F05138]/60">
          <textarea
            ref={textareaRef}
            rows={1}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={loading}
            placeholder="Ask anything about Swift concurrency, generics, ARC, optionals, protocols..."
            className="max-h-40 w-full resize-none bg-transparent px-2.5 py-2 text-sm text-zinc-100 placeholder-zinc-500 focus:outline-none disabled:opacity-60"
          />
          <div className="flex items-center justify-between gap-2 px-1.5 pt-1">
            <div className="flex items-center gap-2">
              <label htmlFor="provider-select" className="text-[11px] text-zinc-500">
                LLM:
              </label>
              <select
                id="provider-select"
                value={provider}
                onChange={(e) => onProviderChange(e.target.value as LLMProviderChoice)}
                className="rounded-md border border-zinc-700/80 bg-zinc-950 px-2 py-1 text-[11px] font-medium text-zinc-300 focus:border-[#F05138] focus:outline-none"
              >
                <option value="default">Server default</option>
                <option value="gemini">Gemini API (Cloud · Free Tier)</option>
                <option value="anthropic">Claude API (Cloud)</option>
                <option value="ollama">Ollama (Local CPU)</option>
              </select>
            </div>
            <button
              type="button"
              onClick={onSend}
              disabled={loading || value.trim().length < 2}
              className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-[#F05138] text-white transition hover:bg-[#e0452d] disabled:cursor-not-allowed disabled:bg-zinc-800 disabled:text-zinc-500"
              aria-label="Send message"
            >
              {loading ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <ArrowUp className="h-4 w-4" />
              )}
            </button>
          </div>
        </div>
        <p className="mt-2 text-center text-[11px] text-zinc-500">
          Answers are grounded in official Swift documentation via Qdrant + nomic-embed-text. Press{" "}
          <kbd className="rounded border border-zinc-700 bg-zinc-900 px-1 py-0.5 text-[10px]">
            Enter
          </kbd>{" "}
          to send.
        </p>
      </div>
    </div>
  );
}
