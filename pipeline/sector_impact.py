"""Step 5b + 6: sector excess returns per event, excluding earnings windows.

Excess return = sector ETF return minus S&P 500 return, from the close of the
trading day before the event to the close of the trading day after it.
A sector is excluded from an event if any of its top 5 holdings reported
earnings within EARNINGS_WINDOW trading days of the event day.
Events on non-trading days (crypto weekends) map to the next trading day.
"""
import sqlite3
import numpy as np
import pandas as pd
from config import DB_PATH, SECTORS, EARNINGS_WINDOW


def main():
    with sqlite3.connect(DB_PATH) as con:
        prices = pd.read_sql("SELECT * FROM prices", con, parse_dates=["date"])
        days = pd.read_sql("SELECT * FROM event_days", con, parse_dates=["date"])
        earn = pd.read_sql("SELECT * FROM earnings", con, parse_dates=["date"])

    wide = prices.pivot(index="date", columns="ticker", values="close").sort_index()
    stock_days = wide["^GSPC"].dropna().index
    pos = {d: i for i, d in enumerate(stock_days)}

    # Earnings dates as trading-day positions, per sector ETF.
    earn_pos = {}
    for etf, grp in earn.groupby("etf"):
        idx = stock_days.searchsorted(grp["date"].values)
        earn_pos[etf] = np.unique(idx)

    rows = []
    for _, ev in days.iterrows():
        i = stock_days.searchsorted(ev.date)  # same day, or next trading day
        if i < 1 or i + 1 >= len(stock_days):
            continue
        before, after = stock_days[i - 1], stock_days[i + 1]
        spx = wide.at[after, "^GSPC"] / wide.at[before, "^GSPC"] - 1
        for etf, name in SECTORS.items():
            sec = wide.at[after, etf] / wide.at[before, etf] - 1
            near = earn_pos.get(etf, np.array([]))
            excluded = bool(np.any(np.abs(near - i) <= EARNINGS_WINDOW))
            rows.append({"date": ev.date.strftime("%Y-%m-%d"), "trade_date": stock_days[i].strftime("%Y-%m-%d"),
                         "etf": etf, "sector": name, "sector_ret": sec, "spx_ret": spx,
                         "excess_ret": sec - spx, "earnings_excluded": excluded,
                         "category": ev.category})
    impact = pd.DataFrame(rows)
    with sqlite3.connect(DB_PATH) as con:
        impact.to_sql("sector_impact", con, if_exists="replace", index=False)
    kept = impact[~impact.earnings_excluded]
    print("pairs:", len(impact), "kept:", len(kept))
    print(kept.groupby(["category", "sector"]).excess_ret.mean().unstack(0).round(4) * 100)


if __name__ == "__main__":
    main()
