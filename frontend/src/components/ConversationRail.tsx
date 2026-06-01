import { useState } from "react";
import { RailButton } from "./Sidebar";

export interface ConversationItem {
  id: string;
  title: string;
}

/** A rail listing conversations, with a "new" action. Styled like the Documents /
 *  data-room folder rail — transparent, blending into the page background — so the
 *  attorney assistant and the portal client chat separate conversations the same way. */
export function ConversationRail({
  items,
  activeId,
  onSelect,
  onNew,
  onDelete,
  busy = false,
  label = "Conversations",
  width = "w-56",
}: {
  items: ConversationItem[];
  activeId: string | null;
  onSelect: (id: string) => void;
  onNew: () => void;
  onDelete?: (id: string) => void;
  busy?: boolean;
  label?: string;
  width?: string;
}) {
  const [confirmingId, setConfirmingId] = useState<string | null>(null);
  return (
    <aside className={`flex ${width} shrink-0 flex-col px-3 py-4`}>
      <div className="mb-2 px-1 eyebrow text-brass-500">{label}</div>
      <button
        onClick={onNew}
        disabled={busy}
        className="mb-2 w-full rounded-lg border border-dashed border-ink-900/15 px-3 py-2 text-sm text-ink-700/60 transition hover:border-accent-300 hover:text-accent-700 disabled:opacity-50"
      >
        + New conversation
      </button>
      <nav className="flex-1 space-y-0.5 overflow-y-auto">
        {items.map((c) => (
          <div key={c.id} className="group/row relative">
            <RailButton active={c.id === activeId} onClick={() => onSelect(c.id)} title={c.title} />
            {onDelete && (
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  setConfirmingId(c.id);
                }}
                aria-label="Delete conversation"
                className="absolute right-1.5 top-1/2 -translate-y-1/2 rounded p-1 text-xs text-ink-700/40 opacity-0 transition hover:bg-ink-900/10 hover:text-ink-900 group-hover/row:opacity-100"
              >
                ✕
              </button>
            )}
          </div>
        ))}
      </nav>

      {onDelete && confirmingId && (
        <div
          className="animate-fade-in fixed inset-0 z-50 flex items-center justify-center bg-ink-900/40 p-4 backdrop-blur-sm"
          onClick={() => setConfirmingId(null)}
        >
          <div
            className="animate-slide-up w-full max-w-sm rounded-2xl bg-white p-6 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <h2 className="font-serif text-lg text-ink-900">Delete conversation?</h2>
            <p className="mt-1 text-sm text-ink-700/60">
              “{items.find((i) => i.id === confirmingId)?.title ?? "This conversation"}” and its
              messages will be permanently removed. This can't be undone.
            </p>
            <div className="mt-5 flex justify-end gap-2">
              <button
                onClick={() => setConfirmingId(null)}
                className="rounded-lg px-3 py-1.5 text-sm text-ink-700/70 transition hover:bg-paper-100"
              >
                Cancel
              </button>
              <button
                onClick={() => {
                  onDelete(confirmingId);
                  setConfirmingId(null);
                }}
                className="rounded-lg bg-red-600 px-4 py-1.5 text-sm font-medium text-white transition hover:bg-red-700"
              >
                Delete
              </button>
            </div>
          </div>
        </div>
      )}
    </aside>
  );
}
