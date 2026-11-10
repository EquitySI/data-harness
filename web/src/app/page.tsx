"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { DataTable } from "@/components/DataTable";
import { Hist } from "@/components/Hist";
import { ErrorBox, Loading, PageHead, Stat, TrustBadge } from "@/components/ui";
import { openUpdate } from "@/components/UpdateDialog";
import { useApi } from "@/lib/client";
import { compact } from "@/lib/format";
import type { TableInfo } from "@/lib/types";

/** Home: every dataset of the lake with size, coverage and freshness; open one to filter its rows, profile it or query it. */
export default function Datasets() {
  const router = useRouter();
  const { data, error } = useApi<TableInfo[]>("tables");
  const [q, setQ] = useState("");
  const [dom, setDom] = useState("all");
  const [staleOnly, setStaleOnly] = useState(false);
  const domains = useMemo(() => Array.from(new Set((data ?? []).map((t) => t.domain))), [data]);
  const list = useMemo(() => (data ?? []).filter((t) => (dom === "all" || t.domain === dom) && (!staleOnly || t.stale)
    && (!q || `${t.id} ${t.title} ${t.tags.join(" ")}`.toLowerCase().includes(q.toLowerCase()))), [data, q, dom, staleOnly]);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const rows = data.reduce((a, t) => a + t.rows, 0), mb = data.reduce((a, t) => a + t.mb, 0), stale = data.filter((t) => t.stale).length;
  const bySize = [...data].sort((a, b) => b.rows - a.rows);
  const trust = data.flatMap((t) => t.sources.map((s) => s.trust)).reduce<Record<string, number>>((m, t) => ({ ...m, [t]: (m[t] ?? 0) + 1 }), {});
  return (
    <>
      <PageHead title="Datasets" actions={<button className="btn primary" onClick={() => openUpdate()}>↻ Update data</button>}>
        {data.length} datasets in one lake. Open one to filter and read its rows, see its statistics, or query it with SQL.
      </PageHead>
      <div className="grid g4">
        <Stat label="Datasets" value={data.length} hint={`${data.filter((t) => t.rows).length} with data`} />
        <Stat label="Rows" value={compact(rows)} hint={`${(mb / 1000).toFixed(1)} GB of Parquet`} />
        <Stat label="Out of date" value={stale} hint={stale ? "later than their cadence allows" : "all within their cadence"} />
        <Stat label="Sources" value={Object.entries(trust).map(([k, v]) => `${v} ${k}`).join(" · ")} hint="by trust tier" />
      </div>
      <div className="card section">
        <h2>Rows per dataset</h2>
        <Hist height={90} bars={bySize.map((t) => ({ label: t.id, n: t.rows, hint: `${t.id}: ${t.rows.toLocaleString()} rows` }))} note="datasets, largest first (hover for the name)" />
      </div>
      <div className="row" style={{ margin: "18px 0 12px" }}>
        <input type="search" placeholder="Search datasets: oil, free float, funding…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search datasets" />
        {["all", ...domains].map((d) => <button key={d} className={`chip ${dom === d ? "on" : ""}`} onClick={() => setDom(d)}>{d}</button>)}
        <label className="row" style={{ gap: 5 }}><input type="checkbox" checked={staleOnly} onChange={(e) => setStaleOnly(e.target.checked)} /> out of date only</label>
      </div>
      <DataTable csvName="datasets.csv" maxHeight={760} rows={list as unknown as Record<string, unknown>[]}
        onRow={(r) => router.push(`/d/${r.id}`)}
        columns={[
          { name: "id", render: (r) => <Link href={`/d/${r.id}`} className="mono" onClick={(e) => e.stopPropagation()}>{String(r.id)}</Link> },
          { name: "title", wrap: true },
          { name: "domain" },
          { name: "rows", numeric: true, render: (r) => compact(r.rows as number) },
          { name: "symbols", numeric: true, render: (r) => ((r.symbols as number) ? compact(r.symbols as number) : "") },
          { name: "coverage", render: (r) => (r.from ? `${String(r.from).slice(0, 10)} → ${String(r.to).slice(0, 10)}` : "") },
          { name: "age_days", numeric: true, render: (r) => (r.age_days === null ? "" : <span className={`badge ${r.stale ? "stale" : "fresh"}`} title={r.stale ? "Later than its cadence allows" : "Within its cadence"}>{String(r.age_days)} d</span>) },
          { name: "freq" },
          { name: "mb", numeric: true },
          { name: "sources", render: (r) => <span className="row" style={{ gap: 4 }}>{(r.sources as TableInfo["sources"]).map((s) => <TrustBadge key={s.id} trust={s.trust} />).slice(0, 3)}</span> },
          { name: "update", render: (r) => (r.updatable
            ? <button className="btn" style={{ padding: "2px 8px" }} onClick={(e) => { e.stopPropagation(); openUpdate([String(r.id)]); }} title="Download the latest data of this dataset">↻</button>
            : <span className="faint" title={String(r.update_note ?? "")}>snapshot</span>) },
        ]} />
    </>
  );
}
