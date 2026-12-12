"""Baseline (v1) keyword classifier, kept unchanged so validate_labels.py can report before vs after.

Free, transparent keyword scoring. Each category has weighted patterns; the
highest score wins. Headlines that match nothing fall into "Other public event".
The event day takes the most common specific label among its headlines,
as long as at least 2 headlines carry a specific label; otherwise "Other".
"""
import re
import sqlite3
import pandas as pd
from config import DB_PATH, CATEGORIES

POLICY, COURT, WORLD, OTHER = CATEGORIES

RULES = {
    POLICY: [
        (3, r"\bfed\b|federal reserve|powell|fomc|rate (hike|cut)|interest rates?|basis points?"),
        (3, r"tariffs?|trade war|white house|executive order|treasury|yellen|bessent"),
        (2, r"congress|senate|house (passes|votes)|debt ceiling|shutdown|stimulus|budget|tax (bill|cut)"),
        (2, r"\bsec\b|regulat\w+|cpi|inflation|jobs report|payrolls|unemployment|gdp|jobless|retail sales"),
        (2, r"president (biden|trump)|biden administration|trump administration|government"),
        (1, r"policy|sanction(s)? on|ban on|approv(es|al) .*etf|\betf approval"),
    ],
    COURT: [
        (4, r"\bcourt\b|judge|ruling|rules? (that|against|in favor)|verdict|lawsuit|sued|sues"),
        (3, r"supreme court|appeals court|antitrust (case|trial)|settlement|guilty|convicted|sentenced"),
        (2, r"litigation|indict\w*|trial|injunction|legal battle|ftx|bankman-fried|grayscale wins"),
        (3, r"(ripple|xrp).*(win|ruling|judge|sec)|sec (sues|lawsuit|charges)|charged by|appeal"),
    ],
    WORLD: [
        (4, r"\bwar\b|invasion|missile|attack|ceasefire|israel|gaza|hamas|iran|ukraine|russia"),
        (3, r"china|beijing|opec|oil (price|supply)|middle east|houthi|red sea|taiwan"),
        (2, r"global|europe|ecb|bank of japan|\bboj\b|yen|japan|earthquake|pandemic|election in"),
        (2, r"bank (collapse|failure|run)|svb|silicon valley bank|credit suisse|contagion"),
    ],
}
# Company earnings headlines are tagged and left out of the day's vote, since
# the analysis is meant to exclude moves driven by quarterly results.
EARNINGS = re.compile(r"earnings|quarterly (results|profit|revenue)|q[1-4] (results|profit|revenue|earnings)|"
                      r"beats? (estimates|expectations)|misses? (estimates|expectations)|guidance", re.I)
COMPILED = {c: [(w, re.compile(p, re.I)) for w, p in rules] for c, rules in RULES.items()}


def classify(title: str) -> tuple[str, int]:
    if EARNINGS.search(title):
        return ("Company earnings (excluded)", 0)
    scores = {c: sum(w for w, rx in rules if rx.search(title)) for c, rules in COMPILED.items()}
    best = max(scores, key=scores.get)
    return (best, scores[best]) if scores[best] > 0 else (OTHER, 0)


def main():
    with sqlite3.connect(DB_PATH) as con:
        news = pd.read_sql("SELECT * FROM headlines", con)
    news[["category", "score"]] = news["title"].apply(lambda t: pd.Series(classify(t)))

    def day_label(grp):
        grp = grp[grp.category != "Company earnings (excluded)"]
        if grp.empty:
            return OTHER
        specific = grp[grp.category != OTHER]
        # A specific label needs at least 2 headlines; otherwise the day is "Other".
        pool = specific if len(specific) >= 2 else grp
        # Most headlines wins; ties broken by total keyword score.
        tally = pool.groupby("category").agg(n=("title", "size"), s=("score", "sum"))
        return tally.sort_values(["n", "s"], ascending=False).index[0]

    day_cat = news.groupby("date").apply(day_label, include_groups=False).rename("category").reset_index()
    with sqlite3.connect(DB_PATH) as con:
        news.to_sql("headlines", con, if_exists="replace", index=False)
        days = pd.read_sql("SELECT * FROM event_days", con).drop(columns=["category"], errors="ignore")
        days = days.drop(columns=["top_headline"], errors="ignore").merge(day_cat, on="date", how="left")
        days["category"] = days["category"].fillna(OTHER)
        # Top headline: the highest-ranked headline carrying the day's label.
        first = news.reset_index().merge(days[["date", "category"]], on=["date", "category"])
        top = first.sort_values("index").drop_duplicates("date")[["date", "title"]]
        fallback = news.drop_duplicates("date")[["date", "title"]]
        top = pd.concat([top, fallback]).drop_duplicates("date").rename(columns={"title": "top_headline"})
        days = days.merge(top, on="date", how="left")
        days.to_sql("event_days", con, if_exists="replace", index=False)
    print(news.category.value_counts(), "\n", days.category.value_counts())


if __name__ == "__main__":
    main()
