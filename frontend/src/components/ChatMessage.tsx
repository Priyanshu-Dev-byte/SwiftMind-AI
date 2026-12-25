import { useState, type ReactNode } from "react";
import { AlertTriangle, BookOpen, Check, Copy, ExternalLink, Sparkles, User } from "lucide-react";
import ReactMarkdown from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import remarkGfm from "remark-gfm";
import type { ChatMessage as ChatMessageType, Citation } from "../types";

interface ChatMessageProps {
  message: ChatMessageType;
}

function CodeBlock({ className, children }: { className?: string; children?: ReactNode }) {
  const [copied, setCopied] = useState(false);
  const match = /language-(\w+)/.exec(className || "");
  const language = match ? match[1] : "text";
  const isInline = !className && typeof children === "string" && !children.includes("\n");

  if (isInline) {
    return <code>{children}</code>;
  }

  const extractText = (node: ReactNode): string => {
    if (typeof node === "string" || typeof node === "number") return String(node);
    if (Array.isArray(node)) return node.map(extractText).join("");
    if (node && typeof node === "object" && "props" in node) {
      return extractText((node as { props?: { children?: ReactNode } }).props?.children);
    }
    return "";
  };

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(extractText(children).replace(/\n$/, ""));
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard API unavailable
    }
  };

  return (
    <div className="my-3 overflow-hidden rounded-xl border border-zinc-800 bg-zinc-950/90">
      <div className="flex items-center justify-between border-b border-zinc-800/80 bg-zinc-900/70 px-3 py-1.5 text-[11px]">
        <span className="font-mono font-medium uppercase tracking-wide text-zinc-400">
          {language}
        </span>
        <button
          type="button"
          onClick={handleCopy}
          className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-zinc-400 transition hover:bg-zinc-800 hover:text-zinc-100"
        >
          {copied ? (
            <>
              <Check className="h-3 w-3 text-emerald-400" />
              <span className="text-emerald-400">Copied</span>
            </>
          ) : (
            <>
              <Copy className="h-3 w-3" />
              <span>Copy</span>
            </>
          )}
        </button>
      </div>
      <pre className="overflow-x-auto p-3.5 text-[13px] leading-relaxed">
        <code className={className}>{children}</code>
      </pre>
    </div>
  );
}

/**
 * Turns bracketed citation markers like [1] or [2] inside plain markdown text
 * into clickable Markdown links pointing to the matching official docs URL.
 */
