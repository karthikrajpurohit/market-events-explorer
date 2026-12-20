"""Knowledge graph of market events (networkx), plus the typed queries the agent runs on it.

Node types (id prefix): Asset (asset:), Sector (sector:), Company (company:), Category (category:),
EventDay (event:), AssetMove (move:), Headline (headline:), FedDecision (fomc:), EarningsReport (earnings:),
Flag (flag:).

Edge types: IN_SECTOR (company->sector), OF_ASSET / ON_DAY (move->asset / event), CLASSIFIED_AS
(event->category), REPORTED_ON (headline->event), SECTOR_REACTION (event->sector, excess_ret),
FED_REACTION (fomc->asset or sector, ret / excess_ret), PRECEDED (fomc->event within 5 trading days),
REPORTED (earnings->company), NEAR_EVENT (earnings->event within 2 trading days), FLAGGED (move->flag).
"""
import json
from collections import defaultdict
from functools import lru_cache

import networkx as nx
import pandas as pd

from .config import GRAPH_PATH
from .data import ASSETS, REASON_TEXT, SECTORS, TOP_HOLDINGS, fmt_pct, load
from .corpus import clean

FED_WINDOW = 5        # trading days after a decision that count as "preceded"
EARNINGS_WINDOW = 2   # trading days either side of a report that count as "near"


def build_graph() -> nx.MultiDiGraph:
    t = load()
    g = nx.MultiDiGraph()
    trading = sorted(t["prices"].date.unique())
    tpos = {d: i for i, d in enumerate(trading)}

    def pos(date):  # index of the trading day on or after date
        import bisect
        return bisect.bisect_left(trading, date)

    for tk, name in ASSETS.items():
        g.add_node(f"asset:{name}", type="Asset", name=name, ticker=tk)
    for etf, sector in SECTORS.items():
        g.add_node(f"sector:{sector}", type="Sector", name=sector, etf=etf)
        for tk in TOP_HOLDINGS[etf]:
            g.add_node(f"company:{tk}", type="Company", name=tk)
            g.add_edge(f"company:{tk}", f"sector:{sector}", type="IN_SECTOR")
    for cat in t["event_days"].category.unique():
        g.add_node(f"category:{cat}", type="Category", name=cat)
    for code, text in REASON_TEXT.items():
        g.add_node(f"flag:{code}", type="Flag", name=code, description=text)

    for d in t["event_days"].itertuples():
        e = f"event:{d.date}"
        g.add_node(e, type="EventDay", date=d.date, category=d.category, lead_asset=d.lead_asset,
                   lead_ret=d.lead_ret, max_abs_z=d.max_abs_z, top_headline=clean(d.top_headline))
        g.add_edge(e, f"category:{d.category}", type="CLASSIFIED_AS")
    for m in t["context_checks"].itertuples():
        mid = f"move:{m.date}:{m.asset}"
        g.add_node(mid, type="AssetMove", date=m.date, asset=m.asset, ret=m.ret, z=m.z, next_ret=m.next_ret,
                   tone=m.tone, note=clean(m.reason_text))
        g.add_edge(mid, f"asset:{m.asset}", type="OF_ASSET")
        g.add_edge(mid, f"event:{m.date}", type="ON_DAY")
        for code in str(m.reasons or "").split("|"):
            if code in REASON_TEXT:
                g.add_edge(mid, f"flag:{code}", type="FLAGGED")
    for i, h in enumerate(t["headlines"].itertuples()):
        hid = f"headline:{h.date}:{i}"
        g.add_node(hid, type="Headline", date=h.date, title=clean(h.title), url=h.url, domain=h.domain)
        g.add_edge(hid, f"event:{h.date}", type="REPORTED_ON")
    for s in t["sector_impact"].itertuples():
        g.add_edge(f"event:{s.date}", f"sector:{s.sector}", type="SECTOR_REACTION", excess_ret=s.excess_ret,
                   sector_ret=s.sector_ret, earnings_excluded=bool(s.earnings_excluded))

    event_dates = sorted(t["event_days"].date)
    for _, f in t["fed_decisions"].iterrows():
        fid = f"fomc:{f.decision_date}"
        g.add_node(fid, type="FedDecision", date=f.decision_date, direction=f.direction, change_bp=int(f.change_bp),
                   target=f"{f.target_lower:.2f}-{f.target_upper:.2f}%", yield_2y=f.yield_2y)
        for name in ASSETS.values():
            g.add_edge(fid, f"asset:{name}", type="FED_REACTION", ret=f[f"ret_{name}"])
        for sector in SECTORS.values():
            g.add_edge(fid, f"sector:{sector}", type="FED_REACTION", excess_ret=f[f"xs_{sector}"])
        p0 = pos(f.decision_date)
        for ed in event_dates:
            gap = pos(ed) - p0
            if 0 <= gap <= FED_WINDOW:
                g.add_edge(fid, f"event:{ed}", type="PRECEDED", trading_days=int(gap))

    for r in t["earnings"].itertuples():
        rid = f"earnings:{r.ticker}:{r.date}"
        g.add_node(rid, type="EarningsReport", date=r.date, ticker=r.ticker)
        g.add_edge(rid, f"company:{r.ticker}", type="REPORTED")
        p0 = pos(r.date)
        for ed in event_dates:
            if abs(pos(ed) - p0) <= EARNINGS_WINDOW:
                g.add_edge(rid, f"event:{ed}", type="NEAR_EVENT", trading_days=int(pos(ed) - p0))
    return g


