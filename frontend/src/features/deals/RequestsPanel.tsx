import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  type DocumentRequest,
  type Grant,
  type RequestDoc,
  type RequestItemInput,
} from "../../lib/api";
import { Button, Input } from "../../components/ui";
import { DealDocumentPreview } from "../../components/DealDocumentPreview";
import { DocumentThumbnail } from "../../components/DocumentThumbnail";
import { EmptyState, EmptyIcons, LineIcon } from "../../components/EmptyState";
import { RailButton } from "../../components/Sidebar";

interface PreviewTarget {
  documentId: string;
  title: string;
}

export function RequestsPanel({ dealId }: { dealId: string }) {
  const qc = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [preview, setPreview] = useState<PreviewTarget | null>(null);

  const { data: requests } = useQuery({
    queryKey: ["requests", dealId],
    queryFn: () => api<DocumentRequest[]>(`/deals/${dealId}/requests`),
  });

  const remove = useMutation({
    mutationFn: (id: string) => api(`/deals/${dealId}/requests/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["requests", dealId] });
      qc.invalidateQueries({ queryKey: ["folders", dealId] });
      qc.invalidateQueries({ queryKey: ["documents", dealId] });
      setSelectedId(null);
    },
  });

  const list = requests ?? [];
  const active = list.find((r) => r.id === selectedId) ?? null;

  return (
    <div className="flex min-h-full gap-6">
      {/* Requests rail */}
      <aside className="w-60 shrink-0">
        <div className="eyebrow mb-2 px-1 text-brass-500">Requests</div>
        <nav className="space-y-0.5">
          {list.length === 0 && (
            <p className="px-2 py-3 text-sm leading-relaxed text-ink-700/45">
              No requests yet — create one below.
            </p>
          )}
          {list.map((r) => (
            <RailButton
              key={r.id}
              active={r.id === selectedId}
              onClick={() => setSelectedId(r.id)}
              title={r.name}
              subtitle={`${r.items.length} item${r.items.length === 1 ? "" : "s"}`}
            />
          ))}
        </nav>
        <button
          onClick={() => setAdding(true)}
          className="mt-2 w-full rounded-lg border border-dashed border-ink-900/15 px-3 py-2 text-sm text-ink-700/60 transition hover:border-accent-300 hover:text-accent-700"
        >
          + New request
        </button>
      </aside>

      {/* Detail */}
      <section className="flex min-w-0 flex-1 flex-col">
        {active ? (
          <RequestDetail
            dealId={dealId}
            request={active}
            onDelete={() => remove.mutate(active.id)}
            onOpenDoc={(documentId, title) => setPreview({ documentId, title })}
          />
        ) : list.length === 0 ? (
          <EmptyState
            tall
            icon={<LineIcon>{EmptyIcons.request}</LineIcon>}
            eyebrow="Document requests"
            title="No requests yet"
            description="Create a request to collect documents from a client or counterparty — name it and let AI suggest the checklist, then share an upload link."
            action={<Button onClick={() => setAdding(true)}>+ New request</Button>}
          />
        ) : (
          <EmptyState
            tall
            icon={<LineIcon>{EmptyIcons.request}</LineIcon>}
            eyebrow="Document requests"
            title="Select a request"
            description="Choose a request on the left to see its checklist, uploads, and data-room links."
          />
        )}
      </section>

      {adding && (
        <NewRequestModal
          dealId={dealId}
          onClose={() => setAdding(false)}
          onCreated={(r) => {
            qc.invalidateQueries({ queryKey: ["requests", dealId] });
            qc.invalidateQueries({ queryKey: ["folders", dealId] });
            setSelectedId(r.id);
            setAdding(false);
          }}
        />
      )}

      {preview && (
        <DealDocumentPreview
          dealId={dealId}
          documentId={preview.documentId}
          title={preview.title}
          onClose={() => setPreview(null)}
        />
      )}
    </div>
  );
}

function RequestDetail({
  dealId,
  request,
  onDelete,
  onOpenDoc,
}: {
  dealId: string;
  request: DocumentRequest;
  onDelete: () => void;
  onOpenDoc: (documentId: string, title: string) => void;
}) {
  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-3">
        <h1 className="font-serif text-2xl text-accent-900">{request.name}</h1>
        <button
          onClick={onDelete}
          className="rounded-lg px-2 py-1 text-xs text-ink-700/50 transition hover:bg-paper-100 hover:text-red-600"
          title="Delete request"
        >
          Delete
        </button>
      </div>

      <RequestLinks dealId={dealId} requestId={request.id} />

      <section className="space-y-3">
        <h2 className="text-sm font-semibold text-ink-900">Requested documents</h2>
        {request.items.length === 0 && (
          <p className="text-sm text-ink-700/50">No items in this request.</p>
        )}
        {request.items.map((item) => (
          <div key={item.id} className="rounded-xl border border-ink-900/10 bg-white p-4 shadow-sm">
            <div className="font-medium text-ink-900">{item.title}</div>
            {item.description && <p className="text-sm text-ink-700/55">{item.description}</p>}
            {item.documents.length > 0 ? (
              <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
                {item.documents.map((d: RequestDoc) => (
                  <div key={d.document_id} className="space-y-1">
                    <DocumentThumbnail
                      title={d.title}
                      filename={d.filename}
                      contentType={d.content_type}
                      versionCount={d.version_count}
                      lastAt={d.created_at}
                      onClick={() => onOpenDoc(d.document_id, d.title)}
                    />
                    {d.description && (
                      <p className="px-1 text-[0.7rem] text-ink-700/55">{d.description}</p>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <p className="mt-2 text-xs text-ink-700/40">Not provided yet.</p>
            )}
          </div>
        ))}
      </section>
    </div>
  );
}

function RequestLinks({ dealId, requestId }: { dealId: string; requestId: string }) {
  const qc = useQueryClient();
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [copied, setCopied] = useState<string | null>(null);
  const key = ["request-grants", requestId];

  const { data: grants } = useQuery({
    queryKey: key,
    queryFn: () => api<Grant[]>(`/deals/${dealId}/requests/${requestId}/grants`),
  });
  const create = useMutation({
    mutationFn: () =>
      api<Grant>(`/deals/${dealId}/requests/${requestId}/grants`, {
        method: "POST",
        body: JSON.stringify({ email, name: name || null }),
      }),
    onSuccess: () => {
      setEmail("");
      setName("");
      qc.invalidateQueries({ queryKey: key });
    },
  });
  const revoke = useMutation({
    mutationFn: (id: string) =>
      api(`/deals/${dealId}/requests/${requestId}/grants/${id}/revoke`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: key }),
  });

  return (
    <section className="rounded-xl border border-ink-900/10 bg-paper-50/50 p-4">
      <h2 className="text-sm font-semibold text-ink-900">Data-room links</h2>
      <p className="mt-0.5 text-xs text-ink-700/55">
        Invite uploaders by email. They sign in at the portal and see only this request.
      </p>
      <div className="mt-3 flex items-end gap-2">
        <Input placeholder="uploader@example.com" value={email} onChange={(e) => setEmail(e.target.value)} />
        <Input placeholder="Name (optional)" value={name} onChange={(e) => setName(e.target.value)} />
        <Button
          className="shrink-0"
          onClick={() => email.trim() && create.mutate()}
          disabled={create.isPending}
        >
          Create link
        </Button>
      </div>
      <div className="mt-2 space-y-1">
        {grants?.length === 0 && <p className="text-xs text-ink-700/45">No links yet.</p>}
        {grants?.map((g) => (
          <div
            key={g.id}
            className={`flex items-center justify-between rounded-lg border border-ink-900/10 bg-white px-3 py-2 text-sm ${g.revoked ? "opacity-50" : ""}`}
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
    </section>
  );
}

function NewRequestModal({
  dealId,
  onClose,
  onCreated,
}: {
  dealId: string;
  onClose: () => void;
  onCreated: (r: DocumentRequest) => void;
}) {
  const [name, setName] = useState("");
  const [items, setItems] = useState<RequestItemInput[]>([{ title: "", description: "" }]);

  const suggest = useMutation({
    mutationFn: () =>
      api<{ items: RequestItemInput[] }>(`/deals/${dealId}/requests/suggest`, {
        method: "POST",
        body: JSON.stringify({ name: name || null }),
      }),
    onSuccess: (data) => setItems(data.items.length ? data.items : items),
  });
  const create = useMutation({
    mutationFn: () =>
      api<DocumentRequest>(`/deals/${dealId}/requests`, {
        method: "POST",
        body: JSON.stringify({
          name: name.trim(),
          items: items.filter((i) => i.title.trim()),
        }),
      }),
    onSuccess: onCreated,
  });

  const setItem = (i: number, patch: Partial<RequestItemInput>) =>
    setItems((prev) => prev.map((it, idx) => (idx === i ? { ...it, ...patch } : it)));

  return (
    <div
      className="animate-fade-in fixed inset-0 z-50 flex items-center justify-center bg-ink-900/40 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="animate-slide-up flex max-h-[88vh] w-full max-w-lg flex-col rounded-2xl bg-white p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-3">
          <div className="eyebrow text-brass-500">New request</div>
          <h2 className="font-serif text-lg text-ink-900">What documents do you need?</h2>
        </div>
        <Input placeholder="Request name (e.g. Onboarding documents)" value={name} onChange={(e) => setName(e.target.value)} />

        <div className="mt-3 flex items-center justify-between">
          <span className="text-xs font-medium text-ink-700/60">Checklist</span>
          <button
            onClick={() => suggest.mutate()}
            disabled={suggest.isPending}
            className="text-xs text-accent-600 hover:underline disabled:opacity-50"
          >
            {suggest.isPending ? "Suggesting…" : "✦ Suggest with AI"}
          </button>
        </div>

        <div className="mt-1 flex-1 space-y-2 overflow-y-auto">
          {items.map((it, i) => (
            <div key={i} className="rounded-lg border border-ink-900/10 p-2">
              <div className="flex items-center gap-2">
                <input
                  value={it.title}
                  onChange={(e) => setItem(i, { title: e.target.value })}
                  placeholder="Document title"
                  className="flex-1 rounded border border-ink-900/15 px-2 py-1 text-sm focus:border-accent-400 focus:outline-none"
                />
                <button
                  onClick={() => setItems((p) => p.filter((_, idx) => idx !== i))}
                  className="rounded px-1.5 text-ink-700/40 hover:text-red-600"
                  title="Remove"
                >
                  ✕
                </button>
              </div>
              <input
                value={it.description ?? ""}
                onChange={(e) => setItem(i, { description: e.target.value })}
                placeholder="Short description (optional)"
                className="mt-1 w-full rounded border border-ink-900/10 px-2 py-1 text-xs text-ink-700/70 focus:border-accent-400 focus:outline-none"
              />
            </div>
          ))}
          <button
            onClick={() => setItems((p) => [...p, { title: "", description: "" }])}
            className="w-full rounded-lg border border-dashed border-ink-900/15 px-3 py-1.5 text-xs text-ink-700/60 hover:border-accent-300 hover:text-accent-700"
          >
            + Add item
          </button>
        </div>

        <div className="mt-4 flex justify-end gap-2">
          <button onClick={onClose} className="rounded-lg px-3 py-1.5 text-sm text-ink-700/70 hover:bg-paper-100">
            Cancel
          </button>
          <Button onClick={() => name.trim() && create.mutate()} disabled={create.isPending || !name.trim()}>
            {create.isPending ? "Creating…" : "Create request"}
          </Button>
        </div>
      </div>
    </div>
  );
}
