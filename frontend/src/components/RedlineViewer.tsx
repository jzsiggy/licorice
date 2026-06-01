import type { RedlineSpan } from "../lib/api";

/** Renders redline spans inline: insertions underlined green, deletions struck red. */
export function RedlineViewer({ spans }: { spans: RedlineSpan[] }) {
  return (
    <div className="whitespace-pre-wrap rounded-md border border-slate-200 bg-slate-50 p-4 font-mono text-sm leading-relaxed">
      {spans.map((s, i) => {
        if (s.op === "insert")
          return (
            <span key={i} className="bg-green-100 text-green-800 underline decoration-green-500">
              {s.text}
            </span>
          );
        if (s.op === "delete")
          return (
            <span key={i} className="bg-red-100 text-red-700 line-through decoration-red-500">
              {s.text}
            </span>
          );
        return <span key={i}>{s.text}</span>;
      })}
    </div>
  );
}
