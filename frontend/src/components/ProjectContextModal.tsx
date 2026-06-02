import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, type Deal } from "../lib/api";
import { Button } from "./ui";

const SUGGESTIONS = [
  "Buy-side M&A",
  "Sell-side M&A",
  "Study on IP precedents",
  "Litigation matter",
  "Contract review",
  "Regulatory research",
];

/** Collects/edits a project's open-ended context. Used right after creating a
 *  project and for editing it later from the workspace. */
export function ProjectContextModal({
  dealId,
  initial = "",
  onClose,
}: {
  dealId: string;
  initial?: string;
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const [text, setText] = useState(initial);

  const save = useMutation({
    mutationFn: () =>
      api<Deal>(`/deals/${dealId}`, {
        method: "PATCH",
        body: JSON.stringify({ context: text.trim() || null }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["deals"] });
      qc.invalidateQueries({ queryKey: ["deal", dealId] });
      onClose();
    },
  });

  return (
    <div
      className="animate-fade-in fixed inset-0 z-50 flex items-center justify-center bg-ink-900/40 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="animate-slide-up w-full max-w-lg space-y-3 rounded-2xl bg-white p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div>
          <div className="eyebrow text-brass-500">Project context</div>
          <h2 className="font-serif text-lg text-ink-900">What is this project?</h2>
          <p className="mt-1 text-sm text-ink-700/60">
            A line or two grounds the assistant and document tools. Anything goes — a deal, a
            matter, or a research topic.
          </p>
        </div>
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={3}
          autoFocus
          placeholder="e.g. Buy-side acquisition of a SaaS company; focus on IP and data privacy."
          className="w-full rounded-lg border border-ink-900/15 px-3 py-2 text-sm focus:border-accent-400 focus:outline-none"
        />
        <div className="flex flex-wrap gap-1.5">
          {SUGGESTIONS.map((s) => (
            <button
              key={s}
              onClick={() => setText(s)}
              className="rounded-full border border-ink-900/10 bg-paper-50 px-2.5 py-1 text-xs text-ink-700/70 transition hover:border-accent-300 hover:text-accent-700"
            >
              {s}
            </button>
          ))}
        </div>
        <div className="flex justify-end gap-2 pt-1">
          <button onClick={onClose} className="rounded-lg px-3 py-1.5 text-sm text-ink-700/70 hover:bg-paper-100">
            Skip
          </button>
          <Button onClick={() => save.mutate()} disabled={save.isPending}>
            {save.isPending ? "Saving…" : "Save"}
          </Button>
        </div>
      </div>
    </div>
  );
}
