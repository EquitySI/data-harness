"use client";
import Link from "next/link";
import { ErrorBox, Loading, PageHead, TrustBadge } from "@/components/ui";
import { useApi } from "@/lib/client";
import type { SourceInfo } from "@/lib/types";

const ORDER = ["official", "institutional", "aggregator", "community", "derived", "unknown"];
const BLURB: Record<string, string> = {
  official: "Statistical offices, central banks, exchanges and regulators: the producer of the number.",
  institutional: "Established data libraries and exchange APIs.",
  aggregator: "Vendors redistributing market data. Fine for research; cross-check before money decisions.",
  community: "Crowd-sourced or scraped. Reference only.",
  derived: "Computed inside the lake from other tables.",
};

export default function Sources() {
  const { data, error } = useApi<SourceInfo[]>("sources");
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  return (
    <>
      <PageHead title="Sources">Where every table's data comes from, how far to trust it, its terms and its refresh cadence. Only sources that need an account use credentials (set as environment variables for the data skill).</PageHead>
      {ORDER.map((tier) => {
        const list = data.filter((s) => s.trust === tier);
        if (!list.length) return null;
        return (
          <div key={tier} className="section" style={{ marginTop: 20 }}>
            <div className="row"><TrustBadge trust={tier} /><span className="muted">{BLURB[tier]}</span></div>
            <div className="grid g2" style={{ marginTop: 8 }}>
              {list.map((s) => (
                <div key={s.id} className="card">
                  <div className="row"><strong>{s.name}</strong><span className="spacer" />{s.auth === "key" && <span className="badge aggregator">key: {s.env.join(", ")}</span>}</div>
                  <p className="muted" style={{ margin: "4px 0" }}>{s.provides}</p>
                  <dl className="kv">
                    {s.url && <><dt>Link</dt><dd><a href={s.url} target="_blank" rel="noreferrer">{s.url}</a></dd></>}
                    {s.cadence && <><dt>Cadence</dt><dd>{s.cadence}</dd></>}
                    {s.terms && <><dt>Terms</dt><dd>{s.terms}</dd></>}
                    {s.notes && <><dt>Notes</dt><dd>{s.notes}</dd></>}
                    <dt>Feeds</dt><dd>{s.tables.map((t) => <Link key={t} href={`/catalog/${t}`} style={{ marginRight: 8 }}>{t}</Link>)}</dd>
                  </dl>
                </div>
              ))}
            </div>
          </div>
        );
      })}
    </>
  );
}
