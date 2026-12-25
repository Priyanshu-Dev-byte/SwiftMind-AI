import { MessageSquare, Plus, Trash2, X } from "lucide-react";
import type { Conversation } from "../types";

interface SidebarProps {
  conversations: Conversation[];
  activeId: string | null;
  open: boolean;
  onClose: () => void;
  onNewChat: () => void;
  onSelect: (id: string) => void;
  onDelete: (id: string) => void;
}

export function Sidebar({
  conversations,
  activeId,
  open,
  onClose,
  onNewChat,
  onSelect,
  onDelete,
}: SidebarProps) {
  return (
    <>
      {open && (
        <div
          className="fixed inset-0 z-30 bg-black/60 backdrop-blur-xs lg:hidden"
          onClick={onClose}
        />
      )}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-72 flex-col border-r border-zinc-800/80 bg-zinc-950/95 transition-transform duration-200 lg:static lg:translate-x-0 ${
          open ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-14 items-center justify-between border-b border-zinc-800/80 px-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#F05138] shadow-sm shadow-[#F05138]/30">
              <span className="text-xs font-bold text-white">S</span>
            </div>
            <div>
              <p className="text-sm font-semibold leading-none text-zinc-100">SwiftMind AI</p>
              <p className="mt-0.5 text-[11px] text-zinc-400">Official Swift Docs RAG</p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="rounded-md p-1.5 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200 lg:hidden"
            aria-label="Close sidebar"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="p-3">
          <button
            onClick={() => {
              onNewChat();
              onClose();
            }}
            className="flex w-full items-center justify-center gap-2 rounded-lg border border-zinc-700/80 bg-zinc-900 px-3 py-2 text-sm font-medium text-zinc-100 transition hover:border-[#F05138]/60 hover:bg-zinc-800"
          >
            <Plus className="h-4 w-4 text-[#F05138]" />
            <span>New conversation</span>
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-2 pb-4">
          <p className="px-2 pb-2 text-[11px] font-medium uppercase tracking-wider text-zinc-500">
            History
          </p>
          {conversations.length === 0 ? (
            <p className="px-2 py-6 text-center text-xs text-zinc-500">
              Your conversations are saved locally in your browser.
            </p>
          ) : (
            <ul className="space-y-1">
              {conversations.map((conv) => {
                const active = conv.id === activeId;
                return (
                  <li key={conv.id} className="group relative flex items-center">
                    <button
                      onClick={() => {
                        onSelect(conv.id);
                        onClose();
                      }}
                      className={`flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 pr-8 text-left text-sm transition ${
                        active
                          ? "bg-zinc-800/90 text-zinc-100"
                          : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200"
                      }`}
                    >
                      <MessageSquare
                        className={`h-3.5 w-3.5 shrink-0 ${active ? "text-[#F05138]" : "text-zinc-500"}`}
                      />
                      <span className="truncate">{conv.title}</span>
                    </button>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        onDelete(conv.id);
                      }}
                      className="absolute right-1.5 rounded p-1 text-zinc-500 opacity-0 transition hover:bg-zinc-700 hover:text-red-300 group-hover:opacity-100 focus:opacity-100"
                      aria-label={`Delete conversation ${conv.title}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <div className="border-t border-zinc-800/80 px-4 py-3 text-[11px] text-zinc-500">
          Source:{" "}
          <a
            href="https://docs.swift.org/swift-book/documentation/the-swift-programming-language/"
            target="_blank"
            rel="noopener noreferrer"
            className="text-zinc-300 underline decoration-zinc-600 underline-offset-2 hover:text-[#F05138]"
          >
            docs.swift.org
          </a>
        </div>
      </aside>
    </>
  );
}
