"use client";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { Markdown } from "@/components/Markdown";
import { ErrorBox, Loading, PageHead } from "@/components/ui";
import { useApi } from "@/lib/client";
import type { SkillDetail } from "@/lib/types";

export default function SkillPage() {
  const { name } = useParams<{ name: string }>();
  const { data, error } = useApi<SkillDetail>("skill", { name });
  const [tab, setTab] = useState("SKILL");
  if (error) return <ErrorBox error={error} />;
  if (!data) return <Loading />;
  const tabs = ["SKILL", ...Object.keys(data.references)];
  const text = tab === "SKILL" ? data.body : data.references[tab];
  return (
    <>
      <PageHead title={`/dh:${data.name}`} actions={<Link href="/skills">← Skills</Link>}>{data.description}</PageHead>
      <div className="row" style={{ marginBottom: 10 }}>{tabs.map((t) => <button key={t} className={`chip ${tab === t ? "on" : ""}`} onClick={() => setTab(t)}>{t === "SKILL" ? "SKILL.md" : `references/${t}`}</button>)}</div>
      <div className="card"><Markdown>{text}</Markdown></div>
    </>
  );
}
