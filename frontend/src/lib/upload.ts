import { api, type Version } from "./api";

interface InitResponse {
  upload_url: string;
  s3_key: string;
  document_id: string;
}

/**
 * Upload a file as a new document version: ask the backend for a presigned PUT,
 * upload the bytes directly to storage, then register the version. For text
 * files we also send the extracted text so the redline/AI features can use it.
 */
export async function uploadVersion(
  dealId: string,
  file: File,
  opts: { title: string; documentId?: string; folderId?: string | null },
): Promise<Version> {
  const init = await api<InitResponse>(`/deals/${dealId}/documents/upload-init`, {
    method: "POST",
    body: JSON.stringify({
      title: opts.title,
      filename: file.name,
      content_type: file.type || "application/octet-stream",
      document_id: opts.documentId ?? null,
      folder_id: opts.folderId ?? null,
    }),
  });

  const putRes = await fetch(init.upload_url, {
    method: "PUT",
    headers: { "Content-Type": file.type || "application/octet-stream" },
    body: file,
  });
  if (!putRes.ok) throw new Error(`Upload failed (${putRes.status})`);

  const isText = file.type.startsWith("text/") || /\.(txt|md|csv)$/i.test(file.name);
  const extractedText = isText ? await file.text() : null;

  return api<Version>(`/deals/${dealId}/documents/upload-complete`, {
    method: "POST",
    body: JSON.stringify({
      document_id: init.document_id,
      s3_key: init.s3_key,
      filename: file.name,
      content_type: file.type || null,
      extracted_text: extractedText,
    }),
  });
}
