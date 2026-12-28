"""Macro / rates / positioning sources. Each function returns (observations, meta) shaped like macro_series / macro_series_meta
or a catalog-shaped frame. Nothing is filled or interpolated; values are as served (revised vintage, not first release)."""

from __future__ import annotations

import csv
import io
import re
import zipfile
from datetime import date, datetime, timedelta

import polars as pl

from . import http
from .. import env

META_COLS = ["series_id", "market", "name", "topic", "frequency", "unit", "seasonal_adj", "lag_days", "source", "source_code", "description"]


def _obs(rows: list[tuple]) -> pl.DataFrame:
    """rows: (market, series_id, date, value) -> macro_series frame (available_at filled later by `with_available`)."""
    return pl.DataFrame(rows, schema={"market": pl.String, "series_id": pl.String, "date": pl.Date, "value": pl.Float64}, orient="row")


def with_available(obs: pl.DataFrame, meta: pl.DataFrame) -> pl.DataFrame:
    """available_at = end of (date + lag_days) at the series level. An estimate; macro_series_meta.lag_days documents it."""
    lag = meta.select("series_id", pl.col("lag_days").fill_null(0))
    return (obs.join(lag, on="series_id", how="left")
            .with_columns((pl.col("date").cast(pl.Datetime("ms")) + pl.duration(days=pl.col("lag_days").fill_null(0) + 1)).alias("available_at"))
            .drop("lag_days"))


def meta_row(series_id, market, name, topic, freq, unit, sa, lag, source, code, description=None) -> dict:
    return dict(series_id=series_id, market=market, name=name, topic=topic, frequency=freq, unit=unit, seasonal_adj=sa, lag_days=lag,
                source=source, source_code=code, description=description)


def _month_end(y: int, m: int) -> date:
    return (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1))


def _per_end(p: str) -> date | None:
    """'2026-03-05' | '2026-03' | '2026-Q1' | '2026' -> reference-period END date."""
    p = p.strip()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p):
            return date.fromisoformat(p)
        if re.fullmatch(r"\d{4}-\d{2}", p):
            return _month_end(int(p[:4]), int(p[5:7]))
        m = re.fullmatch(r"(\d{4})-?Q([1-4])", p)
        if m:
            return _month_end(int(m.group(1)), int(m.group(2)) * 3)
        if re.fullmatch(r"\d{4}", p):
            return date(int(p), 12, 31)
        m = re.fullmatch(r"(\d{4})-?M(\d{2})", p)
        if m:
            return _month_end(int(m.group(1)), int(m.group(2)))
    except ValueError:
        return None
    return None


# ------------------------------------------------------------------------------------------------ Treasury
TENORS = {"1 Mo": "1M", "1.5 Month": "6W", "2 Mo": "2M", "3 Mo": "3M", "4 Mo": "4M", "6 Mo": "6M", "1 Yr": "1Y", "2 Yr": "2Y", "3 Yr": "3Y",
          "5 Yr": "5Y", "7 Yr": "7Y", "10 Yr": "10Y", "20 Yr": "20Y", "30 Yr": "30Y", "5 YR": "5Y", "7 YR": "7Y", "10 YR": "10Y",
          "20 YR": "20Y", "30 YR": "30Y"}


def treasury_curves(start_year: int = 1990, log=print) -> pl.DataFrame:
    out = []
    for kind, curve, first in (("daily_treasury_yield_curve", "treasury_par", start_year), ("daily_treasury_real_yield_curve", "treasury_real", max(start_year, 2003))):
        for y in range(first, date.today().year + 1):
            url = (f"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{y}/all"
                   f"?type={kind}&field_tdr_date_value={y}&page&_format=csv")
            try:
                txt = http.get(url, timeout=60).text
            except Exception as e:
                log(f"    ! treasury {kind} {y}: {e}")
                continue
            df = pl.read_csv(io.StringIO(txt), infer_schema_length=0)
            for c in df.columns:
                if c == "Date" or c not in TENORS:
                    continue
                out.append(df.select(pl.lit("us").alias("market"), pl.lit(curve).alias("curve"), pl.lit(TENORS[c]).alias("tenor"),
                                     pl.col("Date").str.to_date("%m/%d/%Y").alias("date"),
                                     pl.col(c).cast(pl.Float64, strict=False).alias("yield_pct")).drop_nulls("yield_pct"))
        log(f"    treasury {curve} done")
    return pl.concat(out).unique(["market", "curve", "tenor", "date"], keep="last") if out else pl.DataFrame()


# ------------------------------------------------------------------------------------------------ Ken French
KF = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
KF_FILES = {  # market: (five-factor file, momentum file)
    "us": ("F-F_Research_Data_5_Factors_2x3_daily_CSV.zip", "F-F_Momentum_Factor_daily_CSV.zip"),
    "developed": ("Developed_5_Factors_Daily_CSV.zip", "Developed_Mom_Factor_Daily_CSV.zip"),
    "europe": ("Europe_5_Factors_Daily_CSV.zip", "Europe_Mom_Factor_Daily_CSV.zip"),
    "japan": ("Japan_5_Factors_Daily_CSV.zip", "Japan_Mom_Factor_Daily_CSV.zip"),
    "asia_pacific_ex_japan": ("Asia_Pacific_ex_Japan_5_Factors_Daily_CSV.zip", "Asia_Pacific_ex_Japan_MOM_Factor_Daily_CSV.zip"),
}
KF_NAMES = {"mkt-rf": "mkt_rf", "smb": "smb", "hml": "hml", "rmw": "rmw", "cma": "cma", "rf": "rf", "mom": "mom", "wml": "mom"}


def _kf_parse(raw: bytes) -> pl.DataFrame:
    z = zipfile.ZipFile(io.BytesIO(raw))
    text = z.read(z.namelist()[0]).decode("latin-1")
    lines = text.splitlines()
    hdr = next(i for i, l in enumerate(lines) if re.match(r"^\s*,", l) and re.search(r"[A-Za-z]", l))
    cols = [c.strip().lower() for c in lines[hdr].split(",")][1:]
    rows = []
    for l in lines[hdr + 1:]:
        parts = [p.strip() for p in l.split(",")]
        if not parts or not re.fullmatch(r"\d{8}", parts[0]):
            break
        d = datetime.strptime(parts[0], "%Y%m%d").date()
        for c, v in zip(cols, parts[1:]):
            try:
                f = float(v)
            except ValueError:
                continue
            if f <= -99:  # -99.99 = missing in the library
                continue
            rows.append((d, KF_NAMES.get(c, c), f))
    return pl.DataFrame(rows, schema={"date": pl.Date, "factor": pl.String, "value": pl.Float64}, orient="row")


