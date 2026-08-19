import createClient from "openapi-fetch";

import type { paths } from "./api-schema";

const TOKEN_KEY = "redcredit_token";

type Listener = () => void;
const listeners = new Set<Listener>();

function notify(): void {
  for (const listener of listeners) listener();
}

/**
 * Subscribes to token changes (login, logout, or a 401 clearing the
 * session). `web/shared/auth.ts` is the only consumer — it wraps this in
 * `useSyncExternalStore` so any component reading auth state re-renders the
 * instant the token changes, anywhere in the app.
 */
export function subscribeToken(listener: Listener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/**
 * JWT storage (AD-11): `localStorage` is the single place any part of the
 * app reads/writes the session token. No feature implements its own.
 */
export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
  notify();
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
  notify();
}

// `||` (not `??`) is deliberate: an explicitly-empty `VITE_API_BASE_URL`
// (e.g. an unset build-time env var resolving to `""`) must also fall back
// to the default, not resolve to a same-origin/empty base URL.
const baseUrl = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

/**
 * Typed API client generated from the backend's OpenAPI schema (AD-10).
 * Regenerate with `npm run openapi:generate` (backend must be running
 * locally) — `api-schema.d.ts` is never hand-edited.
 */
export const apiClient = createClient<paths>({ baseUrl });

// Single 401-handling interceptor (AD-11): every protected request goes
// through this one place. No screen/feature handles a 401 on its own —
// clearing the token here flips `useIsAuthenticated()` to false wherever
// it's read, which is what makes the app "redirect" to Login without a
// router (AD-13/consistency conventions: no client-side router).
apiClient.use({
  onRequest({ request }) {
    const token = getToken();
    if (token) {
      request.headers.set("Authorization", `Bearer ${token}`);
    }
    return request;
  },
  onResponse({ response }) {
    if (response.status === 401) {
      clearToken();
    }
    return response;
  },
});
