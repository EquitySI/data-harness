"use client";
import { Suspense, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { LineChart } from "@/components/Chart";
import { DataTable } from "@/components/DataTable";
import { ErrorBox, Loading, PageHead } from "@/components/ui";
import { useApi, useDebounced } from "@/lib/client";
import type { MacroList, MarketRow } from "@/lib/types";

type MacroOne = { meta: import("@/lib/types").MacroMeta; series: { dates: string[]; value: (number | null)[]; points: number; last_date?: string } };

function Detail({ id }: { id: string }) {
  const { data, error } = useApi<MacroOne>("macro", { series_id: id });
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const m = data.meta, s = data.series;
  return (
    <div className="card" style={{ marginBottom: 14 }}>
      <h2>{m.name}</h2>
      <p className="muted"><code>{m.series_id}</code> · {m.frequency} · {m.unit ?? "no unit"} · {m.seasonal_adj ?? "n/a"} · source <strong>{m.source}</strong>{m.source_code ? ` (${m.source_code})` : ""} · typically published {m.lag_days ?? "?"} days after the period ends</p>
      {m.description && <p className="muted">{m.description}</p>}
      <LineChart dates={s.dates} lines={[{ name: m.name, values: s.value }]} area label={m.name} height={300} />
      <p className="faint" style={{ fontSize: 12 }}>{s.points.toLocaleString()} observations · last {s.last_date} · <code>dh plot --series {m.series_id}</code></p>
    </div>
  );
}

function MacroInner() {
  const sp = useSearchParams();
  const router = useRouter();
  const sel = sp.get("series");
  const [q, setQ] = useState("");
  const [market, setMarket] = useState("");
  const [topic, setTopic] = useState("");
  const [source, setSource] = useState("");
  const dq = useDebounced(q);
  const mk = useApi<MarketRow[]>("markets");
  const list = useApi<MacroList>("macro_list", { q: dq, market: market || undefined, topic: topic || undefined, source: source || undefined, limit: 200 });
  const markets = useMemo(() => (mk.data ?? []).filter((m) => (m.macro_series ?? 0) > 0), [mk.data]);
  return (
    <>
      <PageHead title="Macro">Policy rates, inflation, growth, labour, trade, debt and commodity prices for {markets.length} countries and regions, from central banks and official statistical agencies.</PageHead>
      {sel && <Detail id={sel} />}
      <div className="row" style={{ marginBottom: 10 }}>
        <input type="search" placeholder="Search series, e.g. unemployment, brent, policy rate…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search macro series" />
        <select value={market} onChange={(e) => setMarket(e.target.value)} aria-label="Market"><option value="">all markets</option>{markets.map((m) => <option key={m.market} value={m.market}>{m.name} ({m.macro_series})</option>)}</select>
        <select value={topic} onChange={(e) => setTopic(e.target.value)} aria-label="Topic"><option value="">all topics</option>{list.data?.facets.topic.map((f) => <option key={f.value} value={f.value}>{f.value} ({f.n})</option>)}</select>
        <select value={source} onChange={(e) => setSource(e.target.value)} aria-label="Source"><option value="">all sources</option>{list.data?.facets.source.map((f) => <option key={f.value} value={f.value}>{f.value} ({f.n})</option>)}</select>
      </div>
      {list.error ? <ErrorBox error={list.error} /> : !list.data ? <Loading /> : (
        <>
          <p className="faint" style={{ margin: "0 0 6px" }}>{list.data.total.toLocaleString()} series{list.data.total > 200 ? " (first 200 shown, narrow the filters)" : ""}. Click one to chart it.</p>
          <DataTable csvName="macro-series.csv" maxHeight={520} rows={list.data.series as unknown as Record<string, unknown>[]}
            onRow={(r) => { router.replace(`/macro?series=${encodeURIComponent(String(r.series_id))}`); window.scrollTo({ top: 0, behavior: "smooth" }); }}
            columns={[{ name: "series_id" }, { name: "name", wrap: true }, { name: "market" }, { name: "topic" }, { name: "frequency" }, { name: "unit" }, { name: "source" }]} />
        </>
      )}
    </>
  );
}
export default function Macro() { return <Suspense fallback={<Loading />}><MacroInner /></Suspense>; }