def french_factors(log=print) -> pl.DataFrame:
    out = []
    for market, files in KF_FILES.items():
        for f in files:
            try:
                out.append(_kf_parse(http.get(KF + f, timeout=120).content).with_columns(pl.lit(market).alias("market")))
            except Exception as e:
                log(f"    ! ken french {f}: {e}")
        log(f"    ken french {market} done")
    return pl.concat(out).unique(["market", "factor", "date"], keep="last").select("market", "factor", "date", "value") if out else pl.DataFrame()


# ------------------------------------------------------------------------------------------------ World Bank
WB_INDICATORS = [  # code, name, topic, unit, series name
    ("NY.GDP.MKTP.CD", "GDP (current US$)", "growth", "usd", "gdp_usd_wb"),
    ("NY.GDP.MKTP.KD.ZG", "GDP growth (annual %)", "growth", "percent", "gdp_growth_wb"),
    ("NY.GDP.PCAP.CD", "GDP per capita (current US$)", "growth", "usd", "gdp_per_capita_wb"),
    ("NY.GDP.PCAP.PP.CD", "GDP per capita, PPP (current international $)", "growth", "usd", "gdp_per_capita_ppp_wb"),
    ("FP.CPI.TOTL.ZG", "CPI inflation (annual %)", "inflation", "percent", "cpi_annual_wb"),
    ("SL.UEM.TOTL.ZS", "Unemployment (% of labour force, ILO)", "labor", "percent", "unemployment_wb"),
    ("SP.POP.TOTL", "Population, total", "demographics", "persons", "population_wb"),
    ("SP.POP.GROW", "Population growth (annual %)", "demographics", "percent", "population_growth_wb"),
    ("BN.CAB.XOKA.GD.ZS", "Current account balance (% of GDP)", "trade", "percent_gdp", "current_account_gdp_wb"),
    ("NE.TRD.GNFS.ZS", "Trade (% of GDP)", "trade", "percent_gdp", "trade_gdp_wb"),
    ("NE.EXP.GNFS.ZS", "Exports of goods and services (% of GDP)", "trade", "percent_gdp", "exports_gdp_wb"),
    ("BX.KLT.DINV.WD.GD.ZS", "FDI net inflows (% of GDP)", "trade", "percent_gdp", "fdi_inflows_gdp_wb"),
    ("GC.DOD.TOTL.GD.ZS", "Central government debt (% of GDP)", "fiscal", "percent_gdp", "govt_debt_gdp_wb"),
    ("GC.BAL.CASH.GD.ZS", "Cash surplus/deficit (% of GDP)", "fiscal", "percent_gdp", "fiscal_balance_gdp_wb"),
    ("FR.INR.RINR", "Real interest rate (%)", "rate", "percent", "real_interest_rate_wb"),
    ("FR.INR.LEND", "Lending interest rate (%)", "rate", "percent", "lending_rate_wb"),
    ("FM.LBL.BMNY.GD.ZS", "Broad money (% of GDP)", "money", "percent_gdp", "broad_money_gdp_wb"),
    ("FS.AST.PRVT.GD.ZS", "Domestic credit to private sector (% of GDP)", "credit", "percent_gdp", "private_credit_gdp_wb"),
    ("NE.GDI.TOTL.ZS", "Gross capital formation (% of GDP)", "growth", "percent_gdp", "investment_gdp_wb"),
    ("NY.GNS.ICTR.ZS", "Gross savings (% of GDP)", "growth", "percent_gdp", "savings_gdp_wb"),
    ("PA.NUS.FCRF", "Official exchange rate (LCU per US$, period average)", "fx", "lcu_per_usd", "fx_lcu_per_usd_wb"),
    ("CM.MKT.LCAP.GD.ZS", "Market capitalization of listed companies (% of GDP)", "equity", "percent_gdp", "market_cap_gdp_wb"),
    ("EG.USE.PCAP.KG.OE", "Energy use (kg of oil equivalent per capita)", "other", "kg_oe", "energy_use_pc_wb"),
    ("IT.NET.USER.ZS", "Individuals using the Internet (% of population)", "other", "percent", "internet_users_wb"),
]


def worldbank(log=print) -> tuple[pl.DataFrame, pl.DataFrame]:
    ctry = http.get_json("https://api.worldbank.org/v2/country", params={"format": "json", "per_page": 400})[1]
    iso = {c["id"]: c["iso2Code"].lower() for c in ctry if c["region"]["id"] != "NA" and len(c["iso2Code"]) == 2}
    names = {c["id"]: c["name"] for c in ctry}
    # the World Bank uses 'XK' etc.; euro area aggregates are excluded (region NA); map EMU explicitly
    rows, meta = [], {}
    for code, label, topic, unit, sname in WB_INDICATORS:
        got = 0
        page = 1
        while True:
            j = http.get_json(f"https://api.worldbank.org/v2/country/all/indicator/{code}",
                              params={"format": "json", "per_page": 20000, "date": "1960:2026", "page": page}, timeout=120)
            if not isinstance(j, list) or len(j) < 2 or not j[1]:
                break
            for r in j[1]:
                cid = r["countryiso3code"]  # the country list is keyed by ISO3, the observations carry it in countryiso3code
                if r["value"] is None or cid not in iso:
                    continue
                m = iso[cid]
                sid = f"{m}.{topic}.{sname}"
                rows.append((m, sid, date(int(r["date"]), 12, 31), float(r["value"])))
                meta.setdefault(sid, meta_row(sid, m, f"{label} - {names[cid]}", topic, "1y", unit, "na", 270, "worldbank", code))
                got += 1
            if page >= j[0].get("pages", 1):
                break
            page += 1
        log(f"    worldbank {code}: {got:,} obs")
    obs = _obs(rows)
    m = pl.DataFrame(list(meta.values()), infer_schema_length=None).select(META_COLS)
    return with_available(obs, m), m


