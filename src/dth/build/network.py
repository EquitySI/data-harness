"""Corporate ownership graph from ownership_holders + ownership_subsidiaries (+ instruments for names).

Differences from the original builder: unknown ownership stays NULL (the legacy script silently substituted 50% for subsidiaries
and 1% for holders, which fabricated half of the subsidiary weights); weight is null when the ownership is unknown.
"""

from __future__ import annotations

from collections import defaultdict

import polars as pl

from .. import store

STATE = ["bộ ", "ủy ban", "scic", "ngân hàng nhà nước", "tổng công ty đầu tư và kinh doanh vốn", "ubnd", "tập đoàn dầu khí", "tập đoàn điện lực",
         "tập đoàn bưu chính", "bộ giao thông", "bộ công thương", "tổng công ty hàng không", "viettel", "bộ quốc phòng",
         "state capital investment", "ministry", "people's committee"]
AUDIT = ["kpmg", "ernst & young", "deloitte", "pwc", "price waterhouse", "a&c", "vaaco", "aasc"]


def _w(pct):
    return None if pct is None or pct <= 0 else min(1.0, max(0.0, pct / 100.0))


def _pagerank(out: dict, nodes: list, alpha: float = 0.85, iters: int = 100, tol: float = 1e-10) -> dict:
    """Weighted PageRank by power iteration (dangling nodes spread uniformly) - no scipy needed."""
    n = len(nodes)
    pr = {v: 1.0 / n for v in nodes}
    wsum = {v: sum(w for _, w in out[v]) for v in nodes}
    for _ in range(iters):
        dangling = sum(pr[v] for v in nodes if wsum[v] == 0)
        nxt = {v: (1 - alpha) / n + alpha * dangling / n for v in nodes}
        for v in nodes:
            if wsum[v]:
                share = alpha * pr[v] / wsum[v]
                for t, w in out[v]:
                    nxt[t] += share * w
        if sum(abs(nxt[v] - pr[v]) for v in nodes) < tol:
            pr = nxt
            break
        pr = nxt
    return pr


def build() -> tuple[pl.DataFrame, pl.DataFrame]:
    sub = store.load("ownership_subsidiaries", market="vn")
    sh = store.load("ownership_holders", market="vn")
    inst = store.load("instruments", asset_class="equity", market="vn")
    info = {r["symbol"]: (r["name_local"] or r["name"] or r["symbol"], r["sector"] or "General") for r in inst.iter_rows(named=True)}
    edges = []
    out, indeg, outdeg = defaultdict(list), defaultdict(int), defaultdict(int)

    def link(a, b, w):
        out[a].append((b, w))
        out.setdefault(b, out.get(b, []))
        outdeg[a] += 1
        indeg[b] += 1
    for r in sub.iter_rows(named=True):
        src = r["symbol"]
        tgt = (r["relation_name_local"] or r["relation_name"] or f"REL_{r['relation_id']}").strip()
        low = tgt.lower()
        rt = r["relation_type"] or "RELATED"
        if any(k in low for k in AUDIT):
            tt, et = "AUDITOR", "AUDITOR_SERVICE"
        elif rt == "SUBSIDIARY":
            tt, et = "SUBSIDIARY", "SUBSIDIARY_CONTROL"
        elif rt == "ASSOCIATE":
            tt, et = "ASSOCIATE", "ASSOCIATE_AFFILIATE"
        elif rt == "PARENT":
            tt, et = "PARENT_GROUP", "PARENT_GROUP"
        else:
            tt, et = "AFFILIATED_ENTITY", rt
        pct = r["ownership_pct"]
        cap = r["investment_capital"]
        edges.append({"market": "vn", "source_id": src, "source_name": info.get(src, (src, ""))[0], "source_type": "LISTED_EQUITY", "target_id": tgt,
                      "target_name": tgt, "target_type": tt, "relationship_type": et, "ownership_pct": pct if pct and pct > 0 else None,
                      "capital_value_vnd": cap if cap and cap > 0 else None, "effective_date": r["effective_date"], "weight": _w(pct), "is_directed": True})
        link(src, tgt, _w(pct) or 0.1)
    for r in sh.iter_rows(named=True):
        holder = str(r["holder_name"] or "").strip()
        if not holder:
            continue
        low = holder.lower()
        if any(k in low for k in STATE):
            st, et = "STATE_OWNED_ENTITY", "STATE_EQUITY_CONTROL"
        elif r["holder_type"] in ("COMPANY", "ORGANIZATION"):
            st, et = "INSTITUTIONAL_INVESTOR", "INSTITUTIONAL_BLOCK_HOLDING"
        else:
            st, et = "INDIVIDUAL_INSIDER", "INSIDER_MANAGEMENT_HOLDING"
        pct = r["ownership_pct"]
        edges.append({"market": "vn", "source_id": holder, "source_name": holder, "source_type": st, "target_id": r["symbol"],
                      "target_name": info.get(r["symbol"], (r["symbol"], ""))[0], "target_type": "LISTED_EQUITY", "relationship_type": et,
                      "ownership_pct": pct if pct and pct > 0 else None, "capital_value_vnd": None, "effective_date": r["effective_date"],
                      "weight": _w(pct), "is_directed": True})
        link(holder, r["symbol"], _w(pct) or 0.1)
    e = pl.DataFrame(edges, infer_schema_length=None)
    e = e.sort("ownership_pct", descending=True, nulls_last=True).unique(["market", "source_id", "target_id", "relationship_type"], keep="first")
    pr = _pagerank(out, list(out))
    nodes = []
    for n in out:
        s, low = str(n), str(n).lower()
        if s in info:
            nt, nm, sec = "LISTED_EQUITY", info[s][0], info[s][1]
        elif any(k in low for k in STATE):
            nt, nm, sec = "STATE_OWNED_ENTITY", s, "Government & State Institutions"
        elif any(k in low for k in AUDIT):
            nt, nm, sec = "AUDIT_FIRM", s, "Auditing & Assurance"
        elif any(k in low for k in ("công ty", "tổng công ty", "jsc", "corp", "ltd", "company")):
            nt, nm, sec = "CORPORATE_AFFILIATE", s, "Corporate Enterprise"
        else:
            nt, nm, sec = "INDIVIDUAL_OR_OTHER", s, "Private Individual / Family"
        nodes.append({"market": "vn", "node_id": s, "node_name": nm, "node_type": nt, "sector": sec, "in_degree": int(indeg.get(n, 0)),
                      "out_degree": int(outdeg.get(n, 0)), "total_degree": int(indeg.get(n, 0) + outdeg.get(n, 0)), "pagerank": float(pr.get(n, 0.0))})
    return e, pl.DataFrame(nodes)
