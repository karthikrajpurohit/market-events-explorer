"""Validate the event-day labels against a hand-labelled sample.

Method (written up in docs/classification_validation.md):
1. A stratified sample of 41 event days (every Court and Other day, plus a random
   draw of Policy and World days) was labelled by reading each day's headlines,
   without looking at the classifier's label. Where two labels are both fair, the
   second is recorded in `also_acceptable`. File: validation/gold_labels.csv.
2. The sample is split in two: a "dev" half used to find and fix errors, and a
   "test" half that is not looked at while fixing. The test half gives an honest
   score for the fixed classifier.
3. Both the old (v1) and new (v2) classifiers are scored on both halves:
   accuracy, a confusion matrix, and precision and recall per category.
"""
import sqlite3
import pandas as pd
from config import DB_PATH, ROOT, CATEGORIES
import classify as v2
import classify_v1 as v1

POLICY, COURT, WORLD, OTHER = CATEGORIES
SHORT = {POLICY: "Policy", COURT: "Court", WORLD: "World", OTHER: "Other"}
GOLD = ROOT / "validation" / "gold_labels.csv"
OUT = ROOT / "docs" / "classification_validation.md"
POLITICS = r"\b(?:elections?|midterms?|president-elect|electoral|voters?|assassinat\w*|campaign)\b"


def v1_day_label(grp):
    grp = grp[grp.category != "Company earnings (excluded)"]
    if grp.empty:
        return OTHER
    specific = grp[grp.category != OTHER]
    pool = specific if len(specific) >= 2 else grp
    tally = pool.groupby("category").agg(n=("title", "size"), s=("score", "sum"))
    return tally.sort_values(["n", "s"], ascending=False).index[0]


def score(gold, pred):
    g = gold.assign(pred=gold.date.map(pred).fillna(OTHER))
    alt = g.also_acceptable.fillna("").str.split("|")
    g["ok"] = [p == h or p in a for p, h, a in zip(g.pred, g.human_label, alt)]
    # For the matrix, an acceptable alternate counts as agreeing with the human.
    g["truth"] = [p if ok else h for p, h, ok in zip(g.pred, g.human_label, g.ok)]
    return g


def per_category(g):
    rows = []
    for c in CATEGORIES:
        tp = ((g.pred == c) & (g.truth == c)).sum()
        p_n, t_n = (g.pred == c).sum(), (g.truth == c).sum()
        rows.append({"Category": SHORT[c], "Precision": f"{tp}/{p_n}" + (f" ({tp/p_n:.0%})" if p_n else ""),
                     "Recall": f"{tp}/{t_n}" + (f" ({tp/t_n:.0%})" if t_n else "")})
    return pd.DataFrame(rows)


def matrix(g):
    m = pd.crosstab(g.truth.map(SHORT), g.pred.map(SHORT), rownames=["Human"], colnames=["Classifier"])
    order = [SHORT[c] for c in CATEGORIES]
    return m.reindex(index=order, columns=order, fill_value=0)


def md(df, index=False):
    return df.to_markdown(index=index)


