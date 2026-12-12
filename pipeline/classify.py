"""Step 4: label each headline with one of four event categories (v2).

Free, transparent keyword scoring. Each category has weighted patterns; the
highest score wins. v2 changes, made after checking the v1 labels against a
hand-labelled sample (see validation/ and docs/classification_validation.md):

* Every pattern has word boundaries, so "trial" no longer matches "Industrials".
* Court terms are specific (court, judge, lawsuit, indicted...). Generic words
  such as "verdict", "appeal" and "settlement" no longer count on their own.
* Political and public events (elections, assassination attempts, CEO scandals,
  outages, IPOs...) have their own rules and map to "Other public event",
  instead of falling through to whichever rule matched a stray word.
* "Trade war" counts as policy, not war. Words such as "global", "Japan" and
  "oil prices" no longer make a headline a world event by themselves.
* Sports headlines (Olympic gold medals) are tagged off-topic and left out.
* A day's label needs at least 2 headlines that carry it; otherwise "Other".
"""
import re
import sqlite3
import pandas as pd
from config import DB_PATH, CATEGORIES

POLICY, COURT, WORLD, OTHER = CATEGORIES
EXCLUDED = ("Company earnings (excluded)", "Off-topic (excluded)")

RULES = {
    POLICY: [
        (4, r"fed|federal reserve|powell|fomc|rate (hike|cut)s?|interest rates?|basis points?|hassett|warsh"),
        (4, r"tariffs?|trade (war|deal|talks|truce)|executive order|white house|treasury|yellen|bessent|lutnick"),
        (2, r"congress|senate|house (passes|votes)|debt ceiling|government shutdown|shutdown (fight|ends|looms|deal)|"
            r"stimulus|budget|tax (bill|cuts?)"),
        (2, r"sec|regulat\w+|cpi|inflation|jobs report|payrolls|unemployment|gdp|jobless|retail sales"),
        (2, r"president (biden|trump)|(biden|trump) administration|federal government"),
        (1, r"policy|sanctions?|ban on|etf approval|approv(es|al) .*etf"),
    ],
    WORLD: [
        (4, r"(?<!trade )war|invasion|missiles?|attacks? on|airstrikes?|ceasefire|israel\w*|gaza|hamas|iran\w*|"
            r"ukrain\w*|russia\w*|hezbollah|venezuela\w*"),
        (3, r"china|chinese|beijing|opec\+?|middle east|houthis?|red sea|taiwan|north korea"),
        (2, r"ecb|bank of japan|boj|bank of england|eurozone|earthquake|pandemic|covid"),
        (2, r"bank (collapse|failure|run)s?|svb|silicon valley bank|credit suisse|contagion|banking crisis"),
    ],
    COURT: [
        (4, r"court|judge|ruling|rules? (that|against|in favou?r)|jury|lawsuits?|sued|sues"),
        (3, r"supreme court|appeals court|antitrust (case|trial)|(sec|ftc|doj) settlement|settles? (with|charges)|"
            r"pleads? guilty|found guilty|convicted|sentenced|indicted|indictment"),
        (2, r"litigation|injunction|legal battle|bankman-fried|criminal trial|hush money|trial (begins|starts|verdict)"),
        (3, r"(ripple|xrp)\b.*\b(wins?|ruling|judge)|sec (sues|lawsuit|charges)"),
    ],
    OTHER: [
        (4, r"elections?|midterms?|electoral|voters?|exit polls?|polls? (close|closed|show)|president-elect|"
            r"inauguration|campaign|wins? (the )?(presidency|white house|senate|house)|victory speech"),
        (4, r"assassinat\w*|gunman|shooting|shot at|dies|death of|scandal\w*|resigns?|resignation|quits|ousted|"
            r"steps down|outages?|hack(ed|ers?)?|cyberattack|ipo|bankrupt\w*|collapses?"),
        (2, r"ai|artificial intelligence|chatgpt|openai|deepseek|nvidia|musk|tesla|apple|microsoft"),
    ],
}
# Company earnings headlines are tagged and left out of the day's vote, since
# the analysis is meant to exclude moves driven by quarterly results.
EARNINGS = re.compile(r"\b(earnings|quarterly (results|profit|revenue)|q[1-4] (results|profit|revenue|earnings)|"
                      r"beats? (estimates|expectations)|misses? (estimates|expectations)|guidance)\b", re.I)
OFF_TOPIC = re.compile(r"\b(olympics?|olympic|medals?|medalist|world cup|super bowl|nba|nfl|premier league|"
                       r"grammys?|oscars?)\b", re.I)
COMPILED = {c: [(w, re.compile(rf"\b(?:{p})\b", re.I)) for w, p in rules] for c, rules in RULES.items()}


def classify(title: str) -> tuple[str, int]:
    if OFF_TOPIC.search(title):
        return ("Off-topic (excluded)", 0)
    if EARNINGS.search(title):
        return ("Company earnings (excluded)", 0)
    scores = {c: sum(w for w, rx in rules if rx.search(title)) for c, rules in COMPILED.items()}
    best = max(scores, key=scores.get)  # ties go to the earlier category: policy, world, court, other
    return (best, scores[best]) if scores[best] > 0 else (OTHER, 0)


def day_label(grp: pd.DataFrame) -> str:
    """The day's label: the category most headlines vote for (ties broken by
    keyword score). Only headlines that matched a rule vote. The winner needs at
    least 2 headlines; otherwise the day is "Other public event"."""
    votes = grp[~grp.category.isin(EXCLUDED) & (grp.score > 0)]
    if votes.empty:
        return OTHER
    tally = votes.groupby("category").agg(n=("title", "size"), s=("score", "sum"))
    tally = tally.sort_values(["n", "s"], ascending=False)
    return tally.index[0] if tally.n.iloc[0] >= 2 else OTHER


def label_days(news: pd.DataFrame, classifier=classify, labeller=day_label) -> pd.Series:
    news = news.copy()
    news[["category", "score"]] = news["title"].apply(lambda t: pd.Series(classifier(t)))
    return news, news.groupby("date").apply(labeller, include_groups=False).rename("category")


def main():
    with sqlite3.connect(DB_PATH) as con:
        news = pd.read_sql("SELECT date, title, url, domain, seendate FROM headlines", con)
    news, day_cat = label_days(news)
    day_cat = day_cat.reset_index()
    with sqlite3.connect(DB_PATH) as con:
        news.to_sql("headlines", con, if_exists="replace", index=False)
        days = pd.read_sql("SELECT * FROM event_days", con).drop(columns=["category"], errors="ignore")
        days = days.drop(columns=["top_headline"], errors="ignore").merge(day_cat, on="date", how="left")
        days["category"] = days["category"].fillna(OTHER)
        # Top headline: the highest-ranked headline carrying the day's label.
        first = news.reset_index().merge(days[["date", "category"]], on=["date", "category"])
        first = first[first.category != OTHER].sort_values("index").drop_duplicates("date")[["date", "title"]]
        relevant = news[~news.category.isin(EXCLUDED)].drop_duplicates("date")[["date", "title"]]
        fallback = news.drop_duplicates("date")[["date", "title"]]
        top = pd.concat([first, relevant, fallback]).drop_duplicates("date").rename(columns={"title": "top_headline"})
        days = days.merge(top, on="date", how="left")
        days.to_sql("event_days", con, if_exists="replace", index=False)
    print(news.category.value_counts(), "\n", days.category.value_counts())


if __name__ == "__main__":
    main()
