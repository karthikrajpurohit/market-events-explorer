"""Embedding model x chunk size experiment for the two n8n chat workflows (GraphRAG and vector RAG).

Runs against a local n8n with the public API enabled and a local Neo4j:

    N8N_URL=http://localhost:5678 N8N_API_KEY=... NEO4J_URL=http://localhost:7474/db/neo4j/query/v2 \
    NEO4J_USER=neo4j NEO4J_PASSWORD=... OPENROUTER_API_KEY=... python n8n/run_n8n_grid.py

It imports workflows 1-4 from n8n/workflows/, swaps the manual triggers of workflows 1 and 2 for webhooks
so they can be started from here, loads the graph once, then for every (embedding model, chunk size):
re-ingests the text with that splitter and model, points both chat workflows at the same model, asks the
10 evaluation questions to each and grades them with the judge from eval/run_eval.py.
Results go to n8n/n8n_grid_results.json (read by the Streamlit "Embedding & chunking" tab).
"""
import copy
import json
import os
import statistics
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from eval.embed_chunk_grid import CHUNKINGS, EMBED_MODELS, patient_judge  # noqa: E402
from eval.run_eval import NOT_FOUND  # noqa: E402

N8N = os.environ.get("N8N_URL", "http://localhost:5678")
H = {"X-N8N-API-KEY": os.environ.get("N8N_API_KEY", ""), "content-type": "application/json"}
WF = ROOT / "n8n" / "workflows"
OUT = ROOT / "n8n" / "n8n_grid_results.json"


def api(method, path, **kw):
    r = requests.request(method, f"{N8N}/api/v1{path}", headers=H, timeout=60, **kw)
    if r.status_code >= 400:
        raise RuntimeError(f"{method} {path} -> {r.status_code}: {r.text[:400]}")
    return r.json() if r.text else {}


def credentials():
    specs = [("Neo4j Aura", "httpBasicAuth", {"user": os.environ["NEO4J_USER"], "password": os.environ["NEO4J_PASSWORD"]}),
             ("OpenRouter", "openRouterApi", {"apiKey": os.environ["OPENROUTER_API_KEY"]}),
             ("OpenRouter (embeddings)", "openAiApi", {"apiKey": os.environ["OPENROUTER_API_KEY"],
                                                       "url": "https://openrouter.ai/api/v1", "header": False})]
    return {name: api("POST", "/credentials", json={"name": name, "type": t, "data": d})["id"] for name, t, d in specs}


def load(name, cred_ids):
    w = json.loads((WF / name).read_text())
    for n in w["nodes"]:
        for c in n.get("credentials", {}).values():
            c["id"] = cred_ids[c["name"]]
        if n["name"] == "Settings":
            for a in n["parameters"]["assignments"]["assignments"]:
                if a["name"] == "neo4j_url":
                    a["value"] = os.environ.get("NEO4J_URL", "http://localhost:7474/db/neo4j/query/v2")
    return w


def webhook_trigger(w, path):
    """Replace the manual Start trigger with a webhook that answers when the last node finishes."""
    for n in w["nodes"]:
        if n["name"] == "Start":
            n.update(type="n8n-nodes-base.webhook", typeVersion=2, webhookId=str(uuid.uuid4()),
                     parameters={"httpMethod": "POST", "path": path, "responseMode": "lastNode", "options": {}})
    return w


def configure(w, model=None, size=None, overlap=None):
    w = copy.deepcopy(w)
    for n in w["nodes"]:
        if n["type"].endswith("embeddingsOpenAi") and model:
            n["parameters"]["model"] = model
        if n["type"].endswith("textSplitterRecursiveCharacterTextSplitter") and size:
            n["parameters"].update(chunkSize=size, chunkOverlap=overlap)
    return w


def put(wid, w):
    try:
        api("POST", f"/workflows/{wid}/deactivate")
    except RuntimeError:
        pass
    body = {k: w[k] for k in ("name", "nodes", "connections", "settings")}
    api("PUT", f"/workflows/{wid}", json=body)
    api("POST", f"/workflows/{wid}/activate")


