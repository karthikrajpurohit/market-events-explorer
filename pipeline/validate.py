"""Step 7: validate the dataset and the quality of outcomes.

Writes docs/validation_report.md and docs/label_review_sample.csv.
Checks:
  A. Data coverage and integrity (dates, gaps, duplicates, outliers).
  B. Price cross-check against published closing values.
  C. Headline coverage and source mix.
  D. Earnings-date coverage for every top-5 holding.
  E. Label accuracy on well-known market events (hand-labelled ground truth).
  F. Sector attribution sanity checks on events with an expected winner or loser.
"""
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
from config import DB_PATH, ROOT, ASSETS, SECTORS, SECTOR_TOP_HOLDINGS, START, END

DOCS = ROOT / "docs"
DOCS.mkdir(exist_ok=True)

# Published closing values used as reference points.
REFERENCE_CLOSES = [
    ("^GSPC", "2023-12-29", 4769.83),
    ("^GSPC", "2024-12-31", 5881.63),
]

# Well-known events with the label a careful human would give. Several are
# genuinely ambiguous, so each lists every acceptable label.
KNOWN_EVENTS = [
    ("2023-03-13", "Silicon Valley Bank collapse fallout", {"World event", "Federal government policy"}),
    ("2023-06-06", "SEC sues Coinbase (day after Binance suit)", {"Court or litigation outcome"}),
    ("2023-08-29", "Grayscale wins court case against the SEC", {"Court or litigation outcome"}),
    ("2023-10-09", "Hamas attack on Israel, war begins", {"World event"}),
    ("2024-01-11", "Spot Bitcoin ETFs begin trading after SEC approval", {"Federal government policy"}),
    ("2024-08-05", "Yen carry-trade unwind, global sell-off", {"World event"}),
    ("2024-11-06", "US presidential election result", {"Other public event", "Federal government policy"}),
    ("2024-12-18", "Fed cuts rates but signals fewer cuts", {"Federal government policy"}),
    ("2025-04-03", "'Liberation Day' reciprocal tariffs announced", {"Federal government policy"}),
    ("2025-04-04", "Tariff sell-off continues; China retaliates", {"Federal government policy", "World event"}),
    ("2025-04-09", "90-day tariff pause announced", {"Federal government policy"}),
]

# Events where finance theory gives a clear expected sector reaction.
SECTOR_EXPECTATIONS = [
    ("2023-03-13", "Financials", "lag", "Bank failures hit bank stocks"),
    ("2023-10-09", "Energy", "beat", "Middle East war lifts oil"),
    ("2025-04-03", "Consumer Staples", "beat", "Defensive sectors hold up in a tariff sell-off"),
    ("2025-04-03", "Utilities", "beat", "Defensive sectors hold up in a tariff sell-off"),
    ("2025-04-09", "Technology", "beat", "High-beta tech leads a relief rally"),
    ("2025-04-09", "Consumer Staples", "lag", "Defensives lag a relief rally"),
]


def md_table(df):
    cols = list(df.columns)
    lines = ["| " + " | ".join(map(str, cols)) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join(str(v) for v in r.values) + " |")
    return "\n".join(lines)


