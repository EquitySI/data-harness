export type Trust = "official" | "institutional" | "aggregator" | "community" | "derived" | "unknown";
export type SourceRef = { id: string; name: string; trust: Trust; url?: string | null };
export type TableInfo = {
  id: string; title: string; domain: string; freq: string | null; grain: string[]; partition: string | null; time_column: string | null; time_kind: string | null;
  skills: string[]; tags: string[]; sources: SourceRef[]; columns: number; rows: number; partitions: number; mb: number; symbols: number; from: string | null; to: string | null;
  age_days: number | null; stale: boolean; updatable: boolean; update_note: string | null;
};
export type ColumnInfo = { name: string; type: string; unit: string | null; desc: string; note: string | null; key: boolean };
export type TableDetail = Omit<TableInfo, "columns"> & {
  description: string; path: string; time: Record<string, string>; refresh: Record<string, string>; caveats: string[]; see_also: string[];
  fks: unknown[]; checks: string[]; columns: ColumnInfo[]; partitions_detail: { partition: string; rows: number; symbols?: number; min?: string; max?: string; mb?: number }[];
};
export type Overview = {
  generated_at: string; tables: number; tables_with_data: number; rows: number; mb: number; markets: number; has_data: boolean; data_home: string;
  domains: { domain: string; tables: number; rows: number; mb: number }[];
  counts: { equities: number; indices: number; etfs: number; fx_pairs: number; futures: number; crypto: number; macro_series: number };
  trust: Record<string, number>;
};
export type MarketRow = {
  market: string; name: string; first: string | null; last: string | null; equities?: number; indices?: number; etfs?: number; fundamentals?: number;
  free_float?: number; flows?: number; macro_series?: number; datasets: number;
};
export type WatchItem = { label: string; table: string; market: string; symbol: string; last: number; date: string; d1: number | null; w1: number | null; m1: number | null; y1: number | null; ytd: number | null; spark: number[] };
export type WatchGroup = { group: string; items: WatchItem[] };
export type Instrument = { asset_class: string; market: string; symbol: string; name: string | null; exchange: string | null; sector: string | null; currency: string | null; table: string | null };
export type Series = { table: string; points: number; step: number; dates: string[]; last_date?: string; last?: Record<string, number>; [col: string]: unknown };
export type RowsResult = { table: string; total: number; returned: number; offset: number; sql: string; columns: { name: string; type: string }[]; rows: Record<string, unknown>[] };
export type Condition = { col: string; op: "eq" | "ne" | "gt" | "ge" | "lt" | "le" | "contains" | "in" | "null" | "notnull"; value: string };
export type ColumnStat = { name: string; type: string; key: boolean; non_null: number; null_pct: number | null; distinct: number; min: string | null; max: string | null; mean?: number | null; std?: number | null; p25?: number | null; p50?: number | null; p75?: number | null };
export type TableStats = { id: string; market: string | null; rows: number; columns: ColumnStat[]; by_year: { year: number; rows: number }[]; by_partition: { partition: string; rows: number; symbols: number | null }[]; time_column: string | null };
export type ColumnDist = {
  id: string; column: string; type: string; total: number; nulls: number; distinct: number; kind: "numeric" | "categorical" | "years";
  bins?: { lo: number; hi: number; n: number }[]; range?: [number, number] | null; below?: number; above?: number; values?: { value: string; n: number }[]; other?: number;
};
export type SqlResult = { columns: { name: string; type: string }[]; rows: Record<string, unknown>[]; returned: number; truncated: boolean };
export type MacroMeta = { series_id: string; market: string; name: string; topic: string; frequency: string; unit: string | null; seasonal_adj: string | null; lag_days: number | null; source: string; source_code: string | null; description: string | null };
export type MacroList = { total: number; facets: Record<string, { value: string; n: number }[]>; series: MacroMeta[] };
export type SourceInfo = { id: string; name: string; trust: Trust; url: string | null; provides: string | null; auth: string; env: string[]; terms: string | null; cadence: string | null; notes: string | null; tables: string[] };
export type SkillInfo = { name: string; description: string; data: boolean };
export type SkillDetail = SkillInfo & { body: string; references: Record<string, string> };
export type Quality = {
  validate: { generated_at: string; errors: number; warnings: number; issues: { table: string; level: string; check: string; detail: string }[] } | null;
  freshness: { table: string; last: string; age_days: number; future_dated: boolean; freq: string; stale: boolean }[];
};
export type Compare = {
  dates: string[]; rebased: Record<string, (number | null)[]>; names: string[]; corr: (number | null)[][]; common_days: number;
  lead_lag?: { lag: number; corr: number | null }[];
};
export type Relations = {
  labels: string[]; corr: (number | null)[][]; days: number; start: string; end: string; max_lag: number;
  items: { table: string; market: string; symbol: string; series_id?: string; label?: string }[];
  pairs: { a: string; b: string; ia: number; ib: number; corr: number; n: number; best_lag: number | null; best_lag_corr: number | null; lag_beats_same_day: boolean }[];
};

export type UpdateState = "queued" | "running" | "done" | "failed" | "cancelled";
export type UpdateParams = { datasets: string[]; skill: string | null; only: string[]; full: boolean };
/** What a source did not give: `symbols` is null when it was the list of the market itself. */
export type UpdateMissing = { market: string; symbols: number | null; reason: string };
export type UpdateJob = {
  id: string; state: UpdateState; params: UpdateParams; percent: number; job: string | null; job_index: number; jobs_total: number;
  jobs: { name: string; status: "pending" | "running" | "done" | "partial" | "failed" | "cancelled"; seconds: number; expected: number; missing?: UpdateMissing[]; removed?: Record<string, number> }[];
  sub: { done: number; total: number; label: string } | null; message: string; tail: string[]; elapsed: number; eta_seconds: number | null;
  error: string | null; failed_jobs: string[]; partial_jobs?: string[]; finished_at?: string | null;
};
export type UpdateDataset = { name: string; title: string; domain: string; skills: string[]; feeds: string[]; last: string | null; age_days: number | null; expected_seconds: number; expected_full_seconds: number };
export type UpdateDatasets = { datasets: UpdateDataset[]; skills: string[]; running: UpdateJob | null };
export type UpdateStatus = { job: UpdateJob | null; running: boolean };
export type UpdatePlan = { params: UpdateParams; jobs: { name: string; title: string; expected_seconds: number; last: string | null }[]; expected_seconds: number; running: UpdateJob | null };
