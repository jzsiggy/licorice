import type { Provenance } from "../lib/api";
import { DOC_TYPE_COLOR, docType } from "../lib/docType";

function shortDate(iso?: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

export interface DocumentThumbnailProps {
  title: string;
  filename?: string | null;
  contentType?: string | null;
  versionCount: number;
  lastAt?: string | null;
  provenance?: Provenance | null;
  selected?: boolean;
  onClick?: () => void;
}

/** A compact document tile: type badge, name, version count, last-version date,
 *  and where it came from. No rendered page image — clicking opens the preview. */
export function DocumentThumbnail({
  title,
  filename,
  contentType,
  versionCount,
  lastAt,
  provenance,
  selected = false,
  onClick,
}: DocumentThumbnailProps) {
  const t = docType(filename, contentType);
  return (
    <button
      onClick={onClick}
      className={`group flex w-full items-start gap-3 rounded-xl border bg-white p-3 text-left transition-all duration-150 hover:-translate-y-0.5 hover:shadow ${
        selected ? "border-accent-400 ring-2 ring-accent-500/15" : "border-ink-900/10 hover:border-accent-300"
      }`}
    >
      <span
        className={`mt-0.5 flex h-12 w-10 shrink-0 items-center justify-center rounded-md text-[0.6rem] font-bold ring-1 ${DOC_TYPE_COLOR[t.kind]}`}
      >
        {t.ext}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate font-medium text-ink-900">{title}</span>
        <span className="mt-0.5 block text-xs text-ink-700/55">
          {versionCount} version{versionCount === 1 ? "" : "s"}
          {lastAt && <> · {shortDate(lastAt)}</>}
        </span>
        {provenance && (
          <span className="mt-1 block truncate text-[0.7rem] text-ink-700/45">{provenance.label}</span>
        )}
      </span>
    </button>
  );
}
