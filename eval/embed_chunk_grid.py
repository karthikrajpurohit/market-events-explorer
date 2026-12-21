"""Embedding model x chunk size experiment for the Python systems (LangChain vector RAG, LangGraph GraphRAG).

For every (embedding model, chunk size) pair this script:
  1. chunks the corpus and embeds it (cached in eval/grid_cache/, not committed),
  2. scores retrieval alone on a 40-question retrieval set (eval/retrieval_questions.json): did the
     right source document come back in the top 6, and at what rank (hit@6, MRR), for dense-only and
     hybrid (dense + BM25, the production retriever),
  3. runs the 10 evaluation questions end to end through vector RAG and GraphRAG with that retriever
     swapped in, and grades them with the same judge as eval/run_eval.py.

Results go to eval/grid_results.json (read by the Streamlit "Embedding & chunking" tab).

    python -m eval.embed_chunk_grid             # everything
    python -m eval.embed_chunk_grid --retrieval # skip the end-to-end runs
"""
import hashlib
import json
import random
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from langchain_core.documents import Document

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from graphrag import agent  # noqa: E402
from graphrag.config import CHAT_MODEL, OPENROUTER_BASE, TOP_K, api_key, get_embeddings  # noqa: E402
from graphrag.corpus import build_documents, chunk_documents  # noqa: E402
from graphrag.vector_store import CANDIDATES, RRF_K, _tokens  # noqa: E402

EMBED_MODELS = ["openai/text-embedding-3-small", "openai/text-embedding-3-large",
                "google/gemini-embedding-001", "baai/bge-m3"]
CHUNKINGS = [(400, 60), (900, 120), (1600, 200)]          # characters: (chunk size, overlap)
BASELINE = ("openai/text-embedding-3-small", 900)          # what V2.0 ships with
CACHE = ROOT / "eval" / "grid_cache"
RQ_PATH = ROOT / "eval" / "retrieval_questions.json"
OUT = ROOT / "eval" / "grid_results.json"


# ------------------------------------------------------------------ retrieval question set
RQ_PROMPT = """Below is one document from a market-events knowledge base. Write ONE question a user might ask
that this document answers and that would be hard to answer from other documents about other days.
Rules: do not copy sentences; paraphrase. Do not write the date in YYYY-MM-DD form: say it the way a person
would ("early August 2024", "the March 2023 Fed meeting"). Return only the question.

DOCUMENT:
{doc}"""


def retrieval_questions(docs: list[Document], n: int = 40) -> list[dict]:
    if RQ_PATH.exists():
        return json.loads(RQ_PATH.read_text())
    from langchain_openai import ChatOpenAI
    llm = ChatOpenAI(model="openai/gpt-4.1-mini", base_url=OPENROUTER_BASE, api_key=api_key(), temperature=0.3)
    quota = {"news": 14, "move": 10, "sectors": 8, "fomc": 4, "earnings": 4}
    rng = random.Random(7)
    picks = []
    for t, k in quota.items():
        pool = [d for d in docs if d.metadata["doc_type"] == t]
        picks += rng.sample(pool, k)
    def make(d):
        q = llm.invoke(RQ_PROMPT.format(doc=d.page_content[:2500])).content.strip()
        return {"question": q, "source": d.metadata["source"], "doc_type": d.metadata["doc_type"]}
    with ThreadPoolExecutor(8) as ex:
        out = list(ex.map(make, picks[:n]))
    RQ_PATH.write_text(json.dumps(out, indent=1))
    return out


# ------------------------------------------------------------------ in-memory index per config
def _embed_cached(model: str, texts: list[str], kind: str) -> np.ndarray:
    CACHE.mkdir(exist_ok=True)
    h = hashlib.sha1(("\x00".join(texts)).encode()).hexdigest()[:12]
    f = CACHE / f"{model.replace('/', '_')}_{kind}_{h}.npy"
    if f.exists():
        return np.load(f)
    emb = get_embeddings(model)
    vecs = []
    for i in range(0, len(texts), 128):
        for attempt in range(4):
            try:
                vecs += emb.embed_documents(texts[i:i + 128])
                break
            except Exception:
                if attempt == 3:
                    raise
                time.sleep(3 * (attempt + 1))
    a = np.asarray(vecs, dtype=np.float32)
    a /= np.linalg.norm(a, axis=1, keepdims=True) + 1e-9
    np.save(f, a)
    return a


