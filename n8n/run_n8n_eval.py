"""Ask the 10 evaluation questions to the two n8n chat workflows and grade the answers against the gold answers.

    OPENROUTER_API_KEY=... python n8n/run_n8n_eval.py <graphrag chat URL> <vector chat URL>

The chat URLs are the Chat Trigger's production URLs, ending in /chat (workflows must be active).
Correctness is graded by the same judge as eval/run_eval.py. The webhook returns only the answer, not the
retrieved context, so this script does not score faithfulness.
"""
import json
import statistics
import sys
import time
import uuid
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from eval.run_eval import judge  # noqa: E402


def ask(url, question):
    t0 = time.time()
    r = requests.post(url, json={"action": "sendMessage", "sessionId": str(uuid.uuid4()), "chatInput": question}, timeout=180)
    r.raise_for_status()
    return r.json().get("output", r.text), round(time.time() - t0, 1)


def main(graph_url, vector_url):
    qs = json.loads((ROOT / "eval" / "questions.json").read_text())
    rows = []
    for q in qs:
        for mode, url in (("vector", vector_url), ("graphrag", graph_url)):
            answer, secs = ask(url, q["question"])
            v = judge(q["question"], q["gold"], "(not available: graded on correctness only)", answer)
            rows.append({"id": q["id"], "mode": mode, "answer": answer, "correctness": v.correctness, "note": v.note, "latency_s": secs})
            print(q["id"], mode, v.correctness, f"{secs}s", flush=True)
    (ROOT / "n8n" / "n8n_eval_results.json").write_text(json.dumps(rows, indent=1))
    lines = ["# n8n: GraphRAG vs vector RAG on the same 10 questions", "",
             "Answers from the n8n chat workflows (3 and 4), graded for correctness against the gold answers by the same judge as the Python eval.", "",
             "| Metric | Vector RAG (n8n) | GraphRAG (n8n) |", "| --- | --- | --- |"]
    by = {m: [r for r in rows if r["mode"] == m] for m in ("vector", "graphrag")}
    lines.append(f"| Correctness | {statistics.mean(r['correctness'] for r in by['vector']):.0%} | {statistics.mean(r['correctness'] for r in by['graphrag']):.0%} |")
    lines.append(f"| Mean latency (s) | {statistics.mean(r['latency_s'] for r in by['vector']):.1f} | {statistics.mean(r['latency_s'] for r in by['graphrag']):.1f} |")
    lines += ["", "| # | Vector | GraphRAG |", "| --- | --- | --- |"]
    for v, g in zip(by["vector"], by["graphrag"]):
        lines.append(f"| {v['id']} | {v['correctness']:g} | {g['correctness']:g} |")
    lines += ["", "## Answers", ""]
    for v, g in zip(by["vector"], by["graphrag"]):
        lines += [f"### {v['id']}", "", f"**Vector RAG:** {v['answer']}", "", f"**GraphRAG:** {g['answer']}", ""]
    (ROOT / "n8n" / "n8n_eval.md").write_text("\n".join(lines))
    print("wrote n8n/n8n_eval.md")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
