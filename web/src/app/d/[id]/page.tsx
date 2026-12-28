"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { DataTable } from "@/components/DataTable";
import { Hist } from "@/components/Hist";
import { SqlConsole } from "@/components/SqlConsole";
import { ErrorBox, Loading, PageHead, Sources, Stat, Bars } from "@/components/ui";
import { openUpdate } from "@/components/UpdateDialog";
import { useApi } from "@/lib/client";
import { compact, num } from "@/lib/format";
import type { ColumnDist, Condition, RowsResult, TableDetail, TableStats } from "@/lib/types";

const OPS: [Condition["op"], string][] = [["eq", "="], ["ne", "≠"], ["gt", ">"], ["ge", "≥"], ["lt", "<"], ["le", "≤"], ["contains", "contains"], ["in", "in (a,b,c)"], ["null", "is empty"], ["notnull", "is not empty"]];
type Filters = { market: string; symbols: string; start: string; end: string; conds: Condition[]; sort: string; dir: "asc" | "desc"; limit: number };
const NUMERIC = /Float|Int|f64|i64|i32/;

function DataTab({ t, openSql }: { t: TableDetail; openSql: (q: string) => void }) {
  const hasSymbol = t.columns.some((c) => c.name === "symbol");
  const blank: Filters = { market: "", symbols: "", start: "", end: "", conds: [], sort: "", dir: "desc", limit: 100 };
  const [f, setF] = useState<Filters>(blank);
  const [applied, setApplied] = useState<Filters>(blank);
  const [offset, setOffset] = useState(0);
  const where = applied.conds.filter((c) => c.col && (c.op === "null" || c.op === "notnull" || c.value !== ""));
  const { data, error, loading } = useApi<RowsResult>("rows", {
    table: t.id, market: applied.market || undefined, symbols: applied.symbols || undefined, start: applied.start || undefined, end: applied.end || undefined,
    where, sort: applied.sort || undefined, dir: applied.sort ? applied.dir : undefined, limit: applied.limit, offset,
  });
  const apply = () => { setApplied(f); setOffset(0); };
  const setCond = (i: number, patch: Partial<Condition>) => setF((x) => ({ ...x, conds: x.conds.map((c, j) => (j === i ? { ...c, ...patch } : c)) }));
  const [copied, setCopied] = useState(false);
  return (
    <div>
      <form className="filters" onSubmit={(e) => { e.preventDefault(); apply(); }}>
        <div className="row">
          {t.partition === "market" && (
            <select value={f.market} onChange={(e) => setF({ ...f, market: e.target.value })} aria-label="Market">
              <option value="">all markets</option>{t.partitions_detail.map((p) => <option key={p.partition} value={p.partition}>{p.partition} ({compact(p.rows)})</option>)}
            </select>
          )}
          {hasSymbol && <input type="text" placeholder="symbols: AAPL,MSFT" value={f.symbols} onChange={(e) => setF({ ...f, symbols: e.target.value })} aria-label="Symbols" />}
          {t.time.column && <>
            <label className="row faint" style={{ gap: 5 }}>from <input type="date" value={f.start} onChange={(e) => setF({ ...f, start: e.target.value })} aria-label="From date" /></label>
            <label className="row faint" style={{ gap: 5 }}>to <input type="date" value={f.end} onChange={(e) => setF({ ...f, end: e.target.value })} aria-label="To date" /></label>
          </>}
          <select value={f.sort} onChange={(e) => setF({ ...f, sort: e.target.value })} aria-label="Sort by"><option value="">{t.time.column ? `newest first (${t.time.column})` : "stored order"}</option>{t.columns.map((c) => <option key={c.name} value={c.name}>sort: {c.name}</option>)}</select>
          {f.sort && <select value={f.dir} onChange={(e) => setF({ ...f, dir: e.target.value as "asc" | "desc" })} aria-label="Direction"><option value="desc">descending</option><option value="asc">ascending</option></select>}
          <select value={f.limit} onChange={(e) => setF({ ...f, limit: Number(e.target.value) })} aria-label="Rows per page">{[50, 100, 250, 500, 1000].map((n) => <option key={n} value={n}>{n} rows</option>)}</select>
        </div>
        {f.conds.map((c, i) => (
          <div className="cond" key={i}>
            <select value={c.col} onChange={(e) => setCond(i, { col: e.target.value })} aria-label="Column">{t.columns.map((x) => <option key={x.name} value={x.name}>{x.name}</option>)}</select>
            <select value={c.op} onChange={(e) => setCond(i, { op: e.target.value as Condition["op"] })} aria-label="Operator">{OPS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
            {c.op === "null" || c.op === "notnull" ? <span /> : <input type="text" value={c.value} onChange={(e) => setCond(i, { value: e.target.value })} placeholder="value" aria-label="Value" />}
            <button type="button" className="btn" onClick={() => setF({ ...f, conds: f.conds.filter((_, j) => j !== i) })} aria-label="Remove condition">✕</button>
          </div>
        ))}
        <div className="row">
          <button type="button" className="btn" onClick={() => setF({ ...f, conds: [...f.conds, { col: t.columns.find((c) => !c.key)?.name ?? t.columns[0].name, op: "eq", value: "" }] })}>+ Add condition</button>
          <button type="submit" className="btn primary">Apply</button>
          <button type="button" className="btn" onClick={() => { setF(blank); setApplied(blank); setOffset(0); }}>Clear</button>
          <span className="faint" style={{ fontSize: 12 }}>{loading ? "loading…" : ""}</span>
        </div>
      </form>
      {error ? <ErrorBox error={error} /> : data && <>
        <div className="sqlbox" style={{ marginBottom: 10 }}>
          <pre><code>{data.sql}</code></pre>
          <button className="btn" onClick={() => openSql(data.sql.replace(/ LIMIT \d+( OFFSET \d+)?$/, "") + ` LIMIT ${applied.limit}`)} title="Edit this query in the SQL tab">Open in SQL</button>
          <button className="btn" onClick={() => { void navigator.clipboard?.writeText(data.sql); setCopied(true); setTimeout(() => setCopied(false), 1200); }}>{copied ? "Copied" : "Copy"}</button>
        </div>
        <DataTable csvName={`${t.id}.csv`} maxHeight={560} rows={data.rows} columns={data.columns.map((c) => ({ name: c.name, numeric: NUMERIC.test(c.type) }))} />
        <div className="row" style={{ marginTop: 8 }}>
          <button className="btn" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - applied.limit))}>← Previous</button>
          <span className="muted">rows {data.total ? (offset + 1).toLocaleString() : 0}–{(offset + data.returned).toLocaleString()} of {data.total.toLocaleString()}</span>
          <button className="btn" disabled={offset + data.returned >= data.total} onClick={() => setOffset(offset + applied.limit)}>Next →</button>
        </div>
      </>}
    </div>
  );
}

