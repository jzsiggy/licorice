import { API_BASE, CLERK_ENABLED, DEV_USER } from "./config";

// Set by AuthSync (Clerk mode) so the client can attach a fresh session token.
let tokenGetter: (() => Promise<string | null>) | null = null;
export function setTokenGetter(fn: (() => Promise<string | null>) | null) {
  tokenGetter = fn;
}

async function authHeaders(): Promise<Record<string, string>> {
  // Clerk mode: the bearer token carries the active organization (org_id claim),
  // so the backend reads the firm from the token — no X-Org-Id needed.
  if (CLERK_ENABLED && tokenGetter) {
    const token = await tokenGetter();
    return token ? { Authorization: `Bearer ${token}` } : {};
  }
  // Dev fallback: a single implicit firm.
  return { "X-Dev-User": DEV_USER, "X-Org-Id": "dev-org" };
}

export async function api<T>(path: string, opts: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(await authHeaders()),
    ...(opts.headers as Record<string, string> | undefined),
  };

  const res = await fetch(`${API_BASE}/api${path}`, { ...opts, headers });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

/** Fetch raw bytes from an authenticated endpoint (e.g. a document version file). */
export async function apiBlob(path: string): Promise<Blob> {
  const res = await fetch(`${API_BASE}/api${path}`, { headers: await authHeaders() });
  if (!res.ok) throw new Error(`Request failed (${res.status})`);
  return res.blob();
}

// --- Types mirroring the backend schemas ---

export interface Org {
  id: string;
  name: string;
}
export interface Me {
  id: string;
  email: string;
  name: string | null;
  orgs: Org[];
}
export interface Deal {
  id: string;
  org_id: string;
  name: string;
  type: "buy_side_mna" | "sell_side_mna";
  stage: string;
  status: string;
  project_email: string;
  review_gate_threshold: number;
  created_at: string;
}
export interface Contact {
  id: string;
  party_id: string;
  name: string;
  email: string;
  title: string | null;
}
export interface Party {
  id: string;
  deal_id: string;
  name: string;
  role: string;
  contacts: Contact[];
}
export interface Provenance {
  kind: "manual" | "email" | "data_room" | "assistant";
  label: string;
  actor: string | null;
}
export interface Document {
  id: string;
  deal_id: string;
  title: string;
  current_version_id: string | null;
  folder_id: string | null;
  kind: "diligence" | "folder";
  version_count: number;
  last_version_at: string | null;
  latest_filename: string | null;
  latest_content_type: string | null;
  latest_provenance: Provenance | null;
}
export interface Version {
  id: string;
  document_id: string;
  version_no: number;
  filename: string;
  content_type: string | null;
  author_user_id: string | null;
  status: string;
  origin: string;
  source: string | null;
  change_summary: string | null;
  created_at: string;
  provenance: Provenance | null;
}
export interface Folder {
  id: string;
  name: string;
  document_count: number;
}
export interface RedlineSpan {
  op: "equal" | "insert" | "delete";
  text: string;
}
export interface Redline {
  from_version_id: string;
  to_version_id: string;
  spans: RedlineSpan[];
}
export type TouchpointType = "email" | "meeting" | "call" | "note";
export interface Touchpoint {
  id: string;
  type: TouchpointType;
  title: string;
  body: string | null;
  occurred_at: string;
  thread_id: string | null;
}
export interface PartyRef {
  id: string;
  name: string;
  role: string;
}
export interface AttachmentRef {
  document_id: string;
  version_id: string;
  version_no: number;
  title: string;
  filename: string;
  is_new_version: boolean;
}
export interface EmailMessage {
  id: string;
  from_email: string;
  from_name: string | null;
  subject: string | null;
  body_text: string | null;
  received_at: string;
  attachments: AttachmentRef[];
}
export interface ThreadDetail {
  id: string;
  subject: string;
  summary: string | null;
  last_message_at: string | null;
  parties: PartyRef[];
  messages: EmailMessage[];
}
export interface Conversation {
  id: string;
  title: string;
  created_at: string;
}
export interface AssistantSource {
  label: string;
  snippet: string;
  source_type: string;
  source_id: string;
}
export interface AssistantMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources: AssistantSource[] | null;
  created_at: string;
}

// --- Phase 3: due diligence + data room ---
export type DDCategory =
  | "corporate"
  | "financial"
  | "ip"
  | "employment"
  | "litigation"
  | "tax"
  | "real_estate";
export type DDStatus = "open" | "in_review" | "satisfied" | "flagged";
export type Severity = "low" | "medium" | "high" | "critical";
export interface DocRef {
  document_id: string;
  version_id: string;
  version_no: number;
  title: string;
  filename: string;
}
export interface DDItem {
  id: string;
  deal_id: string;
  category: DDCategory;
  title: string;
  description: string | null;
  status: DDStatus;
  priority: "low" | "medium" | "high";
  assignee: string | null;
  uploader_note: string | null;
  not_applicable: boolean;
  documents: DocRef[];
  pending_candidates: number;
  finding_count: number;
  created_at: string;
}
export interface Candidate {
  id: string;
  dd_item_id: string;
  document_version_id: string | null;
  document_id: string | null;
  severity: Severity;
  note: string;
  location: string | null;
  status: string;
  created_at: string;
}
export interface Finding {
  id: string;
  dd_item_id: string;
  item_title: string;
  category: DDCategory;
  severity: Severity;
  note: string;
  location: string | null;
  document_id: string | null;
  document_version_id: string | null;
  created_at: string;
}
export interface Grant {
  id: string;
  email: string;
  name: string | null;
  token: string;
  portal_url: string;
  expires_at: string | null;
  revoked: boolean;
  created_at: string;
}

// --- Phase 5: client chat (attorney review side) ---
export interface PendingAnswer {
  id: string;
  session_id: string;
  question: string;
  content: string;
  sensitivity_score: number | null;
  created_at: string;
}

export const CATEGORY_LABELS: Record<DDCategory, string> = {
  corporate: "Corporate",
  financial: "Financial",
  ip: "Intellectual property",
  employment: "Employment",
  litigation: "Litigation",
  tax: "Tax",
  real_estate: "Real estate",
};
