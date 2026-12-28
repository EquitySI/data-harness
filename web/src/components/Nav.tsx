"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { UpdateButton } from "@/components/UpdateDialog";

const ITEMS = [["/", "Datasets"], ["/sql", "SQL"]] as const;

export function Nav() {
  const path = usePathname();
  const [theme, setTheme] = useState<"auto" | "light" | "dark">("auto");
  useEffect(() => {
    try { const t = localStorage.getItem("dth-theme") || localStorage.getItem("dh-theme"); if (t === "light" || t === "dark") setTheme(t); } catch { /* storage blocked */ }
  }, []);
  const cycle = () => {
    const next = theme === "auto" ? "dark" : theme === "dark" ? "light" : "auto";
    setTheme(next);
    if (next === "auto") document.documentElement.removeAttribute("data-theme"); else document.documentElement.setAttribute("data-theme", next);
    try { if (next === "auto") { localStorage.removeItem("dth-theme"); localStorage.removeItem("dh-theme"); } else localStorage.setItem("dth-theme", next); } catch { /* storage blocked */ }
  };
  return (
    <nav className="nav" aria-label="Main">
      <Link href="/" className="brand"><span className="logo">dth</span>dth</Link>
      {ITEMS.map((it) => (
        <Link key={it[0]} href={it[0]} className={`item ${it[0] === "/" ? (path === "/" || path.startsWith("/d/") ? "active" : "") : path.startsWith(it[0]) ? "active" : ""}`}>{it[1]}</Link>
      ))}
      <UpdateButton />
      <button className="theme" onClick={cycle} aria-label="Switch theme">Theme: {theme}</button>
      <div className="foot">Same data as the <code>dth</code> CLI and the <code>/dth:dth</code> skill.</div>
    </nav>
  );
}
