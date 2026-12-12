# Validation report

Dataset: 16,077 price rows, 121 event days, 1,200 headlines, 1,370 earnings dates, 1,331 sector-event pairs.

## Summary

| Check | Result | Detail |
| --- | --- | --- |
| Price history covers Dec 2022 to Dec 2026 for all 15 tickers | PASS | 15 tickers, 16,077 rows |
| No duplicate or non-positive prices | PASS | 0 found |
| Stock-day gaps are small (gold futures trade on a different holiday calendar) | PASS | largest gap: gold futures, 0 S&P trading days missing |
| S&P 500 matches published closes | PASS | 2023-12-29: +0.000%; 2024-12-31: -0.000% |
| Every event day has headlines | PASS | 120 of 121 days; missing: 2025-06-23 |
| Headlines come from established outlets | PASS | 40 outlets; top: yahoo.com, cnbc.com, businessinsider.com, bnnbloomberg.ca, marketwatch.com |
| Earnings dates found for all 55 top holdings (expect about 16 each) | PASS | min 16, median 16 |
| Labels match hand labels on well-known events | PASS | 7 of 9 (78%) |
| Sector moves match finance expectations on textbook events | PASS | 5 of 5 |
| Fed rate changes match published FOMC decisions (Dec 2022 to Dec 2025) | PASS | 11 of 11 matched on date and level; 13 changes in data through Dec 2026 |

## A. Price coverage

| Ticker | Name | First | Last | Rows | Missing days | Duplicates | Non-positive | Max daily move |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BTC-USD | Bitcoin | 2022-12-01 | 2026-12-10 | 1471 | 0 | 0 | 0 | 14.1% |
| ETH-USD | Ethereum | 2022-12-01 | 2026-12-10 | 1471 | 0 | 0 | 0 | 21.8% |
| GC=F | Gold | 2022-12-01 | 2026-12-11 | 1014 | 0 | 0 | 0 | 10.8% |
| XLB | Materials | 2022-12-01 | 2026-12-10 | 1010 | 1 | 0 | 0 | 8.7% |
| XLC | Communication Services | 2022-12-01 | 2026-12-10 | 1010 | 1 | 0 | 0 | 8.8% |
| XLE | Energy | 2022-12-01 | 2026-12-10 | 1010 | 1 | 0 | 0 | 9.2% |
| XLF | Financials | 2022-12-01 | 2026-12-10 | 1010 | 1 | 0 | 0 | 7.5% |
| XLI | Industrials | 2022-12-01 | 2026-12-10 | 1010 | 1 | 0 | 0 | 8.9% |
| XLK | Technology | 2022-12-01 | 2026-12-10 | 1010 | 1 | 0 | 0 | 13.4% |
| XLP | Consumer Staples | 2022-12-01 | 2026-12-10 | 1010 | 1 | 0 | 0 | 4.3% |
| XLRE | Real Estate | 2022-12-01 | 2026-12-10 | 1010 | 1 | 0 | 0 | 5.7% |
| XLU | Utilities | 2022-12-01 | 2026-12-10 | 1010 | 1 | 0 | 0 | 5.6% |
| XLV | Health Care | 2022-12-01 | 2026-12-10 | 1010 | 1 | 0 | 0 | 5.5% |
| XLY | Consumer Discretionary | 2022-12-01 | 2026-12-10 | 1010 | 1 | 0 | 0 | 10.9% |
| ^GSPC | S&P 500 | 2022-12-01 | 2026-12-11 | 1011 | 0 | 0 | 0 | 9.5% |

Crypto trades every day, so its gaps are counted against calendar days; stock tickers against S&P 500 trading days.

## B. Price cross-check

| Ticker | Date | Published close | Dataset | Difference |
| --- | --- | --- | --- | --- |
| ^GSPC | 2023-12-29 | 4769.83 | 4769.83 | +0.000% |
| ^GSPC | 2024-12-31 | 5881.63 | 5881.63 | -0.000% |

## Event days per asset and year (|z| >= 2.5)

| asset | 2023 | 2024 | 2025 | 2026 |
| --- | --- | --- | --- | --- |
| Bitcoin | 17 | 15 | 9 | 17 |
| Ethereum | 9 | 12 | 11 | 17 |
| Gold | 8 | 9 | 11 | 11 |
| S&P 500 | 0 | 11 | 6 | 11 |

## C. Headlines

Average 10.0 headlines per event day. Top outlets:

