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

/** Optimistic placeholder shown while a file is uploading — same footprint as the
 *  real tile so the layout doesn't jump when it's replaced. */
export function PendingThumbnail({
  filename,
  contentType,
}: {
  filename: string;
  contentType?: string | null;
}) {
  const t = docType(filename, contentType);
  return (
    <div className="flex w-full animate-slide-up items-start gap-3 rounded-xl border border-dashed border-accent-300/70 bg-accent-50/40 p-3 text-left">
      <span
        className={`mt-0.5 flex h-12 w-10 shrink-0 items-center justify-center rounded-md text-[0.6rem] font-bold ring-1 ${DOC_TYPE_COLOR[t.kind]} opacity-60`}
      >
        {t.ext}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate font-medium text-ink-900/80">{filename}</span>
        <span className="mt-1 flex items-center gap-1.5 text-xs text-accent-700">
          <span className="h-3 w-3 animate-spin rounded-full border-[1.5px] border-accent-300 border-t-accent-600" />
          Uploading…
        </span>
        <span className="mt-2 block h-2 w-2/3 animate-pulse rounded-full bg-ink-900/10" />
      </span>
    </div>
  );
}
