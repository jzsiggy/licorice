import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Document, type Folder } from "../../lib/api";
import { uploadVersion } from "../../lib/upload";
import { DealDocumentPreview } from "../../components/DealDocumentPreview";
import { DocumentThumbnail, PendingThumbnail } from "../../components/DocumentThumbnail";
import { EmptyState, EmptyIcons, LineIcon } from "../../components/EmptyState";
import { RailButton } from "../../components/Sidebar";
import { UploadButton } from "../../components/UploadButton";
import { useFileDrop } from "../../lib/useFileDrop";

const ALL_KEY = "__all__";

interface PendingUpload {
  id: string;
  name: string;
  contentType: string | null;
  folderId: string | null;
}

type UploadVars = { id: string; file: File; folderId: string | null };

export function DocumentsPanel({ dealId }: { dealId: string }) {
  const qc = useQueryClient();
  const [selectedFolder, setSelectedFolder] = useState<string | null>(null);
  const [previewDoc, setPreviewDoc] = useState<Document | null>(null);
  const [pending, setPending] = useState<PendingUpload[]>([]);

  const { data: documents } = useQuery({
    queryKey: ["documents", dealId],
    queryFn: () => api<Document[]>(`/deals/${dealId}/documents`),
  });
  const { data: folders } = useQuery({
    queryKey: ["folders", dealId],
    queryFn: () => api<Folder[]>(`/deals/${dealId}/folders`),
  });

  const docs = documents ?? [];
  const folderList = folders ?? [];
  // Default to "All documents"; selecting a folder narrows to it.
  const active = selectedFolder ?? ALL_KEY;
  // Where an area drop / Upload sends files: null in All (backend AI-files it),
  // else the selected folder.
  const targetFolderId = active === ALL_KEY ? null : active;

  const createFolder = useMutation({
    mutationFn: (name: string) =>
      api<Folder>(`/deals/${dealId}/folders`, { method: "POST", body: JSON.stringify({ name }) }),
    onSuccess: (f) => {
      qc.invalidateQueries({ queryKey: ["folders", dealId] });
      setSelectedFolder(f.id);
    },
  });

  const upload = useMutation({
    mutationFn: ({ file, folderId }: UploadVars) =>
      uploadVersion(dealId, file, { title: file.name, folderId }),
    // Show an optimistic pending tile immediately; drop it once the real one lands.
    onMutate: ({ id, file, folderId }: UploadVars) =>
      setPending((p) => [...p, { id, name: file.name, contentType: file.type || null, folderId }]),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["documents", dealId] });
      qc.invalidateQueries({ queryKey: ["folders", dealId] });
    },
    onSettled: (_d, _e, { id }: UploadVars) =>
      setPending((p) => p.filter((x) => x.id !== id)),
  });
  const startUpload = (file: File, folderId: string | null) =>
    upload.mutate({ id: crypto.randomUUID(), file, folderId });
  const uploadFiles = (files: File[], folderId: string | null) =>
    files.forEach((file) => startUpload(file, folderId));

  const visible = useMemo(
    () => (active === ALL_KEY ? docs : docs.filter((d) => d.folder_id === active)),
    [active, docs],
  );
  // Pending tiles show in "All" and in the folder they were dropped on.
  const visiblePending = useMemo(
    () => (active === ALL_KEY ? pending : pending.filter((p) => p.folderId === active)),
    [active, pending],
  );
  const activeLabel =
    active === ALL_KEY ? "All documents" : folderList.find((f) => f.id === active)?.name ?? "Documents";

  const drop = useFileDrop((files) => uploadFiles(files, targetFolderId));

  return (
    <div className="flex min-h-full gap-6">
      {/* Folder rail */}
      <aside className="w-52 shrink-0">
        <div className="eyebrow mb-2 text-brass-500">Folders</div>
        <nav className="space-y-0.5">
          <RailButton
            active={active === ALL_KEY}
            onClick={() => setSelectedFolder(ALL_KEY)}
            title="All documents"
            badge={docs.length}
          />
          {folderList.map((f) => (
            <FolderRailItem
              key={f.id}
              folder={f}
              active={active === f.id}
              onClick={() => setSelectedFolder(f.id)}
              onDropFiles={(files) => uploadFiles(files, f.id)}
            />
          ))}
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

      {/* Documents in the active folder — also a drop target */}
      <section {...drop.handlers} className="flex min-w-0 flex-1 flex-col">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="font-serif text-xl text-accent-900">{activeLabel}</h2>
          <UploadButton
            onPick={(f) => startUpload(f, targetFolderId)}
            busy={upload.isPending}
            label="Upload document"
          />
        </div>

        {drop.dragging ? (
          <div className="flex flex-1 items-center justify-center rounded-xl border-2 border-dashed border-accent-300 bg-accent-50/50 text-center text-sm font-medium text-accent-700">
            {active === ALL_KEY ? "Drop to upload — we'll file it for you" : `Drop to upload to “${activeLabel}”`}
          </div>
        ) : visible.length === 0 && visiblePending.length === 0 ? (
          <EmptyState
            tall
            icon={<LineIcon>{EmptyIcons.document}</LineIcon>}
            eyebrow={active === ALL_KEY ? "Documents" : activeLabel}
            title={active === ALL_KEY ? "No documents yet" : "This folder is empty"}
            description={
              active === ALL_KEY
                ? "Drag files anywhere in this panel and we'll file them automatically, or upload one to get started."
                : `Drag files here to add them to “${activeLabel}”, or use Upload.`
            }
            action={
              <UploadButton
                onPick={(f) => startUpload(f, targetFolderId)}
                busy={upload.isPending}
                label="Upload document"
              />
            }
          />
        ) : (
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-3">
            {visiblePending.map((p) => (
              <PendingThumbnail key={p.id} filename={p.name} contentType={p.contentType} />
            ))}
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

/** A folder in the rail that's also a drop target → uploads straight into it. */
function FolderRailItem({
  folder,
  active,
  onClick,
  onDropFiles,
}: {
  folder: Folder;
  active: boolean;
  onClick: () => void;
  onDropFiles: (files: File[]) => void;
}) {
  const drop = useFileDrop(onDropFiles);
  return (
    <div {...drop.handlers} className={`rounded-lg transition ${drop.dragging ? "ring-2 ring-accent-400" : ""}`}>
      <RailButton
        active={active}
        onClick={onClick}
        title={folder.name}
        subtitle={drop.dragging ? "Drop to add" : folder.request_name ? "From a request" : undefined}
        badge={folder.document_count}
      />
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