# ------------------------------------------------------------------------------------------------ BIS bulk
def _bis(name: str) -> pl.DataFrame:
    raw = http.get(f"https://data.bis.org/static/bulk/{name}_csv_flat.zip", timeout=300).content
    z = zipfile.ZipFile(io.BytesIO(raw))
    df = pl.read_csv(z.open(z.namelist()[0]), infer_schema_length=0, ignore_errors=True)
    df = df.rename({c: c.split(":")[0] for c in df.columns})
    return df


_VALID: set[str] | None = None
_NAMES: dict[str, str] | None = None


def country_names() -> dict[str, str]:
    """iso2 (lowercase) -> English country name (World Bank list); 'eu' -> Euro area."""
    global _NAMES
    if _NAMES is None:
        ctry = http.get_json("https://api.worldbank.org/v2/country", params={"format": "json", "per_page": 400})[1]
        _NAMES = {c["iso2Code"].lower(): c["name"] for c in ctry if c["region"]["id"] != "NA" and len(c["iso2Code"]) == 2}
        _NAMES["eu"] = "Euro area"
    return _NAMES


def prettify_names(meta: pl.DataFrame) -> pl.DataFrame:
    """'... - AR' / '... - DE (Eurostat)' -> '... - Argentina' so that `dth find argentina` works."""
    names = country_names()
    def fix(n: str, m: str) -> str:
        return re.sub(r" - ([A-Z]{2})( \([A-Za-z ]+\))?$", lambda x: f" - {names.get(x.group(1).lower(), x.group(1))}{x.group(2) or ''}", n)
    return meta.with_columns(pl.struct("name", "market").map_elements(lambda r: fix(r["name"], r["market"]), return_dtype=pl.String).alias("name"))


def valid_markets() -> set[str]:
    """Lowercase ISO-3166 alpha-2 country codes (World Bank list without aggregates) + 'eu'."""
    global _VALID
    if _VALID is None:
        ctry = http.get_json("https://api.worldbank.org/v2/country", params={"format": "json", "per_page": 400})[1]
        _VALID = {c["iso2Code"].lower() for c in ctry if c["region"]["id"] != "NA" and len(c["iso2Code"]) == 2} | {"eu"}
    return _VALID


def _area(expr: pl.Expr) -> pl.Expr:
    """'US: United States' -> 'us'; 'XM: Euro area' -> 'eu'; 5J / 5R style aggregates are dropped by the caller."""
    return expr.str.split(":").list.first().str.strip_chars().str.to_lowercase().replace({"xm": "eu"})


def bis(log=print) -> tuple[pl.DataFrame, pl.DataFrame]:
    obs_parts, meta_parts = [], []

    def add(df: pl.DataFrame, name_tpl: str, topic: str, unit: str, freq: str, sa: str, lag: int, code: str):
        d = df.filter(pl.col("market").is_in(list(valid_markets()))).with_columns(
            pl.format("{}.{}.{}", pl.col("market"), pl.lit(topic), pl.lit(name_tpl.split("|")[0])).alias("series_id"))
        o = d.select("market", "series_id", "date", "value")
        mt = (d.select("market", "series_id").unique("series_id")
              .with_columns(pl.format(name_tpl.split("|")[1] + " - {}", pl.col("market").str.to_uppercase()).alias("name"),
                            pl.lit(topic).alias("topic"), pl.lit(freq).alias("frequency"), pl.lit(unit).alias("unit"), pl.lit(sa).alias("seasonal_adj"),
                            pl.lit(lag, dtype=pl.Int32).alias("lag_days"), pl.lit("bis").alias("source"), pl.lit(code).alias("source_code"),
                            pl.lit(None, dtype=pl.String).alias("description")))
        obs_parts.append(o)
        meta_parts.append(mt.select(META_COLS))

    # policy rates: prefer daily series, fall back to monthly
    cb = _bis("WS_CBPOL").with_columns(_area(pl.col("REF_AREA")).alias("market"), pl.col("OBS_VALUE").cast(pl.Float64, strict=False).alias("value"),
                                       pl.col("TIME_PERIOD").map_elements(_per_end, return_dtype=pl.Date).alias("date"),
                                       pl.col("FREQ").str.slice(0, 1).alias("f")).drop_nulls(["value", "date"])
    has_daily = cb.filter(pl.col("f") == "D").select("market").unique()
    cb = pl.concat([cb.filter(pl.col("f") == "D"), cb.filter((pl.col("f") == "M")).join(has_daily, on="market", how="anti")])
    add(cb.filter(pl.col("f") == "D"), "policy_rate_bis|Central bank policy rate (BIS)", "rate", "percent", "1d", "na", 1, "WS_CBPOL")
    add(cb.filter(pl.col("f") == "M"), "policy_rate_bis|Central bank policy rate (BIS)", "rate", "percent", "1m", "na", 1, "WS_CBPOL")
    log("    bis policy rates done")
    # long CPI
    cp = _bis("WS_LONG_CPI").with_columns(_area(pl.col("REF_AREA")).alias("market"), pl.col("OBS_VALUE").cast(pl.Float64, strict=False).alias("value"),
                                          pl.col("TIME_PERIOD").map_elements(_per_end, return_dtype=pl.Date).alias("date"),
                                          pl.col("FREQ").str.slice(0, 1).alias("f")).drop_nulls(["value", "date"])
    cp = cp.filter(pl.col("f") == "M")
    yoy = cp.filter(pl.col("UNIT_MEASURE").str.contains("(?i)per cent|percent|year-on-year"))
    idx = cp.filter(~pl.col("UNIT_MEASURE").str.contains("(?i)per cent|percent|year-on-year"))
    add(yoy, "cpi_yoy_bis|CPI inflation y/y, long history (BIS)", "inflation", "percent", "1m", "nsa", 35, "WS_LONG_CPI")
    add(idx, "cpi_index_bis|CPI index, long history (BIS)", "inflation", "index", "1m", "nsa", 35, "WS_LONG_CPI")
    log("    bis long cpi done")
    # residential property prices
    sp = _bis("WS_SPP").with_columns(_area(pl.col("REF_AREA")).alias("market"), pl.col("OBS_VALUE").cast(pl.Float64, strict=False).alias("value"),
                                     pl.col("TIME_PERIOD").map_elements(_per_end, return_dtype=pl.Date).alias("date")).drop_nulls(["value", "date"])
    for val, vtag in (("N", "nominal"), ("R", "real")):
        sub = sp.filter(pl.col("VALUE").str.starts_with(val))
        for unit_pat, utag, unit in (("(?i)index", "index", "index"), ("(?i)year-on-year|per cent|percent", "yoy", "percent")):
            part = sub.filter(pl.col("UNIT_MEASURE").str.contains(unit_pat))
            add(part, f"property_price_{vtag}_{utag}_bis|Residential property prices, {vtag} ({utag}) (BIS)", "housing", unit, "1q", "na", 90, "WS_SPP")
    log("    bis property prices done")
    # effective exchange rates (broad basket, monthly)
    ee = _bis("WS_EER").filter(pl.col("FREQ").str.starts_with("M") & pl.col("EER_BASKET").str.starts_with("B")).with_columns(
        _area(pl.col("REF_AREA")).alias("market"), pl.col("OBS_VALUE").cast(pl.Float64, strict=False).alias("value"),
        pl.col("TIME_PERIOD").map_elements(_per_end, return_dtype=pl.Date).alias("date")).drop_nulls(["value", "date"])
    for t, tag in (("R", "real"), ("N", "nominal")):
        add(ee.filter(pl.col("EER_TYPE").str.starts_with(t)), f"eer_{tag}_broad_bis|{tag.capitalize()} effective exchange rate, broad basket (BIS)", "fx", "index", "1m", "na", 15, "WS_EER")
    log("    bis effective exchange rates done")
    obs = pl.concat(obs_parts).unique(["market", "series_id", "date"], keep="last")
    meta = pl.concat(meta_parts).unique("series_id", keep="last")
    return with_available(obs, meta), meta


