"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { num } from "@/lib/format";

export const PALETTE = ["var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)", "var(--s5)", "var(--s6)"];
export type Line = { name: string; values: (number | null)[]; color?: string };

function niceTicks(lo: number, hi: number, n = 5): number[] {
  if (!isFinite(lo) || !isFinite(hi)) return [];
  if (lo === hi) return [lo];
  const raw = (hi - lo) / n;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? raw;
  const out: number[] = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(+v.toFixed(12));
  return out;
}

/** Multi-line chart with a crosshair tooltip. Gaps (null) break the line. One axis only. */
export function LineChart({ dates, lines, height = 320, log = false, yFormat = (v: number) => num(v), area = false, label }: {
  dates: string[]; lines: Line[]; height?: number; log?: boolean; yFormat?: (v: number) => string; area?: boolean; label: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(800);
  const [hover, setHover] = useState<number | null>(null);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setW(el.clientWidth || 800));
    ro.observe(el);
    setW(el.clientWidth || 800);
    return () => ro.disconnect();
  }, []);
  const m = { l: 58, r: 12, t: 10, b: 24 };
  const n = dates.length;
  const geo = useMemo(() => {
    const t = (v: number) => (log ? Math.log(v) : v);
    let lo = Infinity, hi = -Infinity;
    for (const l of lines) for (const v of l.values) if (v !== null && v !== undefined && (!log || v > 0)) { const x = t(v); if (x < lo) lo = x; if (x > hi) hi = x; }
    if (!isFinite(lo)) { lo = 0; hi = 1; }
    if (lo === hi) { lo -= 1; hi += 1; }
    const pad = (hi - lo) * 0.06;
    lo -= pad; hi += pad;
    const ticksT = log ? niceTicks(Math.exp(lo), Math.exp(hi)).map((v) => v) : niceTicks(lo, hi);
    return { t, lo, hi, ticks: ticksT };
  }, [lines, log]);
  const X = (i: number) => m.l + (n <= 1 ? 0 : (i / (n - 1)) * (w - m.l - m.r));
  const Y = (v: number) => m.t + (1 - (geo.t(v) - geo.lo) / (geo.hi - geo.lo)) * (height - m.t - m.b);
  const paths = lines.map((l) => {
    let d = "", pen = false;
    l.values.forEach((v, i) => {
      if (v === null || v === undefined || (log && v <= 0)) { pen = false; return; }
      d += `${pen ? "L" : "M"}${X(i).toFixed(1)},${Y(v).toFixed(1)}`;
      pen = true;
    });
    return d;
  });
  const xt = Array.from({ length: Math.min(6, n) }, (_, k) => Math.round((k / Math.max(1, Math.min(6, n) - 1)) * (n - 1)));
  const onMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - r.left;
    setHover(Math.max(0, Math.min(n - 1, Math.round(((x - m.l) / Math.max(1, w - m.l - m.r)) * (n - 1)))));
  };
  const first = lines[0];
  const areaPath = area && first && paths[0] ? `${paths[0]}L${X(n - 1).toFixed(1)},${height - m.b}L${X(0).toFixed(1)},${height - m.b}Z` : null;
  const hx = hover !== null ? X(hover) : 0;
  return (
    <div className="chart" ref={box}>
      <svg height={height} viewBox={`0 0 ${w} ${height}`} role="img" aria-label={label} onMouseMove={onMove} onMouseLeave={() => setHover(null)}>
        {geo.ticks.map((tv) => (
          <g key={tv}>
            <line x1={m.l} x2={w - m.r} y1={Y(tv)} y2={Y(tv)} stroke="var(--grid)" strokeWidth={1} />
            <text x={m.l - 8} y={Y(tv) + 4} textAnchor="end" fontSize={11} fill="var(--text-3)">{yFormat(tv)}</text>
          </g>
        ))}
        {xt.map((i) => <text key={i} x={X(i)} y={height - 6} textAnchor={i === 0 ? "start" : i === n - 1 ? "end" : "middle"} fontSize={11} fill="var(--text-3)">{dates[i]?.slice(0, 10)}</text>)}
        {areaPath && <path d={areaPath} fill={first.color || PALETTE[0]} opacity={0.1} />}
        {paths.map((d, i) => <path key={lines[i].name} d={d} fill="none" stroke={lines[i].color || PALETTE[i % PALETTE.length]} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />)}
        {hover !== null && (
          <g>
            <line x1={hx} x2={hx} y1={m.t} y2={height - m.b} stroke="var(--text-3)" strokeDasharray="3 3" />
            {lines.map((l, i) => { const v = l.values[hover]; return v === null || v === undefined || (log && v <= 0) ? null :
              <circle key={l.name} cx={hx} cy={Y(v)} r={4} fill={l.color || PALETTE[i % PALETTE.length]} stroke="var(--surface)" strokeWidth={2} />; })}
          </g>
        )}
      </svg>
      {hover !== null && (
        <div className="tooltip" style={{ left: Math.min(Math.max(hx + 12, 4), Math.max(4, w - 190)), top: 8 }}>
          <div className="d">{dates[hover]?.slice(0, 10)}</div>
          {lines.map((l, i) => (
            <div className="r" key={l.name}>
              <span><i className="sw" style={{ background: l.color || PALETTE[i % PALETTE.length] }} />{l.name}</span>
              <strong>{l.values[hover] === null || l.values[hover] === undefined ? "–" : yFormat(l.values[hover] as number)}</strong>
            </div>
          ))}
        </div>
      )}
      {lines.length > 1 && (
        <div className="legend">{lines.map((l, i) => <span key={l.name}><i className="sw" style={{ background: l.color || PALETTE[i % PALETTE.length] }} />{l.name}</span>)}</div>
      )}
    </div>
  );
}

