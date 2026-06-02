import { type ReactNode, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  type AssistantMessage,
  type AssistantSource,
  type Conversation,
  type Version,
} from "../../lib/api";
import { ChatMarkdown } from "../../components/ChatMarkdown";
import { ConversationRail } from "../../components/ConversationRail";
import { DealDocumentPreview } from "../../components/DealDocumentPreview";
import { Button } from "../../components/ui";
import { DOC_ACCEPT } from "../../components/UploadButton";
import { uploadVersion } from "../../lib/upload";
import { useFileDrop } from "../../lib/useFileDrop";

const EXAMPLES = [
  "What did the other side propose on the indemnity cap?",
  "Summarize the open points across the deal.",
  "What changed in the latest version of the purchase agreement?",
];

type Attachment = {
  file: File;
  status: "uploading" | "ready" | "error";
  versionId?: string;
};

export function AssistantPanel({ dealId, dealName }: { dealId: string; dealName: string }) {
  const qc = useQueryClient();
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [drafting, setDrafting] = useState(false);
  const [creating, setCreating] = useState(false);
  // The question that's been sent but not yet answered (drives the optimistic
  // user bubble + the assistant loading bubble).
  const [pending, setPending] = useState<string | null>(null);
  const [activeSource, setActiveSource] = useState<AssistantSource | null>(null);
  const [attachment, setAttachment] = useState<Attachment | null>(null);
  const attachTokenRef = useRef(0);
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
  }, [messages?.length, pending]);

  const ask = useMutation({
    mutationFn: ({
      cid,
      content,
      attachmentVersionIds,
    }: {
      cid: string;
      content: string;
      attachmentVersionIds?: string[];
    }) =>
      api(`/deals/${dealId}/assistant/conversations/${cid}/messages`, {
        method: "POST",
        body: JSON.stringify({ content, attachment_version_ids: attachmentVersionIds ?? [] }),
      }),
    // Clear the optimistic bubble only after the refetched messages include the
    // real exchange — so there's no flicker.
    onSuccess: async (_d, { cid }) => {
      await qc.invalidateQueries({ queryKey: ["messages", cid] });
      setPending(null);
    },
    onError: () => setPending(null),
  });

  const del = useMutation({
    mutationFn: (id: string) =>
      api(`/deals/${dealId}/assistant/conversations/${id}`, { method: "DELETE" }),
    onSuccess: (_d, id) => {
      qc.invalidateQueries({ queryKey: ["conversations", dealId] });
      setConversationId((prev) => (prev === id ? null : prev));
    },
  });

  // Upload the moment a file is attached — so it's indexed and shows up in the
  // Documents view right away — and Send simply waits for it to finish.
  function attachFile(file: File) {
    const token = ++attachTokenRef.current;
    setAttachment({ file, status: "uploading" });
    uploadVersion(dealId, file, { title: file.name })
      .then((v) => {
        if (attachTokenRef.current !== token) return; // cleared / superseded
        setAttachment({ file, status: "ready", versionId: v.id });
        qc.invalidateQueries({ queryKey: ["documents", dealId] });
        qc.invalidateQueries({ queryKey: ["folders", dealId] });
      })
      .catch(() => {
        if (attachTokenRef.current !== token) return;
        setAttachment({ file, status: "error" });
      });
  }
  function clearAttach() {
    attachTokenRef.current++; // ignore any in-flight upload's result
    setAttachment(null);
  }

  async function send(text?: string) {
    const q = (text ?? question).trim();
    // Block while the attachment is still uploading — send only once it's ready.
    if (!q || ask.isPending || creating || attachment?.status === "uploading") return;
    setQuestion("");
    setPending(q); // optimistic — show the user bubble immediately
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
      } catch {
        setPending(null);
        return;
      } finally {
        setCreating(false);
      }
    }
    // The attachment is already uploaded — just reference its version as context.
    const attachmentVersionIds = attachment?.versionId ? [attachment.versionId] : undefined;
    clearAttach();
    ask.mutate({ cid, content: q, attachmentVersionIds });
  }

  const uploading = attachment?.status === "uploading";
  const busy = ask.isPending || creating;
  const empty = !conversationId && !pending;

  // Drop a file anywhere on the assistant → upload + stage it as the attachment.
  const drop = useFileDrop((files) => files[0] && attachFile(files[0]));

  const promptBox = (
    <PromptBox
      value={question}
      onChange={setQuestion}
      onSend={() => send()}
      disabled={busy || uploading}
      busy={busy}
      onDraft={() => setDrafting(true)}
      attachedName={attachment?.file.name ?? null}
      attachmentStatus={attachment?.status ?? null}
      onAttach={attachFile}
      onClearAttach={clearAttach}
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
      <div {...drop.handlers} className="relative flex h-full min-w-0 flex-1 flex-col">
      {drop.dragging && (
        <div className="absolute inset-0 z-20 flex items-center justify-center bg-accent-50/80 backdrop-blur-sm">
          <div className="rounded-2xl border-2 border-dashed border-accent-300 px-8 py-6 text-sm font-medium text-accent-700">
            📎 Drop to attach to your question
          </div>
        </div>
      )}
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
                  disabled={busy || uploading}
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
                <MessageBubble key={m.id} m={m} onOpenSource={setActiveSource} />
              ))}
              {pending && (
                <>
                  <div className="animate-slide-up flex justify-end">
                    <div className="max-w-[85%] rounded-2xl bg-accent-600 px-4 py-2 text-sm text-white shadow-sm">
                      {pending}
                    </div>
                  </div>
                  <LoadingBubble />
                </>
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
      {activeSource && (
        <SourceModal dealId={dealId} source={activeSource} onClose={() => setActiveSource(null)} />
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
  attachedName,
  attachmentStatus,
  onAttach,
  onClearAttach,
}: {
  value: string;
  onChange: (v: string) => void;
  onSend: () => void;
  disabled: boolean;
  busy: boolean;
  onDraft: () => void;
  attachedName?: string | null;
  attachmentStatus?: Attachment["status"] | null;
  onAttach: (f: File) => void;
  onClearAttach: () => void;
}) {
  const fileRef = useRef<HTMLInputElement>(null);
  return (
    <div className="rounded-2xl border border-slate-300 bg-white p-2 shadow-sm transition focus-within:border-accent-400 focus-within:ring-2 focus-within:ring-accent-500/15">
      {attachedName && (
        <div className="mx-1 mb-1 flex items-center gap-1.5 rounded-lg bg-accent-50 px-2 py-1 text-xs text-accent-800">
          {attachmentStatus === "uploading" ? (
            <span className="h-3 w-3 shrink-0 animate-spin rounded-full border-[1.5px] border-accent-300 border-t-accent-600" />
          ) : (
            <span className="shrink-0">{attachmentStatus === "error" ? "⚠️" : "📎"}</span>
          )}
          <span className="truncate">{attachedName}</span>
          <span
            className={`shrink-0 ${attachmentStatus === "error" ? "text-red-600" : "text-accent-700/55"}`}
          >
            {attachmentStatus === "uploading"
              ? "Uploading…"
              : attachmentStatus === "error"
                ? "Upload failed"
                : "Ready"}
          </span>
          <button onClick={onClearAttach} className="ml-auto text-accent-700/60 hover:text-accent-900">
            ✕
          </button>
        </div>
      )}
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
        <div className="flex items-center gap-3">
          <input
            ref={fileRef}
            type="file"
            accept={DOC_ACCEPT}
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) onAttach(f);
              e.target.value = "";
            }}
          />
          <button
            onClick={() => fileRef.current?.click()}
            className="text-xs text-slate-500 hover:text-accent-600"
            title="Attach a document"
          >
            📎 Attach
          </button>
          <button onClick={onDraft} className="text-xs text-slate-500 hover:text-accent-600">
            ✎ Draft a document
          </button>
        </div>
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

function LoadingBubble() {
  return (
    <div className="animate-slide-up inline-flex items-center gap-1 rounded-2xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-slate-400 [animation-delay:-0.2s]" />
      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-slate-400 [animation-delay:-0.1s]" />
      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-slate-400" />
    </div>
  );
}

function MessageBubble({
  m,
  onOpenSource,
}: {
  m: AssistantMessage;
  onOpenSource: (s: AssistantSource) => void;
}) {
  if (m.role === "user") {
    return (
      <div className="animate-slide-up flex justify-end">
        <div className="max-w-[85%] rounded-2xl bg-accent-600 px-4 py-2 text-sm text-white shadow-sm">
          {m.content}
        </div>
      </div>
    );
  }
  const sources = m.sources ?? [];
  return (
    <div className="animate-slide-up rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-800 shadow-sm">
      <ChatMarkdown
        content={m.content}
        onCite={(n) => sources[n - 1] && onOpenSource(sources[n - 1])}
      />
      {sources.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1 border-t border-slate-100 pt-2">
          {sources.map((s, i) => (
            <button
              key={i}
              onClick={() => onOpenSource(s)}
              title={s.snippet}
              className="max-w-full truncate rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600 transition hover:bg-accent-50 hover:text-accent-700"
            >
              [{i + 1}] {s.title}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

// Per-type visual treatment for the source card.
const SOURCE_KIND: Record<
  AssistantSource["kind"],
  { eyebrow: string; band: string; chip: string; rule: string; icon: ReactNode }
> = {
  document: {
    eyebrow: "Document",
    band: "bg-accent-50/60",
    chip: "bg-accent-100 text-accent-700",
    rule: "border-accent-300",
    icon: (
      <path d="M5 2.5h6L15 6.5v9a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1v-12a1 1 0 0 1 1-1Z M11 2.5V6h3.5" />
    ),
  },
  email: {
    eyebrow: "Email",
    band: "bg-brass-400/10",
    chip: "bg-brass-400/20 text-brass-500",
    rule: "border-brass-400/50",
    icon: <path d="M3 5h14v10H3z M3 5l7 5 7-5" />,
  },
  note: {
    eyebrow: "Note",
    band: "bg-paper-100",
    chip: "bg-ink-900/10 text-ink-700/70",
    rule: "border-ink-900/20",
    icon: <path d="M4 3.5h12v13H4z M7 7h6 M7 10h6 M7 13h4" />,
  },
  source: {
    eyebrow: "Source",
    band: "bg-paper-100",
    chip: "bg-ink-900/10 text-ink-700/70",
    rule: "border-ink-900/20",
    icon: <path d="M4 4h12v12H4z" />,
  },
};

/** A typed source card: where the answer came from, the excerpt (email content shown
 *  as a mini message), and a link to open the actual document or jump to the source. */
function SourceModal({
  dealId,
  source,
  onClose,
}: {
  dealId: string;
  source: AssistantSource;
  onClose: () => void;
}) {
  const navigate = useNavigate();
  const [openDoc, setOpenDoc] = useState(false);
  const kind = SOURCE_KIND[source.kind] ?? SOURCE_KIND.source;
  const eyebrow = source.kind === "note" ? source.meta || "Note" : kind.eyebrow;

  if (openDoc && source.document_id) {
    return (
      <DealDocumentPreview
        dealId={dealId}
        documentId={source.document_id}
        title={source.title}
        onClose={onClose}
      />
    );
  }

  // For emails the snippet is "subject\n\nbody" — split the body out for the reader view.
  const fromAddr = source.meta.replace(/^From\s+/i, "");
  const emailBody = source.snippet.includes("\n\n")
    ? source.snippet.slice(source.snippet.indexOf("\n\n") + 2)
    : source.snippet;

  return (
    <div
      className="animate-fade-in fixed inset-0 z-40 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="animate-slide-up w-full max-w-xl overflow-hidden rounded-2xl bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Type band */}
        <div className={`flex items-center gap-3 px-6 py-4 ${kind.band}`}>
          <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${kind.chip}`}>
            <svg viewBox="0 0 20 20" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" strokeLinecap="round">
              {kind.icon}
            </svg>
          </span>
          <div className="min-w-0">
            <div className="eyebrow text-ink-700/50">{eyebrow}</div>
            <div className="truncate font-serif text-lg leading-tight text-ink-900">{source.title}</div>
          </div>
        </div>

        {/* Body */}
        <div className="space-y-3 px-6 py-4">
          {source.kind === "email" ? (
            <div className="overflow-hidden rounded-lg border border-ink-900/10">
              <div className="space-y-0.5 border-b border-ink-900/5 bg-paper-100/60 px-3 py-2 text-xs text-ink-700/60">
                <div>
                  <span className="font-medium text-ink-900">From</span> {fromAddr}
                </div>
                <div className="truncate">
                  <span className="font-medium text-ink-900">Subject</span> {source.title}
                </div>
              </div>
              <div className="max-h-72 overflow-y-auto whitespace-pre-wrap px-3 py-3 text-sm leading-relaxed text-ink-700/80">
                {emailBody}
              </div>
            </div>
          ) : (
            <>
              {source.meta && <div className="text-xs text-ink-700/55">{source.meta}</div>}
              <div>
                <div className="eyebrow mb-1 text-ink-700/40">Excerpt</div>
                <blockquote className={`max-h-72 overflow-y-auto whitespace-pre-wrap rounded-r-lg border-l-2 ${kind.rule} bg-paper-100/50 px-3 py-2 text-sm leading-relaxed text-ink-700/80`}>
                  {source.snippet}
                </blockquote>
              </div>
            </>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-end gap-2 border-t border-ink-900/5 px-6 py-3">
          <button onClick={onClose} className="rounded-lg px-3 py-1.5 text-sm text-ink-700/70 hover:bg-paper-100">
            Close
          </button>
          {source.document_id ? (
            <Button onClick={() => setOpenDoc(true)}>Open document →</Button>
          ) : (
            <Button
              onClick={() => {
                navigate(`/deals/${dealId}/timeline`);
                onClose();
              }}
            >
              View in timeline →
            </Button>
          )}
        </div>
      </div>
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
