import { useEffect, useState, type ReactNode } from "react";
import { Routes, Route, Navigate, Link } from "react-router-dom";
import {
  ClerkProvider,
  SignedIn,
  SignedOut,
  SignIn,
  UserButton,
  useAuth,
} from "@clerk/clerk-react";
import { PortalDealsSidebar, PortalEmptyState, PortalWorkspace } from "./PortalPage";
import { setPortalTokenGetter } from "../../lib/portalApi";
import { CLERK_ENABLED, CLERK_PUBLISHABLE_KEY } from "../../lib/config";

/** Guest portal at /portal. Access is by signed-in email — no per-link token. */
export function PortalRoot() {
  if (!CLERK_ENABLED) return <PortalLayout signOut={false} />;
  return (
    <ClerkProvider publishableKey={CLERK_PUBLISHABLE_KEY}>
      <SignedOut>
        <SignInGate />
      </SignedOut>
      <SignedIn>
        <PortalTokenGate>
          <PortalLayout signOut />
        </PortalTokenGate>
      </SignedIn>
    </ClerkProvider>
  );
}

function PortalLayout({ signOut }: { signOut: boolean }) {
  return (
    <div className="flex h-screen flex-col bg-transparent text-ink-900">
      <header className="flex items-center justify-between border-b border-ink-900/10 bg-paper-50/80 px-6 py-3 backdrop-blur">
        <Link to="/portal" className="flex items-baseline gap-2">
          <span className="font-serif text-xl font-semibold tracking-tight text-ink-900">
            licorice<span className="text-brass-500">.ai</span>
          </span>
          <span className="eyebrow text-ink-700/50">Portal</span>
        </Link>
        {signOut && <UserButton />}
      </header>
      <div className="flex flex-1 overflow-hidden">
        <PortalDealsSidebar />
        <main className="flex flex-1 overflow-hidden">
          <Routes>
            <Route index element={<PortalEmptyState />} />
            <Route path="deals/:dealId" element={<PortalWorkspace />} />
            <Route path="deals/:dealId/chat" element={<PortalWorkspace />} />
            <Route path="deals/:dealId/requests/:requestId" element={<PortalWorkspace />} />
            <Route path="*" element={<Navigate to="/portal" replace />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}

function SignInGate() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-6 bg-transparent p-6">
      <div className="text-center">
        <div className="eyebrow mb-2 text-brass-500">Secure access</div>
        <h1 className="font-serif text-2xl text-ink-900">Sign in to your deal portal</h1>
        <p className="mt-1 text-sm text-ink-700/60">
          Use the email address your invitation was sent to.
        </p>
      </div>
      <SignIn
        routing="virtual"
        forceRedirectUrl="/portal"
        signUpForceRedirectUrl="/portal"
      />
    </div>
  );
}

function PortalTokenGate({ children }: { children: ReactNode }) {
  const { getToken } = useAuth();
  const [ready, setReady] = useState(false);
  useEffect(() => {
    setPortalTokenGetter(() => getToken());
    setReady(true);
    return () => setPortalTokenGetter(null);
  }, [getToken]);
  if (!ready)
    return <div className="flex h-screen items-center justify-center text-ink-700/50">Loading…</div>;
  return <>{children}</>;
}