def main():
    gold = pd.read_csv(GOLD)
    with sqlite3.connect(DB_PATH) as con:
        news = pd.read_sql("SELECT date, title FROM headlines", con)
    _, lab1 = v2.label_days(news, v1.classify, v1_day_label)
    news2, lab2 = v2.label_days(news)
    res = {(name, split): score(gold[gold.split == split], lab)
           for name, lab in [("v1", lab1), ("v2", lab2)] for split in ["dev", "test"]}

    acc = pd.DataFrame([{"Classifier": n, "Dev half (used for fixing)": f"{res[(n,'dev')].ok.sum()}/{len(res[(n,'dev')])} ({res[(n,'dev')].ok.mean():.0%})",
                         "Test half (held out)": f"{res[(n,'test')].ok.sum()}/{len(res[(n,'test')])} ({res[(n,'test')].ok.mean():.0%})"}
                        for n in ["v1", "v2"]])
    t1, t2 = res[("v1", "test")], res[("v2", "test")]

    # Political days across all event days, not only the sample.
    pol = news[news.title.str.contains(POLITICS, case=False, regex=True)].groupby("date").size()
    pol_days = pd.DataFrame({"Date": pol.index, "Political headlines": pol.values,
                             "v1 label": [SHORT[lab1.get(d, OTHER)] for d in pol.index],
                             "v2 label": [SHORT[lab2.get(d, OTHER)] for d in pol.index]})
    pol_days = pol_days[pol_days["Political headlines"] >= 2]
    changed = pd.DataFrame({"v1": lab1.map(SHORT), "v2": lab2.map(SHORT)})
    changed = changed[changed.v1 != changed.v2]
    counts = pd.DataFrame({"v1": lab1.map(SHORT).value_counts(), "v2": lab2.map(SHORT).value_counts()}).fillna(0).astype(int)

    errs = t2[~t2.ok][["date", "human_label", "pred"]].assign(
        human_label=lambda d: d.human_label.map(SHORT), pred=lambda d: d.pred.map(SHORT))

    text = f"""# Event classification validation

## Why
A user check found that the US election result days were labelled "Court outcome".
The cause was the v1 keyword rules: they had no word boundaries ("trial" matched
"Industrials"), they counted generic words such as "verdict" ("a verdict on Trump's
economy") and "appeal" as court terms, and they had no rule for elections, so a
single stray match decided the day.

## Method
1. **Blind hand labels.** 41 of the 120 event days with news were sampled, stratified
   so that every Court and Other day is included plus a random draw of Policy and World
   days (`validation/gold_labels.csv`). Each day was labelled by reading its 10
   headlines, without looking at the classifier's label. When two labels are both
   fair (for example a Supreme Court ruling on tariffs), the second one is recorded
   as `also_acceptable` and either counts as correct.
2. **Dev / test split.** The sample is split into a dev half (21 days) and a test
   half (20 days). Only dev-half errors were read while fixing the rules. The test
   half was scored once at the end, so its score is not tuned to the sample.
3. **Scores.** Accuracy on both halves, a confusion matrix and precision and recall
   per category, for the old (v1) and the fixed (v2) classifier.
4. **Targeted check.** Every event day with 2 or more political headlines (election,
   campaign, voters, assassination) is listed with its old and new label.

Rule of thumb for the categories: **Policy** = something the US government or the Fed
did or announced (rates, tariffs, budgets, data releases from federal agencies).
**Court** = a court, judge, jury or regulator lawsuit decided or filed something.
**World** = wars, foreign governments and central banks, global crises.
**Other** = public events that are none of these: elections, assassination attempts,
CEO scandals, outages, AI news, and days with no clear news at all.

## Results
{md(acc)}

The dev score of v2 is optimistic because those days were used to write the fixes.
**The test half is the honest number: {t1.ok.mean():.0%} → {t2.ok.mean():.0%}.**

### Test half, v2: confusion matrix
{md(matrix(t2), index=True)}

### Test half, v2: precision and recall
{md(per_category(t2))}

### Test half, v1 for comparison
{md(matrix(t1), index=True)}

### Remaining v2 errors on the test half
{md(errs.rename(columns={'date':'Date','human_label':'Human','pred':'Classifier'}))}

## Political days (all event days)
{md(pol_days)}

## Label counts across the 120 event days with news
{md(counts, index=True)}

{len(changed)} days changed label between v1 and v2.

## What changed in v2
* Word boundaries on every pattern.
* Court needs specific terms: court, judge, jury, lawsuit, sued, indicted, convicted, settlement *with* the SEC, FTC or DOJ.
* New Other rules for elections, campaigns, assassination attempts, scandals, resignations, outages, hacks, IPOs and AI news.
* "Trade war" is policy, not war. "Global", "Japan" and "oil prices" alone no longer mean World.
* Olympic and other sports headlines are tagged off-topic and do not vote.
* A label needs at least 2 headlines that carry it.

## Limits
* The hand labels were made by the AI assistant that built the app, by reading
  headlines, not by an independent person. A second human rater on the same 41 days
  (and Cohen's kappa between the two) would make this stronger.
* 20 test days is a small sample: one more error moves the score by 5 points.
* Keyword rules see words, not meaning. A Supreme Court case about bump stocks is still
  a "court" headline even though it did not move markets.
"""
    OUT.write_text(text)
    print(acc, "\n", counts, "\n", pol_days)


if __name__ == "__main__":
    main()
