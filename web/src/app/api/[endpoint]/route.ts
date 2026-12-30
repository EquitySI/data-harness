import { NextRequest, NextResponse } from "next/server";
import { ACTIONS, callDth } from "@/lib/server";
import { env } from "@/lib/env";

export const dynamic = "force-dynamic";

const deny = (status: number, error: string) => NextResponse.json({ ok: false, error }, { status, headers: { "Cache-Control": "no-store" } });

/** Starting or stopping an update: POST only, and only where updates are on (`dth web` sets DTH_READONLY when they are not).
 *  Who gets an answer at all is decided before Next.js, for every route: web/address.mjs. */
function actionAllowed(req: NextRequest): string | null {
  if (env("READONLY")) return "updates are off on this server: it is read-only (DTH_READONLY), or open to the network without DTH_WEB_UPDATES=1";
  if (req.method !== "POST") return "this action needs a POST";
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
