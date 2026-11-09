"use client";
import Link from "next/link";
import { ErrorBox, Loading, PageHead } from "@/components/ui";
import { useApi } from "@/lib/client";
import type { SkillInfo } from "@/lib/types";

export default function Skills() {
  const { data, error } = useApi<SkillInfo[]>("skills");
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const core = data.filter((s) => !s.data), dataSkills = data.filter((s) => s.data);
  const card = (s: SkillInfo) => (
    <Link key={s.name} href={`/skills/${s.name}`} className="card" style={{ color: "inherit" }}>
      <div className="row"><strong>/dh:{s.name}</strong>{s.data && <span className="badge institutional">downloads data</span>}</div>
      <p className="muted" style={{ margin: "6px 0 0", display: "-webkit-box", WebkitLineClamp: 4, WebkitBoxOrient: "vertical", overflow: "hidden" }}>{s.description}</p>
    </Link>
  );
  return (
    <>
      <PageHead title="Skills">Agents (Claude Code, Codex, Hermes, OpenCode …) use the lake through these skills. Data skills each download, retrieve and explain their tables with <code>scripts/</code> and <code>references/</code>.</PageHead>
      <h3>Data skills</h3><div className="grid g3">{dataSkills.map(card)}</div>
      <h3 style={{ marginTop: 22 }}>Core skills</h3><div className="grid g3">{core.map(card)}</div>
      <div className="card section"><h2>Install into your agents</h2><pre><code>{`make install            # CLI + skills in every detected harness + data\nclaude: /dh:manager   ·   codex: $dh:manager   ·   omp: /skill:manager   ·   others: dh-manager, dh-<skill>\ndh agents               # the 55 harnesses it knows`}</code></pre></div>
    </>
  );
}
