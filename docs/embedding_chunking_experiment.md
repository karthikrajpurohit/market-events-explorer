# Embedding model × chunk size: all four RAG builds

Four embedding models and three chunk sizes, 12 setups in all, run through every RAG build in this project:
LangChain vector RAG, LangGraph GraphRAG, and the n8n vector RAG and n8n GraphRAG workflows.
Generated tables are below the findings. The Streamlit app's **Embedding & Chunking** tab shows the same results.

## Findings

1. **The architecture matters far more than the embedding model or chunk size.** GraphRAG beats vector RAG in all
   12 setups in both Python (79% vs 38% on average) and n8n (76% vs 41%). The best vector setup (50%) still scores below the worst GraphRAG setup (65%), because vector RAG fails on counting and linking questions ("which sectors did best
   on all hike days?") that need every matching record, not the 6 most similar chunks.
2. **Larger chunks help a little, and consistently.** Going from 400 to 1600 characters lifts LangChain vector RAG
   from 32% to 43%, LangGraph GraphRAG from 74% to 85% (85% with all four models) and n8n vector RAG from 35% to
   46%. Small chunks cut a day's headline list into pieces, so the answer model sees fragments. n8n GraphRAG
   is flat (74 to 79%), most likely because its agent answers most questions from Neo4j queries and leans less on text search.
3. **The embedding model barely changes the answers.** Averaged over chunk sizes, the four models sit within
   10 points of each other in every build. The run-to-run noise is 10 points (see the last section), so none of
   these gaps is meaningful.
4. **On retrieval alone, Gemini embedding-001 is clearly best.** It finds the right source document in the top 6
   for all 40 retrieval questions and ranks it highest (MRR 0.81 to 0.89, against 0.64 to 0.67 for
   text-embedding-3-small). Better retrieval doesn't show up in the 10-question answers because the questions
   vector RAG misses are aggregation questions that retrieval alone can't fix.
5. **Keyword search (BM25) hurts on plain-language questions.** Dense search alone finds the source 93% of the time
   on average, and dense + BM25 only 86%. BM25 earns its place on questions with exact dates or tickers, like the
   10 evaluation questions, and adds noise on questions without them.
6. **The 10-question eval is noisy.** Running the shipped setup 4 times without changes gave 35 to 45% for vector
   RAG and 75 to 85% for GraphRAG. Treat gaps of 10 points or less as ties.

## Recommendation

- Keep **text-embedding-3-small** as the default. It ties the others on answers and is the cheapest
  ($0.02 per million tokens against $0.13 to $0.15 for 3-large and Gemini). The whole corpus is about 110K tokens.
- Move the chunk size from **900 to 1600 characters (overlap 200)**. It's the one change that helped in three
  of four builds, though the gain is close to the noise level.
- If free-text questions become the main use, switch to **gemini-embedding-001** and only add BM25 when
  the question contains a date or ticker.
- To make finer calls, grow the evaluation set beyond 10 questions first.

## Setup

- **Embedding models (4):** OpenAI text-embedding-3-small, OpenAI text-embedding-3-large, Google gemini-embedding-001, BAAI bge-m3 (open source), all through OpenRouter.
- **Chunk sizes (3):** 400 characters with 60 overlap, 900 with 120 (what V2.0 ships with), 1600 with 200. Same recursive splitter in Python and n8n.
- **Builds (4):** LangChain vector RAG and LangGraph GraphRAG (Python, hybrid dense + BM25 retrieval), and the n8n vector RAG and n8n GraphRAG chat workflows (dense retrieval from n8n's Simple Vector Store, graph in Neo4j). Answer model `openai/gpt-4.1-mini` everywhere.
- **End to end:** the 10 evaluation questions in `eval/questions.json`, graded 0 / 0.5 / 1 against gold answers computed from the database by a GPT-4.1 judge.
- **Retrieval alone:** 40 extra questions written by GPT-4.1-mini from randomly chosen source documents (`eval/retrieval_questions.json`), with dates in plain words. A hit means a chunk of that source document came back in the top 6. MRR is the mean of 1/rank.

## Answer correctness

| Embedding model | Chunk | Chunks | LangChain vector | LangGraph GraphRAG | n8n vector | n8n GraphRAG |
| --- | --- | --- | --- | --- | --- | --- |
| OpenAI text-embedding-3-small | 400 | 1899 | 40% | 75% | 40% | 80% |
| OpenAI text-embedding-3-small ★ | 900 | 727 | 45% | 80% | 35% | 75% |
| OpenAI text-embedding-3-small | 1600 | 604 | 45% | 85% | 40% | 75% |
| OpenAI text-embedding-3-large | 400 | 1899 | 25% | 75% | 39% | 80% |
| OpenAI text-embedding-3-large | 900 | 727 | 35% | 75% | 48% | 80% |
| OpenAI text-embedding-3-large | 1600 | 604 | 45% | 85% | 45% | 75% |
| Google gemini-embedding-001 | 400 | 1899 | 25% | 65% | 30% | 80% |
| Google gemini-embedding-001 | 900 | 727 | 35% | 80% | 49% | 65% |
| Google gemini-embedding-001 | 1600 | 604 | 40% | 85% | 50% | 80% |
| BAAI bge-m3 (open source) | 400 | 1899 | 40% | 80% | 30% | 75% |
| BAAI bge-m3 (open source) | 900 | 727 | 35% | 75% | 40% | 75% |
| BAAI bge-m3 (open source) | 1600 | 604 | 40% | 85% | 50% | 75% |

★ = the shipped V2.0 setup.

### Averages

| Average over | LangChain vector | LangGraph GraphRAG | n8n vector | n8n GraphRAG |
| --- | --- | --- | --- | --- |
| 400 characters | 32% | 74% | 35% | 79% |
| 900 characters | 38% | 78% | 43% | 74% |
| 1600 characters | 43% | 85% | 46% | 76% |
| OpenAI text-embedding-3-small | 43% | 80% | 38% | 77% |
| OpenAI text-embedding-3-large | 35% | 78% | 44% | 78% |
| Google gemini-embedding-001 | 33% | 77% | 43% | 75% |
| BAAI bge-m3 (open source) | 38% | 80% | 40% | 75% |
| **All 12 setups** | 38% | 79% | 41% | 76% |

### Latency and grounding (mean per question)

| Build | Mean latency (s) | Faithfulness | Evidence recall |
| --- | --- | --- | --- |
| LangChain vector | 2.3 | 100% | 58% |
| LangGraph GraphRAG | 6.1 | 100% | 100% |
| n8n vector | 6.0 | n/a | n/a |
| n8n GraphRAG | 3.4 | n/a | n/a |

n8n's chat webhook returns only the answer, so faithfulness and evidence recall are measured for the Python builds only.

## Retrieval alone (Python retriever)

| Embedding model | Chunk | Dense hit@6 | Dense MRR | Dense + BM25 hit@6 | Dense + BM25 MRR |
| --- | --- | --- | --- | --- | --- |
| OpenAI text-embedding-3-small | 400 | 90% | 0.64 | 85% | 0.56 |
| OpenAI text-embedding-3-small | 900 | 90% | 0.67 | 82% | 0.56 |
| OpenAI text-embedding-3-small | 1600 | 90% | 0.65 | 82% | 0.55 |
| OpenAI text-embedding-3-large | 400 | 92% | 0.71 | 90% | 0.59 |
| OpenAI text-embedding-3-large | 900 | 90% | 0.71 | 85% | 0.62 |
| OpenAI text-embedding-3-large | 1600 | 92% | 0.70 | 80% | 0.56 |
| Google gemini-embedding-001 | 400 | 100% | 0.81 | 90% | 0.73 |
| Google gemini-embedding-001 | 900 | 100% | 0.89 | 92% | 0.77 |
| Google gemini-embedding-001 | 1600 | 100% | 0.87 | 92% | 0.73 |
| BAAI bge-m3 (open source) | 400 | 85% | 0.64 | 82% | 0.62 |
| BAAI bge-m3 (open source) | 900 | 95% | 0.74 | 85% | 0.61 |
| BAAI bge-m3 (open source) | 1600 | 92% | 0.76 | 85% | 0.56 |

## Run-to-run noise

The shipped setup was run 4 times with nothing changed:

- LangChain vector: 45%, 35%, 45%, 45% (spread 10 points)
- LangGraph GraphRAG: 80%, 75%, 85%, 75% (spread 10 points)
