# When does GraphRAG win, and when does vector RAG win?

Source: the 10-question run in [`graphrag_eval.md`](graphrag_eval.md) (`openai/gpt-4.1-mini` answers, `openai/gpt-4.1` judge, gold answers computed from the database).

## Headline numbers

| | Vector RAG | GraphRAG |
| --- | --- | --- |
| Correctness vs gold | **40%** | **85%** |
| Gold evidence retrieved | 58% | 100% |
| Faithfulness (judge) | 100% | 100% |
| Mean / max latency | 2.3s / 3.8s | 6.2s / 8.5s |

## Where GraphRAG wins: structure, sets and multi-hop links (Q1-Q4, Q8, Q9)

| Question | Why vector RAG failed | What the graph did |
| --- | --- | --- |
| Q1 Best / worst sectors on hike days | Top-6 chunks covered 2 of the 7 hike days, so it reported two single days instead of an average. | `sector_reaction_to_fed("hike")` averaged all 7 decisions in one query. |
| Q2 Cuts in 2024-25 and Bitcoin's move | Retrieved one FOMC note and concluded there were no 2025 cuts. | `fed_decisions("cut", year)` returned all 6 with a count. |
| Q3 Event days within 5 days after a cut | No chunk states "X days after a cut"; it guessed a date and said the link was "implied". | The `PRECEDED` link is precomputed, so the answer is a one-hop lookup. |
| Q4 Tech companies reporting near event days | The text has company calendars and event days in separate documents; nothing joins them. | Company → Sector → EarningsReport → `NEAR_EVENT` → EventDay, a 3-hop path. |
| Q8 Every "not a safe haven" gold move | Found 6 of 7 (top-k cuts off the list). | `flagged_moves("SAFE_HAVEN")` returns the full set from the flag node. |
| Q9 Fed decision + why + sectors | Got the cut and sectors but only said headlines showed "disappointment", missing the reason (a lower 2025 rate-cut outlook). | Routed to *both*: graph gave the decision and sectors, text gave the headlines. |

**Pattern:** any question with "which / every / how many / average / after each" needs a complete set or a join. Vector search returns the k most similar chunks, so it sees a sample and answers as if the sample were the whole. The graph returns the whole set.

## Where vector RAG is as good or better: "why did it move" (Q5-Q7)

- Both scored the same on Q5, Q6 and Q7, and GraphRAG's router correctly sent Q5 and Q6 to text only.
- Vector RAG was **2-3x faster** (about 2s vs 6s), because it skips the router and tool-calling calls.
- The limit here is the corpus, not the retriever: headlines are titles only, so both gave partial answers to Q5 (they missed the next-day bounce and Bitcoin's move) and Q7 (listed headlines without naming the jobless-claims report as the key one).

## Ties

- Q10 (out of scope: Apple's iPhone launch): both refused with "I couldn't find this in the market events data." The refusal path works for both.

## Trade-offs observed

| | Vector RAG | GraphRAG |
| --- | --- | --- |
| Build effort | Chunk + embed, generic | Schema design, 9 query functions, link rules (±2 days for earnings, 0-5 days after Fed) |
| Latency | ~2s | ~6s (router + 1-3 tool rounds) |
| Failure mode | Confident answer from a partial sample, or "not in the data" when it is | Wrong tool or wrong arguments (e.g. Q9 also called `sector_by_category` with an unrelated category); a missing link type means no answer |
| Explaining *why* | Good: reads headline text | Needs the text index too |

## Iterations

1. **Iteration 1** used `openai/gpt-4o-mini` for answers. Graph retrieval was right, but the model dropped list items (one of six cuts in Q2) and wrote 2025 for a 2024 date (Q3). **Fix:** switched to `openai/gpt-4.1-mini`, and graph queries now return a count fact first ("6 Fed rate cuts..."), which stopped miscounts.
2. **Judge fix:** the first judge graded vector refusals as "correct" when the retrieved context was incomplete. **Fix:** the judge now grades correctness only against the gold answer and faithfulness only against the context.
3. **Known judge weakness:** the judge still scored vector Q3 as 100% faithful even though the answer guessed a link the context did not state, so the faithfulness numbers are optimistic for both systems.

## Recommendation

Use the router: send "why / what did the news say" to the text index (fast, explains), send "which / how many / after each" to the graph (complete, exact), and use both for mixed questions. That is what V2.0 does, and it is why GraphRAG scored 85% against 40% without losing the text questions.
