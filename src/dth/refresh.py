"""`dth refresh <table...>`: re-download live sources into the catalog tables.

Incremental by default (last stored date - 7 days per symbol; new symbols get their full history); `--full` re-downloads all.
`--only a,b` restricts a job to some sources / markets (e.g. `--only vn`, `--only us,jp`, `--only worldbank,bis`).
Side effects are documented per job: price jobs also update `instruments`, `corporate_actions`, `classification`, `index_membership`.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone
from functools import partial
from pathlib import Path

import polars as pl

from . import gaps, price_rows, progress, staging, store, universe
from .catalog import build_stats
from .paths import CACHE_DIR
from .refdata import iso, norm_sector, yahoo_market
from .sources import binance, community, derivatives_text, events, global_ext, listings, macro, positioning, sec, vnd, yahoo
from . import structure
from .universe import MARKET_CURRENCY

START_EQUITY = "2010-01-01"   # equities / ETFs: 16+ years keeps the biggest partition under ~80 MB
START_LONG = None              # indices, FX, futures, crypto: full vendor history
DEEP_N = 400                   # Vietnamese stocks that get flows / ownership / fundamentals (most liquid)
OVERLAP_DAYS = 7


def log(msg: str) -> None:
    """Print a progress line (unless a tracked update is running quietly) and record it for the progress state."""
    if progress.note(msg):
        print(msg, flush=True)


def _want(only, *labels) -> bool:
    return only is None or any(l in only for l in labels)


def _exists(table: str) -> bool:
    return bool(store.partition_files(table))


PRICE_TABLES = (*price_rows.TABLES, "corporate_actions")


def purge_incomplete(tables: list[str]) -> None:
    """Remove bars dated today (UTC) or later from these price tables: they may be partial (the vendor serves forming candles)."""
    today = datetime.now(timezone.utc).date()
    for t in tables:
        if t not in PRICE_TABLES:
            continue
        for path, f in store.lake_files(t).items():
            df = pl.read_parquet(f, hive_partitioning=False)
            mx = df["date"].max() if "date" in df.columns and df.height else None
            if mx is not None and mx >= today:
                kept = df.filter(pl.col("date") < today)
                store.stage(path, None if kept.is_empty() else kept)
                log(f"  purged {df.height - kept.height} incomplete rows from {path.rsplit('/', 1)[0]}")


def take_out_empty(tables: list[str]) -> dict[str, int]:
    """Take the empty rows (price_rows.py) out of every market that the open update has written, stored ones and new ones.
    -> market: how many of them the lake had."""
    unit, taken = staging.current(), {}
    for table in tables:
        if table not in price_rows.TABLES:
            continue
        for path, file in store.lake_files(table).items():
            if path not in unit.files:
                continue
            market = path.split("/market=", 1)[1].split("/", 1)[0]
            keys = price_rows.empty(pl.scan_parquet(file, hive_partitioning=False), table, market)
            if keys.is_empty():
                continue
            lake = store.DATA_DIR / path
            old = pl.scan_parquet(lake, hive_partitioning=False).join(keys.lazy(), on=price_rows.KEY, how="semi").select(pl.len()).collect().item() if lake.exists() else 0
            kept = price_rows.without(pl.read_parquet(file, hive_partitioning=False), keys)
            store.stage(path, None if kept.is_empty() else kept)
            log(f"  {table}, {market}: rows without a price or a session: {old:,} taken out of the lake, {keys.height - old:,} new ones not stored")
            if old:
                taken[market] = taken.get(market, 0) + old
    return taken


# ----------------------------------------------------------------------------------------------- helpers
def _last_dates(table: str, col: str = "date") -> dict[tuple[str, str], date]:
    if not _exists(table):
        return {}
    d = store.scan(table, columns=["market", "symbol", col]).group_by("market", "symbol").agg(pl.col(col).max()).collect()
    return {(r["market"], r["symbol"]): r[col] for r in d.iter_rows(named=True)}


def _merge_instruments(new: pl.DataFrame) -> None:
    """Upsert instrument rows; new non-null fields win, old values are kept where new is null."""
    spec = store.spec_of("instruments")
    new = store.conform(new, spec, strict=False)
    collected = new["market"].unique().to_list()
    if _exists("instruments"):
        old = store.load("instruments")
        both = pl.concat([new.with_columns(pl.lit(0).alias("_p")), old.with_columns(pl.lit(1).alias("_p"))]).sort("_p")
        keys = spec.grain
        both = both.group_by(keys, maintain_order=True).agg([pl.col(c).drop_nulls().first() for c in spec.names if c not in keys])
        new = both
    store.write_table("instruments", new, mode="replace", markets=collected)


def _rebuild_gics() -> None:
    if not _exists("instruments"):
        return
    inst = store.load("instruments").filter((pl.col("asset_class") == "equity") & (pl.col("market") != "vn") & pl.col("sector").is_not_null())
    cls = inst.select("market", "symbol", pl.lit("gics").alias("scheme"), pl.lit(1, dtype=pl.Int32).alias("level"), pl.col("sector").alias("code"),
                      pl.col("sector").alias("name_en"), pl.lit(None, dtype=pl.String).alias("name_local"))
    store.write_table("classification", cls, mode="upsert", markets=())      # derived from the instruments: no source was asked


def _collect_new(table: str, market: str, fn) -> pl.DataFrame:
    """Call a source that leaves out what the lake has. Nothing new, and no line that starts with `!` (how every source reports a failure): the market was collected."""
    failures: list[str] = []

    def watch(msg: str) -> None:
        if msg.lstrip().startswith("!"):
            failures.append(msg)
        log(msg)

    df = fn(watch)
    if df.is_empty() and not failures:
        store.mark_collected(table, market)
    return df


def _write_prices(table: str, bars: pl.DataFrame, market_of: dict[str, str]) -> None:
    if bars.is_empty():
        return
    df = bars.with_columns(pl.col("symbol").replace_strict(market_of, default=None).alias("market")).drop_nulls("market")
    df = df.filter(pl.col("close").is_not_null())
    if table != "future_ohlcv_1d":  # a zero/negative price is a vendor placeholder (e.g. VN ticker VNX 2013-2018), not a price; WTI futures can be negative
        bad = df.filter(pl.col("close") <= 0).height
        if bad:
            log(f"  dropped {bad:,} bars with close <= 0 (vendor placeholders)")
        df = df.filter(pl.col("close") > 0)
    res = store.write_table(table, df, mode="upsert")
    log(f"  -> {table}: +{res['rows']:,} rows in {len(res['partitions'])} partitions")


def _download_yahoo(table: str, symbols: list[str], market_of: dict[str, str], *, full: bool, start_full: str | None,
                    last: dict | None = None) -> tuple[pl.DataFrame, pl.DataFrame, list[str], dict[str, str]]:
    """Incremental where possible: stored symbols from (last date - OVERLAP), unseen symbols from start_full."""
    last = {} if full else (last if last is not None else _last_dates(table))
    seen = {s: last[(market_of[s], s)] for s in symbols if (market_of.get(s), s) in last}
    fresh = [s for s in symbols if s not in seen]
    bars, acts, nothing, lost = [], [], [], {}
    calls: list[tuple[str, list[str], str | None]] = []
    if fresh:
        calls.append((f"{len(fresh)} symbols: full history" + (f" from {start_full}" if start_full else ""), fresh, start_full))
    if seen:
        # one start date per recency group: a delisted ticker with an old last bar must not drag every other symbol back years
        top = max(seen.values())
        groups = [{s: d for s, d in seen.items() if d >= top - timedelta(days=30)}, {s: d for s, d in seen.items() if d < top - timedelta(days=30)}]
        for grp in groups:
            if grp:
                start = (min(grp.values()) - timedelta(days=OVERLAP_DAYS)).isoformat()
                calls.append((f"{len(grp)} symbols: incremental from {start}", list(grp), start))
    for k, (msg, syms, start) in enumerate(calls):
        log("  " + msg)
        with progress.frame(k / len(calls), (k + 1) / len(calls)):
            b, a, none, gone = yahoo.download(syms, start=start, log=log)
        bars.append(b); acts.append(a); nothing += none; lost |= gone
    bars = [b for b in bars if not b.is_empty()]
    acts = [a for a in acts if not a.is_empty()]
    if nothing:
        log(f"  no data for {len(nothing)} symbols: {nothing[:12]}{'...' if len(nothing) > 12 else ''}")
    if lost:
        log(f"  ! {len(lost)} symbols lost to an error: {list(lost)[:12]}{'...' if len(lost) > 12 else ''}")
    return (pl.concat(bars) if bars else yahoo.EMPTY_BARS), (pl.concat(acts) if acts else yahoo.EMPTY_ACTIONS), nothing, lost


def _from_yahoo(table: str, market_of: dict[str, str], keep, *, full: bool, start_full: str | None, last: dict | None = None, actions: bool = False) -> gaps.Ask:
    """What asks Yahoo for symbols of this table and stores the answer. `keep(got, nothing)` hears which symbols have bars now, and which Yahoo has none for."""
    def ask(symbols: list[str]) -> dict[str, str]:
        bars, acts, nothing, lost = _download_yahoo(table, symbols, market_of, full=full, start_full=start_full, last=last)
        _write_prices(table, bars, market_of)
        if actions:
            _write_actions(acts, market_of)
        keep(bars["symbol"].unique().to_list(), nothing)
        return lost
    return ask


def _from_vnd(table: str, *, full: bool, first: str = "2000-01-01", keep=None) -> gaps.Ask:
    """The same for VNDirect: a symbol that the lake has from its last days on, any other one with its whole history from `first` on."""
    last = {} if full else _last_dates(table)

    def ask(symbols: list[str]) -> dict[str, str]:
        seen = {s: last["vn", s] for s in symbols if ("vn", s) in last}
        fresh, frames, lost = [s for s in symbols if s not in seen], [], {}
        for syms, start in ((fresh, first), (list(seen), (min(seen.values()) - timedelta(days=OVERLAP_DAYS)).isoformat() if seen else first)):
            if syms:
                log(f"  dchart: {len(syms)} symbols from {start}")
                got, gone = vnd.bars(syms, start=start, log=log)
                lost |= gone
                if not got.is_empty():
                    frames.append(got)
        if frames:
            bars = pl.concat(frames)
            _write_prices(table, bars, {s: "vn" for s in symbols})
            if keep:
                keep(bars["symbol"].unique().to_list())
        return lost
    return ask


def _write_actions(acts: pl.DataFrame, market_of: dict[str, str]) -> None:
    if acts.is_empty():
        return
    df = acts.with_columns(pl.col("symbol").replace_strict(market_of, default=None).alias("market")).drop_nulls("market")
    res = store.write_table("corporate_actions", df, mode="upsert")
    log(f"  -> corporate_actions: +{res['rows']:,} rows")


# ------------------------------------------------------------------------------------------------- prices
def _stages(**present: tuple[bool, float]) -> dict[str, tuple[float, float]]:
    """Split 0..1 of a job over its stages that will run, in proportion to their share: {name: (lo, hi)}."""
    on = {k: w for k, (run, w) in present.items() if run}
    total = sum(on.values()) or 1.0
    out, lo = {}, 0.0
    for k, w in on.items():
        out[k] = (lo, lo + w / total)
        lo += w / total
    return out


def refresh_equity(full: bool, only) -> None:
    run_index = _want(only, "yahoo", "global") or (only and any(k in only for k in universe.DEFAULT_LISTS + universe.OPTIONAL_LISTS)) or \
        (only and any(len(o) == 2 and o != "vn" for o in only)) or only is None
    run_listings = only is None or "listings" in only or any(o in listings.LISTINGS for o in only)
    run_vn = _want(only, "vn", "vndirect")
    st = _stages(index=(bool(run_index), 0.3), listings=(bool(run_listings), 0.65), vn=(bool(run_vn), 0.05))
    with progress.frame(*st.get("index", (0, 0))):
        _equity_index_lists(full, only, run_index)
    with progress.frame(*st.get("listings", (0, 0))):
        if run_listings:
            refresh_listings(full, only)
    with progress.frame(*st.get("vn", (0, 0))):
        if run_vn:
            refresh_vn_equity(full)


def _equity_index_lists(full: bool, only, run: bool) -> None:
    if run:
        lists = list(universe.DEFAULT_LISTS) + [k for k in universe.OPTIONAL_LISTS if only and k in only]
        log("equity: building universe (Wikipedia constituent lists + curated)")
        uni, mem = universe.equity_universe(lists, log=log)
        if _exists("instruments"):  # keep everything already in the lake
            keep = store.load("instruments").filter((pl.col("asset_class") == "equity") & (pl.col("market") != "vn") & (~pl.col("source").is_in(["exchange", "screener"]))).select("market", "symbol", "name", "sector")
            uni = pl.concat([uni.with_columns(pl.lit(0).alias("_p")), keep.with_columns(pl.lit("lake").alias("source"), pl.lit(1).alias("_p"))],
                            how="diagonal_relaxed").sort("_p").unique(["market", "symbol"], keep="first").drop("_p")
        mk = [o for o in (only or []) if len(o) == 2 and o != "vn"]
        if mk:
            uni = uni.filter(pl.col("market").is_in(mk))
        market_of = dict(zip(uni["symbol"], uni["market"]))

        def keep(got: list[str], _nothing: list[str]) -> None:
            if not got:
                return
            _merge_instruments(uni.filter(pl.col("symbol").is_in(got)).select(
                pl.lit("equity").alias("asset_class"), "market", "symbol", "name",
                pl.col("sector").map_elements(norm_sector, return_dtype=pl.String).alias("sector"),
                pl.col("market").replace_strict(MARKET_CURRENCY, default=None).alias("currency"), pl.col("market").alias("country"),
                pl.lit("yahoo").alias("source")))
            _rebuild_gics()
            if not mem.is_empty():
                m = mem.filter(pl.col("symbol").is_in(got)).with_columns(
                    pl.lit(date.today()).alias("effective_date"), pl.lit(datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)).alias("available_at"),
                    pl.lit("current_constituents_snapshot").alias("available_basis"), pl.lit("wikipedia").alias("quality"), pl.lit("wikipedia").alias("source"))
                r = store.write_table("index_membership", m, mode="upsert")
                log(f"  -> index_membership: +{r['rows']:,} current-constituent rows")

        gaps.current().ask(_from_yahoo("equity_ohlcv_1d", market_of, keep, full=full, start_full=START_EQUITY, actions=True), uni["symbol"].to_list(), market_of)


LISTING_RETRY_DAYS = 30   # a listed symbol Yahoo has no bars for is not asked again for this long


def _failed_cache(market: str) -> tuple[Path, dict[str, str]]:
    f = CACHE_DIR / f"listing_no_data_{market}.json"
    try:
        return f, json.loads(f.read_text())
    except (OSError, ValueError):
        return f, {}


def refresh_listings(full: bool, only) -> None:
    """Whole-exchange universes from official listings (see sources/listings.py), downloaded in batches so progress is saved as it goes."""
    want = [o for o in (only or []) if o in listings.LISTINGS or o in {k.split("_")[0] for k in listings.LISTINGS}]
    todo = [(market, fn) for market, fn in listings.LISTINGS.items() if not want or market in want or market.split("_")[0] in want]
    for m_i, (market, fn) in enumerate(todo):
        with progress.frame(m_i / len(todo), (m_i + 1) / len(todo)):
            _refresh_market_listing(market, fn, full)


def _refresh_market_listing(market: str, fn, full: bool) -> None:
    progress.sub(0, 1, f"listings {market}")
    done: set[str] = set()                                  # the list can come in two parts (`gaps.Incomplete`)

    def use(uni: pl.DataFrame) -> None:
        _download_listed(market, uni.filter(~pl.col("symbol").is_in(list(done))), full)
        done.update(uni["symbol"])

    gaps.current().listing(market, fn, use)


def _download_listed(market: str, uni: pl.DataFrame, full: bool) -> None:
    cache_file, bad = _failed_cache(market)
    cutoff = (date.today() - timedelta(days=LISTING_RETRY_DAYS)).isoformat()
    uni = uni.filter(~pl.col("symbol").is_in([s for s, d in bad.items() if d >= cutoff and not full]))
    log(f"listings {market}: {uni.height:,} ordinary shares from the exchange list")
    market_of = dict(zip(uni["symbol"], uni["market"]))
    last = {} if full else _last_dates("equity_ohlcv_1d")

    def keep(got: list[str], nothing: list[str]) -> None:
        bad.update({s: date.today().isoformat() for s in nothing if (market_of[s], s) not in last})        # never one that an error lost
        if got:
            _merge_instruments(uni.filter(pl.col("symbol").is_in(got)).select(
                pl.lit("equity").alias("asset_class"), "market", "symbol", "name", "exchange",
                pl.col("market").replace_strict(MARKET_CURRENCY, default=None).alias("currency"), pl.col("market").alias("country"),
                "source"))
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(bad))

    ask = _from_yahoo("equity_ohlcv_1d", market_of, keep, full=full, start_full=START_EQUITY, last=last, actions=True)
    syms = uni["symbol"].to_list()
    n_batches = -(-len(syms) // gaps.BATCH)
    for b_i, i in enumerate(range(0, len(syms), gaps.BATCH)):
        log(f"  {market} batch {b_i + 1}/{n_batches}")
        with progress.frame(0.05 + 0.95 * b_i / n_batches, 0.05 + 0.95 * (b_i + 1) / n_batches):
            gaps.current().ask(ask, syms[i:i + gaps.BATCH], market_of)
    _rebuild_gics()


def refresh_vn_equity(full: bool) -> None:
    log("equity (vn): stock master + ICB + prices for every HOSE/HNX/UPCOM ticker, listed and delisted")
    gaps.current().listing("vn", lambda: vnd.stock_master(log=log), lambda got: _download_vn(*got, full))


def _download_vn(master: pl.DataFrame, cls: pl.DataFrame, nodes: pl.DataFrame, full: bool) -> None:
    inst = master.select(pl.lit("equity").alias("asset_class"), pl.lit("vn").alias("market"), "symbol", "name", "name_local", "exchange",
                         pl.lit("VND").alias("currency"), pl.lit("vn").alias("country"), "sector", "industry", "isin", "listed_date", "status",
                         pl.lit("vndirect").alias("source"))
    _merge_instruments(inst)
    store.write_table("classification", cls, mode="upsert")
    store.write_table("classification_nodes", nodes.unique(["scheme", "code"]), mode="replace")
    symbols = master["symbol"].to_list()
    gaps.current().ask(_from_vnd("equity_ohlcv_1d", full=full), symbols, {s: "vn" for s in symbols})


def vn_deep_symbols(n: int = DEEP_N) -> list[str]:
    """The n most liquid LISTED HOSE/HNX stocks by median traded value over the last 120 sessions (+ the symbols already deep in the lake)."""
    px = store.scan("equity_ohlcv_1d", market="vn").filter(pl.col("date") >= date.today() - timedelta(days=200)).collect()
    inst = store.load("instruments", asset_class="equity", market="vn").filter((pl.col("status") == "listed") & pl.col("exchange").is_in(["HOSE", "HNX"]))
    liq = (px.join(inst.select("symbol"), on="symbol").with_columns((pl.col("close") * pl.col("volume")).alias("tv"))
           .group_by("symbol").agg(pl.col("tv").median().alias("tv"), pl.len().alias("n")).filter(pl.col("n") >= 60).sort("tv", descending=True))
    top = liq["symbol"].head(n).to_list()
    legacy = set(store.scan("fundamental_facts", market="vn").select("symbol").unique().collect()["symbol"]) if _exists("fundamental_facts") else set()
    return sorted(set(top) | legacy)


def refresh_index(full: bool, only) -> None:
    if _want(only, "yahoo", "global") or (only and any(len(o) == 2 and o != "vn" for o in only)):
        y = universe.yaml_items("index")
        mk = [o for o in (only or []) if len(o) == 2 and o != "vn"]
        if mk:
            y = y.filter(pl.col("market").is_in(mk))
        log(f"index: {y.height} Yahoo indices")
        _ask_yahoo("index_ohlcv_1d", y, full=full, start_full=START_LONG)
    if _want(only, "vn", "vndirect"):
        cands = ["VNINDEX", "VN30", "VN100", "VNALLSHARE", "VNMIDCAP", "VNSMALLCAP", "VNXALLSHARE", "VNX50", "VNDIAMOND", "VNFINLEAD",
                 "VNFINSELECT", "VNSI", "HNX", "HNX30", "HNXINDEX", "UPCOM", "UPCOMINDEX", "VNCOND", "VNCONS", "VNENE", "VNFIN", "VNHEAL", "VNIND",
                 "VNIT", "VNMAT", "VNREAL", "VNUTI"]
        have = set(store.scan("index_ohlcv_1d", market="vn").select("symbol").unique().collect()["symbol"]) if _exists("index_ohlcv_1d") else set()
        syms = sorted(set(cands) | have)
        log(f"index (vn): {len(syms)} candidate indices via dchart")
        names = {"VNINDEX": "VN-Index", "VN30": "VN30 Index", "HNX": "HNX-Index", "HNX30": "HNX30 Index", "UPCOM": "UPCoM-Index"}

        def keep(got: list[str]) -> None:
            _merge_instruments(pl.DataFrame([{"asset_class": "index", "market": "vn", "symbol": s, "name": names.get(s, f"{s} index"), "country": "vn",
                                              "currency": "VND", "source": "vndirect"} for s in got]))

        gaps.current().ask(_from_vnd("index_ohlcv_1d", full=full, keep=keep), syms, {s: "vn" for s in syms})


def refresh_etf(full: bool, only) -> None:
    if _want(only, "yahoo", "global", "us"):
        y = universe.yaml_items("etf")
        log(f"etf: {y.height} US-listed ETFs")
        _ask_yahoo("etf_ohlcv_1d", y.with_columns(pl.lit("us").alias("country")), full=full, start_full=START_EQUITY, actions=True)
    if _want(only, "vn", "vndirect") and _exists("instruments"):
        etfs = store.load("instruments", asset_class="etf", market="vn")["symbol"].to_list()
        if etfs:
            log(f"etf (vn): {len(etfs)} ETFs via dchart")
            gaps.current().ask(_from_vnd("etf_ohlcv_1d", full=full), etfs, {s: "vn" for s in etfs})


def _ask_yahoo(table: str, listed: pl.DataFrame, *, full: bool, start_full: str | None, actions: bool = False) -> None:
    """The bars of a fixed list of symbols, and the instruments of those that have some."""
    def keep(got: list[str], _nothing: list[str]) -> None:
        if got:
            _merge_instruments(listed.filter(pl.col("symbol").is_in(got)).with_columns(pl.lit("yahoo").alias("source")))

    market_of = dict(zip(listed["symbol"], listed["market"]))
    gaps.current().ask(_from_yahoo(table, market_of, keep, full=full, start_full=start_full, actions=actions), listed["symbol"].to_list(), market_of)


def _simple_yahoo(table: str, name: str, full: bool, only) -> None:
    if not _want(only, "yahoo", "global"):
        return
    y = universe.yaml_items(name)
    log(f"{table}: {y.height} Yahoo symbols")
    _ask_yahoo(table, y, full=full, start_full=START_LONG)


def refresh_fx(full, only): _simple_yahoo("fx_ohlcv_1d", "fx", full, only)


def refresh_future(full, only):
    _simple_yahoo("future_ohlcv_1d", "future", full, only)
    if _want(only, "vn", "vndirect"):
        gaps.current().ask(_from_vnd("future_ohlcv_1d", full=full, first="2017-01-01"), ["VN30F1M"], {"VN30F1M": "vn"})


def refresh_crypto(full: bool, only) -> None:
    _simple_yahoo("crypto_ohlcv_1d", "crypto", full, only)
    if _want(only, "binance"):
        pairs = binance.top_usdt_pairs(100)
        log(f"crypto: Binance spot, top {pairs.height} USDT pairs by 24h volume")
        last = {} if full else _last_dates("crypto_ohlcv_1d")
        syms = pairs["symbol"].to_list()

        def ask(symbols: list[str]) -> dict[str, str]:
            old = [s for s in symbols if ("crypto", s) in last]
            frames, lost = [], {}
            for some, start in (([s for s in symbols if s not in old], {}), (old, {"start": (min(last["crypto", s] for s in old) - timedelta(days=OVERLAP_DAYS)).isoformat()} if old else {})):
                if some:
                    got, gone = binance.klines(some, log=log, **start)
                    frames.append(got)
                    lost |= gone
            _write_prices("crypto_ohlcv_1d", pl.concat(frames), {s: "crypto" for s in symbols})
            return lost

        gaps.current().ask(ask, syms, {s: "crypto" for s in syms})
        _merge_instruments(pairs.select(pl.lit("crypto").alias("asset_class"), pl.lit("crypto").alias("market"), "symbol", (pl.col("base") + "/USDT").alias("name"),
                                        pl.col("base").alias("base"), pl.lit("USDT").alias("quote"), pl.lit("USDT").alias("currency"),
                                        pl.lit("binance").alias("source")))


def refresh_crypto_funding(full: bool, only) -> None:
    pairs = binance.top_usdt_pairs(100)["symbol"].to_list()
    log(f"crypto_funding_8h: {len(pairs)} perpetuals")
    start = "2019-09-01"
    if not full and _exists("crypto_funding_8h"):
        mx = store.scan("crypto_funding_8h", columns=["available_at"]).select(pl.col("available_at").max()).collect().item()
        start = (mx - timedelta(days=2)).date().isoformat()
    df = binance.funding(pairs, start=start, log=log)
    if not df.is_empty():
        r = store.write_table("crypto_funding_8h", df.with_columns(pl.lit("crypto").alias("market")), mode="upsert")
        log(f"  -> crypto_funding_8h: +{r['rows']:,} rows")


# --------------------------------------------------------------------------------------- fundamentals
def refresh_fundamental_snapshot(full: bool, only) -> None:
    eq = store.load("instruments", asset_class="equity").filter(pl.col("market") != "vn")
    syms = eq["symbol"].to_list()
    log(f"fundamental_snapshot: Yahoo info for {len(syms)} equities")
    info = yahoo.info(syms, log=log)
    if info.is_empty():
        return
    mk = dict(zip(eq["symbol"], eq["market"]))
    today = date.today()
    snap = info.with_columns(pl.col("symbol").replace_strict(mk, default=None).alias("market"), pl.lit(today).alias("snapshot_date")).drop_nulls("market")
    r = store.write_table("fundamental_snapshot", snap.select([c for c in store.spec_of("fundamental_snapshot").names if c in snap.columns]), mode="upsert")
    log(f"  -> fundamental_snapshot: +{r['rows']:,} rows")
    inst = snap.select(pl.lit("equity").alias("asset_class"), "market", "symbol", "name",
                       pl.col("sector").map_elements(norm_sector, return_dtype=pl.String).alias("sector"), "industry",
                       pl.col("country").map_elements(lambda c: iso(c), return_dtype=pl.String).alias("country"), "exchange",
                       pl.lit("yahoo").alias("source"))
    # keep curated/wikipedia GICS sector if present: _merge_instruments lets the new non-null win, so only fill gaps
    cur = store.load("instruments", asset_class="equity").select("market", "symbol", pl.col("sector").alias("sector_old"), pl.col("name").alias("name_old"))
    inst = inst.join(cur, on=["market", "symbol"], how="left").with_columns(pl.coalesce("sector_old", "sector").alias("sector"),
                                                                            pl.coalesce("name_old", "name").alias("name")).drop("sector_old", "name_old")
    _merge_instruments(inst)
    _rebuild_gics()


US_FACTS_BATCH = 250


def refresh_fundamentals_us(full: bool, only) -> None:
    """SEC XBRL company facts (official, with filing acceptance times) for every US-listed company in the lake that SEC knows by ticker."""
    ciks = sec.cik_map()
    inst = store.load("instruments", asset_class="equity", market="us") if _exists("instruments") else pl.DataFrame({"symbol": []})
    cmap = {s: ciks[s.upper()] for s in sorted(inst["symbol"].unique().to_list()) if s.upper() in ciks}
    log(f"fundamental_facts (us): SEC XBRL company facts for {len(cmap):,} companies (of {inst.height:,} US instruments)")
    items = list(cmap.items())
    total = 0
    n_batches = -(-len(items) // US_FACTS_BATCH)
    for b_i, i in enumerate(range(0, len(items), US_FACTS_BATCH)):
        log(f"  batch {b_i + 1}/{n_batches}")
        progress.sub(b_i, n_batches, "SEC companies")
        f = sec.company_facts(dict(items[i:i + US_FACTS_BATCH]), log=log)
        if f.is_empty():
            continue
        r = store.write_table("fundamental_facts", f.with_columns(pl.lit("us").alias("market")), mode="upsert")
        total += r["rows"]
    progress.sub(1, 1)
    log(f"  -> fundamental_facts: {total:,} rows written (merged)")
    store.write_table("fundamental_concepts", sec.concept_table(), mode="upsert")


def refresh_fundamental_facts(full: bool, only) -> None:
    run_us = _want(only, "us", "sec")
    run_vn = _want(only, "vn", "vndirect")
    run_gl = _want(only, "global", "cn", "hk", "jp", "gb", "de", "eastmoney", "yahoo")
    st = _stages(us=(bool(run_us), 0.70), vn=(bool(run_vn), 0.15), gl=(bool(run_gl), 0.15))
    if run_us:
        with progress.frame(*st["us"]):
            refresh_fundamentals_us(full, only)
    if run_vn:
        with progress.frame(*st["vn"]):
            refresh_fundamentals_vn(full, only)
    if run_gl:
        with progress.frame(*st["gl"]):
            refresh_fundamentals_global(full, only)


def refresh_fundamentals_global(full: bool, only) -> None:
    log("fundamental_facts (global): CN/HK Eastmoney + JP/GB/DE Yahoo statements")
    store.write_table("fundamental_concepts", global_ext.global_concept_table(), mode="upsert")
    frames = []
    if _want(only, "global", "cn", "hk", "eastmoney"):
        frames.append(global_ext.fundamentals_eastmoney_cn_hk(log=log))
    if _want(only, "global", "jp", "gb", "de", "yahoo"):
        frames.append(global_ext.fundamentals_yahoo_global(log=log))
    frames = [f for f in frames if not f.is_empty()]
    if frames:
        df = pl.concat(frames, how="diagonal_relaxed")
        r = store.write_table("fundamental_facts", df, mode="upsert")
        log(f"  -> fundamental_facts (global): +{r['rows']:,} rows in {len(r['partitions'])} partitions")


def refresh_fundamentals_vn(full: bool, only) -> None:
    deep = vn_deep_symbols()
    log(f"fundamental_facts / ratios (vn): {len(deep)} stocks")
    store.write_table("fundamental_concepts", vnd.statement_taxonomy(log=log), mode="upsert" if True else "replace")
    st = vnd.statements(deep, log=log)
    if not st.is_empty():
        # replace the vn partition's statement rows entirely (vendor restates history); keep results_announcement rows
        old = store.load("fundamental_facts", market="vn").filter(pl.col("basis") == "results_announcement") if _exists("fundamental_facts") else pl.DataFrame()
        st = st.with_columns(pl.lit("vn").alias("market"))
        if not old.is_empty():
            st = pl.concat([store.conform(st, store.spec_of("fundamental_facts")), old], how="vertical_relaxed")
        store.write_table("fundamental_facts", st, mode="replace")
        log(f"  -> fundamental_facts (vn): {st.height:,} rows; available_at from vendor createdDate for "
            f"{st.filter(pl.col('available_at').is_not_null()).height:,}")
    ratio_codes = store.load("fundamental_concepts", market="vn", statement="ratio")["concept"].to_list()
    rt = vnd.ratios(deep, ratio_codes, log=log)
    if not rt.is_empty():
        store.write_table("fundamental_ratios", rt.with_columns(pl.lit("vn").alias("market")), mode="replace")
        log(f"  -> fundamental_ratios (vn): {rt.height:,} rows")


# ------------------------------------------------------------------------------------------ VN flows etc.
def _vn_flow(table: str, fn, full: bool, label: str) -> None:
    deep = vn_deep_symbols()
    log(f"{table}: {len(deep)} stocks")
    df = fn(deep, log=log)
    if not df.is_empty():
        r = store.write_table(table, df.with_columns(pl.lit("vn").alias("market")), mode="upsert" if not full else "replace")
        log(f"  -> {table}: {r['rows']:,} rows")


def refresh_foreign_flow(full, only): _vn_flow("foreign_flow_1d", vnd.foreign_flow, full, "foreign")
def refresh_order_flow(full, only): _vn_flow("order_flow_1d", vnd.order_flow, full, "order")
def refresh_ownership_holders(full, only): _vn_flow("ownership_holders", vnd.holders, True, "holders")
def refresh_ownership_subsidiaries(full, only): _vn_flow("ownership_subsidiaries", vnd.relations, True, "relations")
def refresh_capital_events(full, only): _vn_flow("capital_events", vnd.capital_events, full, "events")


def refresh_ownership_network(full, only) -> None:
    from .build.network import build

    edges, nodes = build()
    store.write_table("ownership_network_edges", edges, mode="replace")
    store.write_table("ownership_network_nodes", nodes, mode="replace")
    log(f"  -> ownership_network: {edges.height:,} edges, {nodes.height:,} nodes")


# ----------------------------------------------------------------------------------------- macro & events
def refresh_yield_curve(full, only) -> None:
    if _want(only, "us", "treasury"):
        df = macro.treasury_curves(1990 if full or not _exists("yield_curve_1d") else date.today().year - 1, log=log)
        if not df.is_empty():
            r = store.write_table("yield_curve_1d", df, mode="upsert")
            log(f"  -> yield_curve_1d (us): +{r['rows']:,} rows")
    if _want(only, "global", "jp", "eu", "gb", "ca", "mof_jgb", "ecb", "boe", "boc"):
        df_gl = global_ext.yield_curves_global(log=log)
        if not df_gl.is_empty():
            r = store.write_table("yield_curve_1d", df_gl, mode="upsert")
            log(f"  -> yield_curve_1d (global): +{r['rows']:,} rows in {len(r['partitions'])} partitions")


def refresh_factor_returns(full, only) -> None:
    df = macro.french_factors(log=log)
    if not df.is_empty():
        r = store.write_table("factor_returns_1d", df, mode="replace")
        log(f"  -> factor_returns_1d: {r['rows']:,} rows")


def refresh_positioning(full, only) -> None:
    df = macro.cftc_tff(2010 if full or not _exists("positioning_1w") else date.today().year - 1, log=log)
    if not df.is_empty():
        r = store.write_table("positioning_1w", df, mode="upsert")
        log(f"  -> positioning_1w: +{r['rows']:,} rows")


def refresh_commodity_positioning(full, only) -> None:
    df = macro.cftc_disaggregated(2010 if full or not _exists("commodity_positioning_1w") else date.today().year - 1, log=log)
    if not df.is_empty():
        r = store.write_table("commodity_positioning_1w", df, mode="upsert")
        log(f"  -> commodity_positioning_1w: +{r['rows']:,} rows")


MACRO_PROVIDERS = {"worldbank": macro.worldbank, "bis": macro.bis, "ecb": macro.ecb, "eurostat": macro.eurostat, "bls": macro.bls,
                   "nyfed": macro.nyfed, "boc": macro.boc, "boe": macro.boe, "oecd": macro.oecd, "pinksheet": macro.pinksheet, "fred": macro.fred}


def refresh_macro(full, only) -> None:
    obs_all, meta_all = [], []
    providers = [(n, f) for n, f in MACRO_PROVIDERS.items() if _want(only, n)]
    for k, (name, fn) in enumerate(providers):
        progress.sub(k, len(providers) + 1, f"macro: {name}")
        log(f"macro: {name}")
        try:
            o, m = fn(log=log)
        except Exception as e:
            log(f"  ! {name} failed: {type(e).__name__}: {str(e)[:120]}")
            continue
        if not o.is_empty():
            obs_all.append(o)
            meta_all.append(m)
            log(f"  {name}: {o['series_id'].n_unique():,} series, {o.height:,} observations")
    if not obs_all:
        return
    obs = pl.concat(obs_all).unique(["market", "series_id", "date"], keep="last")
    meta = pl.concat([m.select([pl.col(c).cast(pl.Int32 if c == "lag_days" else pl.String) for c in macro.META_COLS]) for m in meta_all]).unique("series_id", keep="last")
    # a series must have a dictionary row and vice versa
    meta = macro.prettify_names(meta.join(obs.select("series_id").unique(), on="series_id", how="semi"))
    store.write_table("macro_series_meta", meta, mode="upsert")
    r = store.write_table("macro_series", obs, mode="upsert")
    log(f"  -> macro_series: +{r['rows']:,} observations in {len(r['partitions'])} markets; meta +{meta.height:,}")
    prune_macro_meta()


def prune_macro_meta() -> None:
    """macro_series_meta must describe exactly the series that have observations."""
    have = store.scan("macro_series", columns=["series_id"]).select("series_id").unique().collect()
    m = store.load("macro_series_meta")
    kept = macro.prettify_names(m.join(have, on="series_id", how="semi"))
    if kept.height != m.height or kept["name"].to_list() != m["name"].to_list():
        store.write_table("macro_series_meta", kept, mode="replace", markets=())
        log(f"  pruned {m.height - kept.height} meta rows without observations")


def refresh_filings(full, only) -> None:
    ciks = sec.cik_map()
    members = store.load("index_membership", market="us", index="SPX")["symbol"].unique().to_list() if _exists("index_membership") else []
    syms = members or store.load("instruments", asset_class="equity", market="us")["symbol"].to_list()
    cmap = {s: ciks[s.upper()] for s in syms if s.upper() in ciks}
    log(f"filings: 8-K index for {len(cmap)} US companies")
    df = sec.filings_8k(cmap, log=log)
    if not df.is_empty():
        r = store.write_table("filings", df, mode="upsert")
        log(f"  -> filings: +{r['rows']:,} rows")


def refresh_central_bank_comms(full, only) -> None:
    if _want(only, "us", "fed"):
        have = set(store.scan("central_bank_comms", market="us", columns=["url"]).collect()["url"]) if _exists("central_bank_comms") and not full else None
        df = _collect_new("central_bank_comms", "us", lambda watch: community.fed_communications(have=have, log=watch))
        if not df.is_empty():
            r = store.write_table("central_bank_comms", df, mode="upsert")
            log(f"  -> central_bank_comms (us): +{r['rows']:,} documents")
    if _want(only, "global", "eu", "gb", "jp", "ecb", "boe", "boj"):
        df_gl = global_ext.central_bank_comms_global(log=log)
        if not df_gl.is_empty():
            r = store.write_table("central_bank_comms", df_gl, mode="upsert")
            log(f"  -> central_bank_comms (global): +{r['rows']:,} documents in {len(r['partitions'])} partitions")


def _fraction(s: str) -> float:
    s = s.strip()
    m = re.fullmatch(r"(\d+)-(\d+)/(\d+)", s)
    if m:
        return int(m.group(1)) + int(m.group(2)) / int(m.group(3))
    m = re.fullmatch(r"(\d+)/(\d+)", s)
    if m:
        return int(m.group(1)) / int(m.group(2))
    return float(s)


def refresh_policy_rate_decisions(full, only) -> None:
    """Append FOMC decisions parsed from the official statement text ("... target range for the federal funds rate at 4-1/4 to 4-1/2 percent")."""
    comms = store.load("central_bank_comms", market="us").filter(pl.col("doc_type") == "press_release", pl.col("title").str.contains("(?i)FOMC statement"))
    prev = store.load("policy_rate_decisions", market="us").sort("meeting_date")
    last_date = prev["meeting_date"].max()
    last_after, last_low = prev["rate_after"][-1], prev["rate_low_after"][-1]
    rx = re.compile(r"target range for the federal funds rate (?:at|to|of) ([\d\-/\.]+) to ([\d\-/\.]+) percent", re.I)
    rows = []
    for r in comms.sort("available_at").iter_rows(named=True):
        d = r["available_at"].date() - (timedelta(0))
        # announcements at 14:00 ET = 18:00/19:00 UTC: same calendar day in UTC and New York
        if d <= last_date:
            continue
        m = rx.search(r["text"].replace("\n", " "))
        if not m:
            continue
        lo, hi = _fraction(m.group(1)), _fraction(m.group(2))
        chg = round((hi - last_after) * 100, 4)
        rows.append({"market": "us", "bank": "fed", "meeting_date": d, "available_at": r["available_at"], "effective_date": d + timedelta(days=1),
                     "action": "HIKE" if chg > 0 else "CUT" if chg < 0 else "HOLD", "change_bps": chg, "rate_before": last_after, "rate_after": hi,
                     "rate_low_after": lo, "title": r["title"], "url": r["url"]})
        last_after = hi
    if _want(only, "us", "fed"):
        if rows:
            res = store.write_table("policy_rate_decisions", pl.DataFrame(rows), mode="upsert")
            log(f"  -> policy_rate_decisions (us): +{res['rows']} new decisions")
        else:
            store.mark_collected("policy_rate_decisions", "us")
            log("  policy_rate_decisions (us): up to date")
    if _want(only, "global", "bis", "eu", "gb", "jp", "cn", "vn", "ecb", "boe", "boj", "pboc", "sbv"):
        df_gl = global_ext.policy_rate_decisions_bis(log=log)
        if not df_gl.is_empty():
            res = store.write_table("policy_rate_decisions", df_gl, mode="upsert")
            log(f"  -> policy_rate_decisions (global): +{res['rows']} decisions in {len(res['partitions'])} partitions")


def refresh_text_posts(full, only) -> None:
    jobs = {"truth_social": community.truth_social, "hackernews": community.hackernews, "stackexchange": community.stackexchange, "mastodon": community.mastodon}
    for name, fn in jobs.items():
        if not _want(only, name):
            continue
        log(f"text_posts: {name}")
        df = fn(log=log)
        if df.is_empty():
            log(f"  ! {name}: no data")
            continue
        r = store.write_table("text_posts", df, mode="upsert")
        log(f"  -> text_posts: +{r['rows']:,} rows")


def _write_job(table: str, df: pl.DataFrame) -> None:
    if df.is_empty():
        log(f"  ! {table}: no rows returned")
        return
    r = store.write_table(table, df, mode="upsert")
    log(f"  -> {table}: +{r['rows']:,} rows in {len(r['partitions'])} partitions")


def refresh_index_rebalance_events(full, only): _write_job("index_rebalance_events", events.index_rebalance_events(log=log))
def refresh_delisting_events(full, only): _write_job("delisting_events", events.delisting_events(log=log))
def refresh_insider_trades(full, only): _write_job("insider_trades", events.insider_trades_us(log=log))
def refresh_earnings_events(full, only): _write_job("earnings_events", events.earnings_events(log=log))
def refresh_macro_release_calendar(full, only): _write_job("macro_release_calendar", events.macro_release_calendar(log=log))
def refresh_institutional_holdings(full, only): _write_job("institutional_holdings", positioning.institutional_holdings(log=log))
def refresh_short_interest(full, only): _write_job("short_interest", positioning.short_interest(log=log))
def refresh_investor_flow(full, only): _write_job("investor_flow_1d", positioning.investor_flow_1d(log=log))
def refresh_commodity_fundamentals(full, only) -> None:
    if _want(only, "us", "eia"):
        _write_job("commodity_fundamentals", derivatives_text.commodity_fundamentals_eia(log=log))
    if _want(only, "us", "usda", "usda_wasde", "wasde"):
        # releases already stored are skipped, so rows verified through the vision loop are not overwritten
        have = set()
        if _exists("commodity_fundamentals"):
            have = set(store.scan("commodity_fundamentals", market="us").filter(pl.col("source") == "usda_wasde")
                       .select("available_at").unique().collect()["available_at"].to_list())
        _write_job("commodity_fundamentals", _collect_new("commodity_fundamentals", "us", lambda watch: derivatives_text.commodity_fundamentals_wasde(skip=None if full else have, log=watch)))


def refresh_options_summary(full, only): _write_job("options_summary_1d", derivatives_text.options_summary_1d(log=log))
def refresh_crypto_derivatives(full, only): _write_job("crypto_derivatives_1d", derivatives_text.crypto_derivatives_1d(log=log))
def refresh_filing_documents(full, only): _write_job("filing_documents", derivatives_text.filing_documents_sec(log=log))
def refresh_news_articles(full, only): _write_job("news_articles", derivatives_text.news_articles(log=log))
REPORT_MARKETS = {"fed": "us", "ecb": "eu", "boe": "gb", "boj": "jp"}      # the other sources write market `global`


def refresh_research_reports(full, only) -> None:
    # reports already stored are not downloaded again (keeps rows verified through the vision loop); --full re-reads all
    have = None
    if _exists("research_reports") and not full:
        have = set(store.scan("research_reports", columns=["source", "report_id"]).collect().iter_rows())
    for name, fn in derivatives_text.REPORT_SOURCES.items():
        if _want(only, name):
            _write_job("research_reports", _collect_new("research_reports", REPORT_MARKETS.get(name, "global"), lambda watch, fn=fn: fn(skip=have, log=watch)))


# ------------------------------------------------------------------------------------------- registry
JOBS = {
    # order matters: prices first (they create instruments), then things that read instruments
    "equity_ohlcv_1d": refresh_equity,
    "index_ohlcv_1d": refresh_index,
    "etf_ohlcv_1d": refresh_etf,
    "fx_ohlcv_1d": refresh_fx,
    "future_ohlcv_1d": refresh_future,
    "crypto_ohlcv_1d": refresh_crypto,
    "crypto_funding_8h": refresh_crypto_funding,
    "yield_curve_1d": refresh_yield_curve,
    "factor_returns_1d": refresh_factor_returns,
    "positioning_1w": refresh_positioning,
    "commodity_positioning_1w": refresh_commodity_positioning,
    "commodity_fundamentals": refresh_commodity_fundamentals,
    "macro_series": refresh_macro,
    "macro_release_calendar": refresh_macro_release_calendar,
    "fundamental_snapshot": refresh_fundamental_snapshot,
    "index_weights": structure.refresh_index_weights,
    "index_rebalance_events": refresh_index_rebalance_events,
    "delisting_events": refresh_delisting_events,
    "share_structure": structure.refresh_share_structure,
    "institutional_holdings": refresh_institutional_holdings,
    "classification": structure.refresh_official_classification,
    "fundamental_facts": lambda full, only: refresh_fundamental_facts(full, only),
    "foreign_flow_1d": refresh_foreign_flow,
    "order_flow_1d": refresh_order_flow,
    "short_interest": refresh_short_interest,
    "investor_flow_1d": refresh_investor_flow,
    "options_summary_1d": refresh_options_summary,
    "crypto_derivatives_1d": refresh_crypto_derivatives,
    "ownership_holders": refresh_ownership_holders,
    "ownership_subsidiaries": refresh_ownership_subsidiaries,
    "capital_events": refresh_capital_events,
    "ownership_network_edges": refresh_ownership_network,
    "filings": refresh_filings,
    "filing_documents": refresh_filing_documents,
    "insider_trades": refresh_insider_trades,
    "earnings_events": refresh_earnings_events,
    "central_bank_comms": refresh_central_bank_comms,
    "policy_rate_decisions": refresh_policy_rate_decisions,
    "text_posts": refresh_text_posts,
    "news_articles": refresh_news_articles,
    "research_reports": refresh_research_reports,
}
ALIASES = {"corporate_actions": ["equity_ohlcv_1d", "etf_ohlcv_1d"], "instruments": ["equity_ohlcv_1d", "index_ohlcv_1d", "etf_ohlcv_1d"],
           "classification": ["classification"], "classification_nodes": ["equity_ohlcv_1d"], "index_membership": ["index_weights"],
           "fundamental_ratios": ["fundamental_facts"], "fundamental_concepts": ["fundamental_facts"], "macro_series_meta": ["macro_series"],
           "ownership_network_nodes": ["ownership_network_edges"]}
SNAPSHOT_ONLY = {"free_float": "Vietnam index factors: migrated exchange snapshot, no live source (for other markets see share_structure and index_weights)",
                 "index_valuation_1d": "migrated vendor snapshot; no live source yet"}


def jobs() -> dict:
    """Every refresh job: those of the catalog, then one per source that was added to this lake with `dth source add`."""
    from .user_sources import tables

    return JOBS | {t: partial(refresh_user_table, t) for t in tables.jobs() if t not in JOBS}


def refresh_user_table(table: str, full: bool, only) -> None:
    from .user_sources import tables

    if not _want(only, table, tables.OWN + table):
        log(f"{table}: left out, --only names neither it nor {tables.OWN}{table}")
        return
    counts = tables.update(table, full)
    log(f"{table}: {counts}")
    progress.rows(table, counts.new, counts.changed, counts.equal)


def resolve_jobs(tables: list[str] | tuple = (), *, all_: bool = False) -> list[str]:
    """Names of the refresh jobs that update these tables (every job if none are given), in the order they must run."""
    known = jobs()
    if all_ or not tables:
        return list(known)
    wanted: set[str] = set()
    for t in tables:
        if t in SNAPSHOT_ONLY:
            log(f"{t}: {SNAPSHOT_ONLY[t]}")
            continue
        for j in ALIASES.get(t, [t]):
            if j not in known:
                raise SystemExit(f"no refresh job for '{t}'. Jobs: {', '.join(known)}")
            wanted.add(j)
    return [j for j in known if j in wanted]


def fed_by(job: str) -> list[str]:
    """The tables a job writes."""
    return list(dict.fromkeys([job, *(t for t, jobs in ALIASES.items() if job in jobs)]))


def run_jobs(todo: list[str], *, only: list[str] | None = None, full: bool = False) -> list[str]:
    """Run the jobs one after the other, then rebuild the stats. -> names of the failed jobs. What a job did not get goes to the tracker (gaps.py).

    Each job is one update: its tables change together when it is done, and not at all when it fails (a failing job does not stop the rest) or is stopped.
    """
    import traceback

    from . import commit
    from .user_sources import tables as user_tables
    from .user_sources.text import SourceError

    tr = progress.active()
    known = jobs()
    t0 = datetime.now()
    failed: list[str] = []
    with commit.session():
        yahoo.use_own_cache()                              # inside: one process at a time has this lake, so one at a time has the cache
        for j in todo:
            if tr:
                tr.job_start(j)
            log(f"\n=== refresh {j} {'(full)' if full else '(incremental)'} ===")
            error, missing, taken = None, [], {}
            try:
                with commit.unit(j), gaps.job(log) as asked:
                    purge_incomplete(fed_by(j))
                    known[j](full, only)
                    missing = asked.settle()
                    taken = take_out_empty(fed_by(j))
            except Exception as e:  # keep going: one broken source must not block the rest
                error = str(e) if isinstance(e, SourceError) else f"{type(e).__name__}: {e}"
                failed.append(j)
                if not isinstance(e, SourceError):        # that one is a sentence for the user already
                    log(traceback.format_exc().rstrip())
                log(f"!!! {j} failed: {error}")
            if tr:
                tr.job_end(j, error is None, error, missing=missing, removed=taken)
        if tr:
            tr.job_start("stats")
        build_stats()
        if tr:
            tr.job_end("stats", True)
    for note in user_tables.notes():
        log(note)
    log(f"\ndone in {(datetime.now() - t0).seconds}s; catalog/stats.json updated. Next: dth validate")
    return failed


def refresh(tables: list[str], *, all_: bool = False, only: list[str] | None = None, full: bool = False) -> None:
    run_jobs(resolve_jobs(tables, all_=all_), only=only, full=full)