def create(w):
    body = {k: w[k] for k in ("name", "nodes", "connections", "settings")}
    wid = api("POST", "/workflows", json=body)["id"]
    api("POST", f"/workflows/{wid}/activate")
    return wid


def chat_url(wid):
    w = api("GET", f"/workflows/{wid}")
    trig = next(n for n in w["nodes"] if n["type"].endswith("chatTrigger"))
    return f"{N8N}/webhook/{trig['webhookId']}/chat"


def ask(url, question):
    t0 = time.time()
    for attempt in range(4):
        try:
            r = requests.post(url, json={"action": "sendMessage", "sessionId": str(uuid.uuid4()), "chatInput": question}, timeout=240)
            r.raise_for_status()
            out = r.json().get("output", r.text)
            if "429" in out or "rate limit" in out.lower():
                raise RuntimeError(out)
            return out, round(time.time() - t0, 1)
        except Exception as e:
            if attempt == 3:
                return f"ERROR: {e}", round(time.time() - t0, 1)
            time.sleep(20)


def main():
    qs = json.loads((ROOT / "eval" / "questions.json").read_text())
    cred = credentials()
    w1 = webhook_trigger(load("1_load_graph.json", cred), "grid-load-graph")
    w2 = webhook_trigger(load("2_ingest_text.json", cred), "grid-ingest")
    w3, w4 = load("3_graphrag_chat.json", cred), load("4_vector_rag_chat.json", cred)
    for n in w3["nodes"] + w4["nodes"]:
        if n["type"].endswith("chatTrigger"):
            n["webhookId"] = str(uuid.uuid4())
    create(w1)
    time.sleep(5)
    r = requests.post(f"{N8N}/webhook/grid-load-graph", timeout=600)
    print("graph loaded:", r.status_code, r.text[:200], flush=True)
    ids = {"w2": create(w2), "w3": create(w3), "w4": create(w4)}
    urls = {"graphrag": chat_url(ids["w3"]), "vector": chat_url(ids["w4"])}
    print(urls, flush=True)

    results = json.loads(OUT.read_text())["configs"] if OUT.exists() else []
    done = {(c["embed_model"], c["chunk_size"]) for c in results}
    for model in EMBED_MODELS:
        for size, overlap in CHUNKINGS:
            if (model, size) in done:
                continue
            put(ids["w2"], configure(w2, model, size, overlap))
            put(ids["w3"], configure(w3, model))
            put(ids["w4"], configure(w4, model))
            t0 = time.time()
            r = requests.post(f"{N8N}/webhook/grid-ingest", timeout=1800)
            ingest_s = round(time.time() - t0, 1)
            if r.status_code >= 400:
                print("ingest failed", model, size, r.text[:300], flush=True)
                continue

            def one(job):
                q, mode = job
                answer, secs = ask(urls[mode], q["question"])
                v = patient_judge(q["question"], q["gold"], "(not available: graded on correctness only)", answer)
                return {"id": q["id"], "mode": mode, "answer": answer, "correctness": v.correctness,
                        "judge_note": v.note, "latency_s": secs, "refused": NOT_FOUND.lower()[:30] in answer.lower()}
            with ThreadPoolExecutor(3) as ex:
                rows = list(ex.map(one, [(q, m) for q in qs for m in ("vector", "graphrag")]))
            summ = {m: {"correctness": statistics.mean(r["correctness"] for r in rows if r["mode"] == m),
                        "latency_s": statistics.mean(r["latency_s"] for r in rows if r["mode"] == m),
                        "refusals": sum(r["refused"] for r in rows if r["mode"] == m)} for m in ("vector", "graphrag")}
            results.append({"embed_model": model, "chunk_size": size, "chunk_overlap": overlap, "ingest_s": ingest_s,
                            "n8n_vector": summ["vector"], "n8n_graphrag": summ["graphrag"], "rows": rows})
            OUT.write_text(json.dumps({"configs": results}, indent=1))
            print(f"{model:32s} {size:5d} ingest={ingest_s}s vector={summ['vector']['correctness']:.0%} "
                  f"graphrag={summ['graphrag']['correctness']:.0%}", flush=True)


if __name__ == "__main__":
    main()