def save_graph(g: nx.MultiDiGraph) -> None:
    data = nx.node_link_data(g, edges="links")
    GRAPH_PATH.write_text(json.dumps(data, default=lambda x: None if pd.isna(x) else x))


@lru_cache(maxsize=1)
def get_graph() -> nx.MultiDiGraph:
    if GRAPH_PATH.exists():
        return nx.node_link_graph(json.loads(GRAPH_PATH.read_text()), edges="links", multigraph=True, directed=True)
    g = build_graph()
    save_graph(g)
    return g


# ---------------------------------------------------------------- graph queries used as agent tools
# Every query returns a list of facts: {"id": <citation id>, "fact": <one sentence>}.

def _out(g, node, etype):
    return [(v, d) for _, v, d in g.out_edges(node, data=True) if d["type"] == etype]


def _in(g, node, etype):
    return [(u, d) for u, _, d in g.in_edges(node, data=True) if d["type"] == etype]


def _norm_sector(name: str):
    if not name:
        return None
    n = name.lower().replace("services", "").strip()
    for s, etf in ((s, e) for e, s in SECTORS.items()):
        if n in s.lower() or s.lower().startswith(n) or name.upper() == etf:
            return s
    return None


def _norm_asset(name: str):
    if not name:
        return None
    n = name.lower()
    alias = {"spx": "S&P 500", "s&p": "S&P 500", "sp500": "S&P 500", "s&p 500": "S&P 500", "stocks": "S&P 500",
             "btc": "Bitcoin", "bitcoin": "Bitcoin", "eth": "Ethereum", "ethereum": "Ethereum", "gold": "Gold"}
    return alias.get(n) or next((a for a in ASSETS.values() if a.lower() == n), None)


def fed_decisions(direction: str = "any", year: int | None = None) -> list[dict]:
    """List FOMC rate decisions (hike, cut or any), optionally for one year, with each asset's decision-day move."""
    g = get_graph()
    facts = []
    for n, d in sorted(g.nodes(data=True), key=lambda x: x[1].get("date", "")):
        if d["type"] != "FedDecision" or (direction in ("hike", "cut") and d["direction"] != direction):
            continue
        if year and not d["date"].startswith(str(year)):
            continue
        moves = ", ".join(f"{v.split(':')[1]} {fmt_pct(e['ret'])}" for v, e in _out(g, n, "FED_REACTION")
                          if v.startswith("asset:"))
        facts.append({"id": n, "fact": f"{d['date']}: rate {d['direction']} of {abs(d['change_bp'])}bp to "
                                       f"{d['target']}; decision-day moves: {moves}."})
    if not facts:
        return [{"id": "none", "fact": "No matching Fed decisions in the data."}]
    label = {"hike": "rate hikes", "cut": "rate cuts"}.get(direction, "rate decisions")
    return [{"id": "count", "fact": f"{len(facts)} Fed {label}" + (f" in {year}" if year else "") + " in the data."}] + facts