function Dist({ id, column, market }: { id: string; column: string; market: string }) {
  const { data, error, loading } = useApi<ColumnDist>("column_dist", { id, column, market: market || undefined });
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading what={loading ? `Reading ${column}` : "Loading"} />;
  const head = <p className="muted" style={{ margin: "0 0 8px" }}>{data.total.toLocaleString()} rows · {data.nulls.toLocaleString()} empty · about {data.distinct.toLocaleString()} distinct values</p>;
  if (data.kind === "numeric") {
    if (!data.bins?.length) return <>{head}<p className="faint">No values.</p></>;
    return <>{head}<Hist bars={data.bins.map((b) => ({ label: num(b.lo), n: b.n, hint: `${num(b.lo)} – ${num(b.hi)}: ${b.n.toLocaleString()}` }))}
      note={`1st–99th percentile${data.below || data.above ? ` · ${compact((data.below ?? 0) + (data.above ?? 0))} values outside` : ""}`} /></>;
  }
  if (data.kind === "years") return <>{head}<Hist bars={(data.values ?? []).map((v) => ({ label: v.value, n: v.n }))} note="rows per year" /></>;
  return <>{head}<Bars rows={(data.values ?? []).map((v) => ({ label: v.value || "(empty)", value: v.n }))} format={(n) => n.toLocaleString()} />
    {!!data.other && <p className="faint">+ {data.other.toLocaleString()} rows in other values</p>}</>;
}

