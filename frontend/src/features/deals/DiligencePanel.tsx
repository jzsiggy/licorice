import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  CATEGORY_LABELS,
  type Candidate,
  type DDCategory,
  type DDItem,
  type DDStatus,
  type Document,
  type Finding,
  type Grant,
  type Severity,
} from "../../lib/api";
import { Button, Input } from "../../components/ui";
import { DealDocumentPreview } from "../../components/DealDocumentPreview";
import { DocumentThumbnail } from "../../components/DocumentThumbnail";
import { RailButton } from "../../components/Sidebar";

const OVERVIEW_KEY = "__overview__";
const ACCESS_KEY = "__access__";

const SEV_STYLE: Record<Severity, string> = {
  critical: "bg-red-100 text-red-700",
  high: "bg-orange-100 text-orange-700",
  medium: "bg-amber-100 text-amber-700",
  low: "bg-slate-100 text-slate-600",
};
const STATUS_LABEL: Record<DDStatus, string> = {
  open: "open",
  in_review: "in review",
  satisfied: "satisfied",
  flagged: "flagged",
};

interface PreviewTarget {
  documentId: string;
  title: string;
  versionId?: string;
}

export function DiligencePanel({ dealId }: { dealId: string }) {
  const qc = useQueryClient();
  const [selected, setSelected] = useState<string>(OVERVIEW_KEY);
  const [openCats, setOpenCats] = useState<Set<string>>(new Set());
  const [adding, setAdding] = useState(false);
  const [preview, setPreview] = useState<PreviewTarget | null>(null);

  const { data: items } = useQuery({
    queryKey: ["dd-items", dealId],
    queryFn: () => api<DDItem[]>(`/deals/${dealId}/dd/items`),
  });
  const { data: documents } = useQuery({
    queryKey: ["documents", dealId],
    queryFn: () => api<Document[]>(`/deals/${dealId}/documents`),
  });
  const { data: candidates } = useQuery({
    queryKey: ["dd-candidates", dealId],
    queryFn: () => api<Candidate[]>(`/deals/${dealId}/dd/candidates`),
  });
  const { data: findings } = useQuery({
    queryKey: ["dd-findings", dealId],
    queryFn: () => api<Finding[]>(`/deals/${dealId}/dd/findings`),
  });

  const docsById = useMemo(() => {
    const m = new Map<string, Document>();
    for (const d of documents ?? []) m.set(d.id, d);
    return m;
  }, [documents]);

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ["dd-items", dealId] });
    qc.invalidateQueries({ queryKey: ["dd-candidates", dealId] });
    qc.invalidateQueries({ queryKey: ["dd-findings", dealId] });
  };

  const generate = useMutation({
    mutationFn: () => api(`/deals/${dealId}/dd/generate-checklist`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["dd-items", dealId] }),
  });
  const setStatus = useMutation({
    mutationFn: ({ id, status }: { id: string; status: DDStatus }) =>
      api(`/deals/${dealId}/dd/items/${id}`, { method: "PATCH", body: JSON.stringify({ status }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["dd-items", dealId] }),
  });
  const remove = useMutation({
    mutationFn: (id: string) => api(`/deals/${dealId}/dd/items/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["dd-items", dealId] });
      setSelected(OVERVIEW_KEY);
    },
  });
  const accept = useMutation({
    mutationFn: (id: string) =>
      api(`/deals/${dealId}/dd/candidates/${id}/accept`, { method: "POST", body: "{}" }),
    onSuccess: invalidate,
  });
  const dismiss = useMutation({
    mutationFn: (id: string) =>
      api(`/deals/${dealId}/dd/candidates/${id}/dismiss`, { method: "POST" }),
    onSuccess: invalidate,
  });
  const create = useMutation({
    mutationFn: (body: { category: DDCategory; title: string; description: string | null }) =>
      api<DDItem>(`/deals/${dealId}/dd/items`, { method: "POST", body: JSON.stringify(body) }),
    onSuccess: (item) => {
      qc.invalidateQueries({ queryKey: ["dd-items", dealId] });
      setOpenCats((p) => new Set(p).add(item.category));
      setSelected(item.id);
      setAdding(false);
    },
  });

  const byCategory = useMemo(() => {
    const acc: Record<string, DDItem[]> = {};
    for (const i of items ?? []) (acc[i.category] ??= []).push(i);
    return acc;
  }, [items]);

  const pendingTotal = candidates?.length ?? 0;
  const activeItem = items?.find((i) => i.id === selected) ?? null;

  function openDoc(documentId: string, versionId?: string) {
    const title = docsById.get(documentId)?.title ?? "Document";
    setPreview({ documentId, title, versionId });
  }

  return (
    <div className="flex gap-6">
      {/* Rail: overview, access, then categories → request items */}
      <aside className="w-60 shrink-0">
        <div className="mb-2 flex items-center justify-between px-1">
          <span className="eyebrow text-brass-500">Due diligence</span>
        </div>
        <nav className="space-y-0.5">
          <RailButton
            active={selected === OVERVIEW_KEY}
            onClick={() => setSelected(OVERVIEW_KEY)}
            title="Findings overview"
            badge={pendingTotal > 0 ? pendingTotal : undefined}
          />
          <RailButton
            active={selected === ACCESS_KEY}
            onClick={() => setSelected(ACCESS_KEY)}
            title="Data room access"
          />
        </nav>

        {Object.entries(byCategory).map(([cat, catItems]) => {
          const open = openCats.has(cat);
          const pending = catItems.reduce((n, i) => n + i.pending_candidates, 0);
          return (
            <div key={cat} className="mt-3">
              <button
                onClick={() =>
                  setOpenCats((prev) => {
                    const next = new Set(prev);
                    next.has(cat) ? next.delete(cat) : next.add(cat);
                    return next;
                  })
                }
                className="flex w-full items-center justify-between gap-2 rounded-lg px-1 py-1 text-[0.7rem] font-semibold uppercase tracking-wide text-ink-700/40 transition hover:text-ink-700/70"
              >
                <span className="flex min-w-0 items-center gap-1.5">
                  <span className={`inline-block transition-transform ${open ? "rotate-90" : ""}`}>›</span>
                  <span className="truncate">{CATEGORY_LABELS[cat as DDCategory]}</span>
                </span>
                <span className="flex shrink-0 items-center gap-1.5">
                  {pending > 0 && (
                    <span className="rounded-full bg-amber-100 px-1.5 text-amber-700">{pending}</span>
                  )}
                  <span className="text-ink-700/30">{catItems.length}</span>
                </span>
              </button>
              {open && (
                <nav className="mt-0.5 space-y-0.5">
                  {catItems.map((i) => {
                    const docCount = new Set(i.documents.map((d) => d.document_id)).size;
                    const subtitle = i.not_applicable
                      ? "Marked N/A"
                      : `${docCount} doc${docCount === 1 ? "" : "s"} · ${STATUS_LABEL[i.status]}`;
                    return (
                      <RailButton
                        key={i.id}
                        active={selected === i.id}
                        onClick={() => setSelected(i.id)}
                        title={i.title}
                        subtitle={subtitle}
                        badge={i.pending_candidates > 0 ? i.pending_candidates : undefined}
                      />
                    );
                  })}
                </nav>
              )}
            </div>
          );
        })}

        {(items?.length ?? 0) === 0 && (
          <button
            onClick={() => generate.mutate()}
            disabled={generate.isPending}
            className="mt-3 w-full rounded-lg border border-dashed border-ink-900/15 px-3 py-2 text-sm text-ink-700/60 transition hover:border-accent-300 hover:text-accent-700 disabled:opacity-50"
          >
            {generate.isPending ? "Generating…" : "Generate starter checklist"}
          </button>
        )}
        <button
          onClick={() => setAdding(true)}
          className="mt-2 w-full rounded-lg border border-dashed border-ink-900/15 px-3 py-2 text-sm text-ink-700/60 transition hover:border-accent-300 hover:text-accent-700"
        >
          + Add request
        </button>
      </aside>

      {/* Detail */}
      <section className="min-w-0 flex-1">
        {selected === OVERVIEW_KEY ? (
          <FindingsOverview
            items={items ?? []}
            docsById={docsById}
            candidates={candidates ?? []}
            findings={findings ?? []}
            onAccept={(id) => accept.mutate(id)}
            onDismiss={(id) => dismiss.mutate(id)}
            onOpenDoc={openDoc}
          />
        ) : selected === ACCESS_KEY ? (
          <DataRoomAccess dealId={dealId} />
        ) : activeItem ? (
          <ItemDetail
            item={activeItem}
            docsById={docsById}
            candidates={(candidates ?? []).filter((c) => c.dd_item_id === activeItem.id)}
            findings={(findings ?? []).filter((f) => f.dd_item_id === activeItem.id)}
            onStatus={(status) => setStatus.mutate({ id: activeItem.id, status })}
            onDelete={() => remove.mutate(activeItem.id)}
            onAccept={(id) => accept.mutate(id)}
            onDismiss={(id) => dismiss.mutate(id)}
            onOpenDoc={openDoc}
          />
        ) : (
          <p className="text-sm text-ink-700/50">
            {items && items.length === 0
              ? "No requests yet — generate a starter checklist on the left."
              : "Select a request on the left."}
          </p>
        )}
      </section>

      {preview && (
        <DealDocumentPreview
          dealId={dealId}
          documentId={preview.documentId}
          title={preview.title}
          initialVersionId={preview.versionId}
          onClose={() => setPreview(null)}
        />
      )}

      {adding && (
        <AddRequestModal
          busy={create.isPending}
          onClose={() => setAdding(false)}
          onCreate={(body) => create.mutate(body)}
        />
      )}
    </div>
  );
}

function AddRequestModal({
  onCreate,
  onClose,
  busy,
}: {
  onCreate: (body: { category: DDCategory; title: string; description: string | null }) => void;
  onClose: () => void;
  busy: boolean;
}) {
  const [category, setCategory] = useState<DDCategory>("corporate");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");

  return (
    <div
      className="animate-fade-in fixed inset-0 z-50 flex items-center justify-center bg-ink-900/40 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="animate-slide-up w-full max-w-md space-y-3 rounded-2xl bg-white p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <h2 className="font-serif text-lg text-accent-900">Add a request</h2>
        <label className="block space-y-1">
          <span className="text-xs font-medium text-ink-700/60">Category</span>
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value as DDCategory)}
            className="w-full rounded-lg border border-ink-900/15 bg-white px-2 py-1.5 text-sm"
          >
            {(Object.keys(CATEGORY_LABELS) as DDCategory[]).map((c) => (
              <option key={c} value={c}>
                {CATEGORY_LABELS[c]}
              </option>
            ))}
          </select>
        </label>
        <label className="block space-y-1">
          <span className="text-xs font-medium text-ink-700/60">Title</span>
          <Input
            placeholder="e.g. Cap table"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
        </label>
        <label className="block space-y-1">
          <span className="text-xs font-medium text-ink-700/60">Description (optional)</span>
          <textarea
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            rows={3}
            className="w-full rounded-lg border border-ink-900/15 px-3 py-2 text-sm focus:border-accent-500 focus:outline-none"
          />
        </label>
        <div className="flex justify-end gap-2 pt-1">
          <button onClick={onClose} className="rounded-lg px-3 py-1.5 text-sm text-ink-700/70 hover:bg-paper-100">
            Cancel
          </button>
          <Button
            onClick={() => title.trim() && onCreate({ category, title: title.trim(), description: description.trim() || null })}
            disabled={busy || !title.trim()}
          >
            {busy ? "Adding…" : "Add request"}
          </Button>
        </div>
      </div>
    </div>
  );
}

function SevTag({ sev }: { sev: Severity }) {
  return <span className={`rounded-full px-2 py-0.5 text-xs ${SEV_STYLE[sev]}`}>{sev}</span>;
}

function fileLabel(docsById: Map<string, Document>, documentId: string): string | undefined {
  const d = docsById.get(documentId);
  return d?.latest_filename ?? d?.title ?? undefined;
}

function ItemDetail({
  item,
  docsById,
  candidates,
  findings,
  onStatus,
  onDelete,
  onAccept,
  onDismiss,
  onOpenDoc,
}: {
  item: DDItem;
  docsById: Map<string, Document>;
  candidates: Candidate[];
  findings: Finding[];
  onStatus: (s: DDStatus) => void;
  onDelete: () => void;
  onAccept: (id: string) => void;
  onDismiss: (id: string) => void;
  onOpenDoc: (documentId: string, versionId?: string) => void;
}) {
  const docIds = [...new Set(item.documents.map((d) => d.document_id))];

  return (
    <div className="space-y-6">
      <div>
        <div className="eyebrow text-brass-500">{CATEGORY_LABELS[item.category]}</div>
        <div className="flex items-start justify-between gap-3">
          <h1 className="font-serif text-2xl text-accent-900">{item.title}</h1>
          <div className="flex shrink-0 items-center gap-2">
            <select
              value={item.status}
              onChange={(e) => onStatus(e.target.value as DDStatus)}
              className="rounded-lg border border-ink-900/15 bg-white px-2 py-1 text-xs"
            >
              <option value="open">open</option>
              <option value="in_review">in review</option>
              <option value="satisfied">satisfied</option>
              <option value="flagged">flagged</option>
            </select>
            <button
              onClick={onDelete}
              className="rounded-lg px-2 py-1 text-xs text-ink-700/50 transition hover:bg-paper-100 hover:text-red-600"
              title="Delete request"
            >
              Delete
            </button>
          </div>
        </div>
        {item.description && <p className="mt-1 text-sm text-ink-700/60">{item.description}</p>}
        {item.not_applicable && (
          <span className="mt-2 inline-block rounded-full bg-ink-900/10 px-2 py-0.5 text-xs text-ink-700/70">
            Marked N/A by the other side
          </span>
        )}
        {item.uploader_note && (
          <div className="mt-2 rounded-lg border border-brass-400/30 bg-brass-400/5 p-3">
            <div className="eyebrow mb-1 text-brass-500">Note from the other side</div>
            <p className="text-sm text-ink-900">{item.uploader_note}</p>
          </div>
        )}
      </div>

      <section>
        <h2 className="mb-2 text-sm font-semibold text-ink-900">Documents</h2>
        {docIds.length === 0 ? (
          <p className="text-sm text-ink-700/50">
            Nothing uploaded yet — the other side adds responsive documents through the data room.
          </p>
        ) : (
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-3">
            {docIds.map((id) => {
              const d = docsById.get(id);
              const ref = item.documents.find((r) => r.document_id === id)!;
              return (
                <DocumentThumbnail
                  key={id}
                  title={d?.title ?? ref.title}
                  filename={d?.latest_filename ?? ref.filename}
                  contentType={d?.latest_content_type}
                  versionCount={d?.version_count ?? 1}
                  lastAt={d?.last_version_at}
                  provenance={d?.latest_provenance}
                  onClick={() => onOpenDoc(id)}
                />
              );
            })}
          </div>
        )}
      </section>

      <section>
        <h2 className="mb-2 text-sm font-semibold text-ink-900">
          Findings {candidates.length > 0 && `· ${candidates.length} to review`}
        </h2>
        <div className="space-y-2">
          {candidates.map((c) => (
            <CandidateCard
              key={c.id}
              c={c}
              fileName={c.document_id ? fileLabel(docsById, c.document_id) : undefined}
              onAccept={() => onAccept(c.id)}
              onDismiss={() => onDismiss(c.id)}
              onOpenDoc={onOpenDoc}
            />
          ))}
          {findings.map((f) => (
            <div key={f.id} className="rounded-lg bg-paper-100/60 px-3 py-2 text-sm">
              <div className="flex items-start gap-2">
                <SevTag sev={f.severity} />
                <span className="text-ink-900">{f.note}</span>
              </div>
              {f.document_id && (
                <button
                  onClick={() => onOpenDoc(f.document_id!, f.document_version_id ?? undefined)}
                  className="mt-1 text-xs text-accent-600 hover:underline"
                >
                  📎 {fileLabel(docsById, f.document_id) ?? "View document"}
                </button>
              )}
            </div>
          ))}
          {candidates.length === 0 && findings.length === 0 && (
            <p className="text-sm text-ink-700/50">No findings yet.</p>
          )}
        </div>
      </section>
    </div>
  );
}

function CandidateCard({
  c,
  context,
  fileName,
  onAccept,
  onDismiss,
  onOpenDoc,
}: {
  c: Candidate;
  context?: string;
  fileName?: string;
  onAccept: () => void;
  onDismiss: () => void;
  onOpenDoc: (documentId: string, versionId?: string) => void;
}) {
  return (
    <div className="rounded-lg border border-ink-900/10 bg-white p-3">
      {context && (
        <div className="mb-1 text-[0.7rem] uppercase tracking-wide text-ink-700/40">{context}</div>
      )}
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <SevTag sev={c.severity} />
          <p className="mt-1 text-sm text-ink-900">{c.note}</p>
          {c.location && <p className="text-xs text-ink-700/45">{c.location}</p>}
          {c.document_id && (
            <button
              onClick={() => onOpenDoc(c.document_id!, c.document_version_id ?? undefined)}
              className="mt-1 text-xs text-accent-600 hover:underline"
            >
              📎 {fileName ?? "View document"}
            </button>
          )}
        </div>
        <div className="flex shrink-0 gap-2">
          <Button onClick={onAccept}>Accept</Button>
          <Button variant="ghost" onClick={onDismiss}>
            Dismiss
          </Button>
        </div>
      </div>
    </div>
  );
}

function FindingsOverview({
  items,
  docsById,
  candidates,
  findings,
  onAccept,
  onDismiss,
  onOpenDoc,
}: {
  items: DDItem[];
  docsById: Map<string, Document>;
  candidates: Candidate[];
  findings: Finding[];
  onAccept: (id: string) => void;
  onDismiss: (id: string) => void;
  onOpenDoc: (documentId: string, versionId?: string) => void;
}) {
  const itemsById = useMemo(() => new Map(items.map((i) => [i.id, i])), [items]);
  const contextFor = (itemId: string) => {
    const i = itemsById.get(itemId);
    return i ? `${CATEGORY_LABELS[i.category]} · ${i.title}` : undefined;
  };

  return (
    <div className="space-y-6">
      <h1 className="font-serif text-2xl text-accent-900">Findings overview</h1>

      <section>
        <h2 className="mb-2 text-sm font-semibold text-ink-900">
          AI suggestions to review {candidates.length > 0 && `· ${candidates.length}`}
        </h2>
        <div className="space-y-2">
          {candidates.length === 0 && <p className="text-sm text-ink-700/50">Nothing awaiting review.</p>}
          {candidates.map((c) => (
            <CandidateCard
              key={c.id}
              c={c}
              context={contextFor(c.dd_item_id)}
              fileName={c.document_id ? fileLabel(docsById, c.document_id) : undefined}
              onAccept={() => onAccept(c.id)}
              onDismiss={() => onDismiss(c.id)}
              onOpenDoc={onOpenDoc}
            />
          ))}
        </div>
      </section>

      <section>
        <h2 className="mb-2 text-sm font-semibold text-ink-900">Accepted findings</h2>
        <div className="space-y-2">
          {findings.length === 0 && <p className="text-sm text-ink-700/50">No findings yet.</p>}
          {findings.map((f) => (
            <div key={f.id} className="rounded-lg border border-ink-900/10 bg-white p-3">
              <div className="text-[0.7rem] uppercase tracking-wide text-ink-700/40">
                {CATEGORY_LABELS[f.category]} · {f.item_title}
              </div>
              <div className="mt-1 flex items-start gap-2">
                <SevTag sev={f.severity} />
                <span className="text-sm text-ink-900">{f.note}</span>
              </div>
              {f.document_id && (
                <button
                  onClick={() => onOpenDoc(f.document_id!, f.document_version_id ?? undefined)}
                  className="mt-1 text-xs text-accent-600 hover:underline"
                >
                  📎 {fileLabel(docsById, f.document_id) ?? "View document"}
                </button>
              )}
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

function DataRoomAccess({ dealId }: { dealId: string }) {
  const qc = useQueryClient();
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [copied, setCopied] = useState<string | null>(null);

  const { data: grants } = useQuery({
    queryKey: ["grants", dealId],
    queryFn: () => api<Grant[]>(`/deals/${dealId}/data-room/grants`),
  });
  const create = useMutation({
    mutationFn: () =>
      api<Grant>(`/deals/${dealId}/data-room/grants`, {
        method: "POST",
        body: JSON.stringify({ email, name: name || null }),
      }),
    onSuccess: () => {
      setEmail("");
      setName("");
      qc.invalidateQueries({ queryKey: ["grants", dealId] });
    },
  });
  const revoke = useMutation({
    mutationFn: (id: string) =>
      api(`/deals/${dealId}/data-room/grants/${id}/revoke`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["grants", dealId] }),
  });

  return (
    <div className="space-y-4">
      <div>
        <h1 className="font-serif text-2xl text-accent-900">Data room access</h1>
        <p className="text-sm text-ink-700/60">
          Invite the other side by email. They sign in at the portal with that address and see only
          the requests and their own uploads — never findings or internal analysis.
        </p>
      </div>

      <div className="flex items-end gap-2">
        <Input placeholder="uploader@theotherside.com" value={email} onChange={(e) => setEmail(e.target.value)} />
        <Input placeholder="Name (optional)" value={name} onChange={(e) => setName(e.target.value)} />
        <Button onClick={() => email.trim() && create.mutate()} disabled={create.isPending}>
          Create link
        </Button>
      </div>

      <div className="space-y-1">
        {grants?.length === 0 && <p className="text-sm text-ink-700/50">No access links yet.</p>}
        {grants?.map((g) => (
          <div
            key={g.id}
            className={`flex items-center justify-between rounded-lg border border-ink-900/10 px-3 py-2 text-sm ${g.revoked ? "opacity-50" : ""}`}
          >
            <div className="min-w-0">
              <div className="font-medium">{g.name || g.email}</div>
              <div className="truncate font-mono text-xs text-ink-700/40">{g.portal_url}</div>
            </div>
            <div className="flex shrink-0 gap-2">
              {g.revoked ? (
                <span className="text-xs text-ink-700/40">revoked</span>
              ) : (
                <>
                  <Button
                    variant="ghost"
                    onClick={() => {
                      navigator.clipboard.writeText(g.portal_url);
                      setCopied(g.id);
                      setTimeout(() => setCopied(null), 1500);
                    }}
                  >
                    {copied === g.id ? "Copied!" : "Copy link"}
                  </Button>
                  <Button variant="ghost" onClick={() => revoke.mutate(g.id)}>
                    Revoke
                  </Button>
                </>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