# ------------------------------------------------------------------------------------------------ ECB
def _ecb(key: str, start: str = "1999-01-01") -> list[tuple[date, float]]:
    txt = http.get(f"https://data-api.ecb.europa.eu/service/data/{key}", params={"format": "csvdata", "startPeriod": start}, timeout=120).text
    out = []
    for r in csv.DictReader(io.StringIO(txt)):
        d, v = _per_end(r["TIME_PERIOD"]), r.get("OBS_VALUE")
        if d and v not in (None, ""):
            out.append((d, float(v)))
    return out


ECB = [  # series_id, name, topic, freq, unit, lag, key
    ("eu.rate.ecb_deposit_facility", "ECB deposit facility rate", "rate", "1d", "percent", 1, "FM/D.U2.EUR.4F.KR.DFR.LEV"),
    ("eu.rate.ecb_main_refinancing", "ECB main refinancing operations rate", "rate", "1d", "percent", 1, "FM/D.U2.EUR.4F.KR.MRR_FR.LEV"),
    ("eu.rate.ecb_marginal_lending", "ECB marginal lending facility rate", "rate", "1d", "percent", 1, "FM/D.U2.EUR.4F.KR.MLFR.LEV"),
    ("eu.rate.estr", "Euro short-term rate (EUR STR)", "rate", "1d", "percent", 1, "EST/B.EU000A2X2A25.WT"),
    ("eu.yield.ea_aaa_2y", "Euro area AAA government bond spot yield, 2y", "yield", "1d", "percent", 1, "YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_2Y"),
    ("eu.yield.ea_aaa_5y", "Euro area AAA government bond spot yield, 5y", "yield", "1d", "percent", 1, "YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_5Y"),
    ("eu.yield.ea_aaa_10y", "Euro area AAA government bond spot yield, 10y", "yield", "1d", "percent", 1, "YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y"),
    ("eu.yield.ea_aaa_30y", "Euro area AAA government bond spot yield, 30y", "yield", "1d", "percent", 1, "YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_30Y"),
    ("eu.money.m3_yoy", "Euro area M3 annual growth", "money", "1m", "percent", 28, "BSI/M.U2.Y.V.M30.X.I.U2.2300.Z01.A"),
]


def ecb(log=print) -> tuple[pl.DataFrame, pl.DataFrame]:
    rows, meta = [], []
    for sid, name, topic, freq, unit, lag, key in ECB:
        try:
            data = _ecb(key)
        except Exception as e:
            log(f"    ! ecb {key}: {str(e)[:80]}")
            continue
        rows += [("eu", sid, d, v) for d, v in data]
        meta.append(meta_row(sid, "eu", name, topic, freq, unit, "na", lag, "ecb", key))
        log(f"    ecb {sid}: {len(data):,} obs")
    m = pl.DataFrame(meta, infer_schema_length=None).select(META_COLS)
    return with_available(_obs(rows), m), m


# ------------------------------------------------------------------------------------------------ Eurostat
def _jsonstat(j: dict):
    ids, size = j["id"], j["size"]
    cats = {d: sorted(j["dimension"][d]["category"]["index"].items(), key=lambda kv: kv[1]) for d in ids}
    for pos_s, v in j["value"].items():
        pos = int(pos_s)
        coord = {}
        for d, n in reversed(list(zip(ids, size))):
            pos, k = divmod(pos, n)
            coord[d] = cats[d][k][0]
        yield coord, v


EUROSTAT = [  # dataset, name, topic, freq, unit, sa, lag, extra query params, series name
    ("prc_hicp_manr", "HICP inflation, annual rate", "inflation", "1m", "percent", "nsa", 17, {"coicop": "CP00"}, "hicp_yoy"),
    ("une_rt_m", "Unemployment rate, seasonally adjusted", "labor", "1m", "percent", "sa", 35, {"unit": "PC_ACT", "s_adj": "SA", "age": "TOTAL", "sex": "T"}, "unemployment_rate"),
    ("namq_10_gdp", "Real GDP growth, q/q", "growth", "1q", "percent", "sa", 45, {"unit": "CLV_PCH_PRE", "s_adj": "SCA", "na_item": "B1GQ"}, "gdp_growth_qoq"),
    ("sts_inpr_m", "Industrial production index (2021=100), seasonally adjusted", "growth", "1m", "index", "sa", 42, {"indic_bt": "PRD", "nace_r2": "B-D", "s_adj": "SCA", "unit": "I21"}, "industrial_production"),
]
EU_GEO = {"EA20": "eu", "EA": "eu", "DE": "de", "FR": "fr", "IT": "it", "ES": "es", "NL": "nl", "BE": "be", "AT": "at", "IE": "ie", "PT": "pt",
          "FI": "fi", "EL": "gr", "PL": "pl", "SE": "se", "DK": "dk", "CZ": "cz", "HU": "hu", "RO": "ro", "BG": "bg", "HR": "hr", "NO": "no",
          "CH": "ch", "UK": "gb"}


