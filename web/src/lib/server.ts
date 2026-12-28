import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { env } from "@/lib/env";

const run = promisify(execFile);

/** What every `dth api` call returns. */
export type Envelope = { ok: true; data: unknown } | { ok: false; error: string };

export const ENDPOINTS = [
  "health", "healthz", "overview", "tables", "table", "search", "sources", "markets", "instruments", "rows", "table_stats", "column_dist", "series", "compare", "relations",
  "watch", "macro_list", "macro", "sql", "skills", "skill", "quality", "update_datasets", "update_plan", "update_status",
] as const;
/** The only endpoints that change anything (start / stop the downloader); see route.ts for who may call them. */
export const ACTIONS = ["update_start", "update_cancel"] as const;

// The dashboard reads through the CLI. `dth web` hosts the CLI's API in-process (Python and DuckDB stay warm: tens of ms per call); if that is not
// reachable, every call spawns `dth api <endpoint>` instead (about a second). Either way no Parquet file is read here.
const SERVE_URL = env("SERVE_URL") || "http://127.0.0.1:8787";
const DTH_BIN = env("BIN") || "dth";
let serveDownUntil = 0;

async function viaServe(endpoint: string, params: Record<string, unknown>): Promise<Envelope | null> {
  if (Date.now() < serveDownUntil) return null;
  try {
    const res = await fetch(`${SERVE_URL}/${endpoint}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params),
      signal: AbortSignal.timeout(120_000),
      cache: "no-store",
    });
    return (await res.json()) as Envelope;
  } catch (e) {
    if (e instanceof Error && e.name === "TimeoutError") return { ok: false, error: "the query took too long" };
    serveDownUntil = Date.now() + 15_000; // not running: use the CLI directly for a while
    return null;
  }
}

export async function callDth(endpoint: string, params: Record<string, unknown> = {}): Promise<Envelope> {
  if (!(ENDPOINTS as readonly string[]).includes(endpoint) && !(ACTIONS as readonly string[]).includes(endpoint)) return { ok: false, error: `unknown endpoint '${endpoint}'` };
  const served = await viaServe(endpoint, params);
  if (served) return served;
  try {
    const { stdout } = await run(DTH_BIN, ["api", endpoint, JSON.stringify(params)], { maxBuffer: 256 * 1024 * 1024, timeout: 180_000 });
    return JSON.parse(stdout) as Envelope;
  } catch (e) {
    const err = e as { stdout?: string; code?: string; message: string };
    if (err.stdout) {
      try { return JSON.parse(err.stdout) as Envelope; } catch { /* fall through */ }
    }
    if (err.code === "ENOENT") return { ok: false, error: `the 'dth' command was not found (set DTH_BIN, or run 'make install' in the dth repository)` };
    return { ok: false, error: err.message.slice(0, 400) };
  }
}
