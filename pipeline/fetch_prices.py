"""Step 1: download daily closes for assets and sector ETFs into SQLite."""
import sqlite3
import pandas as pd
import yfinance as yf
from config import ASSETS, SECTORS, START, END, DB_PATH


def main():
    tickers = list(ASSETS) + list(SECTORS)
    raw = yf.download(tickers, start=START, end=END, auto_adjust=True, progress=False)
    close = raw["Close"].copy()
    close.index = pd.to_datetime(close.index).tz_localize(None).normalize()
    long = (close.reset_index().melt(id_vars="Date", var_name="ticker", value_name="close")
            .dropna().rename(columns={"Date": "date"}))
    long["date"] = long["date"].dt.strftime("%Y-%m-%d")
    DB_PATH.parent.mkdir(exist_ok=True)
    with sqlite3.connect(DB_PATH) as con:
        long.to_sql("prices", con, if_exists="replace", index=False)
    print(long.groupby("ticker")["date"].agg(["min", "max", "count"]))


if __name__ == "__main__":
    main()
