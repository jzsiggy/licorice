import { createContext, useContext, type ReactNode } from "react";
import { useOrganization } from "@clerk/clerk-react";

/** The active firm = the active Clerk Organization id, or "dev-org" in dev mode.
 *  `ready` is false while Clerk is still loading the active org. */
interface OrgCtx {
  orgId: string | null;
  ready: boolean;
}

const Ctx = createContext<OrgCtx>({ orgId: "dev-org", ready: true });

/** Dev fallback: a single implicit firm; the api client sends X-Org-Id: dev-org. */
export function DevOrgProvider({ children }: { children: ReactNode }) {
  return <Ctx.Provider value={{ orgId: "dev-org", ready: true }}>{children}</Ctx.Provider>;
}

/** Clerk mode: the active org comes from Clerk and rides in the session token. */
export function ClerkOrgProvider({ children }: { children: ReactNode }) {
  const { organization, isLoaded } = useOrganization();
  return (
    <Ctx.Provider value={{ orgId: organization?.id ?? null, ready: isLoaded }}>
      {children}
    </Ctx.Provider>
  );
}

export const useOrgId = () => useContext(Ctx);
