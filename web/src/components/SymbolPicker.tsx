"use client";
import { useEffect, useRef, useState } from "react";
import { useApi, useDebounced } from "@/lib/client";
import type { Instrument } from "@/lib/types";

export function SymbolPicker({ onPick, placeholder = "Search any ticker or name…", assetClass, market }: {
  onPick: (i: Instrument) => void; placeholder?: string; assetClass?: string; market?: string;
}) {
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [hi, setHi] = useState(0);
  const dq = useDebounced(q.trim(), 200);
  const box = useRef<HTMLDivElement>(null);
  const { data, loading } = useApi<Instrument[]>("instruments", { q: dq, asset_class: assetClass, market, limit: 40 }, dq.length < 1);
  const list = (data ?? []).filter((i) => i.table);
  useEffect(() => {
    const close = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);
  const pick = (i: Instrument) => { onPick(i); setQ(""); setOpen(false); };
  return (
    <div className="picker" ref={box}>
      <input type="search" value={q} placeholder={placeholder} aria-label="Search instruments" style={{ width: 300 }}
        onChange={(e) => { setQ(e.target.value); setOpen(true); setHi(0); }} onFocus={() => setOpen(true)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") { setHi((h) => Math.min(list.length - 1, h + 1)); e.preventDefault(); }
          else if (e.key === "ArrowUp") { setHi((h) => Math.max(0, h - 1)); e.preventDefault(); }
          else if (e.key === "Enter" && list[hi]) pick(list[hi]);
          else if (e.key === "Escape") setOpen(false);
        }} />
      {open && dq.length >= 1 && (
        <div className="drop" role="listbox">
          {loading && !list.length && <div className="opt faint">Searching…</div>}
          {!loading && !list.length && <div className="opt faint">No price series match “{dq}”.</div>}
          {list.map((i, k) => (
            <div key={`${i.table}${i.market}${i.symbol}`} className={`opt ${k === hi ? "hi" : ""}`} role="option" aria-selected={k === hi} onMouseEnter={() => setHi(k)} onClick={() => pick(i)}>
              <span className="sym">{i.symbol}</span><span style={{ flex: 1 }}>{i.name}</span><span className="faint">{i.asset_class} · {i.market}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