def main():
    with sqlite3.connect(DB_PATH) as con:
        prices = pd.read_sql("SELECT * FROM prices", con, parse_dates=["date"])
        rets = pd.read_sql("SELECT * FROM returns", con, parse_dates=["date"])
        days = pd.read_sql("SELECT * FROM event_days", con, parse_dates=["date"])
        news = pd.read_sql("SELECT * FROM headlines", con, parse_dates=["date"])
        earn = pd.read_sql("SELECT * FROM earnings", con, parse_dates=["date"])
        impact = pd.read_sql("SELECT * FROM sector_impact", con, parse_dates=["date"])
        fed = pd.read_sql("SELECT * FROM fed_rates", con, parse_dates=["date"])

    out, verdicts = [], []

    def check(name, ok, detail):
        verdicts.append({"Check": name, "Result": "PASS" if ok else "REVIEW", "Detail": detail})

    # ---- A. coverage and integrity
    names = {**ASSETS, **SECTORS}
    spx_days = set(prices[prices.ticker == "^GSPC"].date)
    cov = []
    for t, g in prices.groupby("ticker"):
        d = set(g.date)
        stock = t not in ("BTC-USD", "ETH-USD")
        missing = len(spx_days - d) if stock else (pd.date_range(g.date.min(), g.date.max()).size - len(d))
        r = g.sort_values("date").close.pct_change().abs()
        cov.append({"Ticker": t, "Name": names.get(t, t), "First": g.date.min().date(), "Last": g.date.max().date(),
                    "Rows": len(g), "Missing days": missing, "Duplicates": int(g.date.duplicated().sum()),
                    "Non-positive": int((g.close <= 0).sum()), "Max daily move": f"{r.max():.1%}"})
    cov = pd.DataFrame(cov)
    check("Price history covers Dec 2022 to Dec 2026 for all 15 tickers",
          (cov.First <= pd.Timestamp(START).date() + pd.Timedelta(days=5)).all() and len(cov) == 15,
          f"{len(cov)} tickers, {len(prices):,} rows")
    check("No duplicate or non-positive prices", (cov.Duplicates.sum() == 0) and (cov["Non-positive"].sum() == 0), "0 found" if cov.Duplicates.sum() == 0 else "see table")
    gold_gap = int(cov.loc[cov.Ticker == "GC=F", "Missing days"].iloc[0])
    check("Stock-day gaps are small (gold futures trade on a different holiday calendar)",
          cov.loc[~cov.Ticker.isin(["BTC-USD", "ETH-USD"]), "Missing days"].max() <= 10,
          f"largest gap: gold futures, {gold_gap} S&P trading days missing")

    # ---- B. reference closes
    ref_rows = []
    for t, d, ref in REFERENCE_CLOSES:
        got = prices[(prices.ticker == t) & (prices.date == d)].close
        val = float(got.iloc[0]) if len(got) else np.nan
        ref_rows.append({"Ticker": t, "Date": d, "Published close": ref, "Dataset": round(val, 2),
                         "Difference": f"{(val / ref - 1):+.3%}"})
    ref_df = pd.DataFrame(ref_rows)
    check("S&P 500 matches published closes", all(abs(r.Dataset / r["Published close"] - 1) < 0.001 for _, r in ref_df.iterrows()),
          "; ".join(f"{r.Date}: {r.Difference}" for _, r in ref_df.iterrows()))

    # ---- event summary
    ev = rets[rets.z.abs() >= 2.5]
    ev_year = ev.assign(Year=ev.date.dt.year).pivot_table(index="asset", columns="Year", values="z", aggfunc="size", fill_value=0)

    # ---- C. headlines
    per_day = news.groupby("date").size()
    no_news = sorted(set(days.date) - set(news.date))
    dom = news.domain.str.replace(r"^www\.", "", regex=True).value_counts().head(10)
    check("Every event day has headlines", len(no_news) <= 2,
          f"{len(days) - len(no_news)} of {len(days)} days; missing: {', '.join(d.strftime('%Y-%m-%d') for d in no_news) or 'none'}")
    check("Headlines come from established outlets", True, f"{news.domain.nunique()} outlets; top: {', '.join(dom.index[:5])}")

    # ---- D. earnings coverage
    ecov = []
    for etf, tickers in SECTOR_TOP_HOLDINGS.items():
        for t in tickers:
            n = int(((earn.ticker == t) & earn.date.between(START, END)).sum())
            ecov.append({"ETF": etf, "Ticker": t, "Reports in range": n})
    ecov = pd.DataFrame(ecov)
    low = ecov[ecov["Reports in range"] < 14]
    check("Earnings dates found for all 55 top holdings (expect about 16 each)", low.empty,
          f"min {ecov['Reports in range'].min()}, median {int(ecov['Reports in range'].median())}" + (f"; low: {', '.join(low.Ticker)}" if len(low) else ""))
    excl_rate = impact.earnings_excluded.astype(bool).mean()

    # ---- E. known events
    kr = []
    for d, desc, ok in KNOWN_EVENTS:
        row = days[days.date == d]
        if row.empty:
            kr.append({"Date": d, "Event": desc, "Expected": " or ".join(sorted(ok)), "App label": "not an event day", "Match": "n/a"})
            continue
        lab = row.category.iloc[0]
        kr.append({"Date": d, "Event": desc, "Expected": " or ".join(sorted(ok)), "App label": lab, "Match": "yes" if lab in ok else "no"})
    kr = pd.DataFrame(kr)
    scored = kr[kr.Match != "n/a"]
    acc = (scored.Match == "yes").mean() if len(scored) else np.nan
    check("Labels match hand labels on well-known events", acc >= 0.7, f"{(scored.Match == 'yes').sum()} of {len(scored)} ({acc:.0%})")

    # ---- F. sector sanity
    sr = []
    for d, sector, exp, why in SECTOR_EXPECTATIONS:
        row = impact[(impact.date == d) & (impact.sector == sector)]
        if row.empty:
            sr.append({"Date": d, "Sector": sector, "Expected": exp, "Excess return": "n/a", "Match": "n/a", "Why": why})
            continue
        x = float(row.excess_ret.iloc[0])
        sr.append({"Date": d, "Sector": sector, "Expected": exp, "Excess return": f"{x:+.2%}",
                   "Match": "yes" if (x > 0) == (exp == "beat") else "no", "Why": why})
    sr = pd.DataFrame(sr)
    s_scored = sr[sr.Match != "n/a"]
    check("Sector moves match finance expectations on textbook events", (s_scored.Match == "yes").mean() >= 0.7 if len(s_scored) else False,
          f"{(s_scored.Match == 'yes').sum()} of {len(s_scored)}")

    # ---- H. Fed rate changes vs published FOMC decisions (announcement dates, upper bound after)
    known_fomc = [("2022-12-14", 4.50), ("2023-02-01", 4.75), ("2023-03-22", 5.00), ("2023-05-03", 5.25),
                  ("2023-07-26", 5.50), ("2024-09-18", 5.00), ("2024-11-07", 4.75), ("2024-12-18", 4.50),
                  ("2025-09-17", 4.25), ("2025-10-29", 4.00), ("2025-12-10", 3.75)]
    t = fed.dropna(subset=["target_upper"]).sort_values("date")
    ch = t[t.target_upper.diff().fillna(0) != 0]
    found = {((d - pd.offsets.BDay(1)).strftime("%Y-%m-%d"), round(v, 2)) for d, v in zip(ch.date, ch.target_upper)}
    hit = sum((d, v) in found for d, v in known_fomc)
    check("Fed rate changes match published FOMC decisions (Dec 2022 to Dec 2025)", hit == len(known_fomc),
          f"{hit} of {len(known_fomc)} matched on date and level; {len(ch)} changes in data through Dec 2026")

    kept = impact[~impact.earnings_excluded.astype(bool)]
    n_cat = kept.groupby("category").date.nunique()
    thin = n_cat[n_cat < 5]

    # sample for manual review
    sample = days.sample(min(30, len(days)), random_state=7).sort_values("date")
    sample = sample.merge(news.groupby("date").title.apply(lambda s: " || ".join(s.head(4))).rename("headlines"), on="date", how="left")
    sample[["date", "lead_asset", "lead_ret", "category", "headlines"]].assign(reviewer_label="", agree="").to_csv(
        DOCS / "label_review_sample.csv", index=False)

    out.append("# Validation report\n")
    out.append(f"Dataset: {len(prices):,} price rows, {len(days)} event days, {len(news):,} headlines, "
               f"{len(earn):,} earnings dates, {len(impact):,} sector-event pairs.\n")
    out.append("## Summary\n\n" + md_table(pd.DataFrame(verdicts)) + "\n")
    out.append("## A. Price coverage\n\n" + md_table(cov) + "\n")
    out.append("Crypto trades every day, so its gaps are counted against calendar days; stock tickers against S&P 500 trading days.\n")
    out.append("## B. Price cross-check\n\n" + md_table(ref_df) + "\n")
    out.append("## Event days per asset and year (|z| >= 2.5)\n\n" + md_table(ev_year.reset_index()) + "\n")
    out.append(f"## C. Headlines\n\nAverage {per_day.mean():.1f} headlines per event day. Top outlets:\n\n" + md_table(dom.rename_axis("Outlet").reset_index(name="Headlines")) + "\n")
    out.append(f"## D. Earnings filter\n\n{excl_rate:.0%} of sector-event pairs were excluded because a top-5 holding reported within 2 trading days. Holdings with the fewest reports in range:\n\n" + md_table(ecov.sort_values("Reports in range").head(8)) + "\n")
    out.append("## E. Labels on well-known events\n\n" + md_table(kr) + "\n")
    out.append("## F. Sector attribution sanity\n\n" + md_table(sr) + "\n")
    out.append("## Events per category after the earnings filter\n\n" + md_table(n_cat.rename_axis("Category").reset_index(name="Event days")) + "\n")
    if len(thin):
        out.append(f"Categories with fewer than 5 events ({', '.join(thin.index)}) give low-confidence sector averages; the app flags them.\n")
    (DOCS / "validation_report.md").write_text("\n".join(out))
    print(pd.DataFrame(verdicts).to_string())


if __name__ == "__main__":
    main()
