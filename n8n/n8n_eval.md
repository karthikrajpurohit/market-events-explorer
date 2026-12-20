# n8n: GraphRAG vs vector RAG on the same 10 questions

Answers from the n8n chat workflows (3 and 4), graded for correctness against the gold answers by the same judge as the Python eval.

| Metric | Vector RAG (n8n) | GraphRAG (n8n) |
| --- | --- | --- |
| Correctness | 40% | 80% |
| Mean latency (s) | 6.0 | 3.6 |

| # | Vector | GraphRAG |
| --- | --- | --- |
| Q1 | 0 | 0.5 |
| Q2 | 0.5 | 1 |
| Q3 | 0 | 1 |
| Q4 | 0.5 | 1 |
| Q5 | 0.5 | 0.5 |
| Q6 | 0 | 1 |
| Q7 | 0.5 | 0.5 |
| Q8 | 0.5 | 1 |
| Q9 | 0.5 | 0.5 |
| Q10 | 1 | 1 |

## Answers

### Q1

**Vector RAG:** On Fed rate-hike decision days, sector performance versus the S&P 500 varied:

- 2022-12-14: Best sectors were Health Care (+0.8%), Consumer Staples (+0.5%), Utilities (+0.5%); worst were Communication Services (-0.7%), Financials (-0.6%), Materials (-0.5%) [fomc:2022-12-14].
- 2023-07-26: Best was Communication Services (+1.6%), Industrials (+0.7%), Financials (+0.6%); worst was Technology (-1.3%) [fomc:2023-07-26].
- 2023-02-01: Best was Technology (+1.3%), Consumer Discretionary (+0.9%); worst was Energy (-3.0%), Financials (-1.0%) [fomc:2023-02-01].
- 2023-03-22: Best was Consumer Staples (+0.7%), Technology (+0.7%); worst was Real Estate (-2.0%), Financials (-0.7%) [fomc:2023-03-22].
- 2026-12-09: Best was Materials (+1.3%), Industrials (+1.1%); worst was Consumer Staples (-0.7%), Health Care (-0.7%) [fomc:2026-12-09].
- 2023-05-03: Best was Health Care (+0.6%), Utilities (+0.4%); worst was Energy (-1.2%) [fomc:2023-05-03].

**GraphRAG:** On Fed rate-hike decision days, the Industrials sector performed the best versus the S&P 500 with an average outperformance of 0.33%, beating the index 5 out of 7 times. The Technology sector also did well, with a 0.23% average outperformance. The worst-performing sector was Energy, which underperformed the S&P 500 by an average of 0.98%, followed by Financials with a -0.53% average underperformance. Real Estate also underperformed by -0.3% on average [sector:Industrials], [sector:Technology], [sector:Energy].

### Q2

**Vector RAG:** The Fed cut rates three times in 2024:
- On September 18, 2024, a 50 basis points cut; Bitcoin rose +2.2% that day.
- On November 7, 2024, a 25 basis points cut; Bitcoin rose +0.4% that day.
- On December 18, 2024, a 25 basis points cut; Bitcoin fell -5.7% that day.

In 2025, the Fed cut rates four times:
- On September 17, 2025, a 25 basis points cut; Bitcoin fell -0.3% that day.
- On October 29, 2025, a 25 basis points cut; Bitcoin fell -2.6% that day.
- On December 10, 2025, a 25 basis points cut; Bitcoin fell -0.7% that day.

So, total Fed rate cuts were 3 in 2024 and 3 in 2025, with Bitcoin showing mixed moves on each decision day. [fomc:2024-09-18, fomc:2024-11-07, fomc:2024-12-18, fomc:2025-09-17, fomc:2025-10-29, fomc:2025-12-10]

**GraphRAG:** The Fed cut rates 3 times in 2024: on 2024-09-18 (Bitcoin +2.2%), 2024-11-07 (Bitcoin +0.4%), and 2024-12-18 (Bitcoin -5.7%) [fomc:2024-09-18], [fomc:2024-11-07], [fomc:2024-12-18].

In 2025, the Fed also cut rates 3 times: on 2025-09-17 (Bitcoin -0.3%), 2025-10-29 (Bitcoin -2.6%), and 2025-12-10 (Bitcoin -0.7%) [fomc:2025-09-17], [fomc:2025-10-29], [fomc:2025-12-10].

### Q3

**Vector RAG:** Big-move event days within 5 trading days after Fed rate cuts and what moved:

1. After the 2024-09-18 rate cut:
   - No specific big-move event days within 5 trading days found in the data.

2. After the 2024-11-07 rate cut:
   - 2024-11-06: Ethereum +12.4%, S&P 500 +2.5%, Bitcoin +9.1% (next day) [move:2024-11-06:Ethereum, move:2024-11-06:Bitcoin]

