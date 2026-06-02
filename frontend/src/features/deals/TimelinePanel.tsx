import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  type ThreadDetail,
  type Touchpoint,
  type TouchpointType,
} from "../../lib/api";
import { Button, Card, Input } from "../../components/ui";
import { EmptyState, EmptyIcons, LineIcon } from "../../components/EmptyState";

const ICONS: Record<TouchpointType, string> = {
  email: "✉️",
  meeting: "📅",
  call: "📞",
  note: "📝",
};

export function TimelinePanel({ dealId, dealEmail }: { dealId: string; dealEmail: string }) {
  const qc = useQueryClient();
  const { data: touchpoints } = useQuery({
    queryKey: ["touchpoints", dealId],
    queryFn: () => api<Touchpoint[]>(`/deals/${dealId}/touchpoints`),
  });

  const [type, setType] = useState<TouchpointType>("note");
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");

  const addManual = useMutation({
    mutationFn: () =>
      api(`/deals/${dealId}/touchpoints`, {
        method: "POST",
        body: JSON.stringify({ type, title, body: body || null }),
      }),
    onSuccess: () => {
      setTitle("");
      setBody("");
      qc.invalidateQueries({ queryKey: ["touchpoints", dealId] });
    },
  });

  return (
    <Card className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="font-serif text-lg text-accent-900">Activity timeline</h2>
        <span className="text-xs text-slate-500">
          Deal inbox: <span className="font-mono">{dealEmail}</span>
        </span>
      </div>

      <div className="space-y-2">
        {touchpoints?.length === 0 && (
          <EmptyState
            icon={<LineIcon>{EmptyIcons.timeline}</LineIcon>}
            eyebrow="Activity"
            title="Nothing logged yet"
            description={
              <>
                CC the deal inbox to capture correspondence automatically, or log a
                meeting, call, or note below.
              </>
            }
          />
        )}
        {touchpoints?.map((tp) => (
          <TimelineItem key={tp.id} dealId={dealId} tp={tp} />
        ))}
      </div>

      <div className="space-y-2 border-t border-slate-100 pt-3">
        <h3 className="text-xs font-medium text-slate-500">Log a touchpoint</h3>
        <div className="flex items-center gap-2">
          <select
            value={type}
            onChange={(e) => setType(e.target.value as TouchpointType)}
            className="rounded-md border border-slate-300 px-2 py-1.5 text-sm"
          >
            <option value="note">Note</option>
            <option value="meeting">Meeting</option>
            <option value="call">Call</option>
          </select>
          <Input placeholder="Title" value={title} onChange={(e) => setTitle(e.target.value)} />
        </div>
        <textarea
          placeholder="Details (optional)"
          value={body}
          onChange={(e) => setBody(e.target.value)}
          className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
          rows={2}
        />
        <Button onClick={() => title.trim() && addManual.mutate()} disabled={addManual.isPending}>
          Add to timeline
        </Button>
      </div>
    </Card>
  );
}

function TimelineItem({ dealId, tp }: { dealId: string; tp: Touchpoint }) {
  const [open, setOpen] = useState(false);
  const isEmail = tp.type === "email" && tp.thread_id;

  const { data: thread } = useQuery({
    queryKey: ["thread", tp.thread_id],
    enabled: open && !!tp.thread_id,
    queryFn: () => api<ThreadDetail>(`/deals/${dealId}/threads/${tp.thread_id}`),
  });

  return (
    <div className="rounded-md border border-slate-200">
      <button
        onClick={() => isEmail && setOpen((o) => !o)}
        className={`flex w-full items-start gap-3 px-3 py-2 text-left ${isEmail ? "hover:bg-slate-50" : ""}`}
      >
        <span className="mt-0.5">{ICONS[tp.type]}</span>
        <div className="flex-1">
          <div className="flex items-center justify-between">
            <span className="font-medium">{tp.title}</span>
            <span className="text-xs text-slate-400">
              {new Date(tp.occurred_at).toLocaleString()}
            </span>
          </div>
          {tp.body && <p className="mt-0.5 text-sm text-slate-600">{tp.body}</p>}
          {isEmail && (
            <span className="mt-1 inline-block text-xs text-accent-600">
              {open ? "Hide thread ▲" : "View thread ▼"}
            </span>
          )}
        </div>
      </button>

      {open && thread && (
        <div className="space-y-3 border-t border-slate-100 bg-slate-50 px-3 py-3">
          {thread.parties.length > 0 && (
            <div className="flex flex-wrap gap-1 text-xs">
              <span className="text-slate-500">Parties:</span>
              {thread.parties.map((p) => (
                <span key={p.id} className="rounded-full bg-white px-2 py-0.5 text-slate-700">
                  {p.name} ({p.role})
                </span>
              ))}
            </div>
          )}
          {thread.messages.map((m) => (
            <div key={m.id} className="rounded border border-slate-200 bg-white p-2 text-sm">
              <div className="flex items-center justify-between text-xs text-slate-500">
                <span>{m.from_name ? `${m.from_name} <${m.from_email}>` : m.from_email}</span>
                <span>{new Date(m.received_at).toLocaleString()}</span>
              </div>
              <p className="mt-1 whitespace-pre-wrap">{m.body_text}</p>
              {m.attachments.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1 border-t border-slate-100 pt-2">
                  {m.attachments.map((a) => (
                    <span
                      key={a.version_id}
                      className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600"
                      title={a.filename}
                    >
                      📎 {a.title} v{a.version_no}
                      {a.is_new_version && (
                        <span className="ml-1 text-accent-600">(new version)</span>
                      )}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