def sector_reaction_to_fed(direction: str = "hike") -> list[dict]:
    """Average decision-day return of each sector versus the S&P 500 across all Fed hikes or cuts, best to worst."""
    g = get_graph()
    vals = defaultdict(list)
    ids = []
    for n, d in g.nodes(data=True):
        if d["type"] == "FedDecision" and d["direction"] == direction:
            ids.append(n)
            for v, e in _out(g, n, "FED_REACTION"):
                if v.startswith("sector:") and e.get("excess_ret") is not None:
                    vals[v].append(e["excess_ret"])
    rows = sorted(((s, sum(x) / len(x), sum(1 for y in x if y > 0), len(x)) for s, x in vals.items()),
                  key=lambda r: -r[1])
    facts = [{"id": s, "fact": f"{s.split(':')[1]}: average {fmt_pct(a, True)} vs S&P 500 on {direction} days; "
                               f"beat the index on {w} of {n}."} for s, a, w, n in rows]
    facts.append({"id": ",".join(sorted(ids)), "fact": f"Based on {len(ids)} Fed rate {direction}s: {', '.join(i[5:] for i in sorted(ids))}."})
    return facts


def find_events(asset: str | None = None, category: str | None = None, start: str | None = None,
                end: str | None = None, direction: str = "any", min_z: float = 0.0, limit: int = 15) -> list[dict]:
    """Find big-move event days, filtered by asset (S&P 500, Bitcoin, Ethereum, Gold), news category,
    date range (YYYY-MM-DD), direction (up/down/any) and minimum |z|. Sorted by size of move."""
    g = get_graph()
    a = _norm_asset(asset)
    rows = []
    for n, d in g.nodes(data=True):
        if d["type"] != "AssetMove":
            continue
        if a and d["asset"] != a:
            continue
        if start and d["date"] < start or end and d["date"] > end:
            continue
        if direction == "up" and d["ret"] <= 0 or direction == "down" and d["ret"] >= 0:
            continue
        if abs(d["z"]) < min_z:
            continue
        ev = g.nodes[f"event:{d['date']}"]
        if category and category.lower() not in ev["category"].lower():
            continue
        rows.append((n, d, ev))
    rows.sort(key=lambda r: -abs(r[1]["z"]))
    facts = [{"id": n, "fact": f"{d['date']}: {d['asset']} {fmt_pct(d['ret'])} (z {d['z']:+.1f}), category "
                               f"{ev['category']}, top headline: {ev['top_headline']}"} for n, d, ev in rows[:limit]]
    total = {"id": "count", "fact": f"{len(rows)} matching asset moves in total (showing {min(limit, len(rows))})."}
    return [total] + facts


