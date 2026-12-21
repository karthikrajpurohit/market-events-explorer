"""V2.0 tab: how embedding model and chunk size change the four RAG builds (Python and n8n, GraphRAG and vector).

Reads eval/grid_results.json (python -m eval.embed_chunk_grid) and n8n/n8n_grid_results.json
(python n8n/run_n8n_grid.py). Nothing here calls a model.
"""
import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
PY = ROOT / "eval" / "grid_results.json"
N8N = ROOT / "n8n" / "n8n_grid_results.json"
QS = ROOT / "eval" / "questions.json"

# Fixed order and categorical slots 1-4: a system keeps its color whatever is filtered.
SYSTEMS = {"langchain_vector": ("LangChain vector RAG", "#257de0"),
           "langgraph_graphrag": ("LangGraph GraphRAG", "#f47230"),
           "n8n_vector": ("n8n vector RAG", "#00b894"),
           "n8n_graphrag": ("n8n GraphRAG", "#f2a600")}
SEQ = [[0, "#cce3fd"], [0.5, "#519ced"], [1, "#0f4a96"]]          # one hue, light -> dark
SHORT = {"openai/text-embedding-3-small": "OpenAI 3-small", "openai/text-embedding-3-large": "OpenAI 3-large",
         "google/gemini-embedding-001": "Gemini embedding-001", "baai/bge-m3": "BGE-M3 (open source)"}
BASELINE = ("openai/text-embedding-3-small", 900)


@st.cache_data
def _load():
    rows, answers = [], []
    py = json.loads(PY.read_text()) if PY.exists() else {"configs": []}
    n8 = json.loads(N8N.read_text()) if N8N.exists() else {"configs": []}
    for c in py["configs"]:
        base = {"model": c["embed_model"], "chunk": c["chunk_size"], "overlap": c["chunk_overlap"], "n_chunks": c["n_chunks"]}
        rows.append({**base, "system": "retrieval_dense", "score": c["retrieval"]["dense"]["hit@6"], "mrr": c["retrieval"]["dense"]["mrr"]})
        rows.append({**base, "system": "retrieval_hybrid", "score": c["retrieval"]["hybrid"]["hit@6"], "mrr": c["retrieval"]["hybrid"]["mrr"]})
        for key, mode in (("langchain_vector", "vector"), ("langgraph_graphrag", "graphrag")):
            if key in c:
                rows.append({**base, "system": key, "score": c[key]["correctness"], "latency": c[key]["latency_s"],
                             "faithfulness": c[key]["faithfulness"], "evidence": c[key]["evidence_recall"]})
                answers += [{**base, "system": key, **{k: r[k] for k in ("id", "answer", "correctness", "judge_note")}}
                            for r in c["rows"] if r["mode"] == mode]
    for c in n8["configs"]:
        base = {"model": c["embed_model"], "chunk": c["chunk_size"], "overlap": c["chunk_overlap"]}
        for key, mode in (("n8n_vector", "vector"), ("n8n_graphrag", "graphrag")):
            rows.append({**base, "system": key, "score": c[key]["correctness"], "latency": c[key]["latency_s"]})
            answers += [{**base, "system": key, **{k: r[k] for k in ("id", "answer", "correctness", "judge_note")}}
                        for r in c["rows"] if r["mode"] == mode]
    meta = {"answer_model": py.get("answer_model", "openai/gpt-4.1-mini"), "n_rq": py.get("n_retrieval_questions", 40)}
    reps = py.get("baseline_repeats") or []
    if reps:
        c0 = next((c for c in py["configs"] if (c["embed_model"], c["chunk_size"]) == BASELINE), None)
        runs = ([c0] if c0 else []) + reps
        meta["noise"] = "; ".join(
            f"{SYSTEMS[k][0]} " + ", ".join(f"{r[k]['correctness']:.0%}" for r in runs)
            for k in ("langchain_vector", "langgraph_graphrag"))
    return pd.DataFrame(rows), pd.DataFrame(answers), meta


