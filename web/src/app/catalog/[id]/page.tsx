"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { DataTable } from "@/components/DataTable";
import { ErrorBox, Loading, PageHead, Sources, Stat } from "@/components/ui";
import { useApi } from "@/lib/client";
import { compact } from "@/lib/format";
import type { RowsResult, TableDetail } from "@/lib/types";

function Preview({ t }: { t: TableDetail }) {
  const [market, setMarket] = useState("");
  const [symbol, setSymbol] = useState("");
  const [applied, setApplied] = useState<{ market: string; symbol: string }>({ market: "", symbol: "" });
  const hasSymbol = t.grain.includes("symbol");
  const { data, error, loading } = useApi<RowsResult>("rows", { table: t.id, market: applied.market || undefined, symbols: applied.symbol || undefined, limit: 200 });
  return (
    <div className="section">
      <h2>Preview rows</h2>
      <form className="row" style={{ marginBottom: 8 }} onSubmit={(e) => { e.preventDefault(); setApplied({ market, symbol }); }}>
        {t.partition === "market" && (
          <select value={market} onChange={(e) => { setMarket(e.target.value); setApplied({ market: e.target.value, symbol }); }} aria-label="Market">
            <option value="">all markets</option>{t.partitions_detail.map((p) => <option key={p.partition} value={p.partition}>{p.partition} ({compact(p.rows)})</option>)}
          </select>
        )}
        {hasSymbol && <input type="text" placeholder="symbol(s), e.g. AAPL,MSFT" value={symbol} onChange={(e) => setSymbol(e.target.value)} aria-label="Symbols" />}
        {hasSymbol && <button className="btn" type="submit">Apply</button>}
        <span className="faint" style={{ fontSize: 12 }}>newest first{loading ? " · loading…" : ""}</span>
      </form>
      {error ? <ErrorBox error={error} /> : data && <DataTable csvName={`${t.id}.csv`} total={data.total} rows={data.rows} columns={data.columns.map((c) => ({ name: c.name, numeric: /Float|Int/.test(c.type) }))} maxHeight={480} />}
    </div>
  );
}

export default function TablePage() {
  const { id } = useParams<{ id: string }>();
  const { data: t, error } = useApi<TableDetail>("table", { id });
  if (error) return <ErrorBox error={error} />;
  if (!t) return <Loading />;
  return (
    <>
      <PageHead title={t.id} actions={<Link href="/catalog">← Catalog</Link>}>{t.title}</PageHead>
      <div className="grid g4">
        <Stat label="Rows" value={compact(t.rows)} hint={`${t.mb} MB · ${t.partitions} partition(s)`} />
        <Stat label="Symbols" value={t.symbols ? compact(t.symbols) : "–"} />
        <Stat label="Coverage" value={t.from ? String(t.from).slice(0, 4) + " → " + String(t.to).slice(0, 4) : "–"} hint={t.from ? `${String(t.from).slice(0, 10)} → ${String(t.to).slice(0, 10)}` : undefined} />
        <Stat label="Frequency" value={t.freq ?? "–"} hint={t.domain} />
      </div>
      <div className="grid g2 section">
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
            {t.skills.length > 0 && <><dt>Skills</dt><dd>{t.skills.map((s) => <Link key={s} href={`/skills/${s}`} style={{ marginRight: 8 }}>/dh:{s}</Link>)}</dd></>}
          </dl>
        </div>
        <div className="card">
          <h2>Use it</h2>
          <pre><code>{`dh describe ${t.id}\ndh sample ${t.id} -n 5\ndh get ${t.id} ${t.partition === "market" ? "--market us " : ""}${t.grain.includes("symbol") ? "--symbols AAPL " : ""}--limit 100 --out ${t.id}.csv\ndh sql "select * from ${t.id} limit 10"`}</code></pre>
          <pre><code>{`import data_harness as dh\ndf = dh.load("${t.id}"${t.partition === "market" ? ', market="us"' : ""})`}</code></pre>
          {t.caveats.length > 0 && <><h3>Caveats</h3><ul style={{ margin: 0, paddingLeft: 18 }}>{t.caveats.map((c, i) => <li key={i}>{c}</li>)}</ul></>}
          {t.see_also.length > 0 && <p className="muted" style={{ marginTop: 8 }}>See also: {t.see_also.map((s) => <Link key={s} href={`/catalog/${s}`} style={{ marginRight: 8 }}>{s}</Link>)}</p>}
        </div>
      </div>
      <div className="section">
        <h2>Columns ({t.columns.length})</h2>
        <DataTable csvName={`${t.id}-columns.csv`} maxHeight={420} rows={t.columns.map((c) => ({ ...c, key: c.key ? "key" : "" })) as unknown as Record<string, unknown>[]}
          columns={[{ name: "name", render: (r) => <code>{String(r.name)}</code> }, { name: "type" }, { name: "unit" }, { name: "key" }, { name: "desc", wrap: true }, { name: "note", wrap: true }]} />
      </div>
      {t.partitions_detail.length > 1 && (
        <div className="section">
          <h2>Coverage by {t.partition}</h2>
          <DataTable maxHeight={320} rows={t.partitions_detail as unknown as Record<string, unknown>[]} columns={[{ name: "partition" }, { name: "rows", numeric: true }, { name: "symbols", numeric: true }, { name: "min" }, { name: "max" }, { name: "mb", numeric: true }]} />
        </div>
      )}
      <Preview t={t} />
    </>
  );
}