def event_detail(date: str) -> list[dict]:
    """Everything linked to one event day: moves, category, causation flags, top and bottom sectors,
    Fed decisions in the prior 5 trading days, earnings reports within 2 days, and headlines."""
    g = get_graph()
    e = f"event:{date}"
    if e not in g:
        near = sorted((n for n, d in g.nodes(data=True) if d["type"] == "EventDay"),
                      key=lambda n: abs(pd.Timestamp(n[6:]) - pd.Timestamp(date)))[:3]
        return [{"id": "none", "fact": f"{date} is not a big-move event day in the data. Nearest event days: "
                                       f"{', '.join(x[6:] for x in near)}."}]
    d = g.nodes[e]
    facts = [{"id": e, "fact": f"{date} is an event day, news category {d['category']}."}]
    for m, _ in _in(g, e, "ON_DAY"):
        md = g.nodes[m]
        flags = [g.nodes[f]["description"] for f, _ in _out(g, m, "FLAGGED")]
        facts.append({"id": m, "fact": f"{md['asset']} moved {fmt_pct(md['ret'])} (z {md['z']:+.1f}), next day "
                                       f"{fmt_pct(md['next_ret'])}." + (f" Flagged: {'; '.join(flags)}." if flags else "")})
    sec = sorted(_out(g, e, "SECTOR_REACTION"), key=lambda x: -x[1]["excess_ret"])
    if sec:
        fmt = lambda xs: ", ".join(f"{v[7:]} {fmt_pct(x['excess_ret'])}" + (" (earnings nearby)" if x["earnings_excluded"] else "") for v, x in xs)
        facts.append({"id": f"{e}->sectors", "fact": f"Best sectors vs S&P 500: {fmt(sec[:3])}. Worst: {fmt(sec[-3:])}."})
    for f, x in _in(g, e, "PRECEDED"):
        fd = g.nodes[f]
        facts.append({"id": f, "fact": f"Fed rate {fd['direction']} of {abs(fd['change_bp'])}bp on {fd['date']}, "
                                       f"{x['trading_days']} trading days before."})
    reps = [(r, x) for r, x in _in(g, e, "NEAR_EVENT")]
    if reps:
        facts.append({"id": ",".join(r for r, _ in reps[:8]),
                      "fact": "Earnings reports within 2 trading days: " +
                              ", ".join(f"{g.nodes[r]['ticker']} ({g.nodes[r]['date']})" for r, _ in reps) + "."})
    for h, _ in _in(g, e, "REPORTED_ON")[:6]:
        hd = g.nodes[h]
        facts.append({"id": h, "fact": f"Headline: {hd['title']} ({hd['domain']}) {hd['url']}"})
    return facts


def company_profile(ticker: str) -> list[dict]:
    """A company's sector, its earnings report dates, and which event days fell within 2 trading days of them."""
    g = get_graph()
    c = f"company:{ticker.upper()}"
    if c not in g:
        return [{"id": "none", "fact": f"{ticker} is not one of the 55 tracked companies (top-5 holdings of the 11 sector ETFs)."}]
    sector = _out(g, c, "IN_SECTOR")[0][0]
    reps = sorted(_in(g, c, "REPORTED"), key=lambda r: g.nodes[r[0]]["date"])
    facts = [{"id": c, "fact": f"{ticker.upper()} is in the {sector[7:]} sector; {len(reps)} earnings reports in the window."}]
    for r, _ in reps:
        evs = [v[6:] for v, _ in _out(g, r, "NEAR_EVENT")]
        if evs:
            facts.append({"id": r, "fact": f"{ticker.upper()} reported on {g.nodes[r]['date']}, near event day(s) {', '.join(evs)}."})
    facts.append({"id": c + "->reports", "fact": "All report dates: " + ", ".join(g.nodes[r]["date"] for r, _ in reps)})
    return facts


def sector_by_category(sector: str | None = None, category: str | None = None) -> list[dict]:
    """Average sector return vs the S&P 500 on event days, by news category (earnings windows excluded).
    Give a sector, a category, or both."""
    g = get_graph()
    s_name = _norm_sector(sector) if sector else None
    agg = defaultdict(list)
    for e, d in g.nodes(data=True):
        if d["type"] != "EventDay" or (category and category.lower() not in d["category"].lower()):
            continue
        for v, x in _out(g, e, "SECTOR_REACTION"):
            if x["earnings_excluded"] or (s_name and v != f"sector:{s_name}"):
                continue
            agg[(v[7:], d["category"])].append(x["excess_ret"])
    rows = sorted(((k, sum(x) / len(x), len(x)) for k, x in agg.items()), key=lambda r: -r[1])
    return [{"id": f"sector:{s}|category:{c}", "fact": f"{s} on {c} days: average {fmt_pct(a)} vs S&P 500 over {n} events."}
            for (s, c), a, n in rows[:20]] or [{"id": "none", "fact": "No matching sector data."}]


