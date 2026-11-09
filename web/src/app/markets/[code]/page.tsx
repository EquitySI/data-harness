"use client";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { DataTable } from "@/components/DataTable";
import { ErrorBox, Loading, PageHead, Seg, Stat } from "@/components/ui";
import { useApi, useDebounced } from "@/lib/client";
import type { Instrument, MacroList, MarketRow } from "@/lib/types";

export default function MarketDetail() {
  const { code } = useParams<{ code: string }>();
  const router = useRouter();
  const [q, setQ] = useState("");
  const [cls, setCls] = useState("all");
  const dq = useDebounced(q);
  const mk = useApi<MarketRow[]>("markets");
  const ins = useApi<Instrument[]>("instruments", { market: code, q: dq, asset_class: cls === "all" ? undefined : cls, limit: 300 });
  const mac = useApi<MacroList>("macro_list", { market: code, limit: 60 });
  const row = mk.data?.find((m) => m.market === code);
  if (mk.error) return <ErrorBox error={mk.error} />;
  if (!mk.data) return <Loading />;
  if (!row) return <ErrorBox error={`No data for market '${code}'.`} />;
  return (
    <>
      <PageHead title={row.name} actions={<Link href="/markets">← All markets</Link>}>Market code <code>{code}</code>. Coverage here is what the lake holds today; <code>dh markets {code}</code> shows the same in a terminal.</PageHead>
      <div className="grid g4">
        <Stat label="Stocks" value={row.equities ?? 0} hint={row.first ? `${row.first} → ${row.last}` : undefined} />
        <Stat label="Indices · ETFs" value={`${row.indices ?? 0} · ${row.etfs ?? 0}`} />
        <Stat label="Fundamentals · free float" value={`${row.fundamentals ?? 0} · ${row.free_float ?? 0}`} hint="symbols" />
        <Stat label="Macro series" value={row.macro_series ?? 0} />
      </div>
      <div className="section">
        <h2>Instruments</h2>
        <div className="row" style={{ marginBottom: 8 }}>
          <input type="search" placeholder="Search name, ticker, sector…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search instruments" />
          <Seg value={cls} onChange={setCls} label="Asset class" options={[{ value: "all", label: "All" }, { value: "equity", label: "Stocks" }, { value: "index", label: "Indices" }, { value: "etf", label: "ETFs" }]} />
        </div>
        {ins.error ? <ErrorBox error={ins.error} /> : <DataTable csvName={`${code}-instruments.csv`} maxHeight={460} rows={(ins.data ?? []) as unknown as Record<string, unknown>[]}
          onRow={(r) => r.table ? router.push(`/explore?table=${r.table}&market=${r.market}&symbol=${encodeURIComponent(String(r.symbol))}`) : undefined}
          columns={[{ name: "symbol" }, { name: "name", wrap: true }, { name: "asset_class" }, { name: "exchange" }, { name: "sector" }, { name: "currency" }]} />}
      </div>
      <div className="section">
        <h2>Macro series ({mac.data?.total ?? "…"})</h2>
        {mac.data && <DataTable csvName={`${code}-macro.csv`} maxHeight={360} rows={mac.data.series as unknown as Record<string, unknown>[]}
          onRow={(r) => router.push(`/macro?series=${encodeURIComponent(String(r.series_id))}`)}
          columns={[{ name: "series_id" }, { name: "name", wrap: true }, { name: "frequency" }, { name: "unit" }, { name: "source" }]} />}
      </div>
    </>
  );
}
