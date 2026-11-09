import { NextRequest, NextResponse } from "next/server";
import { callDh } from "@/lib/server";

export const dynamic = "force-dynamic";

async function handle(req: NextRequest, ctx: { params: Promise<{ endpoint: string }> }) {
  const { endpoint } = await ctx.params;
  let params: Record<string, unknown> = {};
  if (req.method === "POST") {
    try { params = await req.json(); } catch { return NextResponse.json({ ok: false, error: "body must be JSON" }, { status: 400 }); }
  } else {
    params = Object.fromEntries(req.nextUrl.searchParams.entries());
  }
  const out = await callDh(endpoint, params);
  return NextResponse.json(out, { status: out.ok ? 200 : 400, headers: { "Cache-Control": "no-store" } });
}

export const GET = handle;
export const POST = handle;
