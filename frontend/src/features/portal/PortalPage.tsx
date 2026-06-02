import { useEffect, useRef, useState } from "react";
import { Navigate, useLocation, useMatch, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { Redline, Version } from "../../lib/api";
import {
  portalAccess,
  portalChatHistory,
  portalChatSend,
  portalChatSessions,
  portalCreateSession,
  portalDeleteSession,
  portalFileBlob,
  portalRedline,
  portalRequestView,
  portalUpload,
  portalVersions,
  type PortalUpload as PortalUploadDoc,
} from "../../lib/portalApi";
import { ChatMarkdown } from "../../components/ChatMarkdown";
import { ConversationRail } from "../../components/ConversationRail";
import { EmptyState, EmptyIcons, LineIcon } from "../../components/EmptyState";
import { DocumentPreview, type PreviewAdapter } from "../../components/DocumentPreview";
import { DocumentThumbnail } from "../../components/DocumentThumbnail";
import { RailButton, Sidebar, SidebarHeader } from "../../components/Sidebar";
import { UploadButton } from "../../components/UploadButton";
import { useFileDrop } from "../../lib/useFileDrop";
import type { PortalItem } from "../../lib/portalApi";

function Centered({ children }: { children: React.ReactNode }) {
  return <div className="flex flex-1 items-center justify-center py-20 text-sm text-ink-700/50">{children}</div>;
}

interface DealAccess {
  deal_id: string;
  deal_name: string;
  hasChat: boolean;
  requests: { id: string; name: string }[];
}

function useDealAccess() {
  const q = useQuery({ queryKey: ["portal-access"], queryFn: portalAccess, retry: false });
  const byDeal = new Map<string, DealAccess>();
  for (const i of q.data?.items ?? []) {
    const d = byDeal.get(i.deal_id) ?? {
      deal_id: i.deal_id,
      deal_name: i.deal_name,
      hasChat: false,
      requests: [],
    };
    if (i.role === "client") d.hasChat = true;
    if (i.role === "data_room_uploader" && i.request_id)
      d.requests.push({ id: i.request_id, name: i.request_name ?? "Request" });
    byDeal.set(i.deal_id, d);
  }
  return { ...q, deals: [...byDeal.values()], email: q.data?.email };
}

/** Left rail: the deals this signed-in email can reach. */
export function PortalDealsSidebar() {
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
        {deals.map((d) => {
          const bits = [
            d.requests.length && `${d.requests.length} request${d.requests.length === 1 ? "" : "s"}`,
            d.hasChat && "Chat",
          ].filter(Boolean) as string[];
          return (
            <RailButton
              key={d.deal_id}
              active={d.deal_id === dealId}
              onClick={() => navigate(`/portal/deals/${d.deal_id}`)}
              serif
              title={d.deal_name}
              subtitle={bits.join(" · ")}
            />
          );
        })}
      </nav>
    </Sidebar>
  );
}

export function PortalEmptyState() {
  return (
    <EmptyState
      tall
      icon={<LineIcon>{EmptyIcons.inbox}</LineIcon>}
      eyebrow="Deal portal"
      title="Select a deal"
      description="Choose a deal on the left to view its data room or chat about it."
    />
  );
}