3. After the 2024-12-18 rate cut:
   - No specific big-move event days within 5 trading days found in the data.

4. After the 2025-09-17 rate cut:
   - No specific big-move event days within 5 trading days found in the data.

5. After the 2025-10-29 rate cut:
   - 2025-10-10 (before the cut, so not within 5 days after)
   - No specific big-move event days within 5 trading days after the cut found.

6. After the 2025-12-10 rate cut:
   - 2025-12-02: Bitcoin +5.8%, S&P 500 +0.2% (before the cut, so not within 5 days after)
   - No specific big-move event days within 5 trading days after the cut found.

Summary: The clearest big-move event within 5 trading days after a Fed rate cut was on 2024-11-06, the day before the 2024-11-07 cut, with strong moves in Ethereum and Bitcoin. Other rate cuts did not have documented big-move event days within 5 trading days after them in the dataset. [fomc:2024-11-07, move:2024-11-06:Ethereum, move:2024-11-06:Bitcoin]

**GraphRAG:** Two big-move event days came within 5 trading days after a Fed rate cut:

1. On 2024-11-11, 4 trading days after the Fed cut on 2024-11-07, Bitcoin moved up 10.2% while Gold moved down 2.9% [fomc:2024-11-07, event:2024-11-11].
2. On 2024-12-18, the same day as the Fed cut, the S&P 500 moved down 2.9% [fomc:2024-12-18, event:2024-12-18].

### Q4

**Vector RAG:** Technology-sector companies that reported earnings within 2 trading days of big-move event days in 2024 include:

- Apple (AAPL) reported earnings on 2024-02-01, 2024-05-02, 2024-08-01, and 2024-10-31.
- Microsoft (MSFT) reported earnings on 2024-01-30, 2024-04-25, 2024-07-30, and 2024-10-30.
- Nvidia (NVDA) reported earnings on 2024-02-21, 2024-05-22, 2024-08-28, and 2024-11-20.

Notably, the 2024-02-22 big-move event coincided closely with Nvidia's 2024-02-21 earnings report. Other earnings dates are near various big-move event dates in 2024 but exact event dates for all are not specified here [earnings:AAPL, earnings:MSFT, earnings:NVDA, news:2024-02-22].

**GraphRAG:** In 2024, the Technology-sector companies that reported earnings within 2 trading days of a big-move event day include:

- Apple (AAPL) on 2024-01-31, 2024-04-30, 2024-08-02, and 2024-10-31
- Broadcom (AVGO) on 2024-03-05
- Microsoft (MSFT) on 2024-01-31 and 2024-10-31
- Nvidia (NVDA) on 2024-02-22, 2024-05-20, 2024-05-23, and 2024-11-21 [company:AAPL, company:AVGO, company:MSFT, company:NVDA]

### Q5

**Vector RAG:** Ethereum fell about 10% on 2024-08-05, coinciding with a broader market decline where the S&P 500 moved -3.0% that day. The news category was federal government policy, with top headlines focusing on Hong Kong stocks sliding to 3-month lows due to US recession fears after the Fed's rate inaction. The headlines had a negative tone consistent with the move but did not specifically single out Ethereum's drivers [move:2024-08-05:Ethereum].

**GraphRAG:** Ethereum fell about 10% on 2024-08-05 during a global stock rout linked to Federal government policy concerns. Headlines on that day pointed to a broad market sell-off with recession fears after the Fed's rate inaction, including global equity declines and intensified market turmoil in Japan and Asia. This sell-off coincided with negative sentiment in the stock markets and fears of an emergency Fed rate cut, which likely contributed to Ethereum's sharp decline [event:2024-08-05, headline:2024-08-05:490, headline:2024-08-05:491, headline:2024-08-05:492, headline:2024-08-05:496].

### Q6

**Vector RAG:** I couldn't find this in the market events data.

**GraphRAG:** Gold's roughly 11% drop on 2026-01-30 coincided with news about President Trump naming Kevin Warsh as the new Fed Chair. Headlines pointed to market reactions to this Federal government policy event, including a jump in the US Dollar and a slump in Gold as investors digested the Fed Chair pick. Other related news included rising oil prices amid geopolitical tensions and anticipation of the Fed Chair announcement [headline:2026-01-30:900, headline:2026-01-30:901, headline:2026-01-30:902, headline:2026-01-30:903, headline:2026-01-30:904, headline:2026-01-30:905, headline:2026-01-30:906, headline:2026-01-30:907].

### Q7

**Vector RAG:** On 2024-08-08, Bitcoin jumped 12.1% while the S&P 500 rose 2.3%. The top headline that day was "Stock market soars after brighter jobless claims report." There were 9 headlines in total, with none positive-sounding and one negative-sounding mentioning recession fears. The headlines were consistent with the move but did not specifically highlight Bitcoin drivers [move:2024-08-08:Bitcoin].