function linkifyCitations(text: string, citations?: Citation[]): string {
  if (!citations || citations.length === 0) return text;
  const urlByIndex = new Map<number, string>();
  citations.forEach((c) => urlByIndex.set(c.index, c.source_url));

  // Avoid touching fenced code blocks or inline code spans
  const parts = text.split(/(```[\s\S]*?```|`[^`]+`)/g);
  return parts
    .map((part) => {
      if (part.startsWith("```") || part.startsWith("`")) return part;
      return part.replace(/\[(\d+)\]/g, (match, numStr: string) => {
        const idx = Number(numStr);
        const url = urlByIndex.get(idx);
        return url ? `[[${idx}]](${url})` : match;
      });
    })
    .join("");
}

export function ChatMessage({ message }: ChatMessageProps) {
  const isUser = message.role === "user";
  const [showAllSources, setShowAllSources] = useState(true);

  if (isUser) {
    return (
      <div className="flex justify-end gap-3">
        <div className="max-w-[85%] rounded-2xl rounded-tr-sm border border-zinc-700/60 bg-zinc-800 px-4 py-2.5 text-sm leading-relaxed text-zinc-100 shadow-xs sm:max-w-[75%]">
          <p className="whitespace-pre-wrap">{message.content}</p>
        </div>
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-zinc-700 bg-zinc-800 text-zinc-300">
          <User className="h-4 w-4" />
        </div>
      </div>
    );
  }

  const enrichedMarkdown = linkifyCitations(message.content, message.citations);

  return (
    <div className="flex gap-3">
      <div
        className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full border ${
          message.error
            ? "border-red-500/40 bg-red-500/10 text-red-400"
            : "border-[#F05138]/40 bg-[#F05138]/15 text-[#F05138]"
        }`}
      >
        {message.error ? <AlertTriangle className="h-4 w-4" /> : <Sparkles className="h-4 w-4" />}
      </div>

      <div className="min-w-0 flex-1 space-y-3">
        <div
          className={`rounded-2xl rounded-tl-sm border px-4 py-3.5 shadow-xs ${
            message.error
              ? "border-red-500/30 bg-red-950/25 text-red-200"
              : "border-zinc-800/90 bg-zinc-900/75"
          }`}
        >
          {message.error ? (
            <p className="text-sm leading-relaxed">{message.content}</p>
          ) : (
            <div className="swift-prose">
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                rehypePlugins={[rehypeHighlight]}
                components={{
                  pre: ({ children }) => <>{children}</>,
                  code: ({ className, children }) => (
                    <CodeBlock className={className}>{children}</CodeBlock>
                  ),
                  a: ({ href, children }) => {
                    const text = typeof children === "string" ? children : "";
                    const isCitationChip = /^\[\d+\]$/.test(text.trim());
                    return (
                      <a
                        href={href}
                        target="_blank"
                        rel="noopener noreferrer"
                        className={
                          isCitationChip
                            ? "mx-0.5 inline-flex items-center rounded bg-[#F05138]/15 px-1 text-xs font-medium text-orange-300 no-underline transition hover:bg-[#F05138]/30 hover:text-orange-200"
                            : "text-orange-300 underline decoration-orange-500/50 underline-offset-2 transition hover:text-orange-200"
                        }
                      >
                        {children}
                      </a>
                    );
                  },
                }}
              >
                {enrichedMarkdown}
              </ReactMarkdown>
            </div>
          )}
        </div>

        {/* Citations */}
        {!message.error && message.citations && message.citations.length > 0 && (
          <div className="space-y-2">
            <button
              type="button"
              onClick={() => setShowAllSources((prev) => !prev)}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-zinc-400 transition hover:text-zinc-200"
            >
              <BookOpen className="h-3.5 w-3.5 text-[#F05138]" />
              <span>
                {message.citations.length} official source{message.citations.length > 1 ? "s" : ""}
              </span>
              <span className="text-zinc-600">{showAllSources ? "▾" : "▸"}</span>
            </button>

            {showAllSources && (
              <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {message.citations.map((citation) => (
                  <a
                    key={`${message.id}-${citation.index}`}
                    href={citation.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="group flex flex-col justify-between rounded-xl border border-zinc-800/80 bg-zinc-900/50 p-2.5 transition hover:border-[#F05138]/50 hover:bg-zinc-900"
                  >
                    <div>
                      <div className="flex items-start justify-between gap-2">
                        <span className="inline-flex items-center gap-1.5 text-xs font-medium text-zinc-200 group-hover:text-orange-200">
                          <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded bg-[#F05138]/20 text-[10px] font-semibold text-orange-300">
                            {citation.index}
                          </span>
                          <span className="line-clamp-1">{citation.title}</span>
                        </span>
                        <ExternalLink className="h-3 w-3 shrink-0 text-zinc-500 transition group-hover:text-[#F05138]" />
                      </div>
                      {citation.section && (
                        <p className="mt-1 line-clamp-1 text-[11px] text-zinc-400">
                          {citation.section}
                        </p>
                      )}
                    </div>
                    <div className="mt-2 flex items-center justify-between text-[10px] text-zinc-500">
                      <span>{citation.doc_type}</span>
                      <span>score {citation.score.toFixed(2)}</span>
                    </div>
                  </a>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Latency & Provider Metadata */}
        {!message.error && message.provider && (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-zinc-500">
            <span className="rounded border border-zinc-800 bg-zinc-900 px-1.5 py-0.5 font-mono text-zinc-400">
              {message.provider} · {message.model}
            </span>
            {message.retrieval_ms !== undefined && (
              <span>retrieval {message.retrieval_ms.toFixed(0)} ms</span>
            )}
            {message.generation_ms !== undefined && (
              <span>gen {message.generation_ms.toFixed(0)} ms</span>
            )}
            {message.total_ms !== undefined && <span>total {message.total_ms.toFixed(0)} ms</span>}
          </div>
        )}
      </div>
    </div>
  );
}