def eurostat(since: str = "2000-01", log=print) -> tuple[pl.DataFrame, pl.DataFrame]:
    rows, meta = [], {}
    for ds, label, topic, freq, unit, sa, lag, extra, sname in EUROSTAT:
        params = [("format", "JSON"), ("lang", "EN"), ("sinceTimePeriod", since)] + list(extra.items()) + [("geo", g) for g in EU_GEO]
        try:
            j = http.get_json(f"https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{ds}", params=params, timeout=180)
        except Exception as e:
            log(f"    ! eurostat {ds}: {str(e)[:80]}")
            continue
        n = 0
        for coord, v in _jsonstat(j):
            m = EU_GEO.get(coord["geo"])
            d = _per_end(coord["time"].replace("-Q", "-Q"))
            if m is None or d is None or v is None:
                continue
            sid = f"{m}.{topic}.{sname}_eurostat"
            rows.append((m, sid, d, float(v)))
            meta.setdefault(sid, meta_row(sid, m, f"{label} - {m.upper()} (Eurostat)", topic, freq, unit, sa, lag, "eurostat", ds))
            n += 1
        log(f"    eurostat {ds}: {n:,} obs")
    m = pl.DataFrame(list(meta.values()), infer_schema_length=None).select(META_COLS) if meta else pl.DataFrame(schema={c: pl.String for c in META_COLS})
    return with_available(_obs(rows).unique(["market", "series_id", "date"], keep="last"), m), m


# ------------------------------------------------------------------------------------------------ BLS
BLS = [  # BLS id, series_id, name, topic, freq, unit, sa, lag
    ("CUUR0000SA0", "us.inflation.cpi_all_items", "CPI-U all items, not seasonally adjusted (1982-84=100)", "inflation", "1m", "index", "nsa", 13),
    ("CUSR0000SA0", "us.inflation.cpi_all_items_sa", "CPI-U all items, seasonally adjusted", "inflation", "1m", "index", "sa", 13),
    ("CUSR0000SA0L1E", "us.inflation.cpi_core_sa", "CPI-U less food and energy, seasonally adjusted", "inflation", "1m", "index", "sa", 13),
    ("WPUFD4", "us.inflation.ppi_final_demand", "PPI final demand", "inflation", "1m", "index", "nsa", 15),
    ("LNS14000000", "us.labor.unemployment_rate_bls", "Unemployment rate (U-3), seasonally adjusted", "labor", "1m", "percent", "sa", 5),
    ("LNS11300000", "us.labor.participation_rate", "Labor force participation rate", "labor", "1m", "percent", "sa", 5),
    ("CES0000000001", "us.labor.nonfarm_payrolls", "All employees, total nonfarm (thousands)", "labor", "1m", "thousands", "sa", 5),
    ("CES0500000003", "us.labor.avg_hourly_earnings", "Average hourly earnings, total private", "labor", "1m", "usd", "sa", 5),
    ("JTS000000000000000JOL", "us.labor.job_openings", "JOLTS job openings, total nonfarm (thousands)", "labor", "1m", "thousands", "sa", 40),
]


def bls(log=print) -> tuple[pl.DataFrame, pl.DataFrame]:
    import requests

    rows = []
    for lo, hi in ((2007, 2016), (2017, date.today().year)):
        r = requests.post("https://api.bls.gov/publicAPI/v1/timeseries/data/", json={"seriesid": [b[0] for b in BLS], "startyear": str(lo), "endyear": str(hi)},
                          headers={"Content-type": "application/json"}, timeout=90)
        j = r.json()
        if j.get("status") != "REQUEST_SUCCEEDED":
            log(f"    ! bls {lo}-{hi}: {j.get('message')}")
            continue
        sid_of = {b[0]: b[1] for b in BLS}
        for s in j["Results"]["series"]:
            for p in s["data"]:
                if p["period"].startswith("M") and p["period"] != "M13" and p["value"] not in ("-", ""):
                    rows.append(("us", sid_of[s["seriesID"]], _month_end(int(p["year"]), int(p["period"][1:])), float(p["value"])))
    meta = pl.DataFrame([meta_row(sid, "us", name, topic, freq, unit, sa, lag, "bls", code) for code, sid, name, topic, freq, unit, sa, lag in BLS],
                        infer_schema_length=None).select(META_COLS)
    log(f"    bls: {len(rows):,} obs")
    return with_available(_obs(rows).unique(["market", "series_id", "date"], keep="last"), meta), meta


# ------------------------------------------------------------------------------------------------ NY Fed
def nyfed(log=print) -> tuple[pl.DataFrame, pl.DataFrame]:
    rows, meta = [], []
    for path, rate_id, vol_id, label, start in (("secured/sofr", "us.rate.sofr", "us.rate.sofr_volume", "SOFR", "2018-04-02"),
                                                ("unsecured/effr", "us.rate.effr", "us.rate.effr_volume", "Effective federal funds rate (NY Fed)", "2016-01-04")):
        j = http.get_json(f"https://markets.newyorkfed.org/api/rates/{path}/search.json",
                          params={"startDate": start, "endDate": date.today().isoformat()}, timeout=120)
        for r in j.get("refRates", []):
            d = date.fromisoformat(r["effectiveDate"])
            if r.get("percentRate") is not None:
                rows.append(("us", rate_id, d, float(r["percentRate"])))
            if r.get("volumeInBillions") is not None:
                rows.append(("us", vol_id, d, float(r["volumeInBillions"])))
        meta.append(meta_row(rate_id, "us", f"{label} rate", "rate", "1d", "percent", "na", 1, "nyfed", path))
        meta.append(meta_row(vol_id, "us", f"{label} transaction volume", "rate", "1d", "usd_bn", "na", 1, "nyfed", path))
        log(f"    nyfed {path} done")
    m = pl.DataFrame(meta, infer_schema_length=None).select(META_COLS)
    return with_available(_obs(rows).unique(["market", "series_id", "date"], keep="last"), m), m


