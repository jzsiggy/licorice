export const CLERK_PUBLISHABLE_KEY = import.meta.env.VITE_CLERK_PUBLISHABLE_KEY ?? "";
export const CLERK_ENABLED = CLERK_PUBLISHABLE_KEY.length > 0;
export const DEV_USER = import.meta.env.VITE_DEV_USER ?? "attorney@licorice.ai";

// Base URL of the backend API. Empty in dev so requests stay relative ("/api/…")
// and go through the Vite proxy; set to e.g. "https://api.yourco.com" in prod.
export const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";
