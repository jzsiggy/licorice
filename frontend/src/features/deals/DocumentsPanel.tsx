import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Document, type Folder } from "../../lib/api";
import { uploadVersion } from "../../lib/upload";
import { DealDocumentPreview } from "../../components/DealDocumentPreview";
import { DocumentThumbnail } from "../../components/DocumentThumbnail";
import { RailButton } from "../../components/Sidebar";
import { UploadButton } from "../../components/UploadButton";

const DD_KEY = "__dd__";
const UNFILED_KEY = "__unfiled__";

export function DocumentsPanel({ dealId }: { dealId: string }) {
  const qc = useQueryClient();
  const [selectedFolder, setSelectedFolder] = useState<string | null>(null);
  const [previewDoc, setPreviewDoc] = useState<Document | null>(null);

  const { data: documents } = useQuery({
    queryKey: ["documents", dealId],
    queryFn: () => api<Document[]>(`/deals/${dealId}/documents`),
  });
  const { data: folders } = useQuery({
    queryKey: ["folders", dealId],
    queryFn: () => api<Folder[]>(`/deals/${dealId}/folders`),
  });

  const docs = documents ?? [];
  const diligence = docs.filter((d) => d.kind === "diligence");
  const unfiled = docs.filter((d) => d.kind !== "diligence" && !d.folder_id);

  // The active folder; default to the first custom folder, else Due diligence.
  const active = selectedFolder ?? (folders?.[0]?.id ?? DD_KEY);

  const createFolder = useMutation({
    mutationFn: (name: string) =>
      api<Folder>(`/deals/${dealId}/folders`, { method: "POST", body: JSON.stringify({ name }) }),
    onSuccess: (f) => {
      qc.invalidateQueries({ queryKey: ["folders", dealId] });
      setSelectedFolder(f.id);
    },
  });

  const upload = useMutation({
    mutationFn: (file: File) =>
      uploadVersion(dealId, file, {
        title: file.name,
        folderId: active === UNFILED_KEY ? null : active,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["documents", dealId] });
      qc.invalidateQueries({ queryKey: ["folders", dealId] });
    },
  });

  const isDD = active === DD_KEY;
  const visible = useMemo(() => {
    if (isDD) return diligence;
    if (active === UNFILED_KEY) return unfiled;
    return docs.filter((d) => d.folder_id === active);
  }, [active, isDD, docs, diligence, unfiled]);

  const activeLabel = isDD
    ? "Due diligence"
    : active === UNFILED_KEY
      ? "Unfiled"
      : folders?.find((f) => f.id === active)?.name ?? "Documents";

  return (
    <div className="flex gap-6">
      {/* Folder rail */}
      <aside className="w-52 shrink-0">
        <div className="eyebrow mb-2 text-brass-500">Folders</div>
        <nav className="space-y-0.5">
          <RailButton
            active={isDD}
            onClick={() => setSelectedFolder(DD_KEY)}
            title="Due diligence"
            subtitle="From the data room"
            badge={diligence.length}
          />
          {folders?.map((f) => (
            <RailButton
              key={f.id}
              active={active === f.id}
              onClick={() => setSelectedFolder(f.id)}
              title={f.name}
              badge={f.document_count}
            />
          ))}
          {unfiled.length > 0 && (
            <RailButton
              active={active === UNFILED_KEY}
              onClick={() => setSelectedFolder(UNFILED_KEY)}
              title="Unfiled"
              badge={unfiled.length}
            />
          )}
        </nav>
        <button
          onClick={() => {
            const name = window.prompt("New folder name");
            if (name?.trim()) createFolder.mutate(name.trim());
          }}
          className="mt-2 w-full rounded-lg border border-dashed border-ink-900/15 px-3 py-2 text-sm text-ink-700/60 transition hover:border-accent-300 hover:text-accent-700"
        >
          + New folder
        </button>
      </aside>

      {/* Documents in the active folder */}
      <section className="min-w-0 flex-1">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="font-serif text-xl text-accent-900">{activeLabel}</h2>
            {isDD && (
              <p className="text-xs text-ink-700/55">
                Uploaded by the other side through the data room — read-only here.
              </p>
            )}
          </div>
          {!isDD && (
            <UploadButton onPick={(f) => upload.mutate(f)} busy={upload.isPending} label="Upload document" />
          )}
        </div>

        {visible.length === 0 ? (
          <p className="text-sm text-ink-700/50">
            {isDD ? "No documents have come through the data room yet." : "No documents in this folder yet."}
          </p>
        ) : (
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-3">
            {visible.map((d) => (
              <DocumentThumbnail
                key={d.id}
                title={d.title}
                filename={d.latest_filename}
                contentType={d.latest_content_type}
                versionCount={d.version_count}
                lastAt={d.last_version_at}
                provenance={d.latest_provenance}
                onClick={() => setPreviewDoc(d)}
              />
            ))}
          </div>
        )}
      </section>

      {previewDoc && (
        <AttorneyPreview dealId={dealId} doc={previewDoc} onClose={() => setPreviewDoc(null)} />
      )}
    </div>
  );
}

/** The shared deal-document preview with a "+ New version" upload action. */
function AttorneyPreview({ dealId, doc, onClose }: { dealId: string; doc: Document; onClose: () => void }) {
  const qc = useQueryClient();
  const uploadNew = useMutation({
    mutationFn: (file: File) => uploadVersion(dealId, file, { title: doc.title, documentId: doc.id }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["versions", doc.id] });
      qc.invalidateQueries({ queryKey: ["documents", dealId] });
    },
  });

  return (
    <DealDocumentPreview
      dealId={dealId}
      documentId={doc.id}
      title={doc.title}
      onClose={onClose}
      headerActions={
        <UploadButton
          onPick={(f) => uploadNew.mutate(f)}
          busy={uploadNew.isPending}
          variant="ghost"
          label="+ New version"
        />
      }
    />
  );
}