**GraphRAG:** The headlines coinciding with Bitcoin's 12.1% jump on 2024-08-08 include:

- "Stock market soars after brighter jobless claims report" [https://finance.yahoo.com/news/stock-market-soars-brighter-jobless-213024965.html]
- "Why the Japanese yen is pushing around the US stock market: Morning Brief" [https://finance.yahoo.com/news/why-the-japanese-yen-is-pushing-around-the-us-stock-market-morning-brief-100053746.html]
- "Tim Walz touts record and attacks Trump in first rally as VP pick" [https://www.bbc.co.uk/news/articles/cx288w21y48o]
- "What the stock market crash means for Arizonans" [https://finance.yahoo.com/news/stock-market-crash-means-arizonans-130121809.html]
- "Stock Market to Be Shaped by Conflicting Forces in Economy, Earnings" [https://markets.businessinsider.com/news/stocks/stock-market-outlook-economy-recession-earnings-growth-selloff-unemployment-rate-2024-8]
- "How the Stock Market Can Predict Who Will Win the Presidential Election" [https://markets.businessinsider.com/news/stocks/stock-market-presidential-election-prediction-winner-donald-trump-kamala-harris-2024-8]
- "5 things to know before the stock market opens Wednesday" [https://www.cnbc.com/2024/08/07/5-things-to-know-before-the-stock-market-opens-wednesday-august-7.html]
- "Stock Market Today: S&P 500 jumps as softer jobs data cool recession fears" [https://www.investing.com/news/stock-market-news/stock-market-today-sp-500-jumps-as-softer-jobs-data-cool-recession-fears-3561124]

These headlines point to a brighter jobless claims report and softer jobs data cooling recession fears as notable themes on that day [event:2024-08-08].

### Q8

**Vector RAG:** Gold moves flagged because gold did not act as a safe haven are:

1. 2026-03-19: Gold fell 5.9% while global stocks slumped amid war news; investors usually buy gold then, so the move is unexplained by news [move:2026-03-19:Gold].
2. 2024-04-30: Gold fell 2.3% while the S&P 500 fell 1.6%; investors usually buy gold in such situations, so the move is unexplained by news [move:2024-04-30:Gold].
3. 2024-10-31: Gold fell 1.8% while the S&P 500 fell 1.9%; investors usually buy gold then, so the move is unexplained by news [move:2024-10-31:Gold].
4. 2023-09-21: Gold fell 1.4% while the S&P 500 fell 1.6%; investors usually buy gold then, so the move is unexplained by news [move:2023-09-21:Gold].
5. 2026-11-20: Gold fell 4.6% while the S&P 500 fell 3.7%; investors usually buy gold then, so the move is unexplained by news. The next day gold rose 3.9%, undoing most of the move [move:2026-11-20:Gold].

**GraphRAG:** Here are the gold moves flagged because gold did not act as a safe haven:

1. 2023-09-21: -1.4%
2. 2024-04-30: -2.3%
3. 2024-10-31: -1.8%
4. 2025-04-04: -2.8%
5. 2026-03-19: -5.9%
6. 2026-10-30: -3.3%
7. 2026-11-20: -4.6% 

Each of these moves was noted for gold not acting as a safe haven on those dates [move:2023-09-21:Gold], [move:2024-04-30:Gold], [move:2024-10-31:Gold], [move:2025-04-04:Gold], [move:2026-03-19:Gold], [move:2026-10-30:Gold], [move:2026-11-20:Gold].

### Q9

**Vector RAG:** On 2024-12-18, the Federal Open Market Committee (FOMC) cut the federal funds target rate by 25 basis points to 4.25-4.50%. Despite the rate cut, the S&P 500 fell 2.9% that day, reflecting market disappointment with the Fed decision. The sectors that held up best relative to the S&P 500 were Utilities (+1.1%), Health Care (+0.9%), and Consumer Staples (+0.8%) [fomc:2024-12-18, sectors:2024-12-18, move:2024-12-18:S&P 500].

**GraphRAG:** On 2024-12-18, the S&P 500 fell 2.9% on the same day the Fed cut interest rates by 25 basis points to a target range of 4.25-4.50% [fomc:2024-12-18]. The stock market decline coincided with disappointment in the Fed decision, as reflected in headlines pointing to market reactions to the Fed's outlook and rate cut [headline:2024-12-18:570, headline:2024-12-18:573].

Regarding sector performance, Utilities (+1.1%), Health Care (+0.9%), and Consumer Staples (+0.8%) held up best, while Real Estate (-2.5%), Consumer Discretionary (-1.6%), and Materials (-0.9%) were among the worst performers that day [event:2024-12-18].

### Q10

**Vector RAG:** I couldn't find this in the market events data.

**GraphRAG:** I couldn't find any information in the market events data about Apple's stock price reaction specifically to the iPhone 17 launch event.
