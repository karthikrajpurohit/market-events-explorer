# Market Events Explorer V2.0: GraphRAG for "Why did the market move?"

The Gen Academy, Week 2: Build Your RAG Application. Use case: Project 3, GraphRAG for Organizational Knowledge, applied to market events. Build track: Code (LangChain + LangGraph).

**Code:** https://github.com/karthikrajpurohit/market-events-explorer (V2.0 is the `graphrag/` and `eval/` folders and the "Ask the Data (GraphRAG)" tab)

## 1. Project overview

**One-liner:** My RAG app helps retail investors and finance students answer "why did it move" and "which sectors / which events / how many" questions from ~1,200 news headlines, 13 Fed rate decisions, 882 earnings reports and 121 big-move days (Dec 2022 to Dec 2026, stored as a 2,470-node knowledge graph plus a 727-chunk vector index) in a Streamlit chat tab, with 90% faithfulness and answers in under 10 seconds.

**Result on 10 test questions:** GraphRAG answered 85% correctly against 40% for plain vector RAG, with 100% judged faithfulness for both, and a mean answer time of 6.2 seconds (8.5 seconds max).

V1 (Week 1) was a dashboard that finds days when the S&P 500, Bitcoin, Ethereum or gold made unusually big moves, pulls the news from those days, labels it, and measures how each S&P 500 sector reacted. V2.0 adds a chat tab where you ask questions in plain English. A LangGraph agent decides where the answer lives:

- the **knowledge graph** for questions about sets, counts, rankings and links ("Which sectors did best on Fed hike days?", "Which tech companies reported earnings near a big move?");
- the **text index** for "why did it move" questions ("What news was behind gold's drop on 2026-01-30?");
- or **both** for mixed questions.

