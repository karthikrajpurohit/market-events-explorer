"""Load the V1 SQLite tables and derive the facts both the graph and the text corpus use."""
import sqlite3
from functools import lru_cache

import pandas as pd

from .config import DB_PATH

ASSETS = {"^GSPC": "S&P 500", "BTC-USD": "Bitcoin", "ETH-USD": "Ethereum", "GC=F": "Gold"}
SECTORS = {
    "XLK": "Technology", "XLC": "Communication Services", "XLY": "Consumer Discretionary",
    "XLP": "Consumer Staples", "XLE": "Energy", "XLF": "Financials", "XLV": "Health Care",
    "XLI": "Industrials", "XLB": "Materials", "XLRE": "Real Estate", "XLU": "Utilities",
}
TOP_HOLDINGS = {
    "XLK": ["NVDA", "MSFT", "AAPL", "AVGO", "ORCL"], "XLC": ["META", "GOOGL", "GOOG", "NFLX", "TMUS"],
    "XLY": ["AMZN", "TSLA", "HD", "MCD", "BKNG"], "XLP": ["COST", "WMT", "PG", "KO", "PM"],
    "XLE": ["XOM", "CVX", "COP", "WMB", "EOG"], "XLF": ["BRK-B", "JPM", "V", "MA", "BAC"],
    "XLV": ["LLY", "JNJ", "ABBV", "UNH", "MRK"], "XLI": ["GE", "RTX", "CAT", "UBER", "HON"],
    "XLB": ["LIN", "SHW", "ECL", "APD", "NEM"], "XLRE": ["PLD", "AMT", "WELL", "EQIX", "SPG"],
    "XLU": ["NEE", "SO", "DUK", "CEG", "VST"],
}
REASON_TEXT = {
    "TONE": "price moved against the tone of the headlines",
    "NO_DRIVER": "no headline mentioned the asset or its usual drivers",
    "NO_NEWS": "no headlines found for the day",
    "REVERSED": "the move was mostly undone the next trading day",
    "SAFE_HAVEN": "gold did not act as a safe haven",
    "EARNINGS": "the move came on an earnings-heavy day",
}
START, END = "2022-12-01", "2026-12-12"


@lru_cache(maxsize=1)
def load() -> dict:
    with sqlite3.connect(DB_PATH) as con:
        t = {name: pd.read_sql(f"SELECT * FROM {name}", con) for name in
             ["prices", "returns", "asset_events", "event_days", "headlines", "earnings",
              "sector_impact", "fed_rates", "context_checks"]}
    t["earnings"] = t["earnings"][t["earnings"].date.between(START, END)].drop_duplicates(["ticker", "date"])
    t["fed_decisions"] = fed_decisions(t["fed_rates"], t["prices"])
    return t


def _daily_returns(prices: pd.DataFrame) -> pd.DataFrame:
    wide = prices.pivot(index="date", columns="ticker", values="close").sort_index()
    return wide.pct_change(fill_method=None)


def fed_decisions(fed: pd.DataFrame, prices: pd.DataFrame) -> pd.DataFrame:
    """FOMC rate changes, from the day FRED's target upper bound changes.

    FRED moves the target the day after the decision, so the decision date is the previous
    trading day. Reactions are close-to-close returns on the decision day (statement at 2pm ET).
    """
    f = fed.sort_values("date").reset_index(drop=True)
    f["change"] = f.target_upper.diff()
    rets = _daily_returns(prices)
    rows = []
    for _, r in f[f.change.abs() > 0].iterrows():
        eff = pd.Timestamp(r.date)
        trading = rets.index[rets.index < r.date]
        decision = trading[-1] if len(trading) else r.date
        day = rets.loc[decision]
        spx = day.get("^GSPC")
        row = {"decision_date": decision, "effective_date": eff.strftime("%Y-%m-%d"),
               "direction": "hike" if r.change > 0 else "cut", "change_bp": int(round(r.change * 100)),
               "target_upper": r.target_upper, "target_lower": r.target_upper - 0.25,
               "yield_2y": r.yield_2y}
        for tk, name in ASSETS.items():
            row[f"ret_{name}"] = day.get(tk)
        for etf, sector in SECTORS.items():
            row[f"xs_{sector}"] = (day.get(etf) - spx) if pd.notna(day.get(etf)) and pd.notna(spx) else None
        rows.append(row)
    return pd.DataFrame(rows)


def fmt_pct(x, signed=True) -> str:
    if x is None or pd.isna(x):
        return "n/a"
    return f"{x:+.1%}" if signed else f"{x:.1%}"
