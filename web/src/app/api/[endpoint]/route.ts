import { NextRequest, NextResponse } from "next/server";
import { ACTIONS, callDth } from "@/lib/server";
import { env } from "@/lib/env";

export const dynamic = "force-dynamic";

const deny = (status: number, error: string) => NextResponse.json({ ok: false, error }, { status, headers: { "Cache-Control": "no-store" } });

const isAddress = (name: string) => /^\d{1,3}(\.\d{1,3}){3}$/.test(name) || name.startsWith("[");

/** Starting or stopping an update: POST from a page of this server only, reached by an address, localhost or the name it was given, and only where updates are on
 *  (`dth web` sets DTH_READONLY when they are not). Reading endpoints are open. */
function actionAllowed(req: NextRequest): string | null {
  if (env("READONLY")) return "updates are off on this server: it is read-only (DTH_READONLY), or open to the network without DTH_WEB_UPDATES=1";
  if (req.method !== "POST") return "this action needs a POST";
  const host = req.headers.get("host") ?? "";
  const name = host.replace(/:\d+$/, "").toLowerCase();
  if (!isAddress(name) && !["localhost", env("HOST").toLowerCase(), env("PUBLISHED_HOST").toLowerCase()].includes(name || "-")) return "this action needs the address or the name of this server (DTH_PUBLISHED_HOST)";
  const origin = req.headers.get("origin");
  const site = req.headers.get("sec-fetch-site");
  if ((origin !== null && origin.replace(/^https?:\/\//, "") !== host) || (site !== null && site !== "same-origin" && site !== "none")) return "this action must be called from the dashboard itself";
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