def _heatmap(df, title, key, fmt=".0%"):
    models = [m for m in SHORT if m in set(df.model)]
    chunks = sorted(df.chunk.unique())
    z = [[df[(df.model == m) & (df.chunk == c)].score.mean() for c in chunks] for m in models]
    text = [[("" if pd.isna(v) else f"{v:{fmt}}") + (" ★" if (m, c) == BASELINE else "") for v, c in zip(row, chunks)]
            for row, m in zip(z, models)]
    fig = go.Figure(go.Heatmap(z=z, x=[f"{c} chars" for c in chunks], y=[SHORT[m] for m in models], zmin=0, zmax=1,
                               colorscale=SEQ, text=text, texttemplate="%{text}", xgap=2, ygap=2, showscale=False,
                               hovertemplate="%{y}<br>chunk %{x}<br>score %{z:.0%}<extra></extra>"))
    fig.update_layout(title=dict(text=title, font=dict(size=14)), height=260, margin=dict(l=10, r=10, t=40, b=10),
                      plot_bgcolor="white", yaxis=dict(autorange="reversed"))
    st.plotly_chart(fig, use_container_width=True, key=key)


def render():
    st.subheader("Which embedding model and chunk size work best?")
    df, ans, meta = _load()
    if df.empty:
        st.info("No experiment results yet. Run `python -m eval.embed_chunk_grid` and `python n8n/run_n8n_grid.py`.")
        return
    systems = [s for s in SYSTEMS if s in set(df.system)]
    st.caption(f"The same 4 embedding models × 3 chunk sizes run through all four builds: LangChain vector RAG, "
               f"LangGraph GraphRAG, and the n8n versions of both. Each build answers the 10 evaluation questions "
               f"with `{meta['answer_model']}`, and a GPT-4.1 judge grades them against answers computed from the "
               f"database. The Python retriever is also tested alone on {meta['n_rq']} extra questions. "
               "★ marks the setup V2.0 ships with (OpenAI 3-small, 900 characters).")

    # ---- best setup per build vs the shipped one
    cols = st.columns(len(systems))
    for col, s in zip(cols, systems):
        d = df[df.system == s]
        d = d.assign(is_base=(d.model == BASELINE[0]) & (d.chunk == BASELINE[1]))
        best = d.sort_values(["score", "is_base", "latency"], ascending=[False, False, True]).iloc[0]
        base = d[(d.model == BASELINE[0]) & (d.chunk == BASELINE[1])].score
        delta = f"{(best.score - base.iloc[0]) * 100:+.0f} pts vs ★" if len(base) else None
        col.metric(SYSTEMS[s][0], f"{best.score:.0%}", delta, help=f"Best: {SHORT[best.model]}, {best.chunk} characters")
        col.caption(f"Best: {SHORT[best.model]}, {best.chunk} chars")

    # ---- heatmaps
    view = st.radio("Show", ["Answer correctness (10 questions)", "Retrieval alone (right source in top 6)"],
                    horizontal=True, key="emb_view")
    if view.startswith("Answer"):
        grid = st.columns(2)
        for i, s in enumerate(systems):
            with grid[i % 2]:
                _heatmap(df[df.system == s], SYSTEMS[s][0], f"hm_{s}")
    else:
        grid = st.columns(2)
        with grid[0]:
            _heatmap(df[df.system == "retrieval_dense"], "Dense search only (what n8n uses)", "hm_dense")
        with grid[1]:
            _heatmap(df[df.system == "retrieval_hybrid"], "Dense + keyword search (the Python retriever)", "hm_hybrid")
        st.caption(f"{meta['n_rq']} questions written from random source documents (news days, asset moves, sector "
                   "reactions, Fed meetings, earnings calendars), with dates in plain words. A hit means a chunk "
                   "of that source document came back in the top 6.")

    # ---- averages: does the model or the chunk size matter more?
    by = st.radio("Average over", ["Chunk size", "Embedding model"], horizontal=True, key="emb_by")
    dim = "chunk" if by == "Chunk size" else "model"
    other = "embedding models" if dim == "chunk" else "chunk sizes"
    levels = sorted(df[dim].unique()) if dim == "chunk" else [m for m in SHORT if m in set(df.model)]
    fig = go.Figure()
    for s in systems:
        d = df[df.system == s].groupby(dim).score.mean()
        fig.add_bar(name=SYSTEMS[s][0], marker_color=SYSTEMS[s][1], marker_line=dict(color="white", width=2),
                    x=[f"{l} chars" if dim == "chunk" else SHORT[l] for l in levels], y=[d.get(l) for l in levels],
                    hovertemplate="%{fullData.name}<br>%{x}: %{y:.0%}<extra></extra>")
    fig.update_layout(barmode="group", height=360, yaxis=dict(tickformat=".0%", range=[0, 1], gridcolor="#e7e7e7"),
                      plot_bgcolor="white", legend=dict(orientation="h", y=-0.15, x=0), margin=dict(l=10, r=10, t=40, b=10),
                      title=dict(text=f"Correctness by {by.lower()}, averaged over the {other}", font=dict(size=14)))
    st.plotly_chart(fig, use_container_width=True, key="emb_bars")

    # ---- findings, computed from the results
    st.markdown("**What the results say**")
    st.markdown(_findings(df, systems, meta.get("noise")))

    # ---- drill down
    with st.expander("Compare the four answers for one question and one setup"):
        if not ans.empty:
            qs = {q["id"]: q for q in json.loads(QS.read_text())}
            c1, c2, c3 = st.columns([2, 1, 3])
            model = c1.selectbox("Embedding model", [m for m in SHORT if m in set(ans.model)], format_func=SHORT.get, key="emb_m")
            chunk = c2.selectbox("Chunk size", sorted(ans.chunk.unique()), index=1, key="emb_c")
            qid = c3.selectbox("Question", list(qs), format_func=lambda i: f"{i}. {qs[i]['question']}", key="emb_q")
            st.markdown(f"**Gold answer:** {qs[qid]['gold']}")
            sel = ans[(ans.model == model) & (ans.chunk == chunk) & (ans.id == qid)]
            for s in systems:
                r = sel[sel.system == s]
                if len(r):
                    r = r.iloc[0]
                    st.markdown(f"**{SYSTEMS[s][0]}**, judged {r.correctness:g}: {r.answer}")
                    st.caption(f"Judge: {r.judge_note}")
    with st.expander("Table view"):
        t = df[df.system.isin(systems + ["retrieval_dense", "retrieval_hybrid"])].copy()
        t["system"] = t.system.map(lambda s: SYSTEMS.get(s, (s.replace("_", " "),))[0])
        t["model"] = t.model.map(SHORT)
        cols = [c for c in ("system", "model", "chunk", "overlap", "n_chunks", "score", "faithfulness", "evidence", "latency") if c in t]
        st.dataframe(t[cols].rename(columns={"score": "correctness / hit@6", "latency": "latency (s)"}),
                     hide_index=True, use_container_width=True,
                     column_config={c: st.column_config.NumberColumn(format="percent") for c in ("correctness / hit@6", "faithfulness", "evidence")})