def flagged_moves(flag: str | None = None, asset: str | None = None) -> list[dict]:
    """Big moves the headlines do NOT explain. flag is one of TONE, NO_DRIVER, NO_NEWS, REVERSED, SAFE_HAVEN, EARNINGS."""
    g = get_graph()
    a = _norm_asset(asset)
    codes = [flag.upper()] if flag and flag.upper() in REASON_TEXT else list(REASON_TEXT)
    facts = []
    for code in codes:
        for m, _ in _in(g, f"flag:{code}", "FLAGGED"):
            md = g.nodes[m]
            if a and md["asset"] != a:
                continue
            facts.append({"id": m, "fact": f"{md['date']} {md['asset']} {fmt_pct(md['ret'])}: {REASON_TEXT[code]}."})
    facts.sort(key=lambda f: f["fact"])
    return [{"id": "count", "fact": f"{len(facts)} flagged moves match."}] + facts[:25]


def fed_then_event(direction: str = "any") -> list[dict]:
    """Event days that came within 5 trading days after a Fed rate decision, with what moved."""
    g = get_graph()
    facts = []
    for f, fd in sorted(g.nodes(data=True), key=lambda x: x[1].get("date", "")):
        if fd["type"] != "FedDecision" or (direction in ("hike", "cut") and fd["direction"] != direction):
            continue
        for e, x in _out(g, f, "PRECEDED"):
            ms = ", ".join(f"{g.nodes[m]['asset']} {fmt_pct(g.nodes[m]['ret'])}" for m, _ in _in(g, e, "ON_DAY"))
            facts.append({"id": f"{f}->{e}", "fact": f"Fed {fd['direction']} on {fd['date']} -> event day {e[6:]} "
                                                    f"({x['trading_days']} trading days later): {ms}."})
    return facts or [{"id": "none", "fact": "No event days followed a matching Fed decision within 5 trading days."}]


def earnings_events(sector: str | None = None, year: int | None = None) -> list[dict]:
    """Event days that had a top-holding earnings report within 2 trading days, optionally for one sector
    and/or one year."""
    g = get_graph()
    s_name = _norm_sector(sector) if sector else None
    by_event = defaultdict(set)
    for r, rd in g.nodes(data=True):
        if rd["type"] != "EarningsReport":
            continue
        comp = f"company:{rd['ticker']}"
        sec = _out(g, comp, "IN_SECTOR")[0][0][7:]
        if s_name and sec != s_name:
            continue
        for e, _ in _out(g, r, "NEAR_EVENT"):
            if year and not e[6:].startswith(str(year)):
                continue
            by_event[e].add(f"{rd['ticker']} ({sec})")
    facts = [{"id": e, "fact": f"{e[6:]}: earnings nearby from {', '.join(sorted(v))}."} for e, v in sorted(by_event.items())]
    return [{"id": "count", "fact": f"{len(facts)} event days had earnings within 2 trading days."}] + facts[:25]


GRAPH_TOOLS = [fed_decisions, sector_reaction_to_fed, find_events, event_detail, company_profile,
               sector_by_category, flagged_moves, fed_then_event, earnings_events]


def stats(g=None) -> dict:
    g = g or get_graph()
    nodes = pd.Series([d["type"] for _, d in g.nodes(data=True)]).value_counts().to_dict()
    edges = pd.Series([d["type"] for _, _, d in g.edges(data=True)]).value_counts().to_dict()
    return {"nodes": g.number_of_nodes(), "edges": g.number_of_edges(), "node_types": nodes, "edge_types": edges}


if __name__ == "__main__":
    g = build_graph()
    save_graph(g)
    print(json.dumps(stats(g), indent=1))
