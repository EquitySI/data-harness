"use client";
import { useEffect, useRef, useState } from "react";
import { DataTable } from "@/components/DataTable";
import { ErrorBox } from "@/components/ui";
import { api } from "@/lib/client";
import type { SqlResult } from "@/lib/types";

/** Read-only SQL over the whole lake (every dataset id is a view). `auto` runs the query when the console opens. */
export function SqlConsole({ initial, auto = false, rows = 8, examples = [] }: { initial: string; auto?: boolean; rows?: number; examples?: [string, string][] }) {
  const [q, setQ] = useState(initial);
  const [res, setRes] = useState<SqlResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [ms, setMs] = useState<number | null>(null);
  const ta = useRef<HTMLTextAreaElement>(null);
  const run = async (query = q) => {
    setBusy(true); setErr(null);
    const t0 = performance.now();
    try { setRes(await api<SqlResult>("sql", { query, limit: 2000 })); setMs(performance.now() - t0); }
    catch (e) { setErr((e as Error).message); setRes(null); }
    finally { setBusy(false); }
  };
  useEffect(() => { setQ(initial); if (auto) void run(initial); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [initial]);
  return (
    <div>
      <textarea ref={ta} rows={rows} value={q} onChange={(e) => setQ(e.target.value)} spellCheck={false} aria-label="SQL query"
        onKeyDown={(e) => { if ((e.metaKey || e.ctrlKey) && e.key === "Enter") { e.preventDefault(); void run(); } }} />
      <div className="row" style={{ margin: "8px 0" }}>
        <button className="btn primary" onClick={() => void run()} disabled={busy}>{busy ? "Running…" : "Run  (Ctrl+Enter)"}</button>
        {ms !== null && !err && <span className="faint">{Math.round(ms)} ms</span>}
        <span className="spacer" />
        {examples.length > 0 && <select aria-label="Examples" value="" onChange={(e) => { if (e.target.value) setQ(examples[Number(e.target.value)][1]); }}>
          <option value="">Examples…</option>{examples.map((x, i) => <option key={x[0]} value={i}>{x[0]}</option>)}</select>}
      </div>
      {err && <ErrorBox error={err} />}
      {res && <>
        {res.truncated && <p className="faint">Showing the first {res.returned.toLocaleString()} rows.</p>}
        <DataTable csvName="query.csv" maxHeight={520} rows={res.rows} columns={res.columns.map((c) => ({ name: c.name, numeric: /INT|FLOAT|DOUBLE|DECIMAL/i.test(c.type) }))} />
      </>}
    </div>
  );
}