# ------------------------------------------------------------------------------------------------ Bank of Canada / England
def boc(log=print) -> tuple[pl.DataFrame, pl.DataFrame]:
    series = [("V39079", "ca.rate.boc_target_overnight", "Bank of Canada target overnight rate", "rate"),
              ("BD.CDN.2YR.DQ.YLD", "ca.yield.govbond_2y", "Canada government bond yield, 2y benchmark", "yield"),
              ("BD.CDN.5YR.DQ.YLD", "ca.yield.govbond_5y", "Canada government bond yield, 5y benchmark", "yield"),
              ("BD.CDN.10YR.DQ.YLD", "ca.yield.govbond_10y", "Canada government bond yield, 10y benchmark", "yield"),
              ("CPI_TRIM", "ca.inflation.cpi_trim", "CPI-trim, y/y", "inflation")]
    rows, meta = [], []
    for code, sid, name, topic in series:
        try:
            j = http.get_json(f"https://www.bankofcanada.ca/valet/observations/{code}/json", params={"start_date": "2000-01-01"}, timeout=90)
        except Exception as e:
            log(f"    ! boc {code}: {str(e)[:60]}")
            continue
        for o in j.get("observations", []):
            v = o.get(code, {}).get("v")
            if v not in (None, ""):
                rows.append(("ca", sid, date.fromisoformat(o["d"]), float(v)))
        meta.append(meta_row(sid, "ca", name, topic, "1d" if topic != "inflation" else "1m", "percent", "na", 1 if topic != "inflation" else 20, "bankofcanada", code))
    m = pl.DataFrame(meta, infer_schema_length=None).select(META_COLS)
    log(f"    boc: {len(rows):,} obs")
    return with_available(_obs(rows).unique(["market", "series_id", "date"], keep="last"), m), m


def boe(log=print) -> tuple[pl.DataFrame, pl.DataFrame]:
    series = [("IUDBEDR", "gb.rate.bank_rate", "Bank of England Bank Rate", "rate"), ("IUDSOIA", "gb.rate.sonia", "SONIA overnight rate", "rate"),
              ("IUDMNZC", "gb.yield.gilt_nominal_10y_boe", "UK 10y nominal par yield (BoE)", "yield")]
    rows, meta = [], []
    for code, sid, name, topic in series:
        url = ("https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp?csv.x=yes&Datefrom=01/Jan/2000&Dateto=now"
               f"&SeriesCodes={code}&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N")
        try:
            txt = http.get(url, timeout=90).text
            for r in csv.DictReader(io.StringIO(txt)):
                v = r.get(code)
                if v not in (None, ""):
                    rows.append(("gb", sid, datetime.strptime(r["DATE"].strip(), "%d %b %Y").date(), float(v)))
            meta.append(meta_row(sid, "gb", name, topic, "1d", "percent", "na", 1, "bankofengland", code))
        except Exception as e:
            log(f"    ! boe {code}: {str(e)[:60]}")
    m = pl.DataFrame(meta, infer_schema_length=None).select(META_COLS) if meta else pl.DataFrame(schema={c: pl.String for c in META_COLS})
    log(f"    boe: {len(rows):,} obs")
    return with_available(_obs(rows).unique(["market", "series_id", "date"], keep="last"), m), m


# ------------------------------------------------------------------------------------------------ CFTC positioning
TFF_COLS = {
    "Market_and_Exchange_Names": "contract", "Report_Date_as_YYYY-MM-DD": "date", "Report_Date_as_MM_DD_YYYY": "date_us", "CFTC_Contract_Market_Code": "contract_code",
    "Open_Interest_All": "open_interest", "Dealer_Positions_Long_All": "dealer_long", "Dealer_Positions_Short_All": "dealer_short",
    "Asset_Mgr_Positions_Long_All": "asset_mgr_long", "Asset_Mgr_Positions_Short_All": "asset_mgr_short",
    "Lev_Money_Positions_Long_All": "lev_money_long", "Lev_Money_Positions_Short_All": "lev_money_short",
    "Other_Rept_Positions_Long_All": "other_rept_long", "Other_Rept_Positions_Short_All": "other_rept_short",
    "NonRept_Positions_Long_All": "nonrept_long", "NonRept_Positions_Short_All": "nonrept_short",
}


def cftc_tff(start_year: int = 2010, log=print) -> pl.DataFrame:
    out = []
    for y in range(start_year, date.today().year + 1):
        try:
            raw = http.get(f"https://www.cftc.gov/files/dea/history/fut_fin_txt_{y}.zip", timeout=120).content
        except Exception as e:
            log(f"    ! cftc {y}: {str(e)[:60]}")
            continue
        z = zipfile.ZipFile(io.BytesIO(raw))
        import pandas as pd

        df = pl.from_pandas(pd.read_csv(z.open(z.namelist()[0]), dtype=str, skipinitialspace=True), nan_to_null=True)
        df = df.rename({c: c.strip() for c in df.columns})
        keep = [c for c in TFF_COLS if c in df.columns]
        out.append(df.select(keep).rename({c: TFF_COLS[c] for c in keep}))
    if not out:
        return pl.DataFrame()
    df = pl.concat(out, how="diagonal_relaxed")
    if "date_us" not in df.columns:
        df = df.with_columns(pl.lit(None, dtype=pl.String).alias("date_us"))
    num = [c for c in df.columns if c not in ("contract", "date", "date_us", "contract_code")]
    df = df.with_columns(pl.coalesce(pl.col("date").str.strip_chars().str.to_date("%Y-%m-%d", strict=False), pl.col("date_us").str.strip_chars().str.to_date("%Y-%m-%d", strict=False),
                                     pl.col("date_us").str.strip_chars().str.to_date("%m/%d/%Y", strict=False)).alias("date"),
                         *[pl.col(c).cast(pl.Float64, strict=False) for c in num]).drop("date_us").drop_nulls("date")
    # data as of Tuesday; CFTC releases Friday 15:30 America/New_York -> 20:30 UTC (19:30 in winter; the later is the safe bound)
    df = df.with_columns((pl.col("date").cast(pl.Datetime("ms")) + pl.duration(days=3, hours=20, minutes=30)).alias("available_at"),
                         pl.lit("us").alias("market"), pl.col("contract").str.strip_chars())
    return df.unique(["market", "contract_code", "date"], keep="last")


