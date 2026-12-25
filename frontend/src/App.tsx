import { useEffect, useRef, useState } from "react";
import { Menu, Sparkles } from "lucide-react";
import { ApiError, askSwiftMind, fetchReadiness } from "./api";
import { ChatMessage } from "./components/ChatMessage";
import { Composer } from "./components/Composer";
import { Sidebar } from "./components/Sidebar";
import { StatusBadge } from "./components/StatusBadge";
import type {
  ChatMessage as ChatMessageType,
  Conversation,
  LLMProviderChoice,
  ReadyResponse,
} from "./types";

const STORAGE_KEY = "swiftmind_conversations_v1";

const STARTER_PROMPTS = [
  "How do Swift actors prevent data races?",
  "Explain weak vs unowned references in ARC.",
  "When should I use a struct instead of a class?",
  "How does protocol-oriented programming work with associated types?",
];

function loadConversations(): Conversation[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as Conversation[];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export default function App() {
  const [conversations, setConversations] = useState<Conversation[]>(loadConversations);
  const [activeId, setActiveId] = useState<string | null>(() => loadConversations()[0]?.id ?? null);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [provider, setProvider] = useState<LLMProviderChoice>("default");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [ready, setReady] = useState<ReadyResponse | null>(null);
  const [offline, setOffline] = useState(false);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const activeConversation = conversations.find((c) => c.id === activeId) ?? null;

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(conversations));
    } catch {
      // Ignore storage quota issues
    }
  }, [conversations]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [activeConversation?.messages.length, loading]);

  // Poll /ready every 15s for live infrastructure status
  useEffect(() => {
    let active = true;
    const check = async () => {
      try {
        const res = await fetchReadiness();
        if (!active) return;
        setReady(res);
        setOffline(false);
      } catch {
        if (!active) return;
        setOffline(true);
      }
    };
    void check();
    const timer = setInterval(() => void check(), 15000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  const handleNewChat = () => {
    setActiveId(null);
    setInput("");
  };

  const handleDeleteConversation = (id: string) => {
    setConversations((prev) => {
      const next = prev.filter((c) => c.id !== id);
      if (activeId === id) {
        setActiveId(next[0]?.id ?? null);
      }
      return next;
    });
  };

  const sendQuestion = async (rawQuestion: string) => {
    const question = rawQuestion.trim();
    if (question.length < 2 || loading) return;

    const now = new Date().toISOString();
    const userMsg: ChatMessageType = {
      id: crypto.randomUUID(),
      role: "user",
      content: question,
      timestamp: now,
    };

    let convId = activeId;
    let historyTurns: { role: "user" | "assistant"; content: string }[] = [];

    if (!convId) {
      convId = crypto.randomUUID();
      const title = question.length > 48 ? question.slice(0, 45) + "..." : question;
      const newConv: Conversation = {
        id: convId,
        title,
        updatedAt: now,
        messages: [userMsg],
      };
      setConversations((prev) => [newConv, ...prev]);
      setActiveId(convId);
    } else {
      const existing = conversations.find((c) => c.id === convId);
      historyTurns = (existing?.messages ?? [])
        .filter((m) => !m.error)
        .slice(-6)
        .map((m) => ({ role: m.role, content: m.content }));
      setConversations((prev) =>
        prev.map((c) =>
          c.id === convId ? { ...c, updatedAt: now, messages: [...c.messages, userMsg] } : c
        )
      );
    }

    setInput("");
    setLoading(true);

    try {
      const response = await askSwiftMind({
        question,
        provider,
        history: historyTurns,
      });
      const assistantMsg: ChatMessageType = {
        id: crypto.randomUUID(),
        role: "assistant",
        content: response.answer,
        timestamp: new Date().toISOString(),
        citations: response.citations,
        provider: response.provider,
        model: response.model,
        retrieval_ms: response.retrieval_ms,
        generation_ms: response.generation_ms,
        total_ms: response.total_ms,
      };
      setConversations((prev) =>
        prev.map((c) =>
          c.id === convId
            ? { ...c, updatedAt: assistantMsg.timestamp, messages: [...c.messages, assistantMsg] }
            : c
        )
      );
    } catch (err) {
      const errorText =
        err instanceof ApiError
          ? err.status === 503
            ? `Service temporarily unavailable (HTTP 503${err.service ? ` · ${err.service}` : ""}): ${err.message}`
            : err.message
          : "Unable to reach SwiftMind AI backend. Verify containers are running.";

      const errorMsg: ChatMessageType = {
        id: crypto.randomUUID(),
        role: "assistant",
        content: errorText,
        timestamp: new Date().toISOString(),
        error: true,
      };
      setConversations((prev) =>
        prev.map((c) =>
          c.id === convId
            ? { ...c, updatedAt: errorMsg.timestamp, messages: [...c.messages, errorMsg] }
            : c
        )
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex h-full overflow-hidden bg-zinc-950 text-zinc-100">
      <Sidebar
        conversations={conversations}
        activeId={activeId}
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        onNewChat={handleNewChat}
        onSelect={setActiveId}
        onDelete={handleDeleteConversation}
      />

      <main className="flex min-w-0 flex-1 flex-col">
        {/* Header */}
        <header className="flex h-14 shrink-0 items-center justify-between border-b border-zinc-800/80 bg-zinc-950/90 px-4 backdrop-blur-sm">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              className="rounded-md p-1.5 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100 lg:hidden"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <h1 className="truncate text-sm font-semibold text-zinc-100">
              {activeConversation ? activeConversation.title : "New Chat"}
            </h1>
          </div>

          <div className="flex items-center gap-2.5">
            {ready && (
              <span className="hidden rounded-full border border-zinc-800 bg-zinc-900 px-2.5 py-1 font-mono text-[11px] text-zinc-400 md:inline">
                {ready.llm_provider} · {ready.llm_model}
              </span>
            )}
            <StatusBadge ready={ready} offline={offline} />
          </div>
        </header>

        {/* Conversation Area */}
        <div className="flex-1 overflow-y-auto px-3 py-6 sm:px-6">
          <div className="mx-auto max-w-4xl space-y-6">
            {!activeConversation || activeConversation.messages.length === 0 ? (
              <div className="flex min-h-[60vh] flex-col items-center justify-center text-center">
                <div className="mb-5 flex h-14 w-14 items-center justify-center rounded-2xl bg-[#F05138]/15 ring-1 ring-[#F05138]/40">
                  <Sparkles className="h-7 w-7 text-[#F05138]" />
                </div>
                <h2 className="text-2xl font-semibold tracking-tight text-zinc-50">
                  Ask the official Swift docs
                </h2>
                <p className="mt-2 max-w-lg text-sm text-zinc-400">
                  Grounded RAG answers from{" "}
                  <span className="font-medium text-zinc-200">The Swift Programming Language</span>{" "}
                  with top-5 semantic retrieval and clickable citations.
                </p>

                <div className="mt-8 grid w-full max-w-2xl gap-2.5 sm:grid-cols-2">
                  {STARTER_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => void sendQuestion(prompt)}
                      className="rounded-xl border border-zinc-800 bg-zinc-900/60 px-4 py-3 text-left text-sm text-zinc-300 transition hover:border-[#F05138]/50 hover:bg-zinc-900 hover:text-zinc-50"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <>
                {activeConversation.messages.map((msg) => (
                  <ChatMessage key={msg.id} message={msg} />
                ))}
                {loading && (
                  <div className="flex items-center gap-3">
                    <div className="flex h-8 w-8 items-center justify-center rounded-full border border-[#F05138]/40 bg-[#F05138]/15 text-[#F05138]">
                      <Sparkles className="h-4 w-4 animate-pulse" />
                    </div>
                    <div className="rounded-2xl rounded-tl-sm border border-zinc-800 bg-zinc-900/60 px-4 py-3 text-sm text-zinc-400">
                      Searching official Swift documentation &amp; synthesizing answer...
                    </div>
                  </div>
                )}
                <div ref={bottomRef} />
              </>
            )}
          </div>
        </div>

        {/* Input Composer */}
        <Composer
          value={input}
          onChange={setInput}
          onSend={() => void sendQuestion(input)}
          loading={loading}
          provider={provider}
          onProviderChange={setProvider}
        />
      </main>
    </div>
  );
}
