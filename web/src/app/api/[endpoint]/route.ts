import { NextRequest, NextResponse } from "next/server";
import { ACTIONS, callDth } from "@/lib/server";
import { env } from "@/lib/env";

export const dynamic = "force-dynamic";

const deny = (status: number, error: string) => NextResponse.json({ ok: false, error }, { status, headers: { "Cache-Control": "no-store" } });

/** Starting or stopping an update: POST from this site only, and not on a read-only server (DTH_READONLY=1). Reading endpoints are open. */
function actionAllowed(req: NextRequest): string | null {
  if (env("READONLY")) return "updates are disabled on this server (read-only)";
  if (req.method !== "POST") return "this action needs a POST";
  if (req.headers.get("sec-fetch-site") === "cross-site") return "this action must be called from the dashboard itself";
  const origin = req.headers.get("origin");
  if (origin && new URL(origin).host !== req.headers.get("host")) return "this action must be called from the dashboard itself";
  return null;
}

async function handle(req: NextRequest, ctx: { params: Promise<{ endpoint: string }> }) {
  const { endpoint } = await ctx.params;
  if ((ACTIONS as readonly string[]).includes(endpoint)) {
    const why = actionAllowed(req);
    if (why) return deny(403, why);
  }
  let params: Record<string, unknown> = {};
  if (req.method === "POST") {
    try { params = await req.json(); } catch { return deny(400, "body must be JSON"); }
  } else {
    params = Object.fromEntries(req.nextUrl.searchParams.entries());
  }
  const out = await callDth(endpoint, params);
  return NextResponse.json(out, { status: out.ok ? 200 : 400, headers: { "Cache-Control": "no-store" } });
}

export const GET = handle;
export const POST = handle;