# ------------------------------------------------------------------------------------------------ CFTC disaggregated (commodities)
DISAGG_COLS = {
    "market_and_exchange_names": "contract", "report_date_as_yyyy-mm-dd": "date", "report_date_as_mm_dd_yyyy": "date_old", "cftc_contract_market_code": "contract_code",
    "open_interest_all": "open_interest", "prod_merc_positions_long_all": "prod_merc_long", "prod_merc_positions_short_all": "prod_merc_short",
    "swap_positions_long_all": "swap_long", "swap_positions_short_all": "swap_short", "m_money_positions_long_all": "m_money_long",
    "m_money_positions_short_all": "m_money_short", "other_rept_positions_long_all": "other_rept_long",
    "other_rept_positions_short_all": "other_rept_short", "nonrept_positions_long_all": "nonrept_long", "nonrept_positions_short_all": "nonrept_short",
}
_GROUPS = [("energy", ("CRUDE", "BRENT", "NATURAL GAS", "GASOLINE", "HEATING OIL", "ETHANOL", "PROPANE", "NY HARBOR", "GASOIL", "FUEL OIL", "COAL", "DIESEL", "ELECTRICITY", "NAT GAS", " HUB", "BASIS", "WTI", "UTILITIES")),
           ("metals", ("GOLD", "SILVER", "COPPER", "PLATINUM", "PALLADIUM", "ALUMINUM", "ALUMINIUM", "ZINC", "LEAD", "NICKEL", "IRON", "STEEL", "LITHIUM", "COBALT")),
           ("grains", ("WHEAT", "CORN", "SOYBEAN", "OATS", "RICE", "CANOLA", "BARLEY", "SORGHUM", "SOYBEANS")),
           ("softs", ("COFFEE", "SUGAR", "COCOA", "COTTON", "ORANGE JUICE", "LUMBER", "LUMBER")),
           ("livestock", ("CATTLE", "HOGS", "MILK", "BUTTER", "CHEESE", "WHEY", "DAIRY", "EGGS"))]


def commodity_group(name: str) -> str:
    u = name.upper()
    for g, keys in _GROUPS:
        if any(k in u for k in keys):
            return g
    return "other"


def cftc_disaggregated(start_year: int = 2010, log=print) -> pl.DataFrame:
    """CFTC Disaggregated Futures-Only reports: physical commodities (energy, metals, grains, softs, livestock)."""
    import pandas as pd

    out = []
    for y in range(start_year, date.today().year + 1):
        try:
            raw = http.get(f"https://www.cftc.gov/files/dea/history/fut_disagg_txt_{y}.zip", timeout=180).content
        except Exception as e:
            log(f"    ! cftc disagg {y}: {str(e)[:60]}")
            continue
        z = zipfile.ZipFile(io.BytesIO(raw))
        d = pd.read_csv(z.open(z.namelist()[0]), dtype=str, skipinitialspace=True)
        d.columns = [c.strip().lower().replace("__", "_") for c in d.columns]
        df = pl.from_pandas(d, nan_to_null=True)
        keep = [c for c in DISAGG_COLS if c in df.columns]
        out.append(df.select(keep).rename({c: DISAGG_COLS[c] for c in keep}))
    if not out:
        return pl.DataFrame()
    df = pl.concat(out, how="diagonal_relaxed")
    if "date_old" not in df.columns:
        df = df.with_columns(pl.lit(None, dtype=pl.String).alias("date_old"))
    num = [c for c in df.columns if c not in ("contract", "date", "date_old", "contract_code")]
    # files up to 2012 carry the ISO date in the "MM_DD_YYYY" column; later ones in "YYYY-MM-DD"
    df = df.with_columns(pl.coalesce(pl.col("date").str.strip_chars().str.to_date("%Y-%m-%d", strict=False),
                                     pl.col("date_old").str.strip_chars().str.to_date("%Y-%m-%d", strict=False),
                                     pl.col("date_old").str.strip_chars().str.to_date("%m/%d/%Y", strict=False)).alias("date"),
                         *[pl.col(c).cast(pl.Float64, strict=False) for c in num]).drop("date_old").drop_nulls(["date", "contract_code"])
    df = df.with_columns(pl.col("contract").str.strip_chars(), pl.col("contract_code").str.strip_chars(), pl.lit("us").alias("market"),
                         (pl.col("date").cast(pl.Datetime("ms")) + pl.duration(days=3, hours=20, minutes=30)).alias("available_at"))
    # exchanges rename products (CRUDE OIL, LIGHT SWEET -> WTI-PHYSICAL): `commodity` = the code's newest name so one product is one name
    df = df.sort("date").with_columns(pl.col("contract").last().over("contract_code").str.split(" - ").list.first().str.strip_chars().alias("commodity"))
    df = df.with_columns(pl.col("commodity").map_elements(commodity_group, return_dtype=pl.String).alias("commodity_group"))
    return df.unique(["market", "contract_code", "date"], keep="last")


# ------------------------------------------------------------------------------------------------ World Bank Pink Sheet (commodity prices)
PINK_PAGE = "https://www.worldbank.org/en/research/commodity-markets"


def _slug(s: str) -> str:
    import re

    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def pinksheet(log=print) -> tuple[pl.DataFrame, pl.DataFrame]:
    """World Bank Commodity Price Data: ~70 monthly commodity prices since 1960 (crude oil Brent/WTI/Dubai, coal, natural gas US/EU/Japan, LNG,
    gold, silver, platinum, copper, aluminium, grains, softs, fertilisers...). Nominal US dollars."""
    import re

    import pandas as pd

    html = http.get(PINK_PAGE).text
    m = re.search(r'https://thedocs\.worldbank\.org/[^"\']*CMO-Historical-Data-Monthly\.xlsx', html)
    if not m:
        raise RuntimeError("Pink Sheet download link not found on the World Bank page")
    raw = http.get(m.group(0), timeout=180).content
    d = pd.read_excel(io.BytesIO(raw), sheet_name="Monthly Prices", header=None)
    updated = None
    for i in range(6):
        cell = str(d.iat[i, 0])
        mm = re.search(r"Updated on (\w+ \d+, \d{4})", cell)
        if mm:
            updated = datetime.strptime(mm.group(1), "%B %d, %Y")
    names, units = d.iloc[4], d.iloc[5]
    body = d.iloc[6:].copy()
    rows, meta = [], {}
    for j in range(1, d.shape[1]):
        name = str(names.iat[j]).replace("*", "").strip()
        if not name or name == "nan":
            continue
        unit = str(units.iat[j]).strip("()") if str(units.iat[j]) != "nan" else None
        sid = f"global.commodity.{_slug(name)}"
        meta[sid] = meta_row(sid, "global", f"{name} (World Bank Pink Sheet)", "commodity", "1m", unit, "na", 3, "worldbank_pinksheet", name,
                             "Monthly average spot/benchmark price, nominal US dollars.")
        for k in range(len(body)):
            per = str(body.iat[k, 0])
            v = body.iat[k, j]
            if not re.match(r"^\d{4}M\d{2}$", per) or v in ("…", "..", None) or pd.isna(v):
                continue
            try:
                rows.append(("global", sid, _month_end(int(per[:4]), int(per[5:])), float(v)))
            except (TypeError, ValueError):
                continue
    obs = with_available(_obs(rows), pl.DataFrame(list(meta.values()), infer_schema_length=None).select(META_COLS))
    log(f"    pinksheet: {len(meta)} commodities, {obs.height:,} monthly prices (file updated {updated.date() if updated else '?'})")
    return obs, pl.DataFrame(list(meta.values()), infer_schema_length=None).select(META_COLS)


