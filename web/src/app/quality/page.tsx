"use client";
import Link from "next/link";
import { DataTable } from "@/components/DataTable";
import { ErrorBox, Loading, PageHead, Stat } from "@/components/ui";
import { useApi } from "@/lib/client";
import type { Quality } from "@/lib/types";

export default function QualityPage() {
  const { data, error } = useApi<Quality>("quality");
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const v = data.validate;
  const stale = data.freshness.filter((f) => f.stale);
  return (
    <>
      <PageHead title="Quality">Does the data match the catalog? <code>dh validate</code> checks schema, keys, nulls, ranges, foreign keys and per-table rules; freshness compares each table with its expected cadence.</PageHead>
      <div className="grid g4">
        <Stat label="Validation errors" value={v ? <span className={v.errors ? "down" : "up"}>{v.errors}</span> : "–"} hint={v ? `run ${v.generated_at.replace("T", " ")} UTC` : "not run yet: dh validate"} />
        <Stat label="Warnings" value={v ? v.warnings : "–"} hint="known data oddities, documented per table" />
        <Stat label="Stale tables" value={<span className={stale.length ? "down" : "up"}>{stale.length}</span>} hint={stale.length ? "run dh update" : "everything within cadence"} />
      </div>
      {v && v.issues.length > 0 && <div className="section"><h2>Findings</h2>
        <DataTable maxHeight={360} rows={v.issues as unknown as Record<string, unknown>[]} columns={[{ name: "level", render: (r) => <span className={`badge ${r.level === "ERROR" ? "err" : ""}`}>{String(r.level)}</span> }, { name: "table", render: (r) => <Link href={`/catalog/${r.table}`}>{String(r.table)}</Link> }, { name: "check" }, { name: "detail", wrap: true }]} /></div>}
      <div className="section"><h2>Freshness</h2>
        <DataTable csvName="freshness.csv" maxHeight={480} rows={data.freshness as unknown as Record<string, unknown>[]}
          columns={[{ name: "table", render: (r) => <Link href={`/catalog/${r.table}`}>{String(r.table)}</Link> }, { name: "freq" }, { name: "last" }, { name: "age_days", numeric: true },
            { name: "status", render: (r) => <span className={`badge ${r.stale ? "err" : r.future_dated ? "institutional" : "official"}`}>{r.stale ? "stale" : r.future_dated ? "has future dates" : "on time"}</span> }]} /></div>
    </>
  );
}
