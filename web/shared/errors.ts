/**
 * Hand-maintained exception to AD-10 (every other type in `web/` comes from
 * `openapi-typescript`/`openapi-fetch`, generated in `api-schema.d.ts`).
 *
 * None of the 9 exception handlers in `redcredit/adapters/api/main.py` are
 * declared as `response_model`, so the OpenAPI schema never documents this
 * envelope and the generator cannot type `error.code`. This is the single,
 * deliberate exception — see ARCHITECTURE-SPINE.md AD-10. Reused by every
 * feature; never redeclared per screen.
 */
export interface ErrorEnvelope {
  error: {
    code: string;
    message: string;
  };
}

export function isErrorEnvelope(value: unknown): value is ErrorEnvelope {
  if (typeof value !== "object" || value === null || !("error" in value)) {
    return false;
  }
  const err = (value as { error?: unknown }).error;
  return (
    typeof err === "object" &&
    err !== null &&
    typeof (err as { code?: unknown }).code === "string" &&
    typeof (err as { message?: unknown }).message === "string"
  );
}
