"""GraphRAG vs vector RAG on the same 10 questions -> docs/graphrag_eval.md and eval/results.json.

Scores per answer:
  correctness   0 / 0.5 / 1, LLM judge against a gold answer computed from the database
  faithfulness  0-1, LLM judge: share of the answer's claims supported by the retrieved context
  evidence hit  share of the gold evidence ids (dates / graph nodes) present in what was retrieved
  cited         the answer carries at least one valid [G#]/[D#] citation (or correctly refuses)
  latency       wall-clock seconds for the whole flow

Run from the repo root:  python -m eval.run_eval
"""
import json
import os
import statistics
import sys
import time
from pathlib import Path

from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from graphrag.agent import NOT_FOUND, ask  # noqa: E402
from graphrag.config import CHAT_MODEL, EMBED_MODEL, OPENROUTER_BASE, api_key  # noqa: E402

JUDGE_MODEL = os.getenv("JUDGE_MODEL", "openai/gpt-4.1")


class Verdict(BaseModel):
    correctness: float = Field(description="1 if the answer states the gold answer's key facts with no wrong facts, 0.5 if it gets "
                                           "some key facts right but misses or gets others wrong, 0 if mostly wrong or missing. "
                                           "A refusal scores 1 only when the gold answer itself starts with NOT FOUND; otherwise a refusal scores 0.")
    faithfulness: float = Field(description="Share (0-1) of the answer's factual claims that the CONTEXT supports. A pure refusal scores 1.")
    note: str = Field(description="One sentence on what is right or missing.")


JUDGE_PROMPT = """You grade a RAG answer. Be strict and literal.
Grade CORRECTNESS only against the GOLD ANSWER, which is the verified truth from the database: if the system
answer leaves out gold facts, gives different counts, or says the data has no answer when the gold has one,
it is not fully correct, even if the retrieved context was incomplete. Grade FAITHFULNESS only against the
CONTEXT.
QUESTION: {q}
GOLD ANSWER: {gold}
CONTEXT THE SYSTEM RETRIEVED:
{ctx}
SYSTEM ANSWER:
{ans}"""


def judge(q, gold, ctx, ans) -> Verdict:
    from langchain_openai import ChatOpenAI
    llm = ChatOpenAI(model=JUDGE_MODEL, base_url=OPENROUTER_BASE, api_key=api_key(), temperature=0, max_tokens=600)
    return llm.with_structured_output(Verdict).invoke(JUDGE_PROMPT.format(q=q, gold=gold, ctx=ctx[:12000], ans=ans))


def context_text(res) -> str:
    g = [f"[G] {f['fact']}" for f in res.get("graph_facts") or []]
    d = [f"[D] {x['text']}" for x in res.get("docs") or []]
    return "\n".join(g + d) or "(nothing retrieved)"


def evidence_hit(res, evidence) -> float | None:
    if not evidence:
        return None
    hay = " ".join([f["id"] + " " + f["fact"] for f in res.get("graph_facts") or []] +
                   [x["chunk_id"] + " " + x["text"] for x in res.get("docs") or []])
    found = 0
    for e in evidence:
        # graph ids like "event:2024-11-11" also count when the date appears in retrieved text
        key = e.split(":", 1)[1] if e.startswith("event:") else e
        if e.startswith("move:"):
            key = e.split(":")[1]
        found += key in hay
    return found / len(evidence)