function StatsTab({ t }: { t: TableDetail }) {
  const [market, setMarket] = useState("");
  const [col, setCol] = useState<string | null>(null);
  const { data, error, loading } = useApi<TableStats>("table_stats", { id: t.id, market: market || undefined });
  return (
    <div>
      <div className="row" style={{ marginBottom: 12 }}>
        {t.partition === "market" && <select value={market} onChange={(e) => setMarket(e.target.value)} aria-label="Market"><option value="">all markets</option>{t.partitions_detail.map((p) => <option key={p.partition} value={p.partition}>{p.partition}</option>)}</select>}
        <span className="faint">{loading ? "Profiling every column — a table with tens of millions of rows takes up to a minute the first time, then it is cached until the files change." : ""}</span>
      </div>
      {error && <ErrorBox error={error} />}
      {!data && !error && <Loading what="Profiling" />}
      {data && <>
        <div className="grid g2">
          {data.by_year.length > 0 && <div className="card"><h2>Rows per year ({data.time_column})</h2><Hist height={110} bars={data.by_year.map((y) => ({ label: String(y.year), n: y.rows }))} note={`${data.rows.toLocaleString()} rows`} /></div>}
          {data.by_partition.length > 1 && !market && <div className="card"><h2>Rows per {t.partition}</h2><Bars rows={data.by_partition.slice(0, 12).map((p) => ({ label: p.partition, value: p.rows }))} format={compact} /></div>}
        </div>
        <div className="section">
          <h2>Columns ({data.columns.length}) <span className="faint" style={{ fontWeight: 400, fontSize: 12.5 }}>click a column to see its distribution</span></h2>
          <DataTable csvName={`${t.id}-profile.csv`} maxHeight={460} onRow={(r) => setCol(String(r.name))} rows={data.columns as unknown as Record<string, unknown>[]}
            columns={[
              { name: "name", render: (r) => <code>{String(r.name)}{r.key ? " 🔑" : ""}</code> }, { name: "type" },
              { name: "null_pct", render: (r) => <><span className="nullbar"><i style={{ width: `${Math.min(100, Number(r.null_pct ?? 0))}%` }} /></span>{r.null_pct === null ? "" : `${r.null_pct}%`}</> },
              { name: "distinct", numeric: true, render: (r) => compact(r.distinct as number) }, { name: "min" }, { name: "max" },
              { name: "mean", numeric: true, render: (r) => (r.mean === undefined || r.mean === null ? "" : num(r.mean as number)) },
              { name: "p25", numeric: true, render: (r) => (r.p25 === undefined || r.p25 === null ? "" : num(r.p25 as number)) },
              { name: "p50", numeric: true, render: (r) => (r.p50 === undefined || r.p50 === null ? "" : num(r.p50 as number)) },
              { name: "p75", numeric: true, render: (r) => (r.p75 === undefined || r.p75 === null ? "" : num(r.p75 as number)) },
            ]} />
        </div>
        {col && <div className="card section"><div className="row"><h2 style={{ margin: 0 }}>Distribution of <code>{col}</code></h2><span className="spacer" /><button className="btn" onClick={() => setCol(null)}>Close</button></div><div style={{ marginTop: 10 }}><Dist id={t.id} column={col} market={market} /></div></div>}
      </>}
    </div>
  );
}

