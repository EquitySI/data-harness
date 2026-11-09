"use client";
import { useEffect, useRef, useState } from "react";
import { DataTable } from "@/components/DataTable";
import { ErrorBox, PageHead } from "@/components/ui";
import { api, useApi } from "@/lib/client";
import type { SqlResult, TableInfo } from "@/lib/types";

const EXAMPLES: [string, string][] = [
  ["Stocks per market", "select market, count(distinct symbol) as stocks, min(date) as first, max(date) as last\nfrom equity_ohlcv_1d group by market order by stocks desc"],
  ["Brent vs WTI spread", "select b.date, b.close as brent, w.close as wti, b.close - w.close as spread\nfrom future_ohlcv_1d b join future_ohlcv_1d w on b.date = w.date and w.symbol = 'CL=F'\nwhere b.symbol = 'BZ=F' and b.date >= '2024-01-01' order by b.date desc"],
  ["Gold, last 10 closes", "select date, close, volume from future_ohlcv_1d where symbol = 'GC=F' order by date desc limit 10"],
  ["Free float as announced", "select symbol, index_code, effective_date, free_float_factor\nfrom free_float where market = 'vn' order by effective_date desc limit 20"],
  ["Latest unemployment by country", "select market, date, value from macro_series\nwhere series_id like '%.labor.unemployment_rate_oecd' qualify row_number() over (partition by market order by date desc) = 1 order by value desc"],
  ["Series that exist for a topic", "select series_id, name, frequency, source from macro_series_meta where topic = 'commodity' order by name"],
];

export default function SqlPage() {
  const [q, setQ] = useState(EXAMPLES[0][1]);
  const [res, setRes] = useState<SqlResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [ms, setMs] = useState<number | null>(null);
  const tbl = useApi<TableInfo[]>("tables");
  const [open, setOpen] = useState<string | null>(null);
  const cols = useApi<{ columns: { name: string; type: string }[] }>("table", { id: open }, !open);
  const ta = useRef<HTMLTextAreaElement>(null);
  const run = async () => {
    setBusy(true); setErr(null);
    const t0 = performance.now();
    try { setRes(await api<SqlResult>("sql", { query: q, limit: 2000 })); setMs(performance.now() - t0); }
    catch (e) { setErr((e as Error).message); setRes(null); }
    finally { setBusy(false); }
  };
  useEffect(() => { void run(); /* first example on load */ // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return (
    <>
      <PageHead title="SQL">DuckDB over the whole lake. Every table id is a view (hive partitions included), so <code>select … from equity_ohlcv_1d</code> just works. Read-only: one SELECT, WITH, DESCRIBE or SUMMARIZE at a time.</PageHead>
      <div className="grid" style={{ gridTemplateColumns: "minmax(0,1fr) 240px", alignItems: "start" }}>
        <div>
          <textarea ref={ta} rows={8} value={q} onChange={(e) => setQ(e.target.value)} spellCheck={false} aria-label="SQL query"
            onKeyDown={(e) => { if ((e.metaKey || e.ctrlKey) && e.key === "Enter") { e.preventDefault(); void run(); } }} />
          <div className="row" style={{ margin: "8px 0" }}>
            <button className="btn primary" onClick={() => void run()} disabled={busy}>{busy ? "Running…" : "Run  (Ctrl+Enter)"}</button>
            {ms !== null && !err && <span className="faint">{Math.round(ms)} ms</span>}
            <span className="spacer" />
            <select aria-label="Examples" value="" onChange={(e) => { if (e.target.value) setQ(EXAMPLES[Number(e.target.value)][1]); }}><option value="">Examples…</option>{EXAMPLES.map((x, i) => <option key={x[0]} value={i}>{x[0]}</option>)}</select>
          </div>
          {err && <ErrorBox error={err} />}
          {res && <>
            {res.truncated && <p className="faint">Showing the first {res.returned.toLocaleString()} rows.</p>}
            <DataTable csvName="query.csv" maxHeight={520} rows={res.rows} columns={res.columns.map((c) => ({ name: c.name, numeric: /INT|FLOAT|DOUBLE|DECIMAL/i.test(c.type) }))} />
          </>}
        </div>
        <aside className="card" style={{ maxHeight: 640, overflow: "auto" }}>
          <h2>Tables</h2>
          {(tbl.data ?? []).map((t) => (
            <div key={t.id}>
              <button className="chip" style={{ margin: "2px 0", width: "100%", textAlign: "left", borderRadius: 6 }} onClick={() => setOpen(open === t.id ? null : t.id)}>{open === t.id ? "▾" : "▸"} {t.id}</button>
              {open === t.id && cols.data && <div className="faint mono" style={{ padding: "2px 8px 6px", lineHeight: 1.6 }}>
                {(cols.data as unknown as { columns: { name: string; type: string }[] }).columns.map((c) => <div key={c.name} title={c.type}>{c.name} <span style={{ opacity: .6 }}>{c.type}</span></div>)}
                <button className="btn" style={{ marginTop: 4, padding: "2px 8px" }} onClick={() => { setQ(`select * from ${t.id} limit 20`); ta.current?.focus(); }}>select *</button>
              </div>}
            </div>
          ))}
        </aside>
      </div>
    </>
  );
}
