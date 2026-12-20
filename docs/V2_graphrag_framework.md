# V2.0: GraphRAG for Market Events (Week 2, Project 3)

## One-liner
**My RAG app helps retail investors and finance students answer "why did it move" and "which sectors / which events / how many" questions from ~1,200 news headlines, 13 Fed rate decisions, 882 earnings reports and 121 big-move days (Dec 2022 to Dec 2026, stored as a 2,470-node knowledge graph plus a 727-chunk vector index) in a Streamlit chat tab, with 90% faithfulness and answers in under 10 seconds.** Measured on 10 test questions: 100% judged faithfulness, 85% correct (vs 40% for plain vector RAG), 6.2s mean and 8.5s max latency.

## Framework

| Field | Decision |
| --- | --- |
| Use case | A retail investor or student asks "Why did Ethereum drop on 2024-08-05?" or "Which sectors did best on Fed hike days?" in the *Ask the Data (GraphRAG)* tab of the Market Events Explorer Streamlit app. |
| Corpus | The V1 SQLite database: 1,200 English GDELT headlines with URLs (121 event days), 174 asset-move notes with causation checks, 1,331 sector reactions, 13 FOMC rate decisions (FRED), 882 earnings dates for 55 companies (Yahoo Finance). English, owned by this repo's pipeline. Turned into 484 source documents of 5 types (news briefing, move note, sector reaction, FOMC decision, earnings calendar). |
| Ingestion + cleaning | `graphrag/corpus.py` reads the tables, decodes HTML entities, strips markup and collapses whitespace in headlines, and writes one document per event day / move / decision / company with a stable source id for citations. |
| Ingestion + freshness | Batch: rerun the V1 pipeline, then `python -m graphrag.kg` and `python -m graphrag.vector_store` (about a minute). Data is historical, so a weekly refresh is enough; the graph and index ship in `data/`. |
| Chunking + embedding | Recursive split at line breaks, 900 characters (~200 tokens) with 120 overlap, so a headline is never cut and each chunk keeps its document title and date. Embedded with `openai/text-embedding-3-small` (1,536-dim) via OpenRouter: cheap, strong on short news text, and a 200-token chunk suits it. |
| Retrieve | Two stores. **Vector:** Chroma (cosine), hybrid dense + BM25 (keeps tickers and dates exact), fused with reciprocal rank fusion, top-6 chunks. **Graph:** networkx MultiDiGraph with 10 node types and 11 link types, searched by 9 typed graph queries the LLM calls as tools. A LangGraph router sends each question to graph, text or both. |
| Generate | `openai/gpt-4.1-mini` via OpenRouter (switched from gpt-4o-mini, which dropped list items), temperature 0, answers only from numbered context and cites `[G#]` graph facts and `[D#]` text chunks. |
| "I don't know" path | If nothing relevant is retrieved, or the context does not cover the question, the answer is exactly "I couldn't find this in the market events data." The prompt also forbids claiming cause from same-day news. |
| Evaluation | 10 questions (5 aggregation / multi-hop, 3 "why did it move", 1 mixed, 1 out of scope) answered by both GraphRAG and plain vector RAG; gold answers computed from the database; an LLM judge (`openai/gpt-4.1`) scores correctness and faithfulness; evidence recall and latency measured in code. See `docs/graphrag_eval.md`. |

## Knowledge graph schema

```
Company --IN_SECTOR--> Sector <--SECTOR_REACTION(excess_ret)-- EventDay --CLASSIFIED_AS--> Category
EarningsReport --REPORTED--> Company        EarningsReport --NEAR_EVENT(±2 days)--> EventDay
FedDecision --FED_REACTION(ret)--> Asset    FedDecision --FED_REACTION(excess_ret)--> Sector
FedDecision --PRECEDED(0-5 days)--> EventDay
AssetMove --OF_ASSET--> Asset    AssetMove --ON_DAY--> EventDay    AssetMove --FLAGGED--> Flag
Headline --REPORTED_ON--> EventDay
```

| Node type | Count | | Link type | Count |
| --- | --- | --- | --- | --- |
| Headline | 1,200 | | SECTOR_REACTION | 1,331 |
| EarningsReport | 882 | | REPORTED_ON | 1,200 |
| AssetMove | 174 | | REPORTED | 882 |
| EventDay | 121 | | NEAR_EVENT | 435 |
| Company | 55 | | FED_REACTION | 195 |
| FedDecision | 13 | | OF_ASSET / ON_DAY | 174 each |
| Sector | 11 | | CLASSIFIED_AS | 121 |
| Flag | 6 | | FLAGGED | 62 |
| Asset | 4 | | IN_SECTOR | 55 |
| Category | 4 | | PRECEDED | 4 |
| **Total** | **2,470** | | **Total** | **4,633** |

## LangGraph flow

```
START -> route --graph--> graph (LLM tool calls over networkx, up to 3 rounds) --> generate -> END
              --text---> text  (hybrid dense + BM25 over Chroma)              --> generate
              --both---> graph then text                                       --> generate
```
The vector RAG baseline is the same flow with the router removed: `START -> text -> generate -> END`.

## Graph queries (tools)
`fed_decisions`, `sector_reaction_to_fed`, `find_events`, `event_detail`, `company_profile`, `sector_by_category`, `flagged_moves`, `fed_then_event`, `earnings_events`. Each returns facts with a node id, so every graph claim in an answer cites a node.

## Prompts
The router, graph-gathering and answer prompts are in `graphrag/agent.py` (`ROUTER_PROMPT`, `GRAPH_PROMPT`, `ANSWER_PROMPT`); the judge prompt is in `eval/run_eval.py`.

## Limits
- No FOMC statement or earnings call text: the Fed and earnings "documents" are written from the structured data, so questions about statement wording are out of scope.
- Headlines are titles only, not article bodies, so "why" answers are as good as the headlines.
- Same-day news shows correlation, not proven cause.
