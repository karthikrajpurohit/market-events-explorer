"""Step 8: Fed interest rates from FRED (St. Louis Fed), free, no key.

DFEDTARU  Fed funds target range, upper limit (daily)
DFF       Effective federal funds rate (daily)
DGS2      2-year Treasury yield (daily, market's view of where Fed rates are heading)
"""
import io
import sqlite3
import pandas as pd
import requests
from config import DB_PATH, START, END

SERIES = {"DFEDTARU": "target_upper", "DFF": "effective", "DGS2": "yield_2y"}
URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}&cosd={}&coed={}"


def main():
    frames = []
    for sid, col in SERIES.items():
        r = requests.get(URL.format(sid, START, END), timeout=60)
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text), na_values=".")
        df.columns = ["date", col]
        frames.append(df.set_index("date"))
    fed = pd.concat(frames, axis=1).reset_index()
    with sqlite3.connect(DB_PATH) as con:
        fed.to_sql("fed_rates", con, if_exists="replace", index=False)
    t = fed.dropna(subset=["target_upper"])
    changes = t[t.target_upper.diff() != 0].iloc[1:]
    print(len(fed), "rows;", len(changes), "rate changes")
    print(changes[["date", "target_upper"]].to_string(index=False))


if __name__ == "__main__":
    main()