Every answer cites its sources ([G#] for graph facts, [D#] for text chunks, with links to the articles), or says "I couldn't find this in the market events data."

## 2. Datasets used

All data comes from the V1 SQLite database (`data/market_events.db`), which was built from free sources:

| Source | What | Size |
| --- | --- | --- |
| GDELT GKG 2.0 | English news headlines with URLs, from the day before and the day of each event | 1,200 headlines |
| Yahoo Finance | Daily closes for 4 assets and 11 sector ETFs; earnings dates for the top 5 holdings of each sector ETF | 16,077 prices, 882 earnings reports, 55 companies |
| FRED (St. Louis Fed) | Fed funds target range, effective rate, 2-year Treasury yield | 13 rate decisions |
| V1 pipeline output | 121 big-move days, 174 asset moves with causation checks, 1,331 sector reactions | |

**Text corpus for vector RAG:** 484 documents of 5 types (event-day news briefings, asset-move notes, sector reactions, FOMC decision notes, company earnings calendars), cleaned (HTML entities decoded, markup stripped) and split into 727 chunks.

**Knowledge graph:** 2,470 nodes of 10 types (Asset, Sector, Company, Category, EventDay, AssetMove, Headline, FedDecision, EarningsReport, Flag) and 4,633 links of 11 types, such as Company IN_SECTOR Sector, FedDecision PRECEDED EventDay, EarningsReport NEAR_EVENT EventDay, and AssetMove FLAGGED Flag.

## 3. Framework

| Field | Decision |
| --- | --- |
| Use case | A retail investor asks "Why did Ethereum drop on 2024-08-05?" or "Which sectors did best on Fed hike days?" in the chat tab of the Streamlit app. |
| Corpus | The 6 data sets above: English, owned by this repo's pipeline, 484 documents plus the graph. |
| Ingestion + cleaning | A Python script reads the tables, decodes HTML entities, strips markup and whitespace, and writes one document per event day, move, decision and company, each with a source id for citations. |
| Ingestion + freshness | A batch rebuild in about a minute after the V1 pipeline runs; weekly is enough for historical data. The graph and index ship in the repo. |
| Chunking + embedding | Recursive split at line breaks, 900 characters (~200 tokens) with 120 overlap, so headlines are never cut. Embedded with OpenAI text-embedding-3-small through OpenRouter, which is cheap and strong on short news text. |
| Retrieve | Vector: Chroma (cosine), hybrid dense + BM25 (keeps tickers and dates exact), fused with reciprocal rank fusion, top 6 chunks. Graph: networkx, searched by 9 typed graph queries that the model calls as tools. |
| Generate | GPT-4.1-mini through OpenRouter, temperature 0, answers only from the numbered context with citations. |
| "I don't know" path | If nothing relevant is retrieved, or the context does not cover the question, the reply is exactly "I couldn't find this in the market events data." The prompt also forbids claiming cause from same-day news. |

## 4. How it works

1. **Route:** the model reads the question and picks graph, text or both (structured output).
2. **Graph retrieval:** the model calls graph query tools (for example `sector_reaction_to_fed`, `fed_then_event`, `earnings_events`, `event_detail`) for up to 3 rounds. Each returns facts with the node id they came from.
3. **Text retrieval:** dense search in Chroma plus BM25 keyword search, merged by reciprocal rank fusion.
4. **Generate:** the model answers from the numbered facts and chunks only, citing each claim, or refuses.

The plain vector RAG baseline is the same flow without the router and graph: retrieve text, then generate.

## 5. Prompts used

**Router:** "You route questions about a market-events dataset to the right store. The KNOWLEDGE GRAPH holds structured links (assets, sectors, companies and earnings dates, event days, asset moves with causation flags, Fed decisions with reactions, and which Fed decisions or earnings came near which event days). The TEXT INDEX holds headlines and written notes. Choose graph for counting, ranking, aggregating, filtering or multi-hop questions; text for 'why did X move' or what the news said; both when it needs structured facts and the news explanation, or when unsure."

**Graph step:** "Call the graph query tools needed to collect facts for the question. Call several tools if the question has several parts. Do not answer the question yourself."

**Answer:** "Answer using ONLY the numbered context. Every factual sentence ends with citations like [G2] or [D1]. Use exact numbers and dates from the context. If the context does not contain the answer, reply exactly 'I couldn't find this in the market events data.' Same-day news shows correlation, not proven cause: say 'coincided with', not 'caused'. Be concise."

**Judge (evaluation):** grades correctness only against a gold answer computed from the database (1, 0.5 or 0), and faithfulness only against the retrieved context (share of claims supported).

## 6. Evaluation: GraphRAG vs vector RAG on 10 questions

| Metric | Vector RAG | GraphRAG |
| --- | --- | --- |
| Correctness vs gold answer | 40% | 85% |
| Gold evidence retrieved | 58% | 100% |
| Faithfulness | 100% | 100% |
| Mean / max latency | 2.3s / 3.8s | 6.2s / 8.5s |

| # | Question | Vector | GraphRAG |
| --- | --- | --- | --- |
| Q1 | Which sectors did best and worst vs the S&P 500 on Fed hike days? | 0 | 0.5 |
| Q2 | How many Fed cuts in 2024-25, and how did Bitcoin move on each? | 0 | 1 |
| Q3 | Which big-move days came within 5 trading days after a Fed cut? | 0 | 1 |
| Q4 | Which tech companies reported earnings near a big-move day in 2024? | 0 | 1 |
| Q5 | Why did Ethereum fall about 10% on 2024-08-05? | 0.5 | 0.5 |
| Q6 | What news was behind gold's ~11% drop on 2026-01-30? | 1 | 1 |
| Q7 | What headlines coincided with Bitcoin's 12% jump on 2024-08-08? | 0.5 | 0.5 |
| Q8 | List every gold move flagged as "not a safe haven". | 0.5 | 1 |
| Q9 | 2024-12-18: Fed decision, why stocks fell, which sectors held up? | 0.5 | 1 |
| Q10 | How did Apple stock react to the iPhone 17 launch? (out of scope) | 1 (refused) | 1 (refused) |

**When GraphRAG wins:** questions that need a complete set or a join: "which / every / how many / average / after each". Vector search returns the 6 most similar chunks, so it sees a sample and answers as if the sample were everything (2 of 7 hike days in Q1, 1 of 6 cuts in Q2, 6 of 7 gold moves in Q8). It also can't join facts that sit in different documents (company calendars and event days in Q4), and in Q3 it guessed a link the text never states. The graph stores those links, so the same questions become one or two lookups.

**When vector RAG is as good or better:** "why did it move" questions (Q5 to Q7). Both scored the same, the router sent these to the text index, and vector RAG was 2 to 3 times faster because it skips the routing and tool calls. The limit there is the corpus: headlines are titles only.

**Both refuse** the out-of-scope question (Q10).

## 7. Iterations

1. **Answer model:** GPT-4o-mini dropped list items (it listed 5 of 6 Fed cuts) and wrote 2025 for a 2024 date even with correct graph facts. Switching to GPT-4.1-mini, and making graph queries return a count first ("6 Fed rate cuts..."), fixed both.
2. **Judge:** the first judge scored a vector RAG refusal as correct because the retrieved context was incomplete. The judge now grades correctness only against the gold answer and faithfulness only against the context.
3. **Hybrid retrieval:** for "Why did Ethereum fall about 10% on 2024-08-05?", dense search alone filled its top 6 with Ethereum notes from other days and missed that day's news briefing. Adding BM25, with tokens that keep dates and tickers whole, brings the 2024-08-05 headlines into the top 6.
4. **Fair baseline:** the text corpus includes notes written from the structured data (Fed decisions, sector reactions, earnings calendars), so vector RAG has the same facts as the graph. The comparison tests retrieval, not missing data.

## 8. Learnings and observations

- The graph's advantage is completeness and joins, not better text understanding. Where a question needs every item, a top-k retriever cannot know what it didn't retrieve.
- Most of the graph work is schema design: deciding which links to store (for example "earnings within 2 trading days of an event") is where the domain knowledge goes.
- Routing is worth its cost: it keeps "why" questions on the fast text path and sends set questions to the graph.
- An LLM judge needs a gold answer from the source data. Without it, the judge rewards confident partial answers.
- Faithfulness scores are optimistic: the judge missed one answer that guessed a link not in its context.

## 9. Limits

- No FOMC statement text or earnings call transcripts, so questions about statement wording are out of scope.
- Headlines are titles, not full articles.
- Same-day news shows correlation, not proof of cause.
- 10 questions is a small test set; the scores show the pattern, not a precise rate.

## 10. How I used AI coding tools

Claude Code (in Claude's project threads) read the Week 2 handout and the V1 repo, designed the graph schema and text corpus from the existing database, wrote the LangGraph agent, the Streamlit tab, the tests and the evaluation harness, ran the comparison and wrote these documents. I chose the use case (GraphRAG), the framework (LangChain + LangGraph), set up the OpenRouter key, and reviewed the results.
