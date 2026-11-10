"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { UpdateButton } from "@/components/UpdateDialog";

const ITEMS = [
  ["/", "Overview"], ["/explore", "Explore"], ["/relations", "Relations"], ["/markets", "Markets"], ["/commodities", "Commodities"], ["/macro", "Macro"],
  ["/catalog", "Catalog"], ["/sql", "SQL"], null, ["/skills", "Skills"], ["/sources", "Sources"], ["/quality", "Quality"],
] as const;

export function Nav() {
  const path = usePathname();
  const [theme, setTheme] = useState<"auto" | "light" | "dark">("auto");
  useEffect(() => {
    try { const t = localStorage.getItem("dh-theme"); if (t === "light" || t === "dark") setTheme(t); } catch { /* storage blocked */ }
  }, []);
  const cycle = () => {
    const next = theme === "auto" ? "dark" : theme === "dark" ? "light" : "auto";
    setTheme(next);
    if (next === "auto") document.documentElement.removeAttribute("data-theme"); else document.documentElement.setAttribute("data-theme", next);
    try { if (next === "auto") localStorage.removeItem("dh-theme"); else localStorage.setItem("dh-theme", next); } catch { /* storage blocked */ }
  };
  return (
    <nav className="nav" aria-label="Main">
      <Link href="/" className="brand"><span className="logo">dh</span>data-harness</Link>
      {ITEMS.map((it, i) => it === null ? <div key={i} className="sep" /> : (
        <Link key={it[0]} href={it[0]} className={`item ${it[0] === "/" ? (path === "/" ? "active" : "") : path.startsWith(it[0]) ? "active" : ""}`}>{it[1]}</Link>
      ))}
      <UpdateButton />
      <button className="theme" onClick={cycle} aria-label="Switch theme">Theme: {theme}</button>
      <div className="foot">Same data as the <code>dh</code> CLI and the <code>/dh:manager</code> skills.</div>
    </nav>
  );
}