def _findings(df, systems, noise) -> str:
    out = []
    for s in systems:
        d = df[df.system == s]
        by_chunk = d.groupby("chunk").score.mean()
        by_model = d.groupby("model").score.mean()
        out.append(f"- **{SYSTEMS[s][0]}**: {d.score.min():.0%} to {d.score.max():.0%} across the {len(d)} setups. "
                   f"Chunk size moves the average by {(by_chunk.max() - by_chunk.min()) * 100:.0f} points "
                   f"(best {by_chunk.idxmax()} characters); the embedding model by "
                   f"{(by_model.max() - by_model.min()) * 100:.0f} points (best {SHORT[by_model.idxmax()]}).")
    for g, v in (("langgraph_graphrag", "langchain_vector"), ("n8n_graphrag", "n8n_vector")):
        if g in systems and v in systems:
            a = df[df.system == g].set_index(["model", "chunk"]).score
            b = df[df.system == v].set_index(["model", "chunk"]).score
            both = a.index.intersection(b.index)
            wins = int((a[both] > b[both]).sum())
            out.append(f"- {SYSTEMS[g][0]} beats {SYSTEMS[v][0]} in {wins} of {len(both)} setups, by "
                       f"{(a[both].mean() - b[both].mean()) * 100:.0f} points on average. Its graph queries "
                       "answer the counting and linking questions, and no embedding or chunking change touches them.")
    if "retrieval_hybrid" in set(df.system):
        h, d = df[df.system == "retrieval_hybrid"], df[df.system == "retrieval_dense"]
        best = d.groupby("model").mrr.mean()
        out.append(f"- Retrieval alone: {SHORT[best.idxmax()]} ranks the right source highest (mean reciprocal rank "
                   f"{best.max():.2f} vs {best.min():.2f} for the weakest). On these plain-language questions, dense "
                   f"search alone finds the source {d.score.mean():.0%} of the time and dense + keyword "
                   f"{h.score.mean():.0%}: keyword search helps when a question names an exact date or ticker, "
                   "and adds noise when it doesn't.")
    if noise:
        out.append(f"- Noise: re-running the shipped setup gave {noise}. On 10 questions one answer is worth 5 to 10 "
                   "points, so gaps smaller than that are within noise.")
    return "\n".join(out)
