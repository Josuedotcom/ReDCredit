/**
 * The single money formatter for `web/` (AD-5). The backend always
 * serializes `Decimal` amounts as a JSON string, specifically so the
 * frontend never re-parses one into a JS `float` and reintroduces rounding
 * error. This is the only place in the app allowed to touch a raw money
 * string — no feature calls `Intl.NumberFormat` (or anything else) on a
 * money value directly, and nothing in `web/` does `+`/`parseFloat`
 * arithmetic on one either. Any total or derived figure the UI shows comes
 * already computed from the backend.
 *
 * `Numeric(12, 2)` in Postgres backs every money column today, so amounts
 * always carry exactly two decimal places — enforced below by
 * `MONEY_PATTERN` rather than trusted blindly.
 *
 * Deliberately never calls `Number()`/`parseFloat()`/does arithmetic on
 * `amount` (AD-5, SPEC.md Constraints: "float nunca representa dinero, en
 * ningún punto del sistema, incluido el frontend") — the string is split
 * and reassembled by hand so a value that never fit safely in a JS
 * `number` never has to.
 */
const MONEY_PATTERN = /^-?\d+\.\d{2}$/;

/** Not a valid `Numeric(12,2)` string — never mistakable for `$X.XXX,XX`. */
const INVALID_MONEY_PLACEHOLDER = "—";

/**
 * Formats a money string (e.g. `"150000.00"`) for display, with
 * `font-variant-numeric: tabular-nums` applied via the `money` Tailwind
 * utility (`DESIGN.md.typography.money`) — apply that class alongside this
 * function's output, this function only produces the digits/currency
 * symbol, never the styling.
 *
 * Matches `Intl.NumberFormat("es-CO", { style: "currency", currency: "COP",
 * minimumFractionDigits: 2, maximumFractionDigits: 2 })`'s output for any
 * valid input (including the non-breaking space it inserts between `$` and
 * the digits), produced here via string splitting/regex instead of
 * `Intl`/`Number` so the money string is never coerced to a float.
 */
export function formatMoney(amount: string): string {
  if (!MONEY_PATTERN.test(amount)) {
    return INVALID_MONEY_PLACEHOLDER;
  }

  const negative = amount.startsWith("-");
  const unsigned = negative ? amount.slice(1) : amount;
  const [integerPart, decimalPart] = unsigned.split(".");
  const withThousands = integerPart.replace(/\B(?=(\d{3})+(?!\d))/g, ".");

  return `${negative ? "-" : ""}$ ${withThousands},${decimalPart}`;
}
