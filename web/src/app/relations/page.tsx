"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { DataTable } from "@/components/DataTable";
import { SymbolPicker } from "@/components/SymbolPicker";
import { ErrorBox, Loading, PageHead, Seg } from "@/components/ui";
import { useApi } from "@/lib/client";
import { daysAgo } from "@/lib/format";
import type { Instrument, Relations, WatchGroup } from "@/lib/types";

type Item = { label: string; table: string; market: string; symbol: string };
const RANGES = [["1Y", 366], ["3Y", 1100], ["5Y", 1830], ["10Y", 3660]] as const;

function heat(c: number | null): string {
  if (c === null) return "transparent";
  return `color-mix(in srgb, ${c >= 0 ? "var(--s1)" : "var(--s2)"} ${Math.round(Math.min(1, Math.abs(c)) * 70)}%, transparent)`;
}

export default function RelationsPage() {
  const watch = useApi<WatchGroup[]>("watch");
  const [preset, setPreset] = useState("all");
  const [extra, setExtra] = useState<Item[]>([]);
  const [range, setRange] = useState<(typeof RANGES)[number][0]>("5Y");
  const [hi, setHi] = useState<number | null>(null);
  const base: Item[] = useMemo(() => {
    const groups = watch.data ?? [];
    const pick = preset === "all" ? groups : groups.filter((g) => g.group === preset);
    return pick.flatMap((g) => g.items.map((i) => ({ label: i.label, table: i.table, market: i.market, symbol: i.symbol })));
  }, [watch.data, preset]);
  const items = useMemo(() => [...base, ...extra.filter((e) => !base.some((b) => b.symbol === e.symbol))].slice(0, 30), [base, extra]);
  const start = daysAgo(RANGES.find((r) => r[0] === range)![1]);
  const rel = useApi<Relations>("relations", { items, start }, items.length < 2);
  const add = (i: Instrument) => { if (i.table) setExtra((e) => [...e, { label: i.name ? `${i.symbol} · ${i.name.slice(0, 22)}` : i.symbol, table: i.table!, market: i.market, symbol: i.symbol }]); };
  const link = (a: number, b: number) => {
    const q = new URLSearchParams();
    for (const it of [rel.data!.items[a], rel.data!.items[b]]) q.append("i", `${it.table}|${it.market}|${it.symbol}`);
    return `/explore?${q.toString()}`;
  };
  return (
    <>
      <PageHead title="Relations">Which series move together, and does one seem to lead another? Pick a basket, read the correlation map of daily returns, then open any pair to chart it. These are <em>leads to test</em> (point-in-time, out of sample), not findings.</PageHead>
      <div className="row" style={{ marginBottom: 10 }}>
        <select value={preset} onChange={(e) => setPreset(e.target.value)} aria-label="Basket">
          <option value="all">All headline series</option>
          {(watch.data ?? []).map((g) => <option key={g.group} value={g.group}>{g.group}</option>)}
        </select>
        <SymbolPicker onPick={add} placeholder="Add any instrument to the basket…" />
        <span className="spacer" />
        <Seg value={range} onChange={setRange} label="Window" options={RANGES.map((r) => ({ value: r[0], label: r[0] }))} />
      </div>
      {extra.length > 0 && <div className="row" style={{ marginBottom: 10 }}>{extra.map((e) => <button key={e.symbol} className="chip on" onClick={() => setExtra(extra.filter((x) => x.symbol !== e.symbol))}>{e.symbol}<span className="x">✕</span></button>)}</div>}
      {rel.error ? <ErrorBox error={rel.error} /> : !rel.data ? <Loading what="Computing correlations" /> : (
        <>
          <p className="faint" style={{ margin: "0 0 8px" }}>{rel.data.labels.length} series · {rel.data.days.toLocaleString()} days ({rel.data.start} → {rel.data.end}) · pairwise-complete daily returns</p>
          <div className="card" style={{ overflow: "auto" }}>
            <table className="heat" style={{ fontSize: 11.5 }}>
              <thead><tr><th />{rel.data.labels.map((l, j) => <th key={l} style={{ writingMode: "vertical-rl", transform: "rotate(180deg)", height: 120, padding: "6px 3px", background: hi === j ? "var(--accent-bg)" : undefined }}>{l}</th>)}</tr></thead>
              <tbody>{rel.data.corr.map((row, i) => (
                <tr key={i}><th style={{ textAlign: "left", position: "static", background: hi === i ? "var(--accent-bg)" : undefined }}>{rel.data!.labels[i]}</th>
                  {row.map((c, j) => <td key={j} style={{ background: i === j ? "var(--surface-2)" : heat(c), padding: "3px 5px", minWidth: 34 }} title={`${rel.data!.labels[i]} × ${rel.data!.labels[j]}: ${c?.toFixed(3)}`}
                    onMouseEnter={() => setHi(i === j ? null : j)}>
                    {i === j ? "" : c === null ? "" : c.toFixed(2).replace("0.", ".").replace("-.", "−.")}</td>)}</tr>))}
              </tbody>
            </table>
          </div>
          <p className="faint" style={{ fontSize: 12 }}>Blue = move together, orange = move opposite; darker = stronger. Correlation of returns is not causation and is unstable across regimes.</p>

          <div className="section"><h2>Strongest pairs and lead–lag candidates</h2>
            <div className="alert info" style={{ marginBottom: 10 }}><strong>Read lags with care.</strong> Series close at different times (Tokyo before London before New York), so a one-day “lead” of the S&amp;P 500 over the Nikkei is mostly the time zone, not information. Compare like with like (same close time) or use intraday data before believing a lag.</div>
            <DataTable csvName="relations.csv" maxHeight={460}
              rows={rel.data.pairs.slice(0, 120).map((p) => ({ ...p, lag: p.best_lag ? `${p.best_lag > 0 ? "+" : ""}${p.best_lag}` : "", lag_r: p.best_lag_corr === null ? "" : p.best_lag_corr.toFixed(2), r0: p.corr.toFixed(2), flag: p.lag_beats_same_day ? "lag > same day" : "" })) as unknown as Record<string, unknown>[]}
              columns={[{ name: "a", render: (r) => <Link href={link(r.ia as number, r.ib as number)}>{String(r.a)}</Link> }, { name: "b" }, { name: "r0", numeric: true }, { name: "lag", numeric: true }, { name: "lag_r", numeric: true }, { name: "n", numeric: true }, { name: "flag" }]} />
            <p className="faint" style={{ fontSize: 12 }}>r0 = same-day correlation. lag k &gt; 0: b follows a by k trading days; lag_r = correlation at the strongest non-zero lag within ±{rel.data.max_lag}. Click the first series to open the pair in Explore.</p>
          </div>
        </>
      )}
    </>
  );
}
