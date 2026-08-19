import { useState, type FormEvent } from "react";

import { useLogin } from "@/shared/auth";
import { isErrorEnvelope } from "@/shared/errors";
import { Button } from "@/shared/ui/button";
import { Input } from "@/shared/ui/input";
import { Label } from "@/shared/ui/label";

/**
 * Login gate (EXPERIENCE.md > Information Architecture): sits before the
 * app shell, not a tab. Calls `POST /auth/login`; on success `useLogin`
 * stores the JWT (AD-11) and `App` swaps to `Shell`. Invalid credentials
 * render inline next to the password field — never a toast
 * (EXPERIENCE.md > State Patterns > "Invalid credentials").
 */
export function Login() {
  const [login, setLogin] = useState("");
  const [password, setPassword] = useState("");
  const loginMutation = useLogin();

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (loginMutation.isPending) return;
    if (!login.trim() || !password.trim()) return;
    loginMutation.mutate({ login, password });
  }

  // `noValidate` (below) means HTML5 `required` never blocks submission, so
  // `handleSubmit` guards blank fields itself instead of relying on it.
  //
  // Only a real `ErrorEnvelope` (backend rejected the credentials) drives
  // the password field's `aria-invalid`/error slot — a network failure with
  // no envelope is not a rejected password, so it renders in a general,
  // non-field-specific error area instead (EXPERIENCE.md > State Patterns >
  // "Invalid credentials" is about rejected credentials only).
  const errorEnvelope =
    loginMutation.isError && isErrorEnvelope(loginMutation.error) ? loginMutation.error : null;
  const passwordErrorMessage = errorEnvelope?.error.message ?? null;
  const generalErrorMessage =
    loginMutation.isError && !errorEnvelope ? "No se pudo conectar. Intenta de nuevo." : null;

  return (
    <div className="flex min-h-screen items-center justify-center bg-background px-4">
      <div className="w-full max-w-sm rounded-md border border-border bg-surface p-6 shadow-sm">
        <h1 className="text-heading text-primary">ReDCredit</h1>
        <p className="mt-1 text-text-secondary">Inicia sesión para continuar</p>

        <form className="mt-6 flex flex-col gap-4" onSubmit={handleSubmit} noValidate>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="login">Usuario</Label>
            <Input
              id="login"
              name="login"
              autoComplete="username"
              value={login}
              onChange={(event) => setLogin(event.target.value)}
              disabled={loginMutation.isPending}
              required
            />
          </div>

          <div className="flex flex-col gap-1.5">
            <Label htmlFor="password">Contraseña</Label>
            <Input
              id="password"
              name="password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              aria-invalid={passwordErrorMessage ? true : undefined}
              aria-describedby={passwordErrorMessage ? "password-error" : undefined}
              disabled={loginMutation.isPending}
              required
            />
            {passwordErrorMessage ? (
              <p id="password-error" role="alert" className="text-label text-danger">
                {passwordErrorMessage}
              </p>
            ) : null}
          </div>

          {generalErrorMessage ? (
            <p role="alert" className="text-label text-danger">
              {generalErrorMessage}
            </p>
          ) : null}

          <Button type="submit" disabled={loginMutation.isPending} className="mt-1">
            {loginMutation.isPending ? "Ingresando..." : "Ingresar"}
          </Button>
        </form>
      </div>
    </div>
  );
}
