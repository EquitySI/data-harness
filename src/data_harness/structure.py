"""Market-structure jobs: index weights + membership, share structure (free float, foreign holdings) and official classification.

    index_weights          -> index_weights, index_membership        (sources/indices.py)
    share_structure        -> share_structure                        (sources/shares.py)
    official_classification -> classification                        (sources/taxonomy.py)

Markets covered: vn cn us eu(de fr it es nl be fi ie pt at gr se dk pl cz hu) kr jp sg hk tw. `--only` takes a market (cn), a provider (csindex) or an index (CSI300).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from functools import partial

import polars as pl

from . import progress, store
from .sources import indices, shares, taxonomy

EU = ["de", "fr", "it", "es", "nl", "be", "fi", "ie", "pt", "at", "gr", "se", "dk", "pl", "cz", "hu"]
MARKETS = ["vn", "cn", "us", "kr", "jp", "sg", "hk", "tw"] + EU
YAHOO_TTL_DAYS = 14        # vendor fields (float, holders) are refreshed at most this often unless --full
SNAPSHOT_KEEP_DAYS = 45    # share_structure keeps every snapshot of this window, then one per month

OFFICIAL = {"jpx", "nikkei", "csindex", "szse", "tpex", "nasdaq"}
QUALITY = {**{s: "official_file" for s in OFFICIAL}, "ssga": "etf_holdings", "wiseindex": "vendor_file", "wikipedia": "wikipedia_list"}


def log(msg: str) -> None:
    from .refresh import log as _log

    _log(msg)


def _exists(table: str) -> bool:
    return bool(store.partition_files(table))


def _equities() -> pl.DataFrame:
    return store.load("instruments", asset_class="equity").select("market", "symbol", "exchange") if _exists("instruments") else \
        pl.DataFrame(schema={"market": pl.String, "symbol": pl.String, "exchange": pl.String})


def _wanted(only, *labels) -> bool:
    return not only or any(l.lower() in {o.lower() for o in only} for l in labels if l)


# ------------------------------------------------------------------------------------------------- index weights
def _providers() -> list[tuple[str, str, str, callable]]:
    """(provider, market, index label, function) in the order they run."""
    out = [("jpx", "jp", "TOPIX", indices.topix), ("nikkei", "jp", "NI225", indices.nikkei225)]
    out += [("csindex", "cn", name, partial(indices.csi, code)) for code, name in indices.CSI_INDICES.items()]
    out += [("szse", "cn", name, partial(indices.szse, code)) for code, name in indices.SZSE_INDICES.items() if code in ("399001", "399006", "399330", "399673")]
    out += [("ssga", "us", idx, partial(indices.ssga, t)) for t, idx in indices.SSGA_ETFS.items()]
    out += [("nasdaq", "us", "NDX", indices.nasdaq100)]
    out += [("tpex", "tw", name, partial(indices.tpex, ep)) for ep, name in indices.TPEX_INDICES.items() if ep != "tpex200_constituents"]
    out += [("wiseindex", "kr", f"WICS_{s}", partial(indices.wics, s)) for s in indices.WICS_SECTORS]
    out += [("wikipedia", "eu", "SXXP", indices.stoxx600)]
    return out


def refresh_index_weights(full: bool, only) -> None:
    """Index weights and constituent lists from the index providers; every constituent also goes to index_membership."""
    todo = [p for p in _providers() if _wanted(only, p[0], p[1], p[2]) or (p[1] == "eu" and _wanted(only, *EU))]
    eq = _equities()
    known_df = eq.select("market", "symbol")
    known = set(zip(eq["market"], eq["symbol"]))
    market_of = dict(zip(eq["symbol"], eq["market"]))
    kr_code = {s[:-3]: s for m, s in known if m == "kr"}
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    grain = ["market", "index", "symbol", "effective_date"]
    n_w = n_m = 0
    log(f"index_weights: {len(todo)} index files from {len({p[0] for p in todo})} providers")
    for k, (prov, mkt, label, fn) in enumerate(todo):
        progress.sub(k, len(todo), label)
        try:
            df = fn()
        except Exception as e:
            log(f"  {label}: {type(e).__name__}: {str(e)[:100]} - skipped")
            continue
        if df.is_empty():
            log(f"  {label}: empty")
            continue
        if mkt == "kr":      # KRX codes live on .KS or .KQ
            df = df.with_columns(pl.col("symbol").str.slice(0, 6).map_elements(lambda c: kr_code.get(c, c + ".KS"), return_dtype=pl.String).alias("symbol"))
        if mkt == "eu":      # listing country from the lake; names outside the lake are dropped
            df = df.with_columns(pl.col("symbol").replace_strict(market_of, default=None).alias("market")).drop_nulls("market")
        df = df.unique(subset=["market", "index", "symbol", "as_of"], keep="first").filter(pl.col("as_of").is_not_null())
        if df.is_empty():
            log(f"  {label}: no usable rows")
            continue
        missing = df.join(known_df, on=["market", "symbol"], how="anti")
        base = df.select("market", "index", "symbol", pl.col("as_of").alias("effective_date"), pl.lit(now).alias("available_at"),
                         pl.lit("retrieval_time").alias("available_basis"), "source", "source_url")
        mem = base.select(*grain, "available_at", "available_basis",
                          pl.col("source").str.split(":").list.first().replace_strict(QUALITY, default="vendor_file").alias("quality"),
                          pl.col("source").str.split(":").list.first().alias("source"))
        store.write_table("index_membership", mem, mode="upsert")
        n_m += mem.height
        w = df.filter(pl.col("weight").is_not_null() | pl.col("index_shares").is_not_null())
        if not w.is_empty():
            out = base.join(w.select("market", "index", "symbol", pl.col("as_of").alias("effective_date"), pl.col("weight").alias("index_weight"),
                                     "shares_held", "index_shares"), on=grain)
            store.write_table("index_weights", out, mode="upsert")
            n_w += out.height
        log(f"  {label}: {df.height:,} members as of {df['as_of'].max()}" + (f" ({w.height:,} weights)" if not w.is_empty() else " (no weights published)") +
            (f"; {missing.height} not in instruments" if missing.height else ""))
    progress.sub(1, 1)
    log(f"  -> index_membership +{n_m:,}, index_weights +{n_w:,} rows")


# -------------------------------------------------------------------------------------------------- share structure
def _index_members(markets: list[str]) -> set[tuple[str, str]]:
    """Stocks that belong to at least one stored index (any date) in these markets."""
    if not _exists("index_membership"):
        return set()
    d = store.scan("index_membership", columns=["market", "symbol"]).filter(pl.col("market").is_in(markets)).unique().collect()
    return set(zip(d["market"], d["symbol"]))


def _latest_snapshot() -> pl.DataFrame:
    if not _exists("share_structure"):
        return pl.DataFrame()
    return store.load("share_structure").sort("snapshot_date").group_by(["market", "symbol"], maintain_order=True).last()


def refresh_share_structure(full: bool, only) -> None:
    """Shares outstanding, free float and foreign holdings for the stocks of vn cn us eu kr jp sg hk tw (one snapshot per run).

    Bulk sources (SEC, TWSE/TPEx, SZSE, Eastmoney) cover every stock; the float needs one Yahoo call per stock, so it is fetched for index members only
    (`--full`: every stock, hours). Float is carried over from the previous snapshot for stocks fetched in the last YAHOO_TTL_DAYS days."""
    markets = [m for m in MARKETS if _wanted(only, m, "eu" if m in EU else None)] or []
    if only and not markets:
        markets = [o for o in only if len(o) == 2]
    eq = _equities().filter(pl.col("market").is_in(markets))
    log(f"share_structure: {eq.height:,} stocks in {len(markets)} markets")
    frames: list[pl.DataFrame] = []
    steps = [("sec", "us", shares.sec_shares), ("twse", "tw", shares.taiwan), ("szse", "cn", shares.szse_shares),
             ("eastmoney", "cn", partial(shares.eastmoney, "cn")), ("eastmoney", "hk", partial(shares.eastmoney, "hk")),
             ("eastmoney", "us", partial(shares.eastmoney, "us"))]
    steps = [s for s in steps if s[1] in markets]
    with progress.frame(0.0, 0.12):
        for k, (name, mkt, fn) in enumerate(steps):
            progress.sub(k, len(steps), f"{name} {mkt}")
            try:
                f = fn(log=log) if name == "eastmoney" else fn()
                log(f"  {name} {mkt}: {f.height:,} stocks")
                frames.append(f)
            except Exception as e:
                log(f"  {name} {mkt}: {type(e).__name__}: {str(e)[:100]} - skipped")
        progress.sub(1, 1)
    # vendor fields for everyone (float is only available here); skip recently fetched symbols
    prev = _latest_snapshot()
    today = date.today()
    fresh_cut = today - timedelta(days=YAHOO_TTL_DAYS)
    carried = pl.DataFrame()
    suffix = {"hose": ".VN"}
    members = _index_members(markets)
    syms = {}
    for m, s, ex in eq.iter_rows():
        if not (full or (m, s) in members):   # float comes from Yahoo, one call per stock: index members only unless --full
            continue
        if m == "vn":
            ys = s + suffix[ex.lower()] if ex and ex.lower() in suffix else None
        else:
            ys = s
        if ys:
            syms[ys] = (m, s)
    if not prev.is_empty() and not full:
        done = prev.filter((pl.col("snapshot_date") >= fresh_cut) & (pl.col("float_source") == "yahoo")).select("market", "symbol")
        have = set(zip(done["market"], done["symbol"]))
        skip = {y for y, ms in syms.items() if ms in have}
        carried = prev.join(done, on=["market", "symbol"]).with_columns(pl.col("float_source").alias("source")) \
            .select([*shares.SCHEMA, "shares_source", "float_source", "free_float_ratio"])
        syms = {y: ms for y, ms in syms.items() if y not in skip}
    log(f"  yahoo: {len(syms):,} stocks to fetch" + (f" ({carried.height:,} fresher than {YAHOO_TTL_DAYS} days are carried over)" if carried.height else ""))
    with progress.frame(0.12, 1.0):
        y = shares.yahoo({y: m for y, (m, _) in syms.items()}, log=log, progress=lambda n, t: progress.sub(n, t, "yahoo")) if syms else pl.DataFrame()
    if not y.is_empty():
        y = y.with_columns(pl.col("symbol").replace_strict({k: v[1] for k, v in syms.items()}, default=None).alias("symbol")).drop_nulls("symbol")
        frames.append(y)
    if not carried.is_empty():
        frames.append(carried)   # lowest priority: only fills what the fresh downloads did not
    df = shares.merge(frames)
    if df.is_empty():
        log("  nothing downloaded")
        return
    df = df.join(eq.select("market", "symbol"), on=["market", "symbol"], how="semi")
    df = df.with_columns(pl.lit(today).alias("snapshot_date"))
    r = store.write_table("share_structure", df.select([c for c in store.spec_of("share_structure").names if c in df.columns]), mode="upsert")
    got = {c: df[c].drop_nulls().len() for c in ("shares_outstanding", "float_shares", "tradable_shares", "foreign_ownership_ratio")}
    log(f"  -> share_structure: +{r['rows']:,} rows for {today}; non-null {got}")
    _thin_snapshots(markets, today)


def _thin_snapshots(markets: list[str], today: date) -> None:
    """Keep every snapshot of the last SNAPSHOT_KEEP_DAYS days and the last snapshot of each older month."""
    cut = today - timedelta(days=SNAPSHOT_KEEP_DAYS)
    for m in markets:
        try:
            d = store.load("share_structure", market=m)
        except Exception:
            continue
        old = d.filter(pl.col("snapshot_date") < cut)
        if old.is_empty():
            continue
        month = pl.col("snapshot_date").dt.strftime("%Y-%m")
        last = old.with_columns(month.alias("_m")).sort("snapshot_date").group_by(["symbol", "_m"], maintain_order=True).last().drop("_m")
        kept = pl.concat([d.filter(pl.col("snapshot_date") >= cut), last])
        if kept.height < d.height:
            store.write_table("share_structure", kept, mode="replace")


# ----------------------------------------------------------------------------------------------- classification
def refresh_official_classification(full: bool, only) -> None:
    """Official sector / industry schemes of the exchanges (JPX, TWSE/TPEx, SSE/SZSE, KRX), Nasdaq and WICS; added next to the existing ICB and GICS rows."""
    eq = _equities()
    known = set(zip(eq["market"], eq["symbol"]))
    jobs = [("jp", taxonomy.jpx), ("tw", taxonomy.twse), ("cn", taxonomy.csrc), ("cn", partial(taxonomy.eastmoney_industry, "cn")),
            ("hk", partial(taxonomy.eastmoney_industry, "hk")), ("kr", taxonomy.krx), ("us", taxonomy.nasdaq), ("kr", _wics_classes)]
    jobs = [j for j in jobs if _wanted(only, j[0])]
    for k, (mkt, fn) in enumerate(jobs):
        progress.sub(k, len(jobs), mkt)
        try:
            d = fn()
        except Exception as e:
            log(f"  classification {mkt}: {type(e).__name__}: {str(e)[:100]} - skipped")
            continue
        if mkt == "kr" and d.height:   # KRX tickers on .KS / .KQ: align with the lake
            codes = {s[:-3]: s for m, s in known if m == "kr"}
            d = d.with_columns(pl.col("symbol").str.slice(0, 6).map_elements(lambda c: codes.get(c), return_dtype=pl.String).alias("symbol")).drop_nulls("symbol")
        d = d.join(eq.select("market", "symbol"), on=["market", "symbol"], how="semi")
        if d.is_empty():
            log(f"  classification {mkt}: no rows matched the lake")
            continue
        r = store.write_table("classification", d.unique(subset=["market", "symbol", "scheme", "level"], keep="first"), mode="upsert")
        log(f"  classification {mkt} ({', '.join(d['scheme'].unique().to_list())}): {d['symbol'].n_unique():,} stocks")
    progress.sub(1, 1)


def _wics_classes() -> pl.DataFrame:
    rows = []
    for sec, name in indices.WICS_SECTORS.items():
        d = indices.wics(sec)
        rows += [("kr", s, "wics", 1, sec, name, None) for s in d["symbol"].to_list()]
    return taxonomy._frame(rows)
