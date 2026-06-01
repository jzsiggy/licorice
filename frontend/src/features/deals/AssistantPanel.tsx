import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  type AssistantMessage,
  type Conversation,
  type Version,
} from "../../lib/api";
import { ConversationRail } from "../../components/ConversationRail";

const EXAMPLES = [
  "What did the other side propose on the indemnity cap?",
  "Summarize the open points across the deal.",
  "What changed in the latest version of the purchase agreement?",
];

export function AssistantPanel({ dealId, dealName }: { dealId: string; dealName: string }) {
  const qc = useQueryClient();
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [drafting, setDrafting] = useState(false);
  const [creating, setCreating] = useState(false);
  const initedRef = useRef(false);
  const endRef = useRef<HTMLDivElement>(null);

  const { data: conversations } = useQuery({
    queryKey: ["conversations", dealId],
    queryFn: () => api<Conversation[]>(`/deals/${dealId}/assistant/conversations`),
  });
  // On first load, open the most recent conversation; otherwise start a fresh
  // (unsaved) one — it's only persisted once a question is actually asked.
  useEffect(() => {
    if (initedRef.current || !conversations) return;
    initedRef.current = true;
    if (conversations.length) setConversationId(conversations[0].id);
  }, [conversations]);

  const { data: messages } = useQuery({
    queryKey: ["messages", conversationId],
    enabled: !!conversationId,
    queryFn: () =>
      api<AssistantMessage[]>(
        `/deals/${dealId}/assistant/conversations/${conversationId}/messages`,
      ),
  });

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages?.length]);

  const ask = useMutation({
    mutationFn: ({ cid, content }: { cid: string; content: string }) =>
      api(`/deals/${dealId}/assistant/conversations/${cid}/messages`, {
        method: "POST",
        body: JSON.stringify({ content }),
      }),
    onSuccess: (_d, { cid }) => qc.invalidateQueries({ queryKey: ["messages", cid] }),
  });

  const del = useMutation({
    mutationFn: (id: string) =>
      api(`/deals/${dealId}/assistant/conversations/${id}`, { method: "DELETE" }),
    onSuccess: (_d, id) => {
      qc.invalidateQueries({ queryKey: ["conversations", dealId] });
      setConversationId((prev) => (prev === id ? null : prev));
    },
  });

  async function send(text?: string) {
    const q = (text ?? question).trim();
    if (!q || ask.isPending || creating) return;
    setQuestion("");
    let cid = conversationId;
    if (!cid) {
      // Persist the conversation only now, titled from this first question.
      setCreating(true);
      try {
        const c = await api<Conversation>(`/deals/${dealId}/assistant/conversations`, {
          method: "POST",
          body: JSON.stringify({ title: q.length > 48 ? `${q.slice(0, 48)}…` : q }),
        });
        cid = c.id;
        setConversationId(cid);
        qc.invalidateQueries({ queryKey: ["conversations", dealId] });
      } finally {
        setCreating(false);
      }
    }
    ask.mutate({ cid, content: q });
  }

  const busy = ask.isPending || creating;
  const empty = !conversationId;

  const promptBox = (
    <PromptBox
      value={question}
      onChange={setQuestion}
      onSend={() => send()}
      disabled={busy}
      busy={busy}
      onDraft={() => setDrafting(true)}
    />
  );

  return (
    <div className="flex h-full">
      <ConversationRail
        items={conversations ?? []}
        activeId={conversationId}
        onSelect={setConversationId}
        onNew={() => setConversationId(null)}
        onDelete={(id) => del.mutate(id)}
      />
      <div className="flex h-full min-w-0 flex-1 flex-col">
      {empty ? (
        <div className="flex flex-1 flex-col items-center justify-center px-6">
          <div className="animate-slide-up w-full max-w-2xl text-center">
            <div className="eyebrow mb-3 text-brass-500">Deal assistant</div>
            <h1 className="font-serif text-4xl font-semibold leading-tight text-ink-900">
              Ask anything about {dealName}
            </h1>
            <p className="mt-3 text-sm text-ink-700/60">
              Answers are grounded in this deal's documents, emails, and notes.
            </p>
            <div className="mt-6">{promptBox}</div>
            <div className="mt-4 flex flex-wrap justify-center gap-2">
              {EXAMPLES.map((ex) => (
                <button
                  key={ex}
                  onClick={() => send(ex)}
                  disabled={busy}
                  className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-600 hover:border-accent-300 hover:text-accent-700"
                >
                  {ex}
                </button>
              ))}
            </div>
          </div>
        </div>
      ) : (
        <>
          <div className="flex-1 overflow-y-auto px-6 py-6">
            <div className="mx-auto max-w-2xl space-y-4">
              {messages?.map((m) => (
                <MessageBubble key={m.id} m={m} />
              ))}
              {ask.isPending && (
                <p className="animate-pulse text-sm text-slate-400">Thinking…</p>
              )}
              <div ref={endRef} />
            </div>
          </div>
          <div className="px-6 pb-6">
            <div className="mx-auto max-w-2xl">{promptBox}</div>
          </div>
        </>
      )}

      {drafting && (
        <DraftModal dealId={dealId} onClose={() => setDrafting(false)} />
      )}
      </div>
    </div>
  );
}

