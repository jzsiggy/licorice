import { useEffect, useRef } from "react";
import { Routes, Route, Navigate, Link, useNavigate } from "react-router-dom";
import {
  OrganizationSwitcher,
  CreateOrganization,
  UserButton,
  useOrganizationList,
} from "@clerk/clerk-react";
import { useOrgId } from "./lib/org";
import { CLERK_ENABLED } from "./lib/config";
import { ProjectsSidebar } from "./components/ProjectsSidebar";
import { DealWorkspace } from "./features/deals/DealWorkspace";

function Home() {
  return (
    <div className="flex flex-1 items-center justify-center text-ink-700/50">
      Select a project on the left, or create one.
    </div>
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
            <ProjectsSidebar key={orgId} />
            <main className="flex flex-1 overflow-hidden">
              <Routes>
                <Route path="/" element={<Home />} />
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