/** Columns with a zero baseline, for volume / lead-lag profiles. Negative values hang below the axis. */
export function BarChart({ labels, values, height = 150, color = "var(--s1)", yFormat = (v: number) => num(v), label, highlight }: {
  labels: string[]; values: (number | null)[]; height?: number; color?: string; yFormat?: (v: number) => string; label: string; highlight?: number;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(800);
  const [hover, setHover] = useState<number | null>(null);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setW(el.clientWidth || 800));
    ro.observe(el);
    setW(el.clientWidth || 800);
    return () => ro.disconnect();
  }, []);
  const m = { l: 58, r: 12, t: 8, b: 22 };
  const vs = values.map((v) => v ?? 0);
  const lo = Math.min(0, ...vs), hi = Math.max(0, ...vs, 1e-12);
  const Y = (v: number) => m.t + (1 - (v - lo) / (hi - lo || 1)) * (height - m.t - m.b);
  const bw = Math.max(1, (w - m.l - m.r) / values.length - 2);
  const X = (i: number) => m.l + (i + 0.5) * ((w - m.l - m.r) / values.length);
  const ticks = niceTicks(lo, hi, 3);
  return (
    <div className="chart" ref={box}>
      <svg height={height} viewBox={`0 0 ${w} ${height}`} role="img" aria-label={label} onMouseLeave={() => setHover(null)}>
        {ticks.map((tv) => <g key={tv}><line x1={m.l} x2={w - m.r} y1={Y(tv)} y2={Y(tv)} stroke={tv === 0 ? "var(--text-3)" : "var(--grid)"} /><text x={m.l - 8} y={Y(tv) + 4} textAnchor="end" fontSize={11} fill="var(--text-3)">{yFormat(tv)}</text></g>)}
        {values.map((v, i) => {
          const y0 = Y(0), y1 = Y(v ?? 0);
          return <rect key={i} x={X(i) - bw / 2} y={Math.min(y0, y1)} width={bw} height={Math.max(1, Math.abs(y1 - y0))} rx={2}
            fill={color} opacity={highlight === i ? 1 : 0.65} onMouseEnter={() => setHover(i)} />;
        })}
        {labels.map((l, i) => (i % Math.ceil(labels.length / 8) === 0 ? <text key={i} x={X(i)} y={height - 6} textAnchor="middle" fontSize={11} fill="var(--text-3)">{l}</text> : null))}
      </svg>
      {hover !== null && <div className="tooltip" style={{ left: Math.min(X(hover) + 10, Math.max(4, w - 170)), top: 4 }}><div className="d">{labels[hover]}</div><strong>{values[hover] === null ? "–" : yFormat(values[hover] as number)}</strong></div>}
    </div>
  );
}

export function Spark({ values, up }: { values: number[]; up: boolean }) {
  if (values.length < 2) return null;
  const lo = Math.min(...values), hi = Math.max(...values), W = 96, H = 30;
  const pts = values.map((v, i) => `${((i / (values.length - 1)) * W).toFixed(1)},${(H - 2 - ((v - lo) / (hi - lo || 1)) * (H - 4)).toFixed(1)}`);
  return (
    <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} aria-hidden="true">
      <polygon points={`0,${H} ${pts.join(" ")} ${W},${H}`} fill={up ? "var(--up)" : "var(--down)"} opacity={0.1} />
      <polyline points={pts.join(" ")} fill="none" stroke={up ? "var(--up)" : "var(--down)"} strokeWidth={1.6} strokeLinejoin="round" />
    </svg>
  );
}