def main():
    api_key()
    qs = json.loads((ROOT / "eval" / "questions.json").read_text())
    rows = []
    for q in qs:
        for mode in ("vector", "graphrag"):
            t0 = time.time()
            try:
                res = ask(q["question"], mode)
            except Exception as e:  # keep going; record the failure
                res = {"answer": f"ERROR: {e}", "latency_s": round(time.time() - t0, 2)}
            ctx = context_text(res)
            v = judge(q["question"], q["gold"], ctx, res["answer"])
            refused = NOT_FOUND.lower()[:30] in res["answer"].lower()
            rows.append({"id": q["id"], "mode": mode, "type": q["type"], "expected_winner": q["expected_winner"],
                         "question": q["question"], "route": res.get("route"), "tool_calls": res.get("tool_calls"),
                         "answer": res["answer"], "gold": q["gold"],
                         "correctness": v.correctness, "faithfulness": v.faithfulness, "judge_note": v.note,
                         "evidence_hit": evidence_hit(res, q["evidence"]),
                         "cited": bool(res.get("citations")) or refused, "refused": refused,
                         "latency_s": res["latency_s"], "n_graph_facts": len(res.get("graph_facts") or []),
                         "n_chunks": len(res.get("docs") or [])})
            print(f"{q['id']} {mode:8s} correct={v.correctness} faithful={v.faithfulness:.2f} "
                  f"route={res.get('route')} {res['latency_s']}s", flush=True)
    (ROOT / "eval" / "results.json").write_text(json.dumps(rows, indent=1, default=str))
    write_report(rows)


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return statistics.mean(xs) if xs else float("nan")


def write_report(rows):
    by = {m: [r for r in rows if r["mode"] == m] for m in ("vector", "graphrag")}
    lines = ["# GraphRAG vs vector RAG: 10-question comparison", "",
             f"Answer model `{CHAT_MODEL}`, embeddings `{EMBED_MODEL}`, judge `{JUDGE_MODEL}` (all via OpenRouter). "
             "Gold answers were computed directly from `data/market_events.db`. Generated by `python -m eval.run_eval`.", "",
             "## Summary", "", "| Metric | Vector RAG | GraphRAG |", "| --- | --- | --- |"]
    def row(name, key, fmt):
        lines.append(f"| {name} | {fmt(_mean([r[key] for r in by['vector']]))} | {fmt(_mean([r[key] for r in by['graphrag']]))} |")
    pct = lambda x: f"{x:.0%}"
    row("Correctness (judge vs gold)", "correctness", pct)
    row("Faithfulness (claims supported by context)", "faithfulness", pct)
    row("Evidence recall (gold evidence retrieved)", "evidence_hit", pct)
    row("Answers with valid citations or correct refusal", "cited", pct)
    row("Mean latency (s)", "latency_s", lambda x: f"{x:.1f}")
    lat = {m: sorted(r["latency_s"] for r in by[m]) for m in by}
    lines.append(f"| Max latency (s) | {lat['vector'][-1]:.1f} | {lat['graphrag'][-1]:.1f} |")
    lines += ["", "## Per question", "",
              "| # | Question type | Expected winner | GraphRAG route | Vector correct | GraphRAG correct | Vector faithful | GraphRAG faithful | Vector s | GraphRAG s |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for v, g in zip(by["vector"], by["graphrag"]):
        lines.append(f"| {v['id']} | {v['type']} | {v['expected_winner']} | {g['route']} | {v['correctness']:g} | "
                     f"{g['correctness']:g} | {v['faithfulness']:.2f} | {g['faithfulness']:.2f} | {v['latency_s']:.1f} | {g['latency_s']:.1f} |")
    lines += ["", "## Answers", ""]
    for v, g in zip(by["vector"], by["graphrag"]):
        tools = ", ".join(f"{c['tool']}({', '.join(f'{k}={a}' for k, a in c['args'].items())})" for c in g.get("tool_calls") or [])
        lines += [f"### {v['id']}. {v['question']}", "", f"**Gold:** {v['gold']}", "",
                  f"**Vector RAG** (correct {v['correctness']:g}, faithful {v['faithfulness']:.2f}): {v['answer']}", "",
                  f"*Judge:* {v['judge_note']}", "",
                  f"**GraphRAG** (route `{g['route']}`{'; graph queries: ' + tools if tools else ''}; correct {g['correctness']:g}, "
                  f"faithful {g['faithfulness']:.2f}): {g['answer']}", "", f"*Judge:* {g['judge_note']}", ""]
    (ROOT / "docs" / "graphrag_eval.md").write_text("\n".join(lines))
    print("wrote docs/graphrag_eval.md")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--report":
        write_report(json.loads((ROOT / "eval" / "results.json").read_text()))
    else:
        main()