/** Middle rail (the deal's requests + chat) and the chosen section's content. */
export function PortalWorkspace() {
  const { dealId = "", requestId } = useParams();
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { deals, isLoading, isError, error } = useDealAccess();

  if (isLoading) return <Centered>Loading…</Centered>;
  if (isError) return <Centered>{(error as Error).message}</Centered>;

  const deal = deals.find((d) => d.deal_id === dealId);
  if (!deal) return <Centered>You don't have access to this deal.</Centered>;

  const isChat = pathname.endsWith("/chat");
  const options = [
    ...deal.requests.map((r) => ({ key: `requests/${r.id}`, id: r.id, label: r.name, sub: "Data room" })),
    ...(deal.hasChat ? [{ key: "chat", id: null, label: "Chat", sub: "Ask about your deal" }] : []),
  ];

  if (!requestId && !isChat && options[0]) {
    return <Navigate to={`/portal/deals/${dealId}/${options[0].key}`} replace />;
  }
  const activeKey = isChat ? "chat" : requestId ? `requests/${requestId}` : null;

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
              active={activeKey === o.key}
              onClick={() => navigate(`/portal/deals/${dealId}/${o.key}`)}
              title={o.label}
              subtitle={o.sub}
            />
          ))}
        </nav>
      </aside>

      <section key={activeKey ?? "none"} className="flex flex-1 flex-col overflow-hidden">
        {isChat ? (
          <PortalChat dealId={dealId} />
        ) : requestId ? (
          <div className="animate-fade-in flex-1 overflow-y-auto p-6">
            <RequestDataRoom dealId={dealId} requestId={requestId} />
          </div>
        ) : (
          <EmptyState
            tall
            icon={<LineIcon>{EmptyIcons.inbox}</LineIcon>}
            eyebrow="Deal portal"
            title="Nothing shared yet"
            description="There's nothing to show on this deal right now. Your attorney will share requests or open a chat when they're ready."
          />
        )}
      </section>
    </div>
  );
}

/** A request's data room: its items + this uploader's uploads, with upload + preview. */
function RequestDataRoom({ dealId, requestId }: { dealId: string; requestId: string }) {
  const qc = useQueryClient();
  const [preview, setPreview] = useState<PortalUploadDoc | null>(null);
  const [uploadingItem, setUploadingItem] = useState<string | null>(null);
  const key = ["request-view", dealId, requestId];

  const { data, isError, error } = useQuery({
    queryKey: key,
    queryFn: () => portalRequestView(dealId, requestId),
    retry: false,
  });

  const upload = useMutation({
    mutationFn: ({ itemId, file, documentId }: { itemId: string; file: File; documentId?: string }) =>
      portalUpload(dealId, requestId, itemId, file, documentId),
    onMutate: ({ itemId }) => setUploadingItem(itemId),
    onSettled: () => {
      setUploadingItem(null);
      qc.invalidateQueries({ queryKey: key });
    },
  });

  if (isError) return <Centered>{(error as Error).message}</Centered>;
  if (!data) return <Centered>Loading…</Centered>;

  const docsByItem = (itemId: string) => data.uploads.filter((u) => u.item_id === itemId);

  return (
    <div>
      <div className="mb-4">
        <div className="eyebrow text-brass-500">Data room</div>
        <h1 className="font-serif text-2xl text-ink-900">{data.request_name}</h1>
        <p className="text-sm text-ink-700/55">Upload the requested documents.</p>
      </div>

      <div className="space-y-3">
        {data.items.length === 0 && (
          <EmptyState
            icon={<LineIcon>{EmptyIcons.request}</LineIcon>}
            eyebrow="Data room"
            title="No documents requested yet"
            description="When your attorney adds items to this request, they'll appear here for you to upload."
          />
        )}
        {data.items.map((item) => (
          <RequestItemCard
            key={item.id}
            item={item}
            uploads={docsByItem(item.id)}
            busy={uploadingItem === item.id}
            onUpload={(f) => upload.mutate({ itemId: item.id, file: f })}
            onPreview={setPreview}
          />
        ))}
      </div>

      {preview && (
        <PortalDocPreview
          dealId={dealId}
          requestId={requestId}
          doc={preview}
          busy={uploadingItem === preview.item_id}
          onUploadVersion={(f) =>
            preview.item_id &&
            upload.mutate({ itemId: preview.item_id, file: f, documentId: preview.document_id })
          }
          onClose={() => setPreview(null)}
        />
      )}
    </div>
  );
}

