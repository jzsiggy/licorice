import { useEffect, useMemo, useRef, useState } from "react";
import { Navigate, useMatch, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { Redline, Version } from "../../lib/api";
import {
  CATEGORY_LABELS,
  dataRoomView,
  portalAccess,
  portalChatHistory,
  portalChatSend,
  portalChatSessions,
  portalCreateSession,
  portalDeleteSession,
  portalFileBlob,
  portalRedline,
  portalUpdateRequest,
  portalUpload,
  portalVersions,
  type DDCategory,
  type PortalRequest,
  type PortalUpload as PortalUploadDoc,
} from "../../lib/portalApi";
import { ConversationRail } from "../../components/ConversationRail";
import { DocumentPreview, type PreviewAdapter } from "../../components/DocumentPreview";
import { DocumentThumbnail } from "../../components/DocumentThumbnail";
import { RailButton, Sidebar, SidebarHeader } from "../../components/Sidebar";
import { UploadButton } from "../../components/UploadButton";

function Centered({ children }: { children: React.ReactNode }) {
  return <div className="flex flex-1 items-center justify-center py-20 text-sm text-ink-700/50">{children}</div>;
}

interface DealAccess {
  deal_id: string;
  deal_name: string;
  hasDataRoom: boolean;
  hasChat: boolean;
}

function useDealAccess() {
  const q = useQuery({ queryKey: ["portal-access"], queryFn: portalAccess, retry: false });
  const byDeal = new Map<string, DealAccess>();
  for (const i of q.data?.items ?? []) {
    const d = byDeal.get(i.deal_id) ?? {
      deal_id: i.deal_id,
      deal_name: i.deal_name,
      hasDataRoom: false,
      hasChat: false,
    };
    if (i.role === "data_room_uploader") d.hasDataRoom = true;
    if (i.role === "client") d.hasChat = true;
    byDeal.set(i.deal_id, d);
  }
  return { ...q, deals: [...byDeal.values()], email: q.data?.email };
}

/** Left rail: the deals this signed-in email can reach (mirrors the attorney
 *  Projects sidebar). */
export function PortalDealsSidebar() {
  // Rendered outside <Routes>, so read the active deal from the URL directly.
  const match = useMatch("/portal/deals/:dealId/*");
  const dealId = match?.params.dealId;
  const navigate = useNavigate();
  const { deals, email, isLoading } = useDealAccess();

  return (
    <Sidebar>
      <SidebarHeader title="Your deals" />
      <nav className="flex-1 overflow-y-auto px-2 py-1">
        {isLoading && <p className="px-2 py-4 text-sm text-ink-700/45">Loading…</p>}
        {!isLoading && deals.length === 0 && (
          <p className="px-2 py-4 text-sm text-ink-700/55">
            Nothing has been shared with {email ?? "this email"} yet.
          </p>
        )}
        {deals.map((d) => (
          <RailButton
            key={d.deal_id}
            active={d.deal_id === dealId}
            onClick={() => navigate(`/portal/deals/${d.deal_id}`)}
            serif
            title={d.deal_name}
            subtitle={[d.hasDataRoom && "Data room", d.hasChat && "Chat"].filter(Boolean).join(" · ")}
          />
        ))}
      </nav>
    </Sidebar>
  );
}

export function PortalEmptyState() {
  return <Centered>Select a deal on the left.</Centered>;
}

/** Middle rail (deal options: data room / chat) + the chosen section's content. */
export function PortalWorkspace() {
  const { dealId = "", section } = useParams();
  const navigate = useNavigate();
  const { deals, isLoading, isError, error } = useDealAccess();

  if (isLoading) return <Centered>Loading…</Centered>;
  if (isError) return <Centered>{(error as Error).message}</Centered>;

  const deal = deals.find((d) => d.deal_id === dealId);
  if (!deal) return <Centered>You don't have access to this deal.</Centered>;

  const options = [
    deal.hasDataRoom && { key: "data-room", label: "Data room", sub: "Upload requested documents" },
    deal.hasChat && { key: "chat", label: "Chat", sub: "Ask about your deal" },
  ].filter(Boolean) as { key: string; label: string; sub: string }[];

  if (!section && options[0]) return <Navigate to={`/portal/deals/${dealId}/${options[0].key}`} replace />;
  const active = section ?? options[0]?.key;

  return (
    <div className="flex flex-1 overflow-hidden">
      <aside className="flex w-52 shrink-0 flex-col border-r border-ink-900/10 bg-white">
        <div className="border-b border-ink-900/5 px-4 py-4">
          <div className="truncate font-serif text-base text-accent-900">{deal.deal_name}</div>
          <div className="eyebrow mt-1 text-ink-700/45">Deal portal</div>
        </div>
        <nav className="flex-1 px-2 py-2">
          {options.map((o) => (
            <RailButton
              key={o.key}
              active={active === o.key}
              onClick={() => navigate(`/portal/deals/${dealId}/${o.key}`)}
              title={o.label}
              subtitle={o.sub}
            />
          ))}
        </nav>
      </aside>

      <section key={`${dealId}-${active}`} className="flex flex-1 flex-col overflow-hidden">
        {active === "chat" ? (
          <PortalChat dealId={dealId} />
        ) : active === "data-room" ? (
          <div className="animate-fade-in flex-1 overflow-y-auto p-6">
            <DataRoomView dealId={dealId} />
          </div>
        ) : (
          <Centered>Choose an option.</Centered>
        )}
      </section>
    </div>
  );
}

/** Data room — same folder-rail style as the attorney Documents page. */
function DataRoomView({ dealId }: { dealId: string }) {
  const qc = useQueryClient();
  const [category, setCategory] = useState<DDCategory | null>(null);
  const [preview, setPreview] = useState<PortalUploadDoc | null>(null);
  const [uploadingItem, setUploadingItem] = useState<string | null>(null);

  const { data, isError, error } = useQuery({
    queryKey: ["data-room", dealId],
    queryFn: () => dataRoomView(dealId),
    retry: false,
  });

  const upload = useMutation({
    mutationFn: ({ itemId, file, documentId }: { itemId: string; file: File; documentId?: string }) =>
      portalUpload(dealId, itemId, file, documentId),
    onMutate: ({ itemId }) => setUploadingItem(itemId),
    onSettled: () => {
      setUploadingItem(null);
      qc.invalidateQueries({ queryKey: ["data-room", dealId] });
    },
  });
  const update = useMutation({
    mutationFn: ({ itemId, body }: { itemId: string; body: { note?: string | null; not_applicable?: boolean } }) =>
      portalUpdateRequest(dealId, itemId, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["data-room", dealId] }),
  });

  const folders = useMemo(() => {
    const byCat = new Map<DDCategory, PortalRequest[]>();
    for (const r of data?.requests ?? []) {
      const list = byCat.get(r.category) ?? [];
      list.push(r);
      byCat.set(r.category, list);
    }
    return byCat;
  }, [data]);

  if (isError) return <Centered>{(error as Error).message}</Centered>;
  if (!data) return <Centered>Loading…</Centered>;

  const categories = [...folders.keys()];
  const active = category ?? categories[0] ?? null;
  const docsByItem = (itemId: string) => data.uploads.filter((u) => u.dd_item_id === itemId);

  return (
    <div>
      <div className="mb-4">
        <div className="eyebrow text-brass-500">Data room</div>
        <p className="text-sm text-ink-700/55">Upload responsive documents by topic.</p>
      </div>

      {categories.length === 0 ? (
        <p className="text-ink-700/60">No document requests yet.</p>
      ) : (
        <div className="flex gap-6">
          <aside className="w-48 shrink-0">
            <div className="eyebrow mb-2 text-brass-500">Folders</div>
            <nav className="space-y-0.5">
              {categories.map((cat) => {
                const reqs = folders.get(cat)!;
                const done = reqs.filter((r) => docsByItem(r.id).length || r.not_applicable).length;
                return (
                  <RailButton
                    key={cat}
                    active={active === cat}
                    onClick={() => setCategory(cat)}
                    title={CATEGORY_LABELS[cat]}
                    badge={`${done}/${reqs.length}`}
                  />
                );
              })}
            </nav>
          </aside>

          <section className="min-w-0 flex-1 space-y-3">
            {active &&
              folders.get(active)!.map((r) => (
                <RequestCard
                  key={r.id}
                  r={r}
                  uploads={docsByItem(r.id)}
                  uploading={uploadingItem === r.id}
                  savingNa={update.isPending && update.variables?.itemId === r.id}
                  onUpload={(f) => upload.mutate({ itemId: r.id, file: f })}
                  onPreview={(u) => setPreview(u)}
                  onUpdate={(body) => update.mutate({ itemId: r.id, body })}
                />
              ))}
          </section>
        </div>
      )}

      {preview && (
        <PortalDocPreview
          dealId={dealId}
          doc={preview}
          busy={uploadingItem === preview.dd_item_id}
          onUploadVersion={(f) =>
            preview.dd_item_id &&
            upload.mutate({ itemId: preview.dd_item_id, file: f, documentId: preview.document_id })
          }
          onClose={() => setPreview(null)}
        />
      )}
    </div>
  );
}

