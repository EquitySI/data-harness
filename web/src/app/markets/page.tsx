"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { DataTable } from "@/components/DataTable";
import { ErrorBox, Loading, PageHead } from "@/components/ui";
import { useApi } from "@/lib/client";
import type { MarketRow } from "@/lib/types";

export default function Markets() {
  const { data, error } = useApi<MarketRow[]>("markets");
  const [q, setQ] = useState("");
  const [only, setOnly] = useState<"all" | "equities" | "macro">("all");
  const router = useRouter();
  const rows = useMemo(() => (data ?? []).filter((m) => (!q || (m.name + " " + m.market).toLowerCase().includes(q.toLowerCase())) &&
    (only === "all" || (only === "equities" ? (m.equities ?? 0) > 0 : (m.macro_series ?? 0) > 0))), [data, q, only]);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const withEq = data.filter((m) => (m.equities ?? 0) > 0).length;
  return (
    <>
      <PageHead title="Markets">{data.length} markets and regions. {withEq} have exchange-listed stocks; the rest have macro, rates or index coverage. Market codes are lowercase ISO-3166 alpha-2, plus <code>eu</code>, <code>global</code> and <code>crypto</code>.</PageHead>
      <div className="row" style={{ marginBottom: 10 }}>
        <input type="search" placeholder="Filter by country or code…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Filter markets" />
        <div className="seg">{(["all", "equities", "macro"] as const).map((o) => <button key={o} className={only === o ? "on" : ""} onClick={() => setOnly(o)}>{o === "all" ? "All" : o === "equities" ? "With stocks" : "With macro"}</button>)}</div>
      </div>
      <DataTable csvName="markets.csv" onRow={(r) => router.push(`/markets/${r.market}`)} maxHeight={640}
        columns={[{ name: "market", render: (r) => <Link href={`/markets/${r.market}`}>{String(r.name)} <span className="faint">{String(r.market)}</span></Link> },
          { name: "equities", numeric: true }, { name: "indices", numeric: true }, { name: "etfs", numeric: true }, { name: "fundamentals", numeric: true },
          { name: "free_float", numeric: true }, { name: "flows", numeric: true }, { name: "macro_series", numeric: true }, { name: "first" }, { name: "last" }]}
        rows={rows as unknown as Record<string, unknown>[]} />
    </>
  );
}