function SchemaTab({ t }: { t: TableDetail }) {
  return (
    <div>
      <div className="grid g2">
        <div className="card">
          <h2>What it is</h2>
          <p style={{ whiteSpace: "pre-line" }}>{t.description.replace(/\n(?!\n)/g, " ")}</p>
          <dl className="kv" style={{ marginTop: 10 }}>
            <dt>Unique key</dt><dd><code>{t.grain.join(", ")}</code></dd>
            <dt>Time column</dt><dd><code>{t.time.column ?? "none"}</code> <span className="muted">({t.time.kind})</span></dd>
            {t.time.available && <><dt>Available</dt><dd>{t.time.available}</dd></>}
            {t.time.pit_safe && <><dt>Point-in-time safe</dt><dd>{String(t.time.pit_safe)}</dd></>}
            <dt>Stored at</dt><dd><code>{t.path}</code></dd>
            <dt>Refresh</dt><dd><code>{t.refresh.command ?? "–"}</code> <span className="muted">({t.refresh.mode})</span></dd>
            <dt>Sources</dt><dd><Sources list={t.sources} /></dd>
          </dl>
        </div>
        <div className="card">
          <h2>Use it from the terminal</h2>
          <pre><code>{`dth describe ${t.id}\ndh get ${t.id} ${t.partition === "market" ? "--market us " : ""}${t.grain.includes("symbol") ? "--symbols AAPL " : ""}--limit 100 --out ${t.id}.csv\ndh sql "select * from ${t.id} limit 10"\ndh update ${t.id}`}</code></pre>
          {t.caveats.length > 0 && <><h3>Caveats</h3><ul style={{ margin: 0, paddingLeft: 18 }}>{t.caveats.map((c, i) => <li key={i}>{c}</li>)}</ul></>}
          {t.see_also.length > 0 && <p className="muted" style={{ marginTop: 8 }}>See also: {t.see_also.map((s) => <Link key={s} href={`/d/${s}`} style={{ marginRight: 8 }}>{s}</Link>)}</p>}
        </div>
      </div>
      <div className="section">
        <h2>Columns ({t.columns.length})</h2>
        <DataTable csvName={`${t.id}-columns.csv`} maxHeight={460} rows={t.columns.map((c) => ({ ...c, key: c.key ? "key" : "" })) as unknown as Record<string, unknown>[]}
          columns={[{ name: "name", render: (r) => <code>{String(r.name)}</code> }, { name: "type" }, { name: "unit" }, { name: "key" }, { name: "desc", wrap: true }, { name: "note", wrap: true }]} />
      </div>
    </div>
  );
}

const TABS = [["data", "Data"], ["stats", "Statistics"], ["schema", "Schema"], ["sql", "SQL"]] as const;
type Tab = (typeof TABS)[number][0];

export default function DatasetPage() {
  const { id } = useParams<{ id: string }>();
  const { data: t, error } = useApi<TableDetail>("table", { id });
  const [tab, setTab] = useState<Tab>("data");
  const [sql, setSql] = useState("");
  useEffect(() => { const h = window.location.hash.slice(1); if (TABS.some((x) => x[0] === h)) setTab(h as Tab); }, []);
  const go = (x: Tab) => { setTab(x); history.replaceState(null, "", `#${x}`); };
  const defaultSql = useMemo(() => `select * from ${id} limit 100`, [id]);
  if (error) return <ErrorBox error={error} />;
  if (!t) return <Loading />;
  return (
    <>
      <PageHead title={t.id} actions={<><Link href="/" className="btn">← Datasets</Link><button className="btn primary" onClick={() => openUpdate([t.id])}>↻ Update this dataset</button></>}>{t.title}</PageHead>
      <div className="grid g4">
        <Stat label="Rows" value={compact(t.rows)} hint={`${t.mb} MB · ${t.partitions} partition(s)`} />
        <Stat label="Symbols" value={t.symbols ? compact(t.symbols) : "–"} />
        <Stat label="Coverage" value={t.from ? String(t.from).slice(0, 4) + " → " + String(t.to).slice(0, 4) : "–"} hint={t.from ? `${String(t.from).slice(0, 10)} → ${String(t.to).slice(0, 10)}` : undefined} />
        <Stat label="Frequency" value={t.freq ?? "–"} hint={t.domain} />
      </div>
      <div className="tabs" role="tablist">{TABS.map(([v, l]) => <button key={v} role="tab" aria-selected={tab === v} className={tab === v ? "on" : ""} onClick={() => go(v)}>{l}</button>)}</div>
      {tab === "data" && <DataTab t={t} openSql={(q) => { setSql(q); go("sql"); }} />}
      {tab === "stats" && <StatsTab t={t} />}
      {tab === "schema" && <SchemaTab t={t} />}
      {tab === "sql" && <SqlConsole initial={sql || defaultSql} auto rows={7} />}
    </>
  );
}
