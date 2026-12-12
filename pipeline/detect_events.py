"""Step 2: flag event days where an asset's daily return z-score is extreme."""
import sqlite3
import pandas as pd
from config import ASSETS, DB_PATH, Z_WINDOW, Z_THRESHOLD


def main():
    with sqlite3.connect(DB_PATH) as con:
        prices = pd.read_sql("SELECT * FROM prices", con, parse_dates=["date"])
    rows = []
    for t, name in ASSETS.items():
        s = prices[prices.ticker == t].set_index("date")["close"].sort_index()
        r = s.pct_change()
        # Use the previous Z_WINDOW days only, so today's move does not dampen its own z-score.
        mu = r.rolling(Z_WINDOW).mean().shift(1)
        sd = r.rolling(Z_WINDOW).std().shift(1)
        z = (r - mu) / sd
        df = pd.DataFrame({"ret": r, "z": z}).dropna()
        df["ticker"], df["asset"] = t, name
        rows.append(df.reset_index())
    rets = pd.concat(rows)
    rets["date"] = rets["date"].dt.strftime("%Y-%m-%d")
    events = rets[rets.z.abs() >= Z_THRESHOLD].copy()
    # One row per event day, listing which assets triggered it.
    days = (events.sort_values("z", key=abs, ascending=False)
            .groupby("date").agg(trigger_assets=("asset", lambda x: ", ".join(x)),
                                 max_abs_z=("z", lambda x: x.abs().max()),
                                 lead_asset=("asset", "first"),
                                 lead_ret=("ret", "first"),
                                 lead_z=("z", "first"))
            .reset_index())
    with sqlite3.connect(DB_PATH) as con:
        rets.to_sql("returns", con, if_exists="replace", index=False)
        events.to_sql("asset_events", con, if_exists="replace", index=False)
        days.to_sql("event_days", con, if_exists="replace", index=False)
    print(events.groupby("asset").size(), "\nevent days:", len(days))


if __name__ == "__main__":
    main()
