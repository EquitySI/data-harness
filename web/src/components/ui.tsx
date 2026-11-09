"use client";
import type { ReactNode } from "react";
import type { SourceRef, Trust } from "@/lib/types";

export function PageHead({ title, children, actions }: { title: string; children?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="page-head">
      <div><h1>{title}</h1>{children && <p>{children}</p>}</div>
      {actions && <div className="row">{actions}</div>}
    </div>
  );
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: ReactNode }) {
  return (
    <div className="card stat">
      <div className="label">{label}</div>
      <div className="value">{value}</div>
      {hint && <div className="hint">{hint}</div>}
    </div>
  );
}

const TRUST_HELP: Record<string, string> = {
  official: "Published by the statistical office, central bank, exchange or regulator that produces the number",
  institutional: "Established data library or exchange API",
  aggregator: "Vendor that redistributes market data: fine for research, cross-check before money decisions",
  community: "Crowd-sourced or scraped: reference only",
  derived: "Computed from other tables in the lake",
  unknown: "Not classified",
};
export function TrustBadge({ trust }: { trust: Trust | string }) {
  return <span className={`badge ${trust}`} title={TRUST_HELP[trust] || ""}>{trust === "official" ? "✓ " : ""}{trust}</span>;
}
export function Sources({ list }: { list: SourceRef[] }) {
  return <span className="row" style={{ gap: 6 }}>{list.map((s) => <span key={s.id} className="row" style={{ gap: 4 }}><span className="muted">{s.id}</span><TrustBadge trust={s.trust} /></span>)}</span>;
}

export function Loading({ what = "Loading" }: { what?: string }) {
  return <div className="empty"><span className="spin" />{what}…</div>;
}
export function ErrorBox({ error }: { error: string }) {
  return <div className="alert" role="alert"><strong>Could not load.</strong> <span className="muted">{error}</span></div>;
}
export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}

export function Seg<T extends string>({ value, options, onChange, label }: { value: T; options: { value: T; label: string }[]; onChange: (v: T) => void; label?: string }) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {options.map((o) => <button key={o.value} className={o.value === value ? "on" : ""} aria-pressed={o.value === value} onClick={() => onChange(o.value)}>{o.label}</button>)}
    </div>
  );
}

export function Bars({ rows, format }: { rows: { label: string; value: number; hint?: string }[]; format: (n: number) => string }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <div role="list">
      {rows.map((r) => (
        <div className="bar-row" key={r.label} role="listitem" title={r.hint}>
          <span>{r.label}</span>
          <div className="bar"><i style={{ width: `${Math.max(1, (r.value / max) * 100)}%` }} /></div>
          <span className="muted" style={{ textAlign: "right" }}>{format(r.value)}</span>
        </div>
      ))}
    </div>
  );
}