class GridIndex:
    """Same retrieval as graphrag/vector_store.py (dense top 20 + BM25 top 20, RRF k=60, top 6), in memory."""

    def __init__(self, model, size, overlap, docs, queries):
        from rank_bm25 import BM25Okapi
        self.model, self.size = model, size
        self.chunks = chunk_documents(docs, size, overlap)
        t0 = time.time()
        self.vecs = _embed_cached(model, [c.page_content for c in self.chunks], f"c{size}")
        self.embed_s = round(time.time() - t0, 1)
        self.qvecs = dict(zip(queries, _embed_cached(model, queries, "q")))
        self.bm25 = BM25Okapi([_tokens(c.page_content) for c in self.chunks])

    def dense(self, q, k=CANDIDATES):
        sims = self.vecs @ self.qvecs[q]
        order = np.argsort(-sims)[:k]
        return [(int(i), float(sims[i])) for i in order]

    def bm25_rank(self, q, k=CANDIDATES):
        s = self.bm25.get_scores(_tokens(q))
        return [int(i) for i in np.argsort(-s)[:k] if s[i] > 0]

    def hybrid_ids(self, q, k=TOP_K):
        fused = {}
        for r, (i, _) in enumerate(self.dense(q)):
            fused[i] = fused.get(i, 0) + 1 / (RRF_K + r + 1)
        for r, i in enumerate(self.bm25_rank(q)):
            fused[i] = fused.get(i, 0) + 1 / (RRF_K + r + 1)
        return sorted(fused, key=lambda i: -fused[i])[:k]

    def hybrid_search(self, q, k=TOP_K):
        return [Document(page_content=self.chunks[i].page_content, metadata=dict(self.chunks[i].metadata))
                for i in self.hybrid_ids(q, k)]


def retrieval_scores(ix: GridIndex, rqs: list[dict]) -> dict:
    out = {}
    for name, ranker in (("dense", lambda q: [i for i, _ in ix.dense(q, TOP_K)]), ("hybrid", ix.hybrid_ids)):
        hits, rr = [], []
        for r in rqs:
            srcs = [ix.chunks[i].metadata["source"] for i in ranker(r["question"])]
            rank = srcs.index(r["source"]) + 1 if r["source"] in srcs else None
            hits.append(1.0 if rank else 0.0)
            rr.append(1 / rank if rank else 0.0)
        out[name] = {"hit@6": statistics.mean(hits), "mrr": statistics.mean(rr)}
    return out


# ------------------------------------------------------------------ end-to-end on the 10 eval questions
def _patient_llm(temperature: float = 0.0):
    # New OpenRouter accounts are limited to 20 requests a minute per model: retry 429s with backoff.
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(model=CHAT_MODEL, base_url=OPENROUTER_BASE, api_key=api_key(), temperature=temperature,
                      timeout=90, max_retries=10, max_tokens=1200)


def patient_judge(*args):
    from eval.run_eval import judge
    for attempt in range(10):
        try:
            return judge(*args)
        except Exception as e:
            if "429" not in str(e) or attempt == 9:
                raise
            time.sleep(10 + 5 * attempt)


def end_to_end(ix: GridIndex, qs: list[dict]) -> list[dict]:
    from eval.run_eval import NOT_FOUND, context_text, evidence_hit
    judge = patient_judge
    agent.hybrid_search = ix.hybrid_search          # swap the retriever used by the LangGraph text node
    agent.get_llm = _patient_llm

    def one(job):
        q, mode = job
        t0 = time.time()
        try:
            res = agent.ask(q["question"], mode)
        except Exception as e:
            res = {"answer": f"ERROR: {e}", "latency_s": round(time.time() - t0, 2)}
        v = judge(q["question"], q["gold"], context_text(res), res["answer"])
        return {"id": q["id"], "mode": mode, "route": res.get("route"), "answer": res["answer"],
                "correctness": v.correctness, "faithfulness": v.faithfulness, "judge_note": v.note,
                "evidence_hit": evidence_hit(res, q["evidence"]), "latency_s": res["latency_s"],
                "refused": NOT_FOUND.lower()[:30] in res["answer"].lower()}
    with ThreadPoolExecutor(4) as ex:
        return list(ex.map(one, [(q, m) for q in qs for m in ("vector", "graphrag")]))


