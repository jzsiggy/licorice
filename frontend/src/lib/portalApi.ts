// Portal API — access is determined by the signed-in user's email (the backend
// reads it from the Clerk session). There is no per-link token: every call just
// sends the bearer token; the backend resolves what this email may do.
import type { Redline, Version } from "./api";
import { API_BASE, CLERK_ENABLED, DEV_USER } from "./config";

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
  request_id: string | null;
  request_name: string | null;
}
export interface PortalAccess {
  email: string;
  items: AccessItem[];
}
export interface PortalItem {
  id: string;
  title: string;
  description: string | null;
}
export interface PortalUpload {
  document_id: string;
  version_id: string;
  version_no: number;
  version_count: number;
  filename: string;
  content_type: string | null;
  item_id: string | null;
  created_at: string;
}
export interface PortalRequestView {
  request_id: string;
  request_name: string;
  deal_id: string;
  deal_name: string;
  uploader_email: string;
  items: PortalItem[];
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

// --- Per-request data room ---
export const portalRequestView = (dealId: string, requestId: string) =>
  pget<PortalRequestView>(`/portal/deals/${dealId}/requests/${requestId}`);

export async function portalUpload(
  dealId: string,
  requestId: string,
  itemId: string,
  file: File,
  documentId?: string,
): Promise<PortalUpload> {
  const form = new FormData();
  form.append("file", file);
  form.append("item_id", itemId);
  if (documentId) form.append("document_id", documentId);
  return pjson<PortalUpload>(
    await fetch(`${API_BASE}/api/portal/deals/${dealId}/requests/${requestId}/uploads`, {
      method: "POST",
      headers: await authHeaders(),
      body: form,
    }),
  );
}

export const portalVersions = (dealId: string, requestId: string, documentId: string) =>
  pget<Version[]>(`/portal/deals/${dealId}/requests/${requestId}/documents/${documentId}/versions`);

export async function portalRedline(
  dealId: string,
  requestId: string,
  documentId: string,
  toVersionId: string,
  fromVersionId?: string,
): Promise<Redline> {
  const params = new URLSearchParams({ to_version_id: toVersionId });
  if (fromVersionId) params.set("from_version_id", fromVersionId);
  return pget<Redline>(
    `/portal/deals/${dealId}/requests/${requestId}/documents/${documentId}/redline?${params}`,
  );
}

export async function portalFileBlob(
  dealId: string,
  requestId: string,
  versionId: string,
): Promise<Blob> {
  const res = await fetch(
    `${API_BASE}/api/portal/deals/${dealId}/requests/${requestId}/file/${versionId}`,
    { headers: await authHeaders() },
  );
  if (!res.ok) throw new Error(`Request failed (${res.status})`);
  return res.blob();
}

// --- Client chat — multiple conversations per deal ---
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
