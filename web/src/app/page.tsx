"use client";
import Link from "next/link";
import { Spark } from "@/components/Chart";
import { Bars, ErrorBox, Loading, PageHead, Stat, TrustBadge } from "@/components/ui";
import { openUpdate } from "@/components/UpdateDialog";
import { useApi } from "@/lib/client";
import { compact, num, pct } from "@/lib/format";
import type { MarketRow, Overview, Quality, WatchGroup } from "@/lib/types";

function Change({ v }: { v: number | null }) {
  if (v === null) return <span className="faint">–</span>;
  return <span className={v > 0 ? "up" : v < 0 ? "down" : ""}>{v > 0 ? "▲" : v < 0 ? "▼" : "•"} {pct(v)}</span>;
}

export default function Home() {
  const ov = useApi<Overview>("overview");
  const watch = useApi<WatchGroup[]>("watch");
  const mk = useApi<MarketRow[]>("markets");
  const q = useApi<Quality>("quality");
  if (ov.error) return <ErrorBox error={ov.error} />;
  if (!ov.data) return <Loading what="Reading the lake" />;
  const o = ov.data;
  if (!o.has_data) return <div className="alert info"><strong>The data lake is empty.</strong> Run <code>dh update</code> (or <code>make install</code>) to download it into <code>{o.data_home}</code>.</div>;
  const stale = (q.data?.freshness ?? []).filter((f) => f.stale);
  return (
    <>
      <PageHead title="Overview" actions={<button className="btn" onClick={openUpdate}>↻ Update data</button>}>One validated, multi-market data lake: prices, commodities, macro, fundamentals, flows and text. Every table has one meaning per column and carries its caveats.</PageHead>
      <div className="grid g4">
        <Stat label="Rows" value={compact(o.rows)} hint={`${o.tables_with_data}/${o.tables} tables · ${num(o.mb, 0)} MB`} />
        <Stat label="Equities" value={num(o.counts.equities, 0)} hint={`${o.markets} markets with data`} />
        <Stat label="Indices · ETFs" value={`${num(o.counts.indices, 0)} · ${num(o.counts.etfs, 0)}`} hint={`${o.counts.fx_pairs} FX pairs · ${o.counts.futures} futures · ${o.counts.crypto} crypto`} />
        <Stat label="Macro series" value={num(o.counts.macro_series, 0)} hint="countries, central banks, commodities" />
      </div>

      <div className="section">
        <h2>Markets at a glance</h2>
        {watch.error ? <ErrorBox error={watch.error} /> : !watch.data ? <Loading what="Loading prices" /> : watch.data.map((g) => (
          <div key={g.group} style={{ marginBottom: 14 }}>
            <h3>{g.group}</h3>
            <div className="grid g5">
              {g.items.map((it) => (
                <Link key={it.symbol} className="card tile" href={`/explore?table=${it.table}&market=${it.market}&symbol=${encodeURIComponent(it.symbol)}`}>
                  <span className="name">{it.label}</span>
                  <div className="meta">
                    <div><div className="last">{num(it.last)}</div><div className="chg"><Change v={it.d1} /></div></div>
                    <Spark values={it.spark} up={it.spark[it.spark.length - 1] >= it.spark[0]} />
                  </div>
                  <span className="sub">1M <Change v={it.m1} /> · YTD <Change v={it.ytd} /></span>
                </Link>
              ))}
            </div>
          </div>
        ))}
      </div>

      <div className="grid g2 section">
        <div className="card">
          <h2>Rows by domain</h2>
          <Bars rows={o.domains.map((d) => ({ label: d.domain, value: d.rows, hint: `${d.tables} tables, ${d.mb} MB` }))} format={compact} />
        </div>
        <div className="card">
          <h2>Where the data comes from</h2>
          <p className="muted">Sources by trust tier. Official numbers are used as published; vendor prices are flagged on every table.</p>
          <div className="row" style={{ gap: 14, margin: "8px 0" }}>{Object.entries(o.trust).sort((a, b) => b[1] - a[1]).map(([k, v]) => <span key={k} className="row" style={{ gap: 6 }}><TrustBadge trust={k} /><strong>{v}</strong></span>)}</div>
          <Link href="/sources">All sources and terms →</Link>
          {stale.length > 0 && <div className="alert" style={{ marginTop: 12 }}><strong>{stale.length} table(s) behind schedule:</strong> {stale.map((s) => `${s.table} (${s.age_days}d)`).join(", ")}. Run <code>dh update</code> or <button className="btn" style={{ padding: "1px 8px" }} onClick={openUpdate}>update now</button>.</div>}
        </div>
      </div>

      <div className="section">
        <div className="row"><h2 style={{ margin: 0 }}>Largest markets</h2><span className="spacer" /><Link href="/markets">All {o.markets} markets →</Link></div>
        {mk.data && (
          <div className="tbl-wrap" style={{ marginTop: 8 }}>
            <table>
              <thead><tr><th>Market</th><th className="n">Equities</th><th className="n">Indices</th><th className="n">ETFs</th><th className="n">Fundamentals</th><th className="n">Macro series</th></tr></thead>
              <tbody>{mk.data.slice(0, 12).map((m) => (
                <tr key={m.market}><td><Link href={`/markets/${m.market}`}>{m.name}</Link> <span className="faint">{m.market}</span></td>
                  <td className="n">{m.equities ?? ""}</td><td className="n">{m.indices ?? ""}</td><td className="n">{m.etfs ?? ""}</td><td className="n">{m.fundamentals ?? ""}</td><td className="n">{m.macro_series ?? ""}</td></tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}
