import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, apiBlob, type Redline, type Version } from "../lib/api";
import { DocumentPreview, type PreviewAdapter } from "./DocumentPreview";

/** Loads an attorney-side document's versions, then opens the shared preview
 *  (type-aware render, version timeline, redline, change summary, provenance).
 *  Used by both the Documents page and the due-diligence view. */
export function DealDocumentPreview({
  dealId,
  documentId,
  title,
  initialVersionId,
  headerActions,
  onClose,
}: {
  dealId: string;
  documentId: string;
  title: string;
  initialVersionId?: string;
  headerActions?: ReactNode;
  onClose: () => void;
}) {
  const { data: versions } = useQuery({
    queryKey: ["versions", documentId],
    queryFn: () => api<Version[]>(`/deals/${dealId}/documents/${documentId}/versions`),
  });
  if (!versions) return null;

  const adapter: PreviewAdapter = {
    title,
    versions,
    fetchBytes: (vid) => apiBlob(`/deals/${dealId}/documents/versions/${vid}/file`),
    fetchRedline: (toId, fromId): Promise<Redline> => {
      const params = new URLSearchParams({ to_version_id: toId });
      if (fromId) params.set("from_version_id", fromId);
      return api<Redline>(`/deals/${dealId}/documents/${documentId}/redline?${params}`);
    },
  };

  return (
    <DocumentPreview
      adapter={adapter}
      onClose={onClose}
      headerActions={headerActions}
      initialVersionId={initialVersionId}
    />
  );
}
