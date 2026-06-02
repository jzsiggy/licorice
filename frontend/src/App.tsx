import { useEffect, useRef, useState } from "react";
import { Routes, Route, Navigate, Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  OrganizationSwitcher,
  CreateOrganization,
  UserButton,
  useOrganizationList,
} from "@clerk/clerk-react";
import { useOrgId } from "./lib/org";
import { CLERK_ENABLED } from "./lib/config";
import { api, type Deal } from "./lib/api";
import { Button } from "./components/ui";
import { EmptyState, EmptyIcons, LineIcon } from "./components/EmptyState";
import { ProjectsSidebar } from "./components/ProjectsSidebar";
import { DealWorkspace } from "./features/deals/DealWorkspace";

/** The blank canvas before a project is open. First-time firms get a clear nudge to
 *  create their first project; returning users are simply invited to pick one. */
function Home({ orgId, onCreateProject }: { orgId?: string; onCreateProject: () => void }) {
  const { data: deals } = useQuery({
    queryKey: ["deals", orgId],
    queryFn: () => api<Deal[]>("/deals"),
  });
  const firstTime = deals?.length === 0;

  return (
    <EmptyState
      tall
      icon={<LineIcon>{EmptyIcons.project}</LineIcon>}
      eyebrow={firstTime ? "Welcome" : "Your projects"}
      title={firstTime ? "Start your first project" : "Open a project"}
      description={
        firstTime
          ? "A project is a workspace for one matter — its documents, correspondence, requests, and assistant all live together. Create one to begin."
          : "Choose a project from the left to jump back in, or start a new one."
      }
      action={<Button onClick={onCreateProject}>+ New project</Button>}
    />
  );
}

/** Header right side: firm switcher + the signed-in user's menu (Clerk mode),
 *  or a static dev-firm chip in dev. */
function FirmControl() {
  if (!CLERK_ENABLED) {
    return (
      <span className="rounded-full border border-ink-900/10 bg-white px-3 py-1 text-xs text-ink-700/70">
        Dev firm
      </span>
    );
  }
  return (
    <div className="flex items-center gap-3">
      <OrganizationSwitcher
        hidePersonal
        afterCreateOrganizationUrl="/"
        afterSelectOrganizationUrl="/"
        appearance={{ elements: { rootBox: "flex items-center" } }}
      />
      <UserButton />
    </div>
  );
}

/** Shown in Clerk mode when the user has no active organization yet. */
function NeedsOrg() {
  const { userMemberships, isLoaded } = useOrganizationList({
    userMemberships: { infinite: true },
  });
  return (
    <div className="flex flex-1 items-center justify-center p-8">
      <div className="text-center">
        <div className="eyebrow mb-3 text-brass-500">Welcome</div>
        <h1 className="mb-2 font-serif text-3xl text-ink-900">Create your firm</h1>
        <p className="mb-6 text-sm text-ink-700/60">
          {isLoaded && (userMemberships?.count ?? 0) > 0
            ? "Select a firm from the switcher above, or create a new one."
            : "Set up your firm to start managing deals."}
        </p>
        <div className="inline-block rounded-xl border border-ink-900/10 bg-white p-2 shadow-sm">
          <CreateOrganization afterCreateOrganizationUrl="/" />
        </div>
      </div>
    </div>
  );
}

export default function App() {
  const { orgId, ready } = useOrgId();
  const navigate = useNavigate();
  // Bumped to ask the projects sidebar to open its "new project" form (so the
  // Home empty-state CTA can trigger creation that lives in the sidebar).
  const [newProjectNonce, setNewProjectNonce] = useState(0);

  // Switching firms invalidates the current project view — reset to home.
  const prev = useRef(orgId);
  useEffect(() => {
    if (prev.current !== orgId) {
      prev.current = orgId;
      navigate("/");
    }
  }, [orgId, navigate]);

  return (
    <div className="flex h-screen flex-col bg-transparent text-ink-900">
      <header className="flex items-center justify-between border-b border-ink-900/10 bg-paper-50/80 px-6 py-3 backdrop-blur">
        <Link to="/" className="flex items-baseline gap-2">
          <span className="font-serif text-2xl font-semibold tracking-tight text-ink-900">
            licorice<span className="text-brass-500">.ai</span>
          </span>
        </Link>
        <FirmControl />
      </header>

      <div className="flex flex-1 overflow-hidden">
        {!ready ? (
          <div className="flex flex-1 items-center justify-center text-ink-700/50">Loading…</div>
        ) : !orgId ? (
          <NeedsOrg />
        ) : (
          <>
            <ProjectsSidebar key={orgId} openNewNonce={newProjectNonce} />
            <main className="flex flex-1 overflow-hidden">
              <Routes>
                <Route
                  path="/"
                  element={
                    <Home orgId={orgId} onCreateProject={() => setNewProjectNonce((n) => n + 1)} />
                  }
                />
                <Route path="/deals/:dealId" element={<DealWorkspace />} />
                <Route path="/deals/:dealId/:section" element={<DealWorkspace />} />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </main>
          </>
        )}
      </div>
    </div>
  );
}
