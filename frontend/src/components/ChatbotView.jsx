import React, { useEffect, useRef } from "react";
import { ChatIcon, SendIcon, SparklesIcon } from "./Icons.jsx";

export default function ChatbotView({
  chatMessages,
  chatInput,
  setChatInput,
  chatLoading,
  suggestions,
  onSend
}) {
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [chatMessages, chatLoading]);

  return (
    <div className="mx-auto flex h-[calc(100vh-11rem)] min-h-[500px] max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-800/80 bg-slate-900/70 shadow-xl shadow-black/30">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-slate-800/80 bg-slate-950/60 px-6 py-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-blue-500 to-violet-600 text-white shadow">
            <SparklesIcon className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-white">AI Recruiter Copilot</h2>
            <p className="text-xs text-slate-400">
              Query ranked candidates, filter skills, and compare profiles from DynamoDB
            </p>
          </div>
        </div>
        <span className="hidden rounded-full border border-indigo-500/30 bg-indigo-500/10 px-3 py-1 text-[11px] font-medium text-indigo-300 sm:inline-flex">
          POST /chat
        </span>
      </div>

      {/* Suggested Prompts */}
      <div className="border-b border-slate-800/70 bg-slate-950/30 px-6 py-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-medium text-slate-400">Suggested:</span>
          {suggestions.map((prompt) => (
            <button
              key={prompt}
              type="button"
              disabled={chatLoading}
              onClick={() => onSend(prompt)}
              className="rounded-full border border-indigo-500/30 bg-indigo-500/10 px-3 py-1 text-xs font-medium text-indigo-200 transition hover:border-indigo-400/60 hover:bg-indigo-500/20 disabled:opacity-50"
            >
              {prompt}
            </button>
          ))}
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 space-y-4 overflow-y-auto p-6">
        {chatMessages.map((msg, idx) => {
          const isUser = msg.sender === "user";
          return (
            <div key={idx} className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}>
              {!isUser && (
                <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-indigo-500/20 text-indigo-300 ring-1 ring-indigo-500/30">
                  <ChatIcon className="h-4 w-4" />
                </div>
              )}
              <div
                className={`max-w-[82%] space-y-2 rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                  isUser
                    ? "bg-gradient-to-r from-blue-600 to-violet-600 text-white shadow-md shadow-indigo-950/40"
                    : "border border-slate-800 bg-slate-950/75 text-slate-200"
                }`}
              >
                <div className="whitespace-pre-line">{msg.text}</div>
                {!isUser && msg.matchedCandidates?.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 border-t border-slate-800/80 pt-2">
                    {msg.matchedCandidates.map((name) => (
                      <span
                        key={name}
                        className="rounded-md border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 text-[11px] font-medium text-blue-300"
                      >
                        {name}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>
          );
        })}

        {chatLoading && (
          <div className="flex items-center gap-3">
            <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-indigo-500/20 text-indigo-300 ring-1 ring-indigo-500/30">
              <ChatIcon className="h-4 w-4" />
            </div>
            <div className="rounded-2xl border border-slate-800 bg-slate-950/75 px-4 py-2.5 text-xs text-slate-400">
              Analyzing candidate pool...
            </div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Input Bar */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onSend();
        }}
        className="flex items-center gap-3 border-t border-slate-800/80 bg-slate-950/60 p-4"
      >
        <input
          type="text"
          value={chatInput}
          onChange={(e) => setChatInput(e.target.value)}
          placeholder="Ask about top candidates, required skills, scores, or comparisons..."
          aria-label="Ask AI Recruiter Assistant"
          className="flex-1 rounded-xl border border-slate-700/80 bg-slate-900 px-4 py-2.5 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
        />
        <button
          type="submit"
          disabled={chatLoading || !chatInput.trim()}
          className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-violet-600 px-4 py-2.5 text-sm font-semibold text-white shadow-md shadow-indigo-950/50 transition hover:from-blue-500 hover:to-violet-500 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <SendIcon className="h-4 w-4" />
          <span className="hidden sm:inline">Send</span>
        </button>
      </form>
    </div>
  );
}
