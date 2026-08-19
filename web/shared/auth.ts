import { useCallback, useSyncExternalStore } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient, clearToken, getToken, setToken, subscribeToken } from "./apiClient";
import type { ErrorEnvelope } from "./errors";
import { queryKeys } from "./queryClient";

/** Reactive read of the current JWT (AD-11: `localStorage`, single source of truth). */
export function useAuthToken(): string | null {
  return useSyncExternalStore(subscribeToken, getToken);
}

/** True once a token exists in storage. Flips to false the moment the 401 interceptor clears it. */
export function useIsAuthenticated(): boolean {
  return useAuthToken() !== null;
}

/**
 * `GET /auth/me` — the JWT payload only carries `usuario_id` as `sub`, so
 * this is how the shell learns the logged-in operator's `nombre` post-login.
 */
export function useMe() {
  const isAuthenticated = useIsAuthenticated();
  return useQuery({
    queryKey: queryKeys.usuario.me(),
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/auth/me");
      if (error) throw error as ErrorEnvelope;
      return data;
    },
    enabled: isAuthenticated,
  });
}

export interface LoginCredentials {
  login: string;
  password: string;
}

/** `POST /auth/login` — stores the JWT (AD-11) and primes `/auth/me` on success. */
export function useLogin() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (credentials: LoginCredentials) => {
      const { data, error } = await apiClient.POST("/auth/login", {
        body: credentials,
      });
      if (error) throw error as ErrorEnvelope;
      // Defensive: a malformed/empty response body must never silently set
      // a broken/undefined token (AD-11) — fail loudly instead.
      if (!data?.access_token) {
        throw new Error("Respuesta de login inválida: falta access_token");
      }
      return data;
    },
    onSuccess: (data) => {
      setToken(data.access_token);
      void queryClient.invalidateQueries({ queryKey: queryKeys.usuario.me() });
    },
  });
}

/** Clears the session (AD-11) and drops all cached server state (AD-9). */
export function useLogout(): () => void {
  const queryClient = useQueryClient();
  return useCallback(() => {
    clearToken();
    queryClient.clear();
  }, [queryClient]);
}
