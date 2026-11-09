"use client";
import Link from "next/link";
import { useMemo, useState } from "react";
import { ErrorBox, Loading, PageHead, Sources } from "@/components/ui";
import { useApi } from "@/lib/client";
import { compact } from "@/lib/format";
import type { TableInfo } from "@/lib/types";

export default function Catalog() {
  const { data, error } = useApi<TableInfo[]>("tables");
  const [q, setQ] = useState("");
  const [dom, setDom] = useState("all");
  const domains = useMemo(() => Array.from(new Set((data ?? []).map((t) => t.domain))), [data]);
  const list = useMemo(() => (data ?? []).filter((t) => (dom === "all" || t.domain === dom) && (!q || `${t.id} ${t.title} ${t.tags.join(" ")}`.toLowerCase().includes(q.toLowerCase()))), [data, q, dom]);
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  return (
    <>
      <PageHead title="Catalog">{data.length} tables, one per concept. Open a table for its columns, key, time semantics, caveats and sources, and to preview rows.</PageHead>
      <div className="row" style={{ marginBottom: 14 }}>
        <input type="search" placeholder="Search tables, e.g. oil, free float, funding…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search tables" />
        {["all", ...domains].map((d) => <button key={d} className={`chip ${dom === d ? "on" : ""}`} onClick={() => setDom(d)}>{d}</button>)}
      </div>
      <div className="grid g2">
        {list.map((t) => (
          <Link key={t.id} href={`/catalog/${t.id}`} className="card" style={{ color: "inherit" }}>
            <div className="row"><strong className="mono">{t.id}</strong><span className="spacer" /><span className="badge">{t.domain}</span></div>
            <p className="muted" style={{ margin: "4px 0 8px" }}>{t.title}</p>
            <div className="row faint" style={{ fontSize: 12.5, gap: 14 }}>
              <span>{compact(t.rows)} rows</span>{t.symbols > 0 && <span>{compact(t.symbols)} symbols</span>}<span>{t.freq}</span>
              {t.from && <span>{String(t.from).slice(0, 10)} → {String(t.to).slice(0, 10)}</span>}
            </div>
            <div style={{ marginTop: 8 }}><Sources list={t.sources} /></div>
          </Link>
        ))}
        {!list.length && <div className="empty">No table matches.</div>}
      </div>
    </>
  );
}
