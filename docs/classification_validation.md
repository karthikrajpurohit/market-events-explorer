# Event classification validation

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
| Classifier   | Dev half (used for fixing)   | Test half (held out)   |
|:-------------|:-----------------------------|:-----------------------|
| v1           | 16/21 (76%)                  | 14/20 (70%)            |
| v2           | 21/21 (100%)                 | 17/20 (85%)            |

The dev score of v2 is optimistic because those days were used to write the fixes.
**The test half is the honest number: 70% → 85%.**

### Test half, v2: confusion matrix
| Human   |   Policy |   Court |   World |   Other |
|:--------|---------:|--------:|--------:|--------:|
| Policy  |        6 |       1 |       1 |       0 |
| Court   |        0 |       1 |       1 |       0 |
| World   |        0 |       0 |       5 |       0 |
| Other   |        0 |       0 |       0 |       5 |

### Test half, v2: precision and recall
| Category   | Precision   | Recall     |
|:-----------|:------------|:-----------|
| Policy     | 6/6 (100%)  | 6/8 (75%)  |
| Court      | 1/2 (50%)   | 1/2 (50%)  |
| World      | 5/7 (71%)   | 5/5 (100%) |
| Other      | 5/5 (100%)  | 5/5 (100%) |

### Test half, v1 for comparison
| Human   |   Policy |   Court |   World |   Other |
|:--------|---------:|--------:|--------:|--------:|
| Policy  |        8 |       1 |       1 |       0 |
| Court   |        0 |       1 |       1 |       0 |
| World   |        0 |       0 |       5 |       0 |
| Other   |        0 |       2 |       1 |       0 |

### Remaining v2 errors on the test half
| Date       | Human   | Classifier   |
|:-----------|:--------|:-------------|
| 2024-06-07 | Policy  | World        |
| 2024-04-22 | Court   | World        |
| 2024-03-01 | Policy  | Court        |

## Political days (all event days)
| Date       |   Political headlines | v1 label   | v2 label   |
|:-----------|----------------------:|:-----------|:-----------|
| 2024-04-22 |                     2 | World      | World      |
| 2024-07-15 |                     2 | Policy     | Other      |
| 2024-10-31 |                     2 | World      | Other      |
| 2024-11-06 |                    10 | World      | Other      |
| 2024-11-11 |                     2 | Policy     | Policy     |
| 2026-11-04 |                     7 | Policy     | Other      |
| 2026-11-05 |                     2 | Court      | Other      |

## Label counts across the 120 event days with news
| category   |   v1 |   v2 |
|:-----------|-----:|-----:|
| Court      |    5 |    3 |
| Other      |    5 |   25 |
| Policy     |   79 |   75 |
| World      |   31 |   17 |

25 days changed label between v1 and v2.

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
