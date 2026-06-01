// Classify a document by filename / content-type so thumbnails and the preview
// know how to label and render it. Filename extension is the primary signal.

export type DocKind = "pdf" | "docx" | "xlsx" | "csv" | "txt" | "other";

export interface DocTypeInfo {
  kind: DocKind;
  label: string; // short type badge, e.g. "PDF"
  ext: string; // uppercase extension, e.g. "DOCX"
}

export function docType(filename?: string | null, contentType?: string | null): DocTypeInfo {
  const name = (filename ?? "").toLowerCase();
  const ct = (contentType ?? "").toLowerCase();
  const ext = name.includes(".") ? name.split(".").pop()! : "";

  const is = (e: string, frag: string) => ext === e || ct.includes(frag);

  if (is("pdf", "pdf")) return { kind: "pdf", label: "PDF", ext: "PDF" };
  if (is("docx", "wordprocessingml") || ext === "doc")
    return { kind: "docx", label: "Word", ext: "DOCX" };
  if (is("xlsx", "spreadsheetml") || ext === "xls")
    return { kind: "xlsx", label: "Excel", ext: "XLSX" };
  if (is("csv", "csv")) return { kind: "csv", label: "CSV", ext: "CSV" };
  if (is("txt", "text/plain")) return { kind: "txt", label: "Text", ext: "TXT" };
  return { kind: "other", label: "File", ext: ext.toUpperCase() || "FILE" };
}

// A muted accent color per type, for the thumbnail badge.
export const DOC_TYPE_COLOR: Record<DocKind, string> = {
  pdf: "bg-rose-50 text-rose-700 ring-rose-200",
  docx: "bg-sky-50 text-sky-700 ring-sky-200",
  xlsx: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  csv: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  txt: "bg-slate-100 text-slate-600 ring-slate-200",
  other: "bg-slate-100 text-slate-600 ring-slate-200",
};