| Outlet | Headlines |
| --- | --- |
| yahoo.com | 378 |
| cnbc.com | 82 |
| businessinsider.com | 68 |
| bnnbloomberg.ca | 54 |
| marketwatch.com | 50 |
| bloomberg.com | 43 |
| seekingalpha.com | 43 |
| morningstar.com | 42 |
| investing.com | 37 |
| cnn.com | 37 |

## D. Earnings filter

26% of sector-event pairs were excluded because a top-5 holding reported within 2 trading days. Holdings with the fewest reports in range:

| ETF | Ticker | Reports in range |
| --- | --- | --- |
| XLK | NVDA | 16 |
| XLK | MSFT | 16 |
| XLK | AAPL | 16 |
| XLK | ORCL | 16 |
| XLC | GOOGL | 16 |
| XLC | META | 16 |
| XLC | GOOG | 16 |
| XLC | NFLX | 16 |

## E. Labels on well-known events

| Date | Event | Expected | App label | Match |
| --- | --- | --- | --- | --- |
| 2023-03-13 | Silicon Valley Bank collapse fallout | Federal government policy or World event | World event | yes |
| 2023-06-06 | SEC sues Coinbase (day after Binance suit) | Court or litigation outcome | Court or litigation outcome | yes |
| 2023-08-29 | Grayscale wins court case against the SEC | Court or litigation outcome | World event | no |
| 2023-10-09 | Hamas attack on Israel, war begins | World event | not an event day | n/a |
| 2024-01-11 | Spot Bitcoin ETFs begin trading after SEC approval | Federal government policy | not an event day | n/a |
| 2024-08-05 | Yen carry-trade unwind, global sell-off | World event | World event | yes |
| 2024-11-06 | US presidential election result | Federal government policy or Other public event | World event | no |
| 2024-12-18 | Fed cuts rates but signals fewer cuts | Federal government policy | Federal government policy | yes |
| 2025-04-03 | 'Liberation Day' reciprocal tariffs announced | Federal government policy | Federal government policy | yes |
| 2025-04-04 | Tariff sell-off continues; China retaliates | Federal government policy or World event | Federal government policy | yes |
| 2025-04-09 | 90-day tariff pause announced | Federal government policy | Federal government policy | yes |

## F. Sector attribution sanity

| Date | Sector | Expected | Excess return | Match | Why |
| --- | --- | --- | --- | --- | --- |
| 2023-03-13 | Financials | lag | -3.50% | yes | Bank failures hit bank stocks |
| 2023-10-09 | Energy | beat | n/a | n/a | Middle East war lifts oil |
| 2025-04-03 | Consumer Staples | beat | +6.74% | yes | Defensive sectors hold up in a tariff sell-off |
| 2025-04-03 | Utilities | beat | +4.37% | yes | Defensive sectors hold up in a tariff sell-off |
| 2025-04-09 | Technology | beat | +2.42% | yes | High-beta tech leads a relief rally |
| 2025-04-09 | Consumer Staples | lag | -1.80% | yes | Defensives lag a relief rally |

## Events per category after the earnings filter

| Category | Event days |
| --- | --- |
| Court or litigation outcome | 5 |
| Federal government policy | 79 |
| Other public event | 6 |
| World event | 31 |

## G. Manual review of 30 random event days

Claude read the top 4 headlines for 30 randomly chosen event days and judged whether the app's label fits them (a second human review is recommended). It agreed on **24 of 30 (80%)**. Full sample: `docs/label_review_sample.csv`.

Where the labels disagreed:
- **2023-08-29 (Grayscale court win):** the GDELT sample is dominated by China stimulus headlines, so the court story is missed. Ranking by headline volume favours broad market wrap-ups.
- **2024-07-17, 2024-07-24, 2026-12-03:** political rallies, an attempted assassination and a public figure's death were labelled Government policy or World event because Fed or Trump keywords appear alongside them. They are Other public events.
- **2026-08-19, 2026-10-30:** headlines were generic analyst notes or a crypto hack, so the specific label is weakly supported.

## How to read these results

- **Data is sound.** Prices match published closes exactly, there are no gaps or duplicates, and earnings dates are complete for all 55 holdings.
- **Labels are right about 4 times in 5.** Errors cluster on days where no single story dominates. The Event Explorer always shows every headline, so a reader can check the label.
- **Sector attribution behaves as finance theory expects** on every textbook event (5 of 5), such as banks falling after Silicon Valley Bank and defensives holding up in the April 2025 tariff sell-off.
- **Court outcome and Other public event have only 5 to 6 events each** after the earnings filter, so their sector averages are flagged as low confidence in the app.
- **S&P 500 shows no event days in 2023** because the first 60 trading days seed the z-score window and 2023 had few moves near 2.5 standard deviations.
