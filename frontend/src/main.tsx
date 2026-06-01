import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { QueryClientProvider } from "@tanstack/react-query";
import { ClerkProvider, SignedIn, SignedOut, RedirectToSignIn } from "@clerk/clerk-react";

import App from "./App";
import { PortalRoot } from "./features/portal/PortalRoot";
import { queryClient } from "./lib/queryClient";
import { ClerkOrgProvider, DevOrgProvider } from "./lib/org";
import { AuthSync } from "./lib/AuthSync";
import { CLERK_ENABLED, CLERK_PUBLISHABLE_KEY } from "./lib/config";
import "./index.css";

// The firm app. Firms are Clerk Organizations; in dev (no keys) a single
// implicit firm stands in.
function FirmApp() {
  if (!CLERK_ENABLED) {
    return (
      <DevOrgProvider>
        <App />
      </DevOrgProvider>
    );
  }
  return (
    <ClerkProvider publishableKey={CLERK_PUBLISHABLE_KEY}>
      <SignedIn>
        <AuthSync />
        <ClerkOrgProvider>
          <App />
        </ClerkOrgProvider>
      </SignedIn>
      <SignedOut>
        <RedirectToSignIn />
      </SignedOut>
    </ClerkProvider>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          {/* External guest portal — access by signed-in email, its own Clerk sign-in. */}
          <Route path="/portal/*" element={<PortalRoot />} />
          <Route path="/*" element={<FirmApp />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  </React.StrictMode>,
);
