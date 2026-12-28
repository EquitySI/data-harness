import { NextResponse } from "next/server";
import { env } from "@/lib/env";

export const dynamic = "force-dynamic";

const SERVE_URL = env("SERVE_URL") || "http://127.0.0.1:8787";
const headers = { "Cache-Control": "no-store" };

/** Liveness for Docker and Traefik: this server is up and the JSON API behind it (`dth web`) answers. Reads no data, so it is fast. */
export async function GET() {
  try {
    const res = await fetch(`${SERVE_URL}/healthz`, { cache: "no-store", signal: AbortSignal.timeout(2_000) });
    if (res.ok) return NextResponse.json({ ok: true, data: { status: "ok", api: true } }, { headers });
  } catch {
    // fall through: the API is not reachable
  }
  return NextResponse.json({ ok: false, error: "the dth API is not reachable" }, { status: 503, headers });
}
