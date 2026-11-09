"use client";
import { useEffect, useRef, useState } from "react";

export async function api<T>(endpoint: string, params: Record<string, unknown> = {}, signal?: AbortSignal): Promise<T> {
  const res = await fetch(`/api/${endpoint}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(params), signal });
  const body = await res.json().catch(() => ({ ok: false, error: `HTTP ${res.status}` }));
  if (!body.ok) throw new Error(body.error || `HTTP ${res.status}`);
  return body.data as T;
}

export type State<T> = { data: T | null; error: string | null; loading: boolean };

/** Fetch an endpoint whenever its params change (compared as JSON). `skip` pauses it. */
export function useApi<T>(endpoint: string, params: Record<string, unknown> = {}, skip = false): State<T> {
  const key = JSON.stringify([endpoint, params]);
  const [state, setState] = useState<State<T>>({ data: null, error: null, loading: !skip });
  const last = useRef("");
  useEffect(() => {
    if (skip) { setState((s) => ({ ...s, loading: false })); return; }
    const ctl = new AbortController();
    last.current = key;
    setState((s) => ({ data: s.data, error: null, loading: true }));
    api<T>(endpoint, params, ctl.signal)
      .then((data) => { if (last.current === key) setState({ data, error: null, loading: false }); })
      .catch((e: Error) => { if (e.name !== "AbortError") setState({ data: null, error: e.message, loading: false }); });
    return () => ctl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, skip]);
  return state;
}

export function useDebounced<T>(value: T, ms = 250): T {
  const [v, setV] = useState(value);
  useEffect(() => { const t = setTimeout(() => setV(value), ms); return () => clearTimeout(t); }, [value, ms]);
  return v;
}