# ------------------------------------------------------------------------------------------------ FRED (needs a free API key: DTH_FRED_API_KEY)
def fred(log=print) -> tuple[pl.DataFrame, pl.DataFrame]:
    """St. Louis Fed series listed in catalog/universes/fred.yaml. Skipped (empty) unless the data skill credential DTH_FRED_API_KEY is set."""
    import os

    import yaml

    from ..paths import CATALOG_DIR

    key = env.get("FRED_API_KEY")
    if not key:
        log("    fred: DTH_FRED_API_KEY not set - skipped (free key: https://fred.stlouisfed.org/docs/api/api_key.html)")
        return pl.DataFrame(), pl.DataFrame()
    items = yaml.safe_load((CATALOG_DIR / "universes" / "fred.yaml").read_text())["items"]
    rows, meta = [], {}
    for code, (market, topic, name, unit, freq, lag) in items.items():
        try:
            j = http.get_json("https://api.stlouisfed.org/fred/series/observations",
                              params={"series_id": code, "api_key": key, "file_type": "json", "observation_start": "1990-01-01"})
        except Exception as e:
            log(f"    ! fred {code}: {str(e)[:60]}")
            continue
        sid = f"{market}.{topic}.{_slug(code)}"
        meta[sid] = meta_row(sid, market, name, topic, freq, unit, "na", lag, "fred", code)
        for o in j.get("observations", []):
            if o["value"] in (".", "", None):
                continue
            rows.append((market, sid, date.fromisoformat(o["date"]), float(o["value"])))
    if not rows:
        return pl.DataFrame(), pl.DataFrame()
    m = pl.DataFrame(list(meta.values()), infer_schema_length=None).select(META_COLS)
    return with_available(_obs(rows), m), m


# ------------------------------------------------------------------------------------------------ OECD (SDMX, anonymous)
OECD_API = "https://sdmx.oecd.org/public/rest/data/"
OECD = [  # series slug, dataflow/key, name, topic, unit, sa, lag_days, description, filter on columns
    ("unemployment_rate", "OECD.SDD.TPS,DSD_LFS@DF_IALFS_UNE_M,1.0/.UNE_LF_M.PT_LF_SUB._Z.Y._T.Y_GE15._Z.M", "Unemployment rate, 15+ (OECD)", "labor", "percent", "sa", 45,
     "Harmonised monthly unemployment rate, % of labour force, seasonally adjusted."),
    ("cpi_yoy", "OECD.SDD.TPS,DSD_PRICES@DF_PRICES_ALL,1.0/.M.N.CPI.PA._T.N.GY", "CPI inflation, year on year (OECD)", "inflation", "percent", "nsa", 20,
     "Consumer price index, all items, growth rate on the same period of the previous year."),
    ("cli", "OECD.SDD.STES,DSD_STES@DF_CLI,4.1/.M.LI.IX._Z.AA.IX._Z.H", "Composite leading indicator (OECD)", "growth", "index", "sa", 35,
     "Amplitude-adjusted composite leading indicator; 100 = long-run average. Signals turning points about 6 months ahead."),
]


def _iso3_map() -> dict[str, str]:
    ctry = http.get_json("https://api.worldbank.org/v2/country", params={"format": "json", "per_page": 400})[1]
    m = {c["id"]: c["iso2Code"].lower() for c in ctry if c["region"]["id"] != "NA" and len(c["iso2Code"]) == 2}
    m["EA20"] = m["EA19"] = m["EU27_2020"] = "eu"
    return m


def oecd(log=print) -> tuple[pl.DataFrame, pl.DataFrame]:
    """OECD unemployment, CPI inflation and composite leading indicators for OECD members and partners (official statistics)."""
    iso = _iso3_map()
    rows, metas = [], []
    for slug, key, name, topic, unit, sa, lag, desc in OECD:
        try:
            raw = http.get(OECD_API + key, params={"startPeriod": "1990-01", "dimensionAtObservation": "AllDimensions"},
                           headers={"Accept": "application/vnd.sdmx.data+csv"}, timeout=240).content
        except Exception as e:
            log(f"    oecd {slug}: {type(e).__name__}: {str(e)[:80]}")
            continue
        d = pl.read_csv(io.BytesIO(raw), infer_schema_length=0).filter(pl.col("OBS_VALUE").is_not_null())
        d = d.with_columns(pl.col("REF_AREA").replace_strict(iso, default=None).alias("market")).drop_nulls("market")
        for r in d.select("market", "TIME_PERIOD", "OBS_VALUE").iter_rows():
            per = _per_end(r[1])
            if per is None:
                continue
            try:
                rows.append((r[0], f"{r[0]}.{topic}.{slug}_oecd", per, float(r[2])))
            except ValueError:
                continue
        for mk in d["market"].unique():
            metas.append(meta_row(f"{mk}.{topic}.{slug}_oecd", mk, name, topic, "1m", unit, sa, lag, "oecd", key.split("/")[0], desc))
        log(f"    oecd {slug}: {d['market'].n_unique()} markets, {d.height:,} observations")
    meta = pl.DataFrame(metas, infer_schema_length=None).select(META_COLS) if metas else pl.DataFrame()
    if not rows:
        return pl.DataFrame(), meta
    return with_available(_obs(rows).unique(["market", "series_id", "date"], keep="last"), meta), meta
