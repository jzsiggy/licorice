import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Deal, type Grant, type PendingAnswer } from "../../lib/api";
import { Button, Card, Input } from "../../components/ui";
import { EmptyState, EmptyIcons, LineIcon } from "../../components/EmptyState";

export function ClientChatPanel({ dealId }: { dealId: string }) {
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-2xl text-accent-900">Client chat</h1>
      <ReviewGate dealId={dealId} />
      <PendingReview dealId={dealId} />
      <ClientAccess dealId={dealId} />
    </div>
  );
}

function ReviewGate({ dealId }: { dealId: string }) {
  const qc = useQueryClient();
  const { data: deal } = useQuery({
    queryKey: ["deal", dealId],
    queryFn: () => api<Deal>(`/deals/${dealId}`),
  });
  const [value, setValue] = useState(50);
  useEffect(() => {
    if (deal) setValue(deal.review_gate_threshold);
  }, [deal?.review_gate_threshold]);

  const save = useMutation({
    mutationFn: (v: number) =>
      api(`/deals/${dealId}`, { method: "PATCH", body: JSON.stringify({ review_gate_threshold: v }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["deal", dealId] }),
  });

  return (
    <Card className="space-y-3">
      <h2 className="font-serif text-lg text-accent-900">Review gate</h2>
      <p className="-mt-1 text-xs text-slate-500">
        Answers scored at or above this caution level are held for your approval before the
        client sees them. Clearly advisory questions are always held, regardless of the slider.
      </p>
      <div className="flex items-center gap-4">
        <span className="text-xs text-slate-400">0 · off</span>
        <input
          type="range"
          min={0}
          max={100}
          value={value}
          onChange={(e) => setValue(Number(e.target.value))}
          onMouseUp={() => save.mutate(value)}
          onKeyUp={() => save.mutate(value)}
          onTouchEnd={() => save.mutate(value)}
          className="flex-1 accent-accent-600"
        />
        <span className="text-xs text-slate-400">100 · hold all</span>
        <span className="w-10 text-right text-sm font-semibold text-accent-700">{value}</span>
      </div>
    </Card>
  );
}

function PendingReview({ dealId }: { dealId: string }) {
  const qc = useQueryClient();
  const { data: pending } = useQuery({
    queryKey: ["client-pending", dealId],
    queryFn: () => api<PendingAnswer[]>(`/deals/${dealId}/client/pending`),
  });
  const [edits, setEdits] = useState<Record<string, string>>({});

  const approve = useMutation({
    mutationFn: ({ id, content }: { id: string; content?: string }) =>
      api(`/deals/${dealId}/client/messages/${id}/approve`, {
        method: "POST",
        body: JSON.stringify({ content: content ?? null }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["client-pending", dealId] }),
  });

  return (
    <Card className="space-y-3">
      <h2 className="font-serif text-lg text-accent-900">
        Answers awaiting review {pending?.length ? `(${pending.length})` : ""}
      </h2>
      {pending?.length === 0 && (
        <EmptyState
          icon={<LineIcon>{EmptyIcons.chat}</LineIcon>}
          eyebrow="Review queue"
          title="All clear"
          description="When a client asks something sensitive, the assistant's answer waits here for your approval before they see it."
        />
      )}
      {pending?.map((p) => (
        <div key={p.id} className="space-y-2 rounded-lg border border-slate-200 p-3">
          <div className="text-sm">
            <span className="text-slate-400">Client asked:</span> {p.question}
          </div>
          {p.sensitivity_score != null && (
            <span className="inline-block rounded-full bg-amber-100 px-2 py-0.5 text-xs text-amber-700">
              sensitivity {p.sensitivity_score}
            </span>
          )}
          <textarea
            value={edits[p.id] ?? p.content}
            onChange={(e) => setEdits((s) => ({ ...s, [p.id]: e.target.value }))}
            rows={3}
            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
          />
          <Button
            onClick={() =>
              approve.mutate({ id: p.id, content: edits[p.id] !== undefined ? edits[p.id] : undefined })
            }
          >
            Approve &amp; send
          </Button>
        </div>
      ))}
    </Card>
  );
}

function ClientAccess({ dealId }: { dealId: string }) {
  const qc = useQueryClient();
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [copied, setCopied] = useState<string | null>(null);

  const { data: grants } = useQuery({
    queryKey: ["client-grants", dealId],
    queryFn: () => api<Grant[]>(`/deals/${dealId}/client/grants`),
  });
  const create = useMutation({
    mutationFn: () =>
      api<Grant>(`/deals/${dealId}/client/grants`, {
        method: "POST",
        body: JSON.stringify({ email, name: name || null }),
      }),
    onSuccess: () => {
      setEmail("");
      setName("");
      qc.invalidateQueries({ queryKey: ["client-grants", dealId] });
    },
  });
  const revoke = useMutation({
    mutationFn: (id: string) => api(`/deals/${dealId}/client/grants/${id}/revoke`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["client-grants", dealId] }),
  });

  return (
    <Card className="space-y-4">
      <h2 className="font-serif text-lg text-accent-900">Client access</h2>
      <p className="-mt-2 text-xs text-slate-500">
        Invite your client by email. They sign in at the portal to a chatbot scoped to deal
        status and published documents.
      </p>
      <div className="flex items-end gap-2">
        <Input placeholder="client@company.com" value={email} onChange={(e) => setEmail(e.target.value)} />
        <Input placeholder="Name (optional)" value={name} onChange={(e) => setName(e.target.value)} />
        <Button
          className="shrink-0"
          onClick={() => email.trim() && create.mutate()}
          disabled={create.isPending}
        >
          Create link
        </Button>
      </div>
      <div className="space-y-1">
        {grants?.map((g) => (
          <div
            key={g.id}
            className={`flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2 text-sm ${g.revoked ? "opacity-50" : ""}`}
          >
            <div className="min-w-0">
              <div className="font-medium">{g.name || g.email}</div>
              <div className="truncate font-mono text-xs text-slate-400">{g.portal_url}</div>
            </div>
            <div className="flex shrink-0 gap-2">
              {!g.revoked ? (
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
              ) : (
                <span className="text-xs text-slate-400">revoked</span>
              )}
            </div>
          </div>
        ))}
        {grants?.length === 0 && (
          <p className="py-2 text-sm text-slate-500">
            No client links yet — invite your client above to create one.
          </p>
        )}
      </div>
    </Card>
  );
}
