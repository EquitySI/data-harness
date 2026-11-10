"use client";
import { useRef, useState } from "react";
import { SqlConsole } from "@/components/SqlConsole";
import { PageHead } from "@/components/ui";
import { useApi } from "@/lib/client";
import type { TableDetail, TableInfo } from "@/lib/types";

const EXAMPLES: [string, string][] = [
  ["Stocks per market", "select market, count(distinct symbol) as stocks, min(date) as first, max(date) as last\nfrom equity_ohlcv_1d group by market order by stocks desc"],
  ["Largest TOPIX weights", "select symbol, index_weight, effective_date from index_weights\nwhere \"index\" = 'TOPIX' order by index_weight desc limit 20"],
  ["Free float by market", "select market, count(*) as stocks, round(median(free_float_ratio), 2) as median_free_float\nfrom share_structure where free_float_ratio is not null group by market order by stocks desc"],
  ["Gold, last 10 closes", "select date, close, volume from future_ohlcv_1d where symbol = 'GC=F' order by date desc limit 10"],
  ["Describe a dataset", "describe equity_ohlcv_1d"],
  ["Summarize a dataset", "summarize select close, volume from equity_ohlcv_1d where market = 'jp'"],
];

export default function SqlPage() {
  const tbl = useApi<TableInfo[]>("tables");
  const [open, setOpen] = useState<string | null>(null);
  const [q, setQ] = useState(EXAMPLES[0][1]);
  const cols = useApi<TableDetail>("table", { id: open }, !open);
  const key = useRef(0);
  const pick = (query: string) => { key.current += 1; setQ(query + (key.current % 2 ? "" : " ")); };   // a new string re-runs the console even for the same text
  return (
    <>
      <PageHead title="SQL">DuckDB over the whole lake. Every dataset id is a view (partitions included), so <code>select … from equity_ohlcv_1d</code> just works. Read-only: one SELECT, WITH, DESCRIBE or SUMMARIZE at a time.</PageHead>
      <div className="grid" style={{ gridTemplateColumns: "minmax(0,1fr) 240px", alignItems: "start" }}>
        <SqlConsole initial={q} auto rows={9} examples={EXAMPLES} />
        <aside className="card" style={{ maxHeight: 680, overflow: "auto" }}>
          <h2>Datasets</h2>
          {(tbl.data ?? []).map((t) => (
            <div key={t.id}>
              <button className="chip" style={{ margin: "2px 0", width: "100%", textAlign: "left", borderRadius: 6 }} onClick={() => setOpen(open === t.id ? null : t.id)}>{open === t.id ? "▾" : "▸"} {t.id}</button>
              {open === t.id && cols.data && <div className="faint mono" style={{ padding: "2px 8px 6px", lineHeight: 1.6 }}>
                {cols.data.columns.map((c) => <div key={c.name} title={c.desc}>{c.name} <span style={{ opacity: .6 }}>{c.type}</span></div>)}
                <button className="btn" style={{ marginTop: 4, padding: "2px 8px" }} onClick={() => pick(`select * from ${t.id} limit 20`)}>select *</button>
              </div>}
            </div>
          ))}
        </aside>
      </div>
    </>
  );
}
