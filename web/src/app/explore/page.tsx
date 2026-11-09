"use client";
import { Suspense, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { BarChart, LineChart, PALETTE } from "@/components/Chart";
import { SymbolPicker } from "@/components/SymbolPicker";
import { ErrorBox, Loading, PageHead, Seg, Stat } from "@/components/ui";
import { useApi } from "@/lib/client";
import { compact, daysAgo, num, pct } from "@/lib/format";
import type { Compare, Instrument, Series } from "@/lib/types";

type Item = { table: string; market: string; symbol: string; name?: string | null };
const RANGES = [["1M", 31], ["6M", 183], ["1Y", 366], ["5Y", 1830], ["10Y", 3660], ["Max", 0]] as const;
const keyOf = (i: Item) => `${i.table}|${i.market}|${i.symbol}`;

function parse(sp: URLSearchParams): Item[] {
  const list = sp.getAll("i");
  if (list.length) return list.map((s) => { const [table, market, symbol] = s.split("|"); return { table, market, symbol }; }).filter((i) => i.table && i.symbol);
  const t = sp.get("table"), m = sp.get("market"), s = sp.get("symbol");
  return t && s ? [{ table: t, market: m || "", symbol: s }] : [{ table: "index_ohlcv_1d", market: "us", symbol: "^GSPC", name: "S&P 500" }];
}

function Single({ item, start, log }: { item: Item; start: string | undefined; log: boolean }) {
  const hasAdj = item.table !== "fx_ohlcv_1d" && item.table !== "future_ohlcv_1d" && item.table !== "index_ohlcv_1d";
  const cols = hasAdj ? "close,adj_close,volume" : "close,volume";
  const { data, error, loading } = useApi<Series>("series", { table: item.table, market: item.market, symbol: item.symbol, columns: cols, start, max_points: 3000 });
  const [which, setWhich] = useState<"close" | "adj_close">("close");
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading what="Loading series" />;
  const y = (data[which] ?? data.close) as (number | null)[];
  const vals = y.filter((v): v is number => v !== null);
  const vol = (data.volume as (number | null)[] | undefined) ?? [];
  const hasVol = vol.some((v) => v);
  const chg = vals.length > 1 ? (vals[vals.length - 1] / vals[0] - 1) * 100 : null;
  return (
    <div style={{ opacity: loading ? 0.6 : 1 }}>
      <div className="grid g4" style={{ marginBottom: 12 }}>
        <Stat label="Last" value={num(vals[vals.length - 1])} hint={data.last_date} />
        <Stat label="Change in range" value={<span className={chg !== null && chg < 0 ? "down" : "up"}>{pct(chg)}</span>} hint={`${data.points.toLocaleString()} observations`} />
        <Stat label="Low · High" value={`${num(Math.min(...vals))} · ${num(Math.max(...vals))}`} />
        <Stat label="Period" value={`${data.dates[0]?.slice(0, 10)}`} hint={`to ${data.dates[data.dates.length - 1]?.slice(0, 10)}${data.step > 1 ? ` · every ${data.step}th point shown` : ""}`} />
      </div>
      <div className="card">
        {hasAdj && <div className="row" style={{ marginBottom: 6 }}><Seg value={which} onChange={setWhich} label="Price basis" options={[{ value: "close", label: "Close (split-adjusted)" }, { value: "adj_close", label: "Adj. close (with dividends)" }]} /></div>}
        <LineChart dates={data.dates} lines={[{ name: item.symbol, values: y }]} log={log} area label={`${item.symbol} ${which}`} height={340} />
        {hasVol && <><h3>Volume</h3><BarChart labels={data.dates.map((d) => d.slice(0, 10))} values={vol} height={110} yFormat={compact} label={`${item.symbol} volume`} /></>}
      </div>
    </div>
  );
}

function Compared({ items, start, log }: { items: Item[]; start: string | undefined; log: boolean }) {
  const { data, error, loading } = useApi<Compare>("compare", { items, start });
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading what="Aligning series" />;
  const names = items.map((i) => i.symbol);
  const best = data.lead_lag ? data.lead_lag.reduce((a, b) => (Math.abs(b.corr ?? 0) > Math.abs(a.corr ?? 0) ? b : a)) : null;
  return (
    <div style={{ opacity: loading ? 0.6 : 1 }}>
      <div className="card">
        <h2>Rebased to 100 · {data.common_days.toLocaleString()} common dates</h2>
        <LineChart dates={data.dates} lines={data.names.map((n, i) => ({ name: names[i], values: data.rebased[n] }))} log={log} label="Rebased comparison" height={340} />
      </div>
      <div className="grid g2" style={{ marginTop: 12 }}>
        <div className="card">
          <h2>Correlation of daily returns</h2>
          <div className="tbl-wrap"><table className="heat"><thead><tr><th />{names.map((n) => <th key={n}>{n}</th>)}</tr></thead><tbody>
            {data.corr.map((row, i) => <tr key={i}><th>{names[i]}</th>{row.map((c, j) => {
              const a = Math.min(1, Math.abs(c ?? 0));
              return <td key={j} style={{ background: `color-mix(in srgb, ${(c ?? 0) >= 0 ? "var(--s1)" : "var(--s2)"} ${Math.round(a * 55)}%, transparent)` }}>{c === null ? "–" : c.toFixed(2)}</td>;
            })}</tr>)}
          </tbody></table></div>
          <p className="faint" style={{ fontSize: 12 }}>Blue = move together, orange = move opposite. Correlation describes co-movement, not cause.</p>
        </div>
        {data.lead_lag && (
          <div className="card">
            <h2>Lead–lag: {names[0]} vs {names[1]}</h2>
            <BarChart labels={data.lead_lag.map((l) => String(l.lag))} values={data.lead_lag.map((l) => l.corr)} yFormat={(v) => v.toFixed(2)} label="Lead-lag correlation profile" height={170} highlight={best ? data.lead_lag.findIndex((l) => l.lag === best.lag) : undefined} />
            <p className="faint" style={{ fontSize: 12 }}>Bar at lag k = correlation of {names[0]} today with {names[1]} k observations later (k &gt; 0: {names[1]} follows). Strongest: lag {best?.lag} ({best?.corr?.toFixed(2)}). A peak away from 0 is a lead to test point-in-time, not a result.</p>
          </div>
        )}
      </div>
    </div>
  );
}

function ExploreInner() {
  const sp = useSearchParams();
  const router = useRouter();
  const items = useMemo(() => parse(sp), [sp]);
  const [range, setRange] = useState<(typeof RANGES)[number][0]>("5Y");
  const [log, setLog] = useState(false);
  const start = useMemo(() => { const d = RANGES.find((r) => r[0] === range)![1]; return d ? daysAgo(d) : undefined; }, [range]);
  const write = (next: Item[]) => { const q = new URLSearchParams(); next.forEach((i) => q.append("i", keyOf(i))); router.replace(`/explore?${q.toString()}`); };
  const add = (i: Instrument) => { if (!items.some((x) => keyOf(x) === `${i.table}|${i.market}|${i.symbol}`) && items.length < 6) write([...items, { table: i.table!, market: i.market, symbol: i.symbol, name: i.name }]); };
  const names = useApi<Instrument[]>("instruments", { q: items[0]?.symbol, limit: 5 }, !items[0]);
  useEffect(() => { document.title = `${items.map((i) => i.symbol).join(" · ")} · data-harness`; }, [items]);
  const info = names.data?.find((n) => n.symbol === items[0]?.symbol);
  return (
    <>
      <PageHead title="Explore" >Chart any stock, index, ETF, FX pair, future or crypto in the lake. Add a second series to compare them: rebased overlay, correlation of returns and lead–lag.</PageHead>
      <div className="row" style={{ marginBottom: 12 }}>
        <SymbolPicker onPick={add} placeholder={items.length ? "Add another to compare…" : "Search any ticker or name…"} />
        {items.map((i, k) => (
          <span key={keyOf(i)} className="chip on" style={{ borderColor: PALETTE[k % 6] }}>
            <span style={{ color: PALETTE[k % 6] }}>■</span> {i.symbol} <span className="faint">{i.market}</span>
            {items.length > 1 && <button className="x" style={{ background: "none", border: 0, cursor: "pointer" }} aria-label={`Remove ${i.symbol}`} onClick={() => write(items.filter((x) => keyOf(x) !== keyOf(i)))}>✕</button>}
          </span>
        ))}
        <span className="spacer" />
        <Seg value={range} onChange={setRange} label="Range" options={RANGES.map((r) => ({ value: r[0], label: r[0] }))} />
        <label className="row" style={{ gap: 5 }}><input type="checkbox" checked={log} onChange={(e) => setLog(e.target.checked)} /> Log scale</label>
      </div>
      {items.length === 1 && info && <p className="muted" style={{ margin: "0 0 10px" }}><strong>{info.name}</strong> · {info.asset_class} · {info.market}{info.exchange ? ` · ${info.exchange}` : ""}{info.sector ? ` · ${info.sector}` : ""}{info.currency ? ` · ${info.currency}` : ""}</p>}
      {items.length === 1 ? <Single item={items[0]} start={start} log={log} /> : <Compared items={items} start={start} log={log} />}
      <p className="faint" style={{ marginTop: 10, fontSize: 12 }}>Same data in the terminal: <code>dh plot {items[0]?.symbol} --market {items[0]?.market}</code> · <code>dh get {items[0]?.table} --symbols {items[0]?.symbol}</code></p>
    </>
  );
}

export default function Explore() {
  return <Suspense fallback={<Loading />}><ExploreInner /></Suspense>;
}
