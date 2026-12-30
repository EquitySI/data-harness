/** Next.js calls this once when the server starts. Without the address rules (web/address.mjs) every answer is an error. */
export function register() {
  if (process.env.NEXT_RUNTIME === "nodejs" && !(globalThis as Record<symbol, unknown>)[Symbol.for("dth.address.rules")]) {
    throw new Error("the address rules are not loaded: start the dashboard with `dth web`, or Node with --import ./address.mjs");
  }
}