def summarize(rows, mode):
    rs = [r for r in rows if r["mode"] == mode]
    ev = [r["evidence_hit"] for r in rs if r["evidence_hit"] is not None]
    return {"correctness": statistics.mean(r["correctness"] for r in rs),
            "faithfulness": statistics.mean(r["faithfulness"] for r in rs),
            "evidence_recall": statistics.mean(ev) if ev else None,
            "latency_s": statistics.mean(r["latency_s"] for r in rs)}


def main(do_e2e=True):
    api_key()
    docs = build_documents()
    rqs = retrieval_questions(docs)
    qs = json.loads((ROOT / "eval" / "questions.json").read_text())
    queries = sorted({r["question"] for r in rqs} | {q["question"] for q in qs})
    prev = json.loads(OUT.read_text()) if OUT.exists() else {"configs": []}
    done = {(c["embed_model"], c["chunk_size"]): c for c in prev["configs"]}
    configs = []
    for model in EMBED_MODELS:
        for size, overlap in CHUNKINGS:
            ix = GridIndex(model, size, overlap, docs, queries)
            c = {"embed_model": model, "chunk_size": size, "chunk_overlap": overlap, "n_chunks": len(ix.chunks),
                 "dims": int(ix.vecs.shape[1]), "retrieval": retrieval_scores(ix, rqs)}
            old = done.get((model, size))
            if do_e2e and not (old and old.get("rows")):
                rows = end_to_end(ix, qs)
                c.update(rows=rows, langchain_vector=summarize(rows, "vector"), langgraph_graphrag=summarize(rows, "graphrag"))
            elif old and old.get("rows"):
                c.update({k: old[k] for k in ("rows", "langchain_vector", "langgraph_graphrag")})
            configs.append(c)
            line = f"{model:32s} {size:5d}  chunks={len(ix.chunks):5d}  hybrid hit@6={c['retrieval']['hybrid']['hit@6']:.0%}"
            if "langchain_vector" in c:
                line += f"  vector={c['langchain_vector']['correctness']:.0%}  graphrag={c['langgraph_graphrag']['correctness']:.0%}"
            print(line, flush=True)
            OUT.write_text(json.dumps({"answer_model": CHAT_MODEL, "baseline": list(BASELINE),
                                       "n_retrieval_questions": len(rqs), "configs": configs + [
                                           v for k, v in done.items() if k not in {(x["embed_model"], x["chunk_size"]) for x in configs}]},
                                      indent=1, default=str))


def repeat_baseline(n=3):
    """Run the shipped setup n more times: the spread is the run-to-run noise of a 10-question eval."""
    docs = build_documents()
    rqs = retrieval_questions(docs)
    qs = json.loads((ROOT / "eval" / "questions.json").read_text())
    queries = sorted({r["question"] for r in rqs} | {q["question"] for q in qs})
    size, overlap = next(c for c in CHUNKINGS if c[0] == BASELINE[1])
    ix = GridIndex(BASELINE[0], size, overlap, docs, queries)
    data = json.loads(OUT.read_text())
    reps = []
    for i in range(n):
        rows = end_to_end(ix, qs)
        reps.append({"langchain_vector": summarize(rows, "vector"), "langgraph_graphrag": summarize(rows, "graphrag")})
        print("repeat", i + 1, {k: round(v["correctness"], 2) for k, v in reps[-1].items()}, flush=True)
    data["baseline_repeats"] = reps
    OUT.write_text(json.dumps(data, indent=1, default=str))


if __name__ == "__main__":
    if "--repeat" in sys.argv:
        repeat_baseline()
    else:
        main(do_e2e="--retrieval" not in sys.argv)
