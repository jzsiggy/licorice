// Portal API — access is determined by the signed-in user's email (the backend
// reads it from the Clerk session). There is no per-link token: every call just
// sends the bearer token; the backend resolves what this email may do.
import { CATEGORY_LABELS, type DDCategory, type DDStatus, type Redline, type Version } from "./api";
import { API_BASE, CLERK_ENABLED, DEV_USER } from "./config";

export { CATEGORY_LABELS };
export type { DDCategory, DDStatus };

let portalTokenGetter: (() => Promise<string | null>) | null = null;
export function setPortalTokenGetter(fn: (() => Promise<string | null>) | null) {
  portalTokenGetter = fn;
}

async function authHeaders(): Promise<Record<string, string>> {
  if (CLERK_ENABLED && portalTokenGetter) {
    const t = await portalTokenGetter();
    return t ? { Authorization: `Bearer ${t}` } : {};
  }
  return { "X-Dev-User": DEV_USER }; // dev fallback identity
}

export type PortalRole = "data_room_uploader" | "client";
export interface AccessItem {
  deal_id: string;
  deal_name: string;
  role: PortalRole;
}
export interface PortalAccess {
  email: string;
  items: AccessItem[];
}
export interface PortalRequest {
  id: string;
  category: DDCategory;
  title: string;
  description: string | null;
  status: DDStatus;
  uploader_note: string | null;
  not_applicable: boolean;
}
export interface PortalUpload {
  document_id: string;
  version_id: string;
  version_no: number;
  version_count: number;
  filename: string;
  content_type: string | null;
  dd_item_id: string | null;
  created_at: string;
}
export interface PortalView {
  deal_name: string;
  uploader_email: string;
  requests: PortalRequest[];
  uploads: PortalUpload[];
}
export interface ClientMessage {
  id: string;
  role: "client" | "assistant";
  content: string;
  status: "sent" | "pending_review" | "approved";
  created_at: string;
}
export interface ChatSession {
  id: string;
  title: string;
  created_at: string;
}

async function pjson<T>(res: Response): Promise<T> {
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail ?? "Not available");
  return res.json();
}
async function pget<T>(path: string): Promise<T> {
  return pjson<T>(await fetch(`${API_BASE}/api${path}`, { headers: await authHeaders() }));
}

async function ppost<T>(path: string, body: unknown): Promise<T> {
  return pjson<T>(
    await fetch(`${API_BASE}/api${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...(await authHeaders()) },
      body: JSON.stringify(body),
    }),
  );
}

export const portalAccess = () => pget<PortalAccess>("/portal/access");
export const dataRoomView = (dealId: string) =>
  pget<PortalView>(`/portal/deals/${dealId}/data-room`);

export async function portalUpdateRequest(
  dealId: string,
  itemId: string,
  body: { note?: string | null; not_applicable?: boolean },
): Promise<PortalRequest> {
  return pjson<PortalRequest>(
    await fetch(`${API_BASE}/api/portal/deals/${dealId}/requests/${itemId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...(await authHeaders()) },
      body: JSON.stringify(body),
    }),
  );
}

// Client chat — multiple conversations per deal, like the attorney assistant.
export const portalChatSessions = (dealId: string) =>
  pget<ChatSession[]>(`/portal/deals/${dealId}/chat/sessions`);
export const portalCreateSession = (dealId: string, title = "New conversation") =>
  ppost<ChatSession>(`/portal/deals/${dealId}/chat/sessions`, { title });
export async function portalRenameSession(dealId: string, sessionId: string, title: string) {
  return pjson<ChatSession>(
    await fetch(`${API_BASE}/api/portal/deals/${dealId}/chat/sessions/${sessionId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...(await authHeaders()) },
      body: JSON.stringify({ title }),
    }),
  );
}
export const portalChatHistory = (dealId: string, sessionId: string) =>
  pget<ClientMessage[]>(`/portal/deals/${dealId}/chat/sessions/${sessionId}/messages`);
export const portalChatSend = (dealId: string, sessionId: string, content: string) =>
  ppost<ClientMessage>(`/portal/deals/${dealId}/chat/sessions/${sessionId}/messages`, { content });
export async function portalDeleteSession(dealId: string, sessionId: string) {
  const res = await fetch(`${API_BASE}/api/portal/deals/${dealId}/chat/sessions/${sessionId}`, {
    method: "DELETE",
    headers: await authHeaders(),
  });
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail ?? "Could not delete");
}

export async function portalUpload(
  dealId: string,
  ddItemId: string,
  file: File,
  documentId?: string,
): Promise<PortalUpload> {
  const form = new FormData();
  form.append("file", file);
  form.append("dd_item_id", ddItemId);
  if (documentId) form.append("document_id", documentId);
  return pjson<PortalUpload>(
    await fetch(`${API_BASE}/api/portal/deals/${dealId}/uploads`, {
      method: "POST",
      headers: await authHeaders(),
      body: form,
    }),
  );
}

export const portalVersions = (dealId: string, documentId: string) =>
  pget<Version[]>(`/portal/deals/${dealId}/documents/${documentId}/versions`);

export async function portalRedline(
  dealId: string,
  documentId: string,
  toVersionId: string,
  fromVersionId?: string,
): Promise<Redline> {
  const params = new URLSearchParams({ to_version_id: toVersionId });
  if (fromVersionId) params.set("from_version_id", fromVersionId);
  return pget<Redline>(`/portal/deals/${dealId}/documents/${documentId}/redline?${params}`);
}

export async function portalFileBlob(dealId: string, versionId: string): Promise<Blob> {
  const res = await fetch(`${API_BASE}/api/portal/deals/${dealId}/file/${versionId}`, {
    headers: await authHeaders(),
  });
  if (!res.ok) throw new Error(`Request failed (${res.status})`);
  return res.blob();
}
