"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { BarChart, LineChart } from "@/components/Chart";
import { ErrorBox, Loading, PageHead, Seg } from "@/components/ui";
import { Spark } from "@/components/Chart";
import { useApi } from "@/lib/client";
import { compact, num, pct } from "@/lib/format";
import type { MacroList, SqlResult, WatchGroup } from "@/lib/types";

type Contract = { contract_code: string; commodity: string; commodity_group: string; last: string };

function Positioning() {
  const [group, setGroup] = useState("energy");
  const list = useApi<SqlResult>("sql", { query: "select contract_code, commodity, commodity_group, max(date) as last from commodity_positioning_1w group by all order by commodity_group, commodity", limit: 1000 });
  const contracts = useMemo(() => ((list.data?.rows ?? []) as unknown as Contract[]).filter((c) => c.commodity_group === group), [list.data, group]);
  const [pick, setPick] = useState("067651");
  const code = contracts.some((c) => c.contract_code === pick) ? pick : contracts[0]?.contract_code;
  const data = useApi<SqlResult>("sql", { query: `select date, m_money_long - m_money_short as managed_money_net, prod_merc_long - prod_merc_short as producers_net, swap_long - swap_short as swap_net, open_interest from commodity_positioning_1w where contract_code = '${(code ?? "").replace(/[^0-9A-Za-z]/g, "")}' order by date`, limit: 5000 }, !code);
  const rows = (data.data?.rows ?? []) as { date: string; managed_money_net: number | null; producers_net: number | null; swap_net: number | null; open_interest: number | null }[];
  return (
    <div className="card">
      <h2>Who is positioned: CFTC trader classes</h2>
      <p className="muted">Weekly net positions (long minus short, contracts) of managed money (speculators), producers/merchants (hedgers) and swap dealers. Measured on Tuesday, public the following Friday, which is what <code>available_at</code> records.</p>
      <div className="row" style={{ marginBottom: 8 }}>
        <Seg value={group} onChange={setGroup} label="Group" options={["energy", "metals", "grains", "softs", "livestock"].map((g) => ({ value: g, label: g }))} />
        <select value={code} onChange={(e) => setPick(e.target.value)} aria-label="Contract">{contracts.map((c) => <option key={c.contract_code} value={c.contract_code}>{c.commodity} · {c.contract_code}</option>)}</select>
      </div>
      {list.error ? <ErrorBox error={list.error} /> : data.error ? <ErrorBox error={data.error} /> : !rows.length ? <Loading /> : (
        <>
          <LineChart dates={rows.map((r) => r.date)} height={300} label="Net positions by trader class" yFormat={compact}
            lines={[{ name: "Managed money", values: rows.map((r) => r.managed_money_net) }, { name: "Producers / merchants", values: rows.map((r) => r.producers_net) }, { name: "Swap dealers", values: rows.map((r) => r.swap_net) }]} />
          <h3>Open interest</h3>
          <BarChart labels={rows.map((r) => r.date)} values={rows.map((r) => r.open_interest)} height={100} yFormat={compact} label="Open interest" />
        </>
      )}
    </div>
  );
}

function Monthly() {
  const list = useApi<MacroList>("macro_list", { topic: "commodity", market: "global", limit: 100 });
  const [id, setId] = useState("global.commodity.crude_oil_brent");
  const sel = list.data?.series.find((s) => s.series_id === id) ?? list.data?.series[0];
  const s = useApi<{ dates: string[]; value: (number | null)[] }>("series", { table: "macro_series", series_id: sel?.series_id, market: "global", columns: "value" }, !sel);
  return (
    <div className="card">
      <h2>Benchmark prices since 1960 (World Bank Pink Sheet)</h2>
      <p className="muted">Monthly averages in nominal US dollars. Official, long-history series for crude oil, natural gas, coal, gold, silver, copper, grains and fertilisers.</p>
      <div className="row" style={{ marginBottom: 8 }}><select value={sel?.series_id} onChange={(e) => setId(e.target.value)} aria-label="Commodity">{list.data?.series.map((x) => <option key={x.series_id} value={x.series_id}>{x.name.replace(" (World Bank Pink Sheet)", "")} · {x.unit}</option>)}</select></div>
      {s.error ? <ErrorBox error={s.error} /> : !s.data ? <Loading /> : <LineChart dates={s.data.dates} lines={[{ name: sel?.name ?? "", values: s.data.value }]} area label={sel?.name ?? "commodity"} height={280} />}
    </div>
  );
}

export default function Commodities() {
  const watch = useApi<WatchGroup[]>("watch");
  const groups = (watch.data ?? []).filter((g) => g.group === "Energy" || g.group.startsWith("Metals"));
  return (
    <>
      <PageHead title="Commodities">Oil, gas, gold, metals and agriculture: daily futures, ETFs, the S&amp;P GSCI index, monthly World Bank benchmarks since 1960, and who holds the positions (CFTC).</PageHead>
      {watch.error ? <ErrorBox error={watch.error} /> : !watch.data ? <Loading /> : groups.map((g) => (
        <div key={g.group} style={{ marginBottom: 12 }}>
          <h3>{g.group}</h3>
          <div className="grid g5">{g.items.map((it) => (
            <Link key={it.symbol} className="card tile" href={`/explore?table=${it.table}&market=${it.market}&symbol=${encodeURIComponent(it.symbol)}`}>
              <span className="name">{it.label}</span>
              <div className="meta"><div><div className="last">{num(it.last)}</div><div className={`chg ${(it.d1 ?? 0) >= 0 ? "up" : "down"}`}>{(it.d1 ?? 0) >= 0 ? "▲" : "▼"} {pct(it.d1)}</div></div>
                <Spark values={it.spark} up={it.spark[it.spark.length - 1] >= it.spark[0]} /></div>
              <span className="faint" style={{ fontSize: 11.5 }}>1Y {pct(it.y1)} · {it.symbol}</span>
            </Link>))}</div>
        </div>
      ))}
      <div className="grid section" style={{ gap: 14 }}>
        <Monthly />
        <Positioning />
      </div>
    </>
  );
}
