# licorice.ai — M&A Legal Tool (Proof of Concept)

AI-assisted system of record for boutique M&A law firms. A deal lives in the
product: parties, documents (versioned, with redlines), correspondence, due
diligence, and closing — with AI woven through. This repo currently implements
**Phase 0 — Foundation & documents**, **Phase 1 — Passive capture**,
**Phase 2 — Deal-aware assistant**, **Phase 3 — Due diligence & data room**, and
**Phase 5 — Client chatbot**. (Phase 4, closing checklists, was intentionally rolled back.)

Phase 1 adds: a unique inbound email address per deal, a Resend webhook that
parses inbound mail (Svix-verified), auto-creates a party for every participant
on a captured email (Claude labels name + role from the signature/context when it
can; otherwise the address is added with a blank role for the attorney to label,
and the firm's own users + the deal inbox are skipped),
thread grouping (by reply headers + normalized subject), AI thread summaries
(with a deterministic fallback when no Claude key is set), and a unified
activity timeline with manual meeting/call/note entry. Email processing runs as
a Celery task (inline in dev via `CELERY_EAGER`, a real worker in prod).

Inbound **attachments are captured as documents**: the worker hydrates the
metadata-only webhook by fetching the body/headers and attachment bytes from
Resend's API (`/emails/receiving/{id}` and `.../attachments`), or uses inline
base64 in the local simulation. Whether an attachment is a **new version** of an
existing document or a new one is decided by **content** (Claude judges if it
revises an existing instrument, with embedding-similarity as a fallback) — not
by filename. New versions get a change summary; captured files are linked back
to the email and shown on its thread. Manual uploads and emailed attachments
share one version-creation path (`app/services/versioning.py`).

Phase 2 adds the AI assistant: document/email/note text is embedded into
pgvector on write (Voyage AI `voyage-law-2`, with a local fallback when no
`VOYAGE_API_KEY`); a retrieval loop strictly scoped to one `deal_id` assembles
context and asks Claude, with cited sources; an assistant chat with **multiple
conversations** (a conversations rail to switch/start, auto-named from the first
question); AI
document drafts held in a **draft state** (`origin=assistant`) that an attorney
publishes; and plain-language **change summaries** on each new document version.

The product tracks a fixed allow-list of document types — **text, CSV, PDF, Word
(.docx), and worksheets (.xlsx)**. Anything else (images, archives, …) is rejected
on manual/data-room upload and skipped from email attachments (single `is_supported`
allow-list in `services/extract.py`). Text is extracted server-side (pypdf /
python-docx / openpyxl) so redlines, summaries, embeddings, and the assistant work
across all of them. Every version gets a summary in its timeline slot: a change
summary vs. the prior version, or a short "what this document is" summary for the
first version.

Documents are **organized into folders** on the attorney side: a built-in **Due
diligence** view (everything that came through the data room, read-only here) plus
**custom named folders** for the deal's own documents. Manual uploads go into the
selected folder; **emailed attachments are auto-filed by AI** into the best-fitting
existing folder (or a sensibly-named new one). Each document and version carries its
**provenance** — emailed (with sender), manually uploaded (with the attorney's
email), or a data-room upload (with the uploader). A shared, **type-aware document
preview** renders the actual file inline (PDFs in a viewer, `.docx` via docx-preview,
`.xlsx`/CSV as tables, text as text), lets you switch between versions, and shows the
redline + change summary between a version and its predecessor. The same preview and
thumbnails are used in the data room, where the other side organizes uploads by topic
folder, sees a version count per document, and adds a new version by opening the exact
document it revises.

Phase 3 adds **due diligence and the data room**: a deal-type starter request
checklist (Claude-generated, attorney-pruned) organized by M&A category; a
**magic-link data room** where the other side (a deal-scoped `external_access_grant`
token — no Clerk account) sees only the requests and their own uploads; uploaded
documents are versioned (content-matched), tagged to a request, and the item flips
to "in review"; an **AI review** produces candidate findings (severity + note +
location) that an attorney **accepts** (into a clean, human-authored findings table)
or dismisses; and a high-severity **findings rollup** across the deal. The
external-access mechanism is reused by the Phase 5 client chatbot. In the data
room, requests are grouped into a folder per topic (category).

Phase 5 adds the **client chatbot**: clients reach it through the `/portal` (reusing the
Phase 3 external-access mechanism, `client` role); they can hold **multiple conversations**
(a conversations rail, same as the attorney assistant) scoped — by retrieval, not just
prompt — to **published documents and deal status only**; internal touchpoints,
emails, findings, and draft documents are never retrievable (asserted by a test).
Each answer is scored for sensitivity (0–100) and held for attorney approval when it
meets the per-deal **review-gate threshold**; a policy floor always routes clearly
advisory questions to an attorney regardless of the slider. The attorney sets the
threshold, reviews/edits/approves held answers, and manages client links.

## Stack

- **Backend:** Python 3.12 / FastAPI, SQLAlchemy + Alembic, Celery + Redis
- **DB:** PostgreSQL + pgvector
- **Storage:** S3-compatible (MinIO locally)
- **Auth:** Clerk (firm users) — with a dev fallback so it runs without keys
- **Frontend:** React + Vite + TypeScript + Tailwind
- **AI:** Anthropic Claude (from Phase 2)

## Prerequisites

- Docker Desktop (for Postgres, Redis, MinIO)
- [`uv`](https://docs.astral.sh/uv/) (Python toolchain) — `curl -LsSf https://astral.sh/uv/install.sh | sh`
- Node 18+

## Running locally

```bash
# 1. Infrastructure (Postgres+pgvector, Redis, MinIO + bucket)
cd infra && docker compose up -d

# 2. Backend
cd ../backend
cp ../.env.example .env          # dev defaults work as-is (Clerk left blank)
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000

# 3. Frontend (new terminal)
cd ../frontend
cp .env.example .env
npm install
npm run dev                       # http://localhost:5173
```

Open http://localhost:5173, create a firm, then a deal, add parties/contacts,
upload a document, upload a second version, and view the redline between them.

To exercise Phase 1 capture without a real Resend account, POST a simulated
inbound email to the webhook (signature verification is off when
`RESEND_WEBHOOK_SECRET` is empty). Use the deal's inbox shown on its page:

```bash
curl -X POST localhost:8000/api/webhooks/resend/inbound -H "Content-Type: application/json" -d '{
  "data": {
    "email_id": "demo_1",
    "from": "Jane Seller <jane@target.com>",
    "to": ["<DEAL_INBOX>"],
    "subject": "Indemnity cap",
    "text": "We propose a 10% cap.",
    "headers": [{"name": "Message-ID", "value": "<m1@target.com>"}]
  }
}'
```

The thread then appears on the deal's activity timeline, matched to the party
whose contact is `jane@target.com`. In production, point Resend Inbound at this
webhook and run a Celery worker: `celery -A app.workers.celery_app worker`
(set `CELERY_EAGER=false`).

### Auth & firms (Clerk Organizations)

**Firms are Clerk Organizations** — membership, invitations, roles, and the firm
switcher are managed by Clerk. A deal's owning firm is the **active organization**
from the user's Clerk session (the `org_id` claim); deals are stored in our DB,
scoped to that org id. (There's no nested "workspace" in Clerk, so projects/deals
stay app-managed under the org.)

- **Dev (default):** leave `CLERK_*` / `VITE_CLERK_PUBLISHABLE_KEY` blank. The
  frontend sends `X-Dev-User` + `X-Org-Id: dev-org`; everything runs under one
  implicit firm, no login.
- **Clerk:** to enable real firms:
  1. In the Clerk dashboard, **enable Organizations**.
  2. Set the backend `.env`: `CLERK_SECRET_KEY`, `CLERK_PUBLISHABLE_KEY`,
     `CLERK_JWKS_URL`, `CLERK_ISSUER`; and the frontend `.env`:
     `VITE_CLERK_PUBLISHABLE_KEY`. Restart both.
  3. The backend reads the firm from the session token's `org_id` claim, which
     Clerk includes by default when an organization is active. (If you use a
     custom JWT template, include `org_id`.)
  The header shows Clerk's `<OrganizationSwitcher>`; users create/switch firms and
  invite members there. A user with no organization is prompted to create one.

**External guests (data room / client chat)** sign in with Clerk at a single
`/portal` — there's **no per-link token**. Access is determined entirely by the
**signed-in email**. The portal uses the **same cascading two-sidebar shell** as the
attorney app — a deals rail, then a per-deal options rail (data room / chat), then the
content — built from the same shared sidebar/rail and folder components. The data room
reuses the Documents page's folder rail; each action resolves the matching grant from
`(email, deal, role)`. An attorney "invites" a guest by creating a grant
for their email; the guest just signs in at `/portal`. The backend reads the email
from the session token's `email` claim, falling back to Clerk's Backend API (add
`email` to your Clerk JWT template to skip that lookup). Dev mode uses `X-Dev-User`
as the identity.

### AI features (Phase 1–2)

The product runs without AI keys — thread summaries and retrieval fall back to
deterministic stubs. For real output set, in `backend/.env`:

- `ANTHROPIC_API_KEY` — Claude-generated thread/change summaries, assistant
  answers, and document drafts.
- `VOYAGE_API_KEY` — Voyage `voyage-law-2` embeddings for semantic retrieval
  (without it, retrieval uses a non-semantic local fallback).

## Tests

```bash
cd backend && uv run pytest      # redline diff unit tests
```

## Layout

- `backend/app/models` — SQLAlchemy models (orgs, deals, parties, documents, versions, touchpoints)
- `backend/app/api` — FastAPI routers
- `backend/app/services` — storage (S3) and redline diffing
- `frontend/src/features` — deal workspace UI
- `frontend/src/components/RedlineViewer.tsx` — inline insertion/deletion view
- `infra/docker-compose.yml` — local services