/** One request item: upload (click or drag-drop) + its uploaded documents. */
function RequestItemCard({
  item,
  uploads,
  busy,
  onUpload,
  onPreview,
}: {
  item: PortalItem;
  uploads: PortalUploadDoc[];
  busy: boolean;
  onUpload: (file: File) => void;
  onPreview: (u: PortalUploadDoc) => void;
}) {
  const drop = useFileDrop((files) => files.forEach(onUpload));
  return (
    <div
      {...drop.handlers}
      className={`rounded-xl border bg-white p-4 shadow-sm transition ${
        drop.dragging ? "border-accent-400 ring-2 ring-accent-400/40" : "border-ink-900/10"
      }`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="font-medium text-ink-900">{item.title}</div>
          {item.description && <p className="text-sm text-ink-700/55">{item.description}</p>}
        </div>
        <UploadButton onPick={onUpload} busy={busy} label="Upload" className="shrink-0" />
      </div>
      {drop.dragging ? (
        <div className="mt-3 rounded-lg border-2 border-dashed border-accent-300 bg-accent-50/50 py-4 text-center text-sm font-medium text-accent-700">
          Drop to upload
        </div>
      ) : (
        uploads.length > 0 && (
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
        )
      )}
    </div>
  );
}

function PortalDocPreview({
  dealId,
  requestId,
  doc,
  busy,
  onUploadVersion,
  onClose,
}: {
  dealId: string;
  requestId: string;
  doc: PortalUploadDoc;
  busy: boolean;
  onUploadVersion: (file: File) => void;
  onClose: () => void;
}) {
  const { data: versions } = useQuery({
    queryKey: ["portal-versions", requestId, doc.document_id, doc.version_count],
    queryFn: () => portalVersions(dealId, requestId, doc.document_id),
  });
  if (!versions) return null;

  const adapter: PreviewAdapter = {
    title: doc.filename,
    versions: versions as Version[],
    fetchBytes: (vid) => portalFileBlob(dealId, requestId, vid),
    fetchRedline: (toId, fromId): Promise<Redline> =>
      portalRedline(dealId, requestId, doc.document_id, toId, fromId),
  };

  return (
    <DocumentPreview
      adapter={adapter}
      onClose={onClose}
      headerActions={
        doc.item_id ? (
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

/** The client chatbot — multiple conversations, persisted only on first message. */
function PortalChat({ dealId }: { dealId: string }) {
  const qc = useQueryClient();
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [creating, setCreating] = useState(false);
  const [pending, setPending] = useState<string | null>(null);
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

  const del = useMutation({
    mutationFn: (id: string) => portalDeleteSession(dealId, id),
    onSuccess: (_d, id) => {
      qc.invalidateQueries({ queryKey: ["chat-sessions", dealId] });
      setSessionId((prev) => (prev === id ? null : prev));
    },
  });
  const { data: messages } = useQuery({
    queryKey: ["chat-msgs", sessionId],
    enabled: !!sessionId,
    queryFn: () => portalChatHistory(dealId, sessionId!),
  });
  const send = useMutation({
    mutationFn: ({ sid, content }: { sid: string; content: string }) =>
      portalChatSend(dealId, sid, content),
    onSuccess: async (_d, { sid }) => {
      await qc.invalidateQueries({ queryKey: ["chat-msgs", sid] });
      setPending(null);
    },
    onError: () => setPending(null),
  });

  const busy = send.isPending || creating;

  async function submit(prefill?: string) {
    const q = (prefill ?? text).trim();
    if (!q || busy) return;
    setText("");
    setPending(q); // optimistic — show the question immediately
    let sid = sessionId;
    if (!sid) {
      setCreating(true);
      try {
        const s = await portalCreateSession(dealId, q.length > 48 ? `${q.slice(0, 48)}…` : q);
        sid = s.id;
        setSessionId(sid);
        qc.invalidateQueries({ queryKey: ["chat-sessions", dealId] });
      } catch {
        setPending(null);
        return;
      } finally {
        setCreating(false);
      }
    }
    send.mutate({ sid, content: q });
  }

  const empty = !sessionId && !pending;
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
                        <ChatMarkdown content={m.content} />
                      )}
                    </div>
                  ),
                )}
                {pending && (
                  <>
                    <div className="flex justify-end">
                      <div className="max-w-[85%] rounded-2xl bg-accent-600 px-4 py-2 text-sm text-white shadow-sm">
                        {pending}
                      </div>
                    </div>
                    <div className="inline-flex items-center gap-1 rounded-2xl border border-ink-900/10 bg-white px-4 py-3 shadow-sm">
                      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-ink-700/40 [animation-delay:-0.2s]" />
                      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-ink-700/40 [animation-delay:-0.1s]" />
                      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-ink-700/40" />
                    </div>
                  </>
                )}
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