function PromptBox({
  value,
  onChange,
  onSend,
  disabled,
  busy,
  onDraft,
}: {
  value: string;
  onChange: (v: string) => void;
  onSend: () => void;
  disabled: boolean;
  busy: boolean;
  onDraft: () => void;
}) {
  return (
    <div className="rounded-2xl border border-slate-300 bg-white p-2 shadow-sm transition focus-within:border-accent-400 focus-within:ring-2 focus-within:ring-accent-500/15">
      <textarea
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            onSend();
          }
        }}
        placeholder="Ask about this deal…  (Enter to send, Shift+Enter for newline)"
        rows={2}
        className="w-full resize-none px-3 py-2 text-sm focus:outline-none"
      />
      <div className="flex items-center justify-between px-1">
        <button onClick={onDraft} className="text-xs text-slate-500 hover:text-accent-600">
          ✎ Draft a document
        </button>
        <button
          onClick={onSend}
          disabled={disabled}
          className="rounded-xl bg-accent-600 px-5 py-1.5 text-sm font-medium text-white shadow-sm transition-all duration-150 hover:bg-accent-700 hover:shadow active:scale-[0.97] disabled:opacity-50 disabled:active:scale-100"
        >
          {busy ? "…" : "Ask"}
        </button>
      </div>
    </div>
  );
}

function MessageBubble({ m }: { m: AssistantMessage }) {
  if (m.role === "user") {
    return (
      <div className="animate-slide-up flex justify-end">
        <div className="max-w-[85%] rounded-2xl bg-accent-600 px-4 py-2 text-sm text-white shadow-sm">
          {m.content}
        </div>
      </div>
    );
  }
  return (
    <div className="animate-slide-up rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-800 shadow-sm">
      <p className="whitespace-pre-wrap">{m.content}</p>
      {m.sources && m.sources.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1 border-t border-slate-100 pt-2">
          {m.sources.map((s, i) => (
            <span
              key={i}
              title={s.snippet}
              className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600"
            >
              [{i + 1}] {s.label}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

function DraftModal({ dealId, onClose }: { dealId: string; onClose: () => void }) {
  const qc = useQueryClient();
  const [instruction, setInstruction] = useState("");
  const [title, setTitle] = useState("Assistant draft");
  const [error, setError] = useState<string | null>(null);

  const generate = useMutation({
    mutationFn: () =>
      api<Version>(`/deals/${dealId}/assistant/draft`, {
        method: "POST",
        body: JSON.stringify({ instruction, title }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["documents", dealId] });
      onClose();
    },
    onError: (e: Error) => setError(e.message),
  });

  return (
    <div
      className="animate-fade-in fixed inset-0 z-10 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="animate-slide-up w-full max-w-lg space-y-3 rounded-2xl bg-white p-6 shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <h2 className="font-serif text-lg text-accent-900">Generate a document draft</h2>
        <p className="text-xs text-slate-500">
          Saved as an “Assistant draft” under Documents for you to review and publish.
        </p>
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Title"
          className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
        />
        <textarea
          value={instruction}
          onChange={(e) => setInstruction(e.target.value)}
          placeholder="What should the draft say?"
          rows={4}
          className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        {error && <p className="text-xs text-red-600">{error}</p>}
        <div className="flex justify-end gap-2">
          <button onClick={onClose} className="rounded-md px-3 py-1.5 text-sm text-slate-600">
            Cancel
          </button>
          <button
            onClick={() => instruction.trim() && generate.mutate()}
            disabled={generate.isPending}
            className="rounded-md bg-accent-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-accent-700 disabled:opacity-50"
          >
            {generate.isPending ? "Generating…" : "Generate"}
          </button>
        </div>
      </div>
    </div>
  );
}