/** One request in the data room: upload responsive docs, add a note, or mark N/A. */
function RequestCard({
  r,
  uploads,
  uploading,
  savingNa,
  onUpload,
  onPreview,
  onUpdate,
}: {
  r: PortalRequest;
  uploads: PortalUploadDoc[];
  uploading: boolean;
  savingNa: boolean;
  onUpload: (file: File) => void;
  onPreview: (u: PortalUploadDoc) => void;
  onUpdate: (body: { note?: string | null; not_applicable?: boolean }) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(r.uploader_note ?? "");
  const na = r.not_applicable;

  return (
    <div
      className={`rounded-xl border border-ink-900/10 bg-white p-4 shadow-sm transition ${na ? "opacity-60" : ""}`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className={`font-medium text-ink-900 ${na ? "line-through" : ""}`}>{r.title}</span>
            {na && (
              <span className="rounded-full bg-ink-900/10 px-2 py-0.5 text-[0.65rem] uppercase tracking-wide text-ink-700/60">
                N/A
              </span>
            )}
          </div>
          {r.description && <p className="text-sm text-ink-700/55">{r.description}</p>}
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <button
            onClick={() => onUpdate({ not_applicable: !na })}
            disabled={savingNa}
            className="rounded-lg border border-ink-900/15 px-2.5 py-1.5 text-xs text-ink-700/70 transition hover:bg-paper-100 disabled:opacity-50"
          >
            {na ? "Mark applicable" : "Mark N/A"}
          </button>
          {!na && (
            <UploadButton onPick={onUpload} busy={uploading} label="Upload" className="shrink-0" />
          )}
        </div>
      </div>

      {/* Note */}
      <div className="mt-2">
        {editing ? (
          <div className="space-y-2">
            <textarea
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              rows={2}
              placeholder="Add a note for the attorney (e.g. provided under separate cover, or why this doesn't apply)…"
              className="w-full rounded-lg border border-ink-900/15 px-3 py-2 text-sm focus:border-accent-400 focus:outline-none"
            />
            <div className="flex justify-end gap-2">
              <button
                onClick={() => {
                  setDraft(r.uploader_note ?? "");
                  setEditing(false);
                }}
                className="rounded-lg px-2.5 py-1 text-xs text-ink-700/60 hover:bg-paper-100"
              >
                Cancel
              </button>
              <button
                onClick={() => {
                  onUpdate({ note: draft });
                  setEditing(false);
                }}
                className="rounded-lg bg-accent-600 px-3 py-1 text-xs font-medium text-white hover:bg-accent-700"
              >
                Save note
              </button>
            </div>
          </div>
        ) : r.uploader_note ? (
          <div className="rounded-lg bg-paper-100/70 px-3 py-2 text-sm text-ink-700/80">
            <span className="text-ink-900">{r.uploader_note}</span>
            <button
              onClick={() => setEditing(true)}
              className="ml-2 text-xs text-accent-600 hover:underline"
            >
              Edit
            </button>
          </div>
        ) : (
          <button onClick={() => setEditing(true)} className="text-xs text-accent-600 hover:underline">
            + Add note
          </button>
        )}
      </div>

      {uploads.length > 0 && (
        <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
          {uploads.map((u) => (
            <DocumentThumbnail
              key={u.document_id}
              title={u.filename}
              filename={u.filename}
              contentType={u.content_type}
              versionCount={u.version_count}
              lastAt={u.created_at}
              onClick={() => onPreview(u)}
            />
          ))}
        </div>
      )}
    </div>
  );
}

/** Loads a data-room document's versions then opens the shared preview, with an
 *  "upload new version" action that targets exactly this document. */
function PortalDocPreview({
  dealId,
  doc,
  busy,
  onUploadVersion,
  onClose,
}: {
  dealId: string;
  doc: PortalUploadDoc;
  busy: boolean;
  onUploadVersion: (file: File) => void;
  onClose: () => void;
}) {
  const { data: versions } = useQuery({
    queryKey: ["portal-versions", doc.document_id, doc.version_count],
    queryFn: () => portalVersions(dealId, doc.document_id),
  });
  if (!versions) return null;

  const adapter: PreviewAdapter = {
    title: doc.filename,
    versions: versions as Version[],
    fetchBytes: (vid) => portalFileBlob(dealId, vid),
    fetchRedline: (toId, fromId): Promise<Redline> =>
      portalRedline(dealId, doc.document_id, toId, fromId),
  };

  return (
    <DocumentPreview
      adapter={adapter}
      onClose={onClose}
      headerActions={
        doc.dd_item_id ? (
          <UploadButton onPick={onUploadVersion} busy={busy} variant="ghost" label="+ New version" />
        ) : undefined
      }
    />
  );
}

const CHAT_EXAMPLES = [
  "What's the current status of the deal?",
  "What does this document mean in plain terms?",
  "What are the next steps for me?",
];

/** The client chatbot — multiple conversations with a conversation rail; a fresh
 *  conversation is only persisted once a question is actually asked. */
function PortalChat({ dealId }: { dealId: string }) {
  const qc = useQueryClient();
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [creating, setCreating] = useState(false);
  const initedRef = useRef(false);

  const { data: sessions } = useQuery({
    queryKey: ["chat-sessions", dealId],
    queryFn: () => portalChatSessions(dealId),
    retry: false,
  });
  useEffect(() => {
    if (initedRef.current || !sessions) return;
    initedRef.current = true;
    if (sessions.length) setSessionId(sessions[0].id);
  }, [sessions]);

  const { data: messages } = useQuery({
    queryKey: ["chat-msgs", sessionId],
    enabled: !!sessionId,
    queryFn: () => portalChatHistory(dealId, sessionId!),
  });

  const send = useMutation({
    mutationFn: ({ sid, content }: { sid: string; content: string }) =>
      portalChatSend(dealId, sid, content),
    onSuccess: (_d, { sid }) => qc.invalidateQueries({ queryKey: ["chat-msgs", sid] }),
  });

  const del = useMutation({
    mutationFn: (id: string) => portalDeleteSession(dealId, id),
    onSuccess: (_d, id) => {
      qc.invalidateQueries({ queryKey: ["chat-sessions", dealId] });
      setSessionId((prev) => (prev === id ? null : prev));
    },
  });

  const busy = send.isPending || creating;

  async function submit(prefill?: string) {
    const q = (prefill ?? text).trim();
    if (!q || busy) return;
    setText("");
    let sid = sessionId;
    if (!sid) {
      setCreating(true);
      try {
        const s = await portalCreateSession(dealId, q.length > 48 ? `${q.slice(0, 48)}…` : q);
        sid = s.id;
        setSessionId(sid);
        qc.invalidateQueries({ queryKey: ["chat-sessions", dealId] });
      } finally {
        setCreating(false);
      }
    }
    send.mutate({ sid, content: q });
  }

  const empty = !sessionId;

  const promptBox = (
    <div className="rounded-2xl border border-ink-900/15 bg-white p-2 text-left shadow-lg shadow-ink-900/5 transition focus-within:border-accent-400 focus-within:ring-2 focus-within:ring-accent-500/15">
      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            submit();
          }
        }}
        placeholder="Ask about your deal…  (Enter to send, Shift+Enter for newline)"
        rows={2}
        className="w-full resize-none bg-transparent px-3 py-2 text-sm focus:outline-none"
      />
      <div className="flex justify-end px-1">
        <button
          onClick={() => submit()}
          disabled={busy}
          className="rounded-xl bg-accent-600 px-5 py-1.5 text-sm font-medium text-white shadow-sm transition hover:bg-accent-700 active:scale-[0.97] disabled:opacity-50"
        >
          {busy ? "…" : "Ask"}
        </button>
      </div>
    </div>
  );

  return (
    <div className="flex h-full">
      <ConversationRail
        items={sessions ?? []}
        activeId={sessionId}
        onSelect={setSessionId}
        onNew={() => setSessionId(null)}
        onDelete={(id) => del.mutate(id)}
      />
      <div className="flex h-full min-w-0 flex-1 flex-col">
        {empty ? (
          <div className="flex flex-1 flex-col items-center justify-center px-6">
            <div className="animate-slide-up w-full max-w-2xl text-center">
              <div className="eyebrow mb-3 text-brass-500">Deal chat</div>
              <h1 className="font-serif text-4xl font-semibold leading-tight text-ink-900">
                Ask about your deal
              </h1>
              <p className="mt-3 text-sm text-ink-700/60">
                Answers cover your deal's status and documents. Anything that needs legal advice is
                routed to your attorney.
              </p>
              <div className="mt-6">{promptBox}</div>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {CHAT_EXAMPLES.map((ex) => (
                  <button
                    key={ex}
                    onClick={() => submit(ex)}
                    disabled={busy}
                    className="rounded-full border border-ink-900/10 bg-white px-3 py-1.5 text-xs text-ink-700/70 transition hover:border-accent-300 hover:text-accent-700 disabled:opacity-50"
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
              <div className="mx-auto max-w-2xl space-y-3">
                {messages?.map((m) =>
                  m.role === "client" ? (
                    <div key={m.id} className="flex justify-end">
                      <div className="max-w-[85%] rounded-2xl bg-accent-600 px-4 py-2 text-sm text-white shadow-sm">
                        {m.content}
                      </div>
                    </div>
                  ) : (
                    <div key={m.id} className="max-w-[85%] rounded-2xl border border-ink-900/10 bg-white px-4 py-3 text-sm shadow-sm">
                      {m.status === "pending_review" ? (
                        <span className="italic text-ink-700/45">
                          Your attorney is reviewing this response and will get back to you.
                        </span>
                      ) : (
                        <span className="whitespace-pre-wrap">{m.content}</span>
                      )}
                    </div>
                  ),
                )}
                {send.isPending && <p className="animate-pulse text-sm text-ink-700/45">Thinking…</p>}
              </div>
            </div>
            <div className="px-6 pb-6">
              <div className="mx-auto max-w-2xl">{promptBox}</div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
