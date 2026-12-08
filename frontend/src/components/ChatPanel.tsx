"use client";

import { Send, Trash2 } from "lucide-react";
import { FormEvent, useState } from "react";
import {
  Badge,
  NoticeBanner,
  PageHeader,
} from "@/components/UiPrimitives";
import { sendChatQuestion } from "@/lib/api";
import type { ChatMessage, IndexedDocument } from "@/types/studybuddy";

interface ChatPanelProps {
  indexedDocs: IndexedDocument[];
  selectedSource: string | null;
  messages: ChatMessage[];
  onAppendMessage: (msg: ChatMessage) => void;
  onClearMessages: () => void;
  compact?: boolean;
}

export function ChatPanel({
  indexedDocs,
  selectedSource,
  messages,
  onAppendMessage,
  onClearMessages,
  compact = false,
}: ChatPanelProps) {
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [warning, setWarning] = useState<string | null>(null);

  const scopeLabel = selectedSource || "All uploaded PDFs";

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const question = input.trim();
    if (!question || loading) return;

    if (indexedDocs.length === 0) {
      setWarning("Please upload and process at least one PDF note first.");
      return;
    }

    setWarning(null);
    setInput("");
    onAppendMessage({ role: "user", content: question });
    setLoading(true);

    try {
      const result = await sendChatQuestion(question, selectedSource);
      onAppendMessage({
        role: "assistant",
        content: result.answer,
        sources: result.sources,
      });
    } catch (err) {
      onAppendMessage({
        role: "assistant",
        content:
          err instanceof Error
            ? err.message
            : "Unable to answer right now. Please try again.",
        sources: [],
      });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex h-full flex-col">
      {compact ? (
        <div className="mb-3 flex items-center justify-between gap-2">
          <h2 className="text-lg font-bold text-slate-900">AI Chat</h2>
          <button
            type="button"
            onClick={onClearMessages}
            disabled={messages.length === 0 || loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Clear Chat
          </button>
        </div>
      ) : (
        <PageHeader
          title="AI Chat"
          subtitle="Ask questions grounded strictly in your uploaded PDF notes."
          action={
            <button
              type="button"
              onClick={onClearMessages}
              disabled={messages.length === 0 || loading}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-xs transition hover:bg-slate-50 disabled:opacity-50"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Clear Chat
            </button>
          }
        />
      )}

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Badge variant="indigo">Scope: {scopeLabel}</Badge>
        <Badge variant={indexedDocs.length > 0 ? "mint" : "amber"}>
          {indexedDocs.length} PDF(s) ready
        </Badge>
      </div>

      {warning ? (
        <div className="mb-3">
          <NoticeBanner level="warning" message={warning} />
        </div>
      ) : null}

      <div
        className={`flex-1 space-y-3 overflow-y-auto rounded-xl border border-slate-200/80 bg-slate-50/60 p-3.5 ${
          compact ? "max-h-[380px] min-h-[260px]" : "min-h-[380px] max-h-[60vh]"
        }`}
      >
        {messages.length === 0 ? (
          indexedDocs.length === 0 ? (
            <NoticeBanner
              level="info"
              message="Upload and process at least one PDF in Notes before chatting."
            />
          ) : (
            <p className="text-sm text-slate-500">
              Ask any question below — answers include exact PDF and page
              citations.
            </p>
          )
        ) : (
          messages.map((msg, index) => (
            <div
              key={`${msg.role}-${index}`}
              className={`flex ${
                msg.role === "user" ? "justify-end" : "justify-start"
              }`}
            >
              <div
                className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${
                  msg.role === "user"
                    ? "bg-gradient-to-br from-[#8B73FF] to-[#6347F5] text-white shadow-xs"
                    : "border border-slate-200/90 bg-white text-slate-800 shadow-xs"
                }`}
              >
                <div className="whitespace-pre-wrap">{msg.content}</div>
                {msg.role === "assistant" &&
                msg.sources &&
                msg.sources.length > 0 ? (
                  <div className="mt-2.5 rounded-lg border border-indigo-100 bg-indigo-50/70 px-3 py-2 text-xs text-slate-700">
                    <div className="mb-1 font-semibold text-indigo-900">
                      Sources
                    </div>
                    {msg.sources.map((src, sIdx) => (
                      <div key={`${src.source}-${src.page}-${sIdx}`}>
                        {sIdx + 1}. {src.source} · Page {src.page}
                      </div>
                    ))}
                  </div>
                ) : null}
              </div>
            </div>
          ))
        )}

        {loading ? (
          <div className="flex justify-start">
            <div className="rounded-2xl border border-slate-200 bg-white px-4 py-2.5 text-sm text-slate-500">
              Searching your notes...
            </div>
          </div>
        ) : null}
      </div>

      <form onSubmit={handleSubmit} className="mt-3 flex gap-2">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask a question from your notes..."
          disabled={loading}
          className="flex-1 rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder-slate-400 outline-none transition focus:border-violet-500"
        />
        <button
          type="submit"
          disabled={loading || !input.trim()}
          className="inline-flex items-center gap-1.5 rounded-xl bg-gradient-to-br from-[#8B73FF] to-[#6347F5] px-4 py-2.5 text-sm font-semibold text-white shadow-[0_6px_16px_rgba(99,71,245,0.24)] transition hover:opacity-95 disabled:opacity-50"
        >
          <Send className="h-4 w-4" />
          <span>Send</span>
        </button>
      </form>
    </div>
  );
}
