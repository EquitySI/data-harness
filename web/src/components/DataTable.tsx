"use client";
import { useMemo, useState } from "react";
import { cell, download, toCsv } from "@/lib/format";

export type Col = { name: string; numeric?: boolean; wrap?: boolean; render?: (row: Record<string, unknown>) => React.ReactNode };

export function DataTable({ columns, rows, csvName, onRow, maxHeight, total }: {
  columns: Col[]; rows: Record<string, unknown>[]; csvName?: string; onRow?: (r: Record<string, unknown>) => void; maxHeight?: number; total?: number;
}) {
  const [sort, setSort] = useState<{ col: string; dir: 1 | -1 } | null>(null);
  const sorted = useMemo(() => {
    if (!sort) return rows;
    return [...rows].sort((a, b) => {
      const x = a[sort.col], y = b[sort.col];
      if (x === y) return 0;
      if (x === null || x === undefined) return 1;
      if (y === null || y === undefined) return -1;
      return (x > y ? 1 : -1) * sort.dir;
    });
  }, [rows, sort]);
  return (
    <div>
      <div className="tbl-wrap" style={maxHeight ? { maxHeight } : undefined}>
        <table>
          <thead>
            <tr>{columns.map((c) => (
              <th key={c.name} className={c.numeric ? "n" : ""} onClick={() => setSort((s) => (s?.col === c.name ? { col: c.name, dir: (s.dir * -1) as 1 | -1 } : { col: c.name, dir: 1 }))}
                aria-sort={sort?.col === c.name ? (sort.dir === 1 ? "ascending" : "descending") : "none"}>
                {c.name}{sort?.col === c.name ? (sort.dir === 1 ? " ▲" : " ▼") : ""}
              </th>))}
            </tr>
          </thead>
          <tbody>
            {sorted.map((r, i) => (
              <tr key={i} className={onRow ? "click" : ""} onClick={onRow ? () => onRow(r) : undefined}>
                {columns.map((c) => <td key={c.name} className={`${c.numeric ? "n" : ""} ${c.wrap ? "wrap" : ""}`}>{c.render ? c.render(r) : cell(r[c.name])}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="row faint" style={{ marginTop: 6, fontSize: 12 }}>
        <span>{rows.length.toLocaleString()} rows{total !== undefined && total > rows.length ? ` of ${total.toLocaleString()}` : ""}</span>
        <span className="spacer" />
        {csvName && rows.length > 0 && <button className="btn" onClick={() => download(csvName, toCsv(columns.map((c) => c.name), rows))}>Download CSV</button>}
      </div>
    </div>
  );
}
