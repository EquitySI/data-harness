"use client";
import { compact } from "@/lib/format";

/** Vertical bars for a distribution: histogram bins, rows per year, ... Labels at both ends; hover shows the exact count. */
export function Hist({ bars, height = 120, note }: { bars: { label: string; n: number; hint?: string }[]; height?: number; note?: string }) {
  const max = Math.max(1, ...bars.map((b) => b.n));
  return (
    <figure style={{ margin: 0 }}>
      <div className="vbars" style={{ height }} role="img" aria-label={`Distribution, ${bars.length} bars, largest ${compact(max)}`}>
        {bars.map((b, i) => <i key={i} title={b.hint ?? `${b.label}: ${b.n.toLocaleString()}`} style={{ height: `${b.n ? Math.max(2, (b.n / max) * 100) : 0}%` }} />)}
      </div>
      <figcaption className="row faint" style={{ fontSize: 11.5, marginTop: 4 }}>
        <span>{bars[0]?.label}</span><span className="spacer" />{note && <span>{note}</span>}<span className="spacer" /><span>{bars[bars.length - 1]?.label}</span>
      </figcaption>
    </figure>
  );
}
