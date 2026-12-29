"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/client";
import { duration, num } from "@/lib/format";
import type { UpdateDatasets, UpdateJob, UpdatePlan, UpdateStatus } from "@/lib/types";

/** Open the update dialog from anywhere (the sidebar button listens for this). */
export function openUpdate(datasets?: string[]) {
  window.dispatchEvent(new CustomEvent("dth-open-update", { detail: { datasets: datasets ?? [] } }));
}

const active = (j: UpdateJob | null | undefined): boolean => !!j && (j.state === "running" || j.state === "queued");

/** Poll the state of the running (or last) update. Fast while something is running or the dialog is open, slow otherwise. */
function useUpdateStatus(fast: boolean) {
  const [job, setJob] = useState<UpdateJob | null>(null);
  const [error, setError] = useState<string | null>(null);
  const fastRef = useRef(fast);
  fastRef.current = fast;
  const jobRef = useRef<UpdateJob | null>(null);
  const tick = useCallback(async () => {
    try {
      const r = await api<UpdateStatus>("update_status");
      jobRef.current = r.job;
      setJob(r.job);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);
  useEffect(() => {
    let stop = false;
    let timer: ReturnType<typeof setTimeout>;
    const loop = async () => {
      await tick();
      if (!stop) timer = setTimeout(loop, fastRef.current || active(jobRef.current) ? 1000 : 8000);
    };
    void loop();
    return () => { stop = true; clearTimeout(timer); };
  }, [tick]);
  return { job, error, refresh: tick };
}

export function Progress({ percent, state }: { percent: number; state?: string }) {
  return (
    <div className={`pbar ${state ?? ""}`} role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(percent)} aria-label="Update progress">
      <i style={{ width: `${Math.max(0, Math.min(100, percent))}%` }} />
    </div>
  );
}

const ICON: Record<string, string> = { done: "✓", partial: "!", failed: "✗", running: "…", pending: "·", cancelled: "■" };

function RunView({ job, onNew, onClose }: { job: UpdateJob; onNew: () => void; onClose: () => void }) {
  const [stopping, setStopping] = useState<"no" | "asked" | "sent">("no");
  const [err, setErr] = useState<string | null>(null);
  const running = active(job);
  const partial = job.partial_jobs ?? [];
  const missing = job.jobs.flatMap((j) => (j.missing ?? []).map((m) => ({ ...m, job: j.name })));
  const cancel = async (force: boolean) => {
    setErr(null);
    try { await api("update_cancel", { job_id: job.id, force }); setStopping("sent"); } catch (e) { setErr((e as Error).message); }
  };
  const head = job.state === "queued" ? "Starting…" : job.state === "running" ? (stopping === "sent" ? "Stopping…" : "Updating data")
    : job.state === "cancelled" ? "Update stopped" : job.state === "failed" ? "Update failed" : job.failed_jobs.length ? "Update finished with errors" : partial.length ? "Update finished, but not complete" : "Update finished";
  const cls = job.state === "done" && !job.failed_jobs.length && !partial.length ? "up" : job.state === "running" || job.state === "queued" ? "" : "down";
  return (
    <>
      <h2 className={cls} style={{ marginBottom: 6 }}>{head}</h2>
      <div className="row" style={{ alignItems: "baseline", marginBottom: 6 }}>
        <span style={{ fontSize: 28, fontWeight: 650, fontVariantNumeric: "tabular-nums" }}>{job.percent.toFixed(job.percent < 10 || job.percent >= 100 ? 1 : 0)}%</span>
        <span className="muted">
          {job.job === "stats" ? "finishing: rebuilding the coverage stats" : job.job ? `${job.job} (${job.job_index}/${job.jobs_total})` : running ? "starting" : `${job.jobs.filter((j) => j.status === "done" || j.status === "partial").length}/${job.jobs_total} datasets`}
          {job.sub && job.job !== "stats" ? ` · ${job.sub.label ? job.sub.label + " " : ""}${num(job.sub.done, 0)}/${num(job.sub.total, 0)}` : ""}
        </span>
        <span className="spacer" />
        <span className="faint">elapsed {duration(job.elapsed)}{running && job.eta_seconds !== null ? ` · about ${duration(job.eta_seconds)} left` : ""}</span>
      </div>
      <Progress percent={job.percent} state={job.state} />
      {job.error && job.state !== "cancelled" && <div className="alert" style={{ marginTop: 10 }}><strong>Error.</strong> <span className="muted">{job.error}</span></div>}
      {job.failed_jobs.length > 0 && <div className="alert" style={{ marginTop: 10 }}><strong>{job.failed_jobs.length} dataset(s) failed:</strong> <span className="muted">{job.failed_jobs.join(", ")}. The others were updated; run <code>dth update -v</code> for the details.</span></div>}
      {missing.length > 0 && (
        <div className="alert" style={{ marginTop: 10 }}>
          <strong>Not complete.</strong> <span className="muted">What came is stored; the next update asks for the rest.</span>
          <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>
            {missing.map((m) => <li key={`${m.job}-${m.market}-${m.symbols === null}`}><strong>{m.market}</strong>: {m.symbols === null ? "its list of symbols" : `${num(m.symbols, 0)} symbol${m.symbols === 1 ? "" : "s"}`} <span className="muted">({m.reason})</span></li>)}
          </ul>
        </div>
      )}
      <div className="upd-cols">
        <div>
          <h3>Datasets</h3>
          <ul className="upd-jobs">
            {job.jobs.map((j) => (
              <li key={j.name} className={j.status}>
                <span className="ic">{ICON[j.status]}</span><span className="nm">{j.name}</span>
                <span className="faint">{j.status === "done" || j.status === "partial" || j.status === "failed" ? duration(j.seconds) : j.status === "pending" ? `~${duration(j.expected)}` : ""}</span>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h3>Log</h3>
          <pre className="upd-log">{job.tail.slice(-14).join("\n") || "…"}</pre>
        </div>
      </div>
      {err && <div className="alert" style={{ marginTop: 10 }}><strong>Could not stop it.</strong> <span className="muted">{err}</span></div>}
      <div className="row" style={{ marginTop: 14 }}>
        {running ? (
          stopping === "no" ? <button className="btn" onClick={() => setStopping("asked")}>Stop the update</button>
            : stopping === "asked" ? <><span className="muted">Stop now? Datasets already updated stay updated.</span><button className="btn" onClick={() => void cancel(false)}>Yes, stop</button><button className="btn" onClick={() => setStopping("no")}>Keep going</button></>
              : <><span className="muted">Waiting for the update to stop…</span><button className="btn" onClick={() => void cancel(true)}>Force stop</button></>
        ) : (
          <>
            {job.state === "done" && <button className="btn primary" onClick={() => window.location.reload()}>Reload the page with the new data</button>}
            <button className="btn" onClick={onNew}>New update</button>
          </>
        )}
        <span className="spacer" />
        <button className="btn" onClick={onClose}>{running ? "Hide (keeps running)" : "Close"}</button>
      </div>
    </>
  );
}

function PickView({ last, onStarted, preset }: { last: UpdateJob | null; onStarted: () => void; preset: string[] }) {
  const [data, setData] = useState<UpdateDatasets | null>(null);
  const [scope, setScope] = useState<"all" | "skill" | "pick">(preset.length ? "pick" : "all");
  const [skill, setSkill] = useState("");
  const [picked, setPicked] = useState<Set<string>>(new Set(preset));
  const [full, setFull] = useState(false);
  const [only, setOnly] = useState("");
  const [plan, setPlan] = useState<UpdatePlan | null>(null);
  const [planErr, setPlanErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { api<UpdateDatasets>("update_datasets").then((d) => { setData(d); if (!skill && d.skills.length) setSkill(d.skills[0]); }).catch((e: Error) => setErr(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const params = { datasets: scope === "pick" ? Array.from(picked) : [], skill: scope === "skill" ? skill : null, only: only.split(",").map((s) => s.trim()).filter(Boolean), full };
  const key = JSON.stringify(params);
  const empty = scope === "pick" && picked.size === 0;
  useEffect(() => {
    if (empty) { setPlan(null); setPlanErr(null); return; }
    const t = setTimeout(() => { api<UpdatePlan>("update_plan", JSON.parse(key)).then((p) => { setPlan(p); setPlanErr(null); }).catch((e: Error) => { setPlan(null); setPlanErr(e.message); }); }, 250);
    return () => clearTimeout(t);
  }, [key, empty]);
  const start = async () => {
    setBusy(true); setErr(null);
    try { await api("update_start", params); onStarted(); } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  const toggle = (n: string) => setPicked((p) => { const q = new Set(p); if (q.has(n)) q.delete(n); else q.add(n); return q; });
  const domains = Array.from(new Set((data?.datasets ?? []).map((d) => d.domain)));
  return (
    <>
      <h2 style={{ marginBottom: 4 }}>Update data</h2>
      <p className="muted" style={{ margin: "0 0 10px" }}>Downloads the latest data from the sources again and merges it into the lake: new rows are added, and rows the source now reports differently are replaced. Runs in the background; you can close this window.</p>
      {last && <p className="faint" style={{ margin: "0 0 10px", fontSize: 12.5 }}>Last update: {last.state}{last.failed_jobs.length ? ` with ${last.failed_jobs.length} failed` : ""}{last.partial_jobs?.length ? `, not complete: ${last.partial_jobs.join(", ")}` : ""}{last.finished_at ? ` · ${last.finished_at.replace("T", " ").slice(0, 16)} UTC` : ""} · {duration(last.elapsed)}</p>}
      <div className="row" role="radiogroup" aria-label="What to update" style={{ marginBottom: 8 }}>
        {([["all", "Everything"], ["skill", "One data skill"], ["pick", "Choose datasets"]] as const).map(([v, l]) => (
          <label key={v} className="row" style={{ gap: 5 }}><input type="radio" name="scope" checked={scope === v} onChange={() => setScope(v)} /> {l}</label>
        ))}
        {scope === "skill" && <select value={skill} onChange={(e) => setSkill(e.target.value)} aria-label="Data skill">{(data?.skills ?? []).map((s) => <option key={s}>{s}</option>)}</select>}
      </div>
      {scope === "pick" && (
        <div className="upd-pick">
          {domains.map((dom) => (
            <div key={dom}>
              <h3>{dom}</h3>
              {(data?.datasets ?? []).filter((d) => d.domain === dom).map((d) => (
                <label key={d.name} className="upd-item">
                  <input type="checkbox" checked={picked.has(d.name)} onChange={() => toggle(d.name)} />
                  <span><strong className="mono">{d.name}</strong> <span className="muted">{d.title}</span></span>
                  <span className="faint">{d.last ? `data to ${d.last}` : "no data"} · ~{duration(full ? d.expected_full_seconds : d.expected_seconds)}</span>
                </label>
              ))}
            </div>
          ))}
        </div>
      )}
      <label className="row" style={{ gap: 6, margin: "10px 0 4px" }}><input type="checkbox" checked={full} onChange={(e) => setFull(e.target.checked)} /> Re-download the full history <span className="faint">(slower; replaces what is stored)</span></label>
      <details style={{ margin: "4px 0 8px" }}>
        <summary className="muted" style={{ cursor: "pointer" }}>Only some markets or sources</summary>
        <input type="text" placeholder="e.g. us,jp   or   worldbank,bis" value={only} onChange={(e) => setOnly(e.target.value)} aria-label="Only these markets or sources" style={{ marginTop: 6 }} />
      </details>
      {planErr ? <div className="alert" role="alert"><span className="muted">{planErr}</span></div>
        : empty ? <p className="faint">Tick at least one dataset.</p>
          : plan && <p className="muted" style={{ margin: "6px 0" }}>{plan.jobs.length} dataset{plan.jobs.length === 1 ? "" : "s"}, about {duration(plan.expected_seconds)} (estimated from earlier runs){plan.running ? " · an update is already running" : ""}.</p>}
      {err && <div className="alert" role="alert" style={{ marginTop: 6 }}><strong>Could not start.</strong> <span className="muted">{err}</span></div>}
      <div className="row" style={{ marginTop: 12 }}>
        <button className="btn primary" disabled={busy || empty || !!planErr || !data} onClick={() => void start()}>{busy ? "Starting…" : "Start update"}</button>
        <span className="faint" style={{ fontSize: 12 }}>Same as <code>dth update{scope === "skill" ? ` ${skill}` : scope === "pick" && picked.size ? ` ${Array.from(picked).join(" ")}` : ""}{full ? " --full" : ""}</code></span>
      </div>
    </>
  );
}

/** Sidebar button + dialog: choose what to update, start it, watch the progress, stop it. */
export function UpdateButton() {
  const dlg = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const { job, error, refresh } = useUpdateStatus(open);
  const [watching, setWatching] = useState<string | null>(null);   // the job whose progress / result this dialog shows
  const [preset, setPreset] = useState<{ key: number; datasets: string[] }>({ key: 0, datasets: [] });   // datasets ticked when opened from a dataset page
  const show = (datasets: string[] = []) => { setPreset((p) => ({ key: p.key + 1, datasets })); setWatching(null); setOpen(true); if (!dlg.current?.open) dlg.current?.showModal(); void refresh(); };
  const hide = () => { dlg.current?.close(); setOpen(false); };
  useEffect(() => {
    const h = (e: Event) => show((e as CustomEvent<{ datasets?: string[] }>).detail?.datasets ?? []);
    window.addEventListener("dth-open-update", h);
    return () => window.removeEventListener("dth-open-update", h);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => { if (open && job && active(job)) setWatching(job.id); }, [open, job]);
  useEffect(() => { if (window.location.hash === "#update") show(); /* deep link: /#update opens the dialog */ // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const running = active(job);
  const showRun = !!job && (running || watching === job.id);
  return (
    <>
      <button className={`upd-btn ${running ? "busy" : ""}`} onClick={() => show()} aria-label={running ? `Data update running, ${Math.round(job!.percent)} percent` : "Update data"} title="Download the latest data">
        <span>{running ? `Updating ${Math.round(job!.percent)}%` : "↻ Update data"}</span>
        {running && <Progress percent={job!.percent} />}
      </button>
      <dialog ref={dlg} className="modal" onClose={() => setOpen(false)} onClick={(e) => { if (e.target === dlg.current) hide(); }}>
        <div className="modal-body">
          {error && <div className="alert" role="alert" style={{ marginBottom: 10 }}><strong>Could not reach the data service.</strong> <span className="muted">{error}</span></div>}
          {showRun && job ? <RunView job={job} onNew={() => setWatching(null)} onClose={hide} />
            : <><PickView key={preset.key} preset={preset.datasets} last={job} onStarted={() => { void refresh(); }} /><div className="row" style={{ marginTop: 10 }}><span className="spacer" /><button className="btn" onClick={hide}>Close</button></div></>}
        </div>
      </dialog>
    </>
  );
}
