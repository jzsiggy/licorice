import { useEffect, useRef, useState } from "react";
import type { Redline, Version } from "../lib/api";
import { docType, type DocTypeInfo } from "../lib/docType";
import { RedlineViewer } from "./RedlineViewer";

export interface PreviewAdapter {
  title: string;
  versions: Version[]; // ascending by version_no
  fetchBytes: (versionId: string) => Promise<Blob>;
  fetchRedline: (toId: string, fromId?: string) => Promise<Redline>;
}

function fullDate(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

/** Online, type-aware document preview with a version timeline. Switch versions,
 *  read each version's change summary + provenance, and see the redline between a
 *  version and its predecessor. Used identically on the attorney and portal sides.
 *  ``headerActions`` lets a caller add controls (e.g. "Upload new version"). */
export function DocumentPreview({
  adapter,
  onClose,
  headerActions,
  initialVersionId,
}: {
  adapter: PreviewAdapter;
  onClose: () => void;
  headerActions?: React.ReactNode;
  initialVersionId?: string;
}) {
  const versions = adapter.versions;
  const latest = versions[versions.length - 1];
  const [selectedId, setSelectedId] = useState(
    initialVersionId && versions.some((v) => v.id === initialVersionId)
      ? initialVersionId
      : (latest?.id ?? ""),
  );
  const [tab, setTab] = useState<"document" | "changes">("document");

  const selected = versions.find((v) => v.id === selectedId) ?? latest;
  const info = docType(selected?.filename, selected?.content_type);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  if (!selected) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-ink-900/40 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="animate-slide-up flex h-[90vh] w-full max-w-6xl overflow-hidden rounded-2xl bg-paper-50 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Version timeline rail */}
        <aside className="flex w-72 shrink-0 flex-col border-r border-ink-900/10 bg-white">
          <div className="border-b border-ink-900/10 px-4 py-3">
            <div className="eyebrow text-brass-500">{info.label} · {versions.length} version{versions.length === 1 ? "" : "s"}</div>
            <h3 className="mt-0.5 line-clamp-2 font-serif text-lg leading-tight text-ink-900">{adapter.title}</h3>
          </div>
          <ol className="flex-1 space-y-1 overflow-y-auto p-2">
            {[...versions].reverse().map((v) => (
              <li key={v.id}>
                <button
                  onClick={() => setSelectedId(v.id)}
                  className={`w-full rounded-lg border px-3 py-2 text-left text-sm transition ${
                    v.id === selected.id
                      ? "border-accent-400 bg-accent-50"
                      : "border-transparent hover:bg-paper-100"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-ink-900">v{v.version_no}</span>
                    <span className="text-[0.7rem] text-ink-700/45">{fullDate(v.created_at)}</span>
                  </div>
                  {v.provenance && (
                    <div className="mt-0.5 truncate text-[0.7rem] text-ink-700/55">{v.provenance.label}</div>
                  )}
                  {v.change_summary && (
                    <p className="mt-1 line-clamp-3 text-xs text-ink-700/70">{v.change_summary}</p>
                  )}
                </button>
              </li>
            ))}
          </ol>
        </aside>

        {/* Main pane */}
        <section className="flex min-w-0 flex-1 flex-col">
          <header className="flex items-center justify-between border-b border-ink-900/10 px-4 py-2.5">
            <div className="flex gap-1 rounded-lg bg-paper-100 p-0.5">
              {(["document", "changes"] as const).map((t) => (
                <button
                  key={t}
                  onClick={() => setTab(t)}
                  className={`rounded-md px-3 py-1 text-sm font-medium capitalize transition ${
                    tab === t ? "bg-white text-accent-800 shadow-sm" : "text-ink-700/60 hover:text-ink-900"
                  }`}
                >
                  {t}
                </button>
              ))}
            </div>
            <div className="flex items-center gap-3">
              <span className="hidden text-xs text-ink-700/55 sm:inline">
                v{selected.version_no} · {selected.filename}
              </span>
              {headerActions}
              <button
                onClick={onClose}
                className="rounded-md px-2 py-1 text-sm text-ink-700/60 hover:bg-paper-100 hover:text-ink-900"
              >
                ✕
              </button>
            </div>
          </header>

          <div className="min-h-0 flex-1 overflow-auto bg-paper-100/40 p-4">
            {tab === "document" ? (
              <DocumentBody
                key={selected.id}
                info={info}
                load={() => adapter.fetchBytes(selected.id)}
              />
            ) : (
              <ChangesView adapter={adapter} version={selected} />
            )}
          </div>
        </section>
      </div>
    </div>
  );
}

function Centered({ children }: { children: React.ReactNode }) {
  return <div className="flex h-full items-center justify-center text-sm text-ink-700/50">{children}</div>;
}

function DocumentBody({ info, load }: { info: DocTypeInfo; load: () => Promise<Blob> }) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [text, setText] = useState<string | null>(null);
  const [html, setHtml] = useState<string | null>(null);
  const [url, setUrl] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let createdUrl: string | null = null;
    setState("loading");
    setText(null);
    setHtml(null);
    setUrl(null);

    (async () => {
      try {
        const blob = await load();
        if (cancelled) return;
        if (info.kind === "pdf" || info.kind === "other") {
          createdUrl = URL.createObjectURL(blob);
          setUrl(createdUrl);
        } else if (info.kind === "txt") {
          setText(await blob.text());
        } else if (info.kind === "csv") {
          const XLSX = await import("xlsx");
          const wb = XLSX.read(await blob.text(), { type: "string" });
          setHtml(wb.SheetNames.map((n) => XLSX.utils.sheet_to_html(wb.Sheets[n])).join(""));
        } else if (info.kind === "xlsx") {
          const XLSX = await import("xlsx");
          const wb = XLSX.read(await blob.arrayBuffer(), { type: "array" });
          setHtml(
            wb.SheetNames.map(
              (n) => `<h4 class="sheet-name">${n}</h4>` + XLSX.utils.sheet_to_html(wb.Sheets[n]),
            ).join(""),
          );
        } else if (info.kind === "docx") {
          const { renderAsync } = await import("docx-preview");
          if (containerRef.current) {
            containerRef.current.innerHTML = "";
            await renderAsync(blob, containerRef.current, undefined, {
              className: "docx",
              inWrapper: true,
              ignoreWidth: true,
            });
          }
        }
        if (!cancelled) setState("ready");
      } catch {
        if (!cancelled) setState("error");
      }
    })();

    return () => {
      cancelled = true;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [info.kind]);

  if (state === "error") return <Centered>Couldn't render this file.</Centered>;

  // docx renders into the ref container directly, so always mount it for docx.
  if (info.kind === "docx") {
    return (
      <div className="mx-auto max-w-3xl">
        {state === "loading" && <Centered>Loading…</Centered>}
        <div ref={containerRef} className="docx-host rounded-lg bg-white shadow-sm" />
      </div>
    );
  }
  if (state === "loading") return <Centered>Loading…</Centered>;
  if (url)
    return <iframe src={url} title="Document preview" className="h-full w-full rounded-lg border border-ink-900/10 bg-white" />;
  if (html !== null)
    return (
      <div
        className="sheet-view mx-auto max-w-4xl overflow-auto rounded-lg bg-white p-4 text-sm shadow-sm [&_h4]:mb-1 [&_h4]:mt-4 [&_h4]:font-serif [&_h4]:text-base [&_table]:mb-4 [&_table]:w-full [&_table]:border-collapse [&_td]:border [&_td]:border-ink-900/10 [&_td]:px-2 [&_td]:py-1 [&_th]:border [&_th]:border-ink-900/10 [&_th]:bg-paper-100 [&_th]:px-2 [&_th]:py-1"
        dangerouslySetInnerHTML={{ __html: html }}
      />
    );
  if (text !== null)
    return (
      <pre className="mx-auto max-w-3xl whitespace-pre-wrap rounded-lg bg-white p-5 font-mono text-sm leading-relaxed text-ink-900 shadow-sm">
        {text}
      </pre>
    );
  return <Centered>Nothing to preview.</Centered>;
}

function ChangesView({ adapter, version }: { adapter: PreviewAdapter; version: Version }) {
  const earlier = adapter.versions.filter((v) => v.version_no < version.version_no);
  const [fromId, setFromId] = useState<string | undefined>(undefined); // undefined = predecessor
  const [redline, setRedline] = useState<Redline | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");

  useEffect(() => {
    let cancelled = false;
    setState("loading");
    adapter
      .fetchRedline(version.id, fromId)
      .then((r) => !cancelled && (setRedline(r), setState("ready")))
      .catch(() => !cancelled && setState("error"));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [version.id, fromId]);

  if (version.version_no === 1)
    return (
      <div className="mx-auto max-w-3xl">
        {version.change_summary ? (
          <SummaryCard summary={version.change_summary} first />
        ) : (
          <Centered>This is the first version — nothing to compare against.</Centered>
        )}
      </div>
    );

  return (
    <div className="mx-auto max-w-3xl space-y-3">
      {version.change_summary && <SummaryCard summary={version.change_summary} />}
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-ink-700/60">
          Redline into v{version.version_no}
        </span>
        <label className="text-xs text-ink-700/55">
          Compare from{" "}
          <select
            value={fromId ?? ""}
            onChange={(e) => setFromId(e.target.value || undefined)}
            className="rounded border border-ink-900/15 bg-white px-1.5 py-0.5"
          >
            <option value="">previous version</option>
            {earlier.map((v) => (
              <option key={v.id} value={v.id}>
                v{v.version_no}
              </option>
            ))}
          </select>
        </label>
      </div>
      {state === "loading" && <Centered>Computing redline…</Centered>}
      {state === "error" && <Centered>Couldn't load the redline.</Centered>}
      {state === "ready" && redline && <RedlineViewer spans={redline.spans} />}
    </div>
  );
}

function SummaryCard({ summary, first = false }: { summary: string; first?: boolean }) {
  return (
    <div className="rounded-lg border border-brass-400/30 bg-brass-400/5 p-3">
      <div className="eyebrow mb-1 text-brass-500">{first ? "What this is" : "What changed"}</div>
      <p className="text-sm leading-relaxed text-ink-900">{summary}</p>
    </div>
  );
}
