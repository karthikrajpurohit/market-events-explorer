"""Step 5a: earnings report dates for the top 5 holdings of each sector ETF."""
import sqlite3
import time
import pandas as pd
import yfinance as yf
from config import DB_PATH, SECTOR_TOP_HOLDINGS


def main():
    rows = []
    for etf, names in SECTOR_TOP_HOLDINGS.items():
        for t in names:
            try:
                ed = yf.Ticker(t).get_earnings_dates(limit=24)
                for ts in ed.index:
                    rows.append({"etf": etf, "ticker": t, "date": ts.strftime("%Y-%m-%d")})
                print(etf, t, len(ed), flush=True)
            except Exception as e:  # keep going if one ticker fails
                print("failed", t, e)
            time.sleep(1)
    df = pd.DataFrame(rows).drop_duplicates()
    with sqlite3.connect(DB_PATH) as con:
        df.to_sql("earnings", con, if_exists="replace", index=False)
    print("earnings rows:", len(df))


if __name__ == "__main__":
    main()
