"""V2.0 tab: ask questions in plain English, answered by GraphRAG (graph + text) or the vector RAG baseline."""
import math

import networkx as nx
import plotly.graph_objects as go
import streamlit as st

EXAMPLES = [
    "Which sectors did best and worst versus the S&P 500 on Fed rate-hike days?",
    "Why did Ethereum fall about 10% on 2024-08-05?",
    "Which big-move event days came within 5 trading days after a Fed rate cut?",
    "On 2024-12-18 the S&P 500 fell 2.9%. Was there a Fed decision, and which sectors held up best?",
    "Which Technology companies reported earnings near a big-move day in 2024?",
]
TYPE_COLORS = {"FedDecision": "#ec4647", "EventDay": "#257de0", "AssetMove": "#5aa9f0", "Sector": "#00b894",
               "Company": "#7bd389", "Asset": "#f47230", "EarningsReport": "#b08ee0", "Headline": "#a0a0a0",
               "Category": "#555555", "Flag": "#e0b000"}


def _has_key() -> bool:
    try:
        from graphrag.config import api_key
        api_key()
        return True
    except Exception:
        return False


@st.cache_resource
def _graph():
    from graphrag.kg import get_graph, stats
    g = get_graph()
    return g, stats(g)


def _subgraph_figure(g, facts):
    """Draw the graph neighbourhood of the nodes the answer used."""
    seeds = set()
    for f in facts:
        for part in str(f["id"]).replace("->", ",").replace("|", ",").split(","):
            if part in g:
                seeds.add(part)
    if not seeds:
        return None
    nodes = set(seeds)
    for n in list(seeds)[:12]:
        nb = [v for v in nx.all_neighbors(g, n) if g.nodes[v]["type"] not in ("Headline", "EarningsReport")]
        nodes.update(nb[:6])
    sub = nx.Graph(g.subgraph(nodes))
    pos = nx.spring_layout(sub, seed=7, k=1.2 / math.sqrt(max(len(sub), 1)))
    ex, ey = [], []
    for u, v in sub.edges():
        ex += [pos[u][0], pos[v][0], None]
        ey += [pos[u][1], pos[v][1], None]
    fig = go.Figure(go.Scatter(x=ex, y=ey, mode="lines", line=dict(color="#d0d0d0", width=1), hoverinfo="skip"))
    for t in sorted({sub.nodes[n]["type"] for n in sub}):
        ns = [n for n in sub if sub.nodes[n]["type"] == t]
        fig.add_trace(go.Scatter(
            x=[pos[n][0] for n in ns], y=[pos[n][1] for n in ns], mode="markers+text", name=t,
            text=[n.split(":", 1)[1][:18] for n in ns], textposition="top center", textfont=dict(size=9),
            marker=dict(size=[16 if n in seeds else 9 for n in ns], color=TYPE_COLORS.get(t, "#888")),
            hovertext=[n for n in ns], hoverinfo="text"))
    fig.update_layout(height=420, margin=dict(l=0, r=0, t=10, b=0), xaxis=dict(visible=False),
                      yaxis=dict(visible=False), legend=dict(orientation="h"), plot_bgcolor="white")
    return fig


def _show_answer(res, g, key):
    st.markdown(res["answer"])
    route = {"graph": "knowledge graph", "text": "text index", "both": "graph + text"}.get(res.get("route"), "text index")
    t = res.get("timings", {})
    st.caption(f"Answered from the **{route}** in {res['latency_s']:.1f}s"
               + (f" · router: {res.get('route_reason')}" if res.get("route_reason") else "")
               + (f" · graph queries: {', '.join(c['tool'] for c in res['tool_calls'])}" if res.get("tool_calls") else ""))
    cites = res.get("citations") or []
    if cites:
        with st.expander(f"Sources ({len(cites)})", expanded=False):
            for c in cites:
                if c["kind"] == "graph":
                    st.markdown(f"**[{c['ref']}] graph** `{c['id'][:80]}`: {c['text']}")
                else:
                    link = f" [open article]({c['url']})" if c.get("url") else ""
                    st.markdown(f"**[{c['ref']}] {c['title']}** `{c['id']}`{link}")
                    st.caption(c["text"][:700])
    if res.get("graph_facts"):
        fig = _subgraph_figure(g, res["graph_facts"])
        if fig is not None:
            with st.expander("Graph neighbourhood used for this answer"):
                st.plotly_chart(fig, use_container_width=True, key=f"sub_{key}")


def render():
    st.subheader("Ask the data: GraphRAG over market events (V2.0)")
    st.caption("Ask in plain English. A LangGraph agent decides whether the answer lives in the **knowledge graph** "
               "(companies, sectors, event days, Fed decisions, earnings, causation flags) or in the **text index** "
               "(headlines and notes, searched with dense + keyword retrieval), then answers with citations, "
               "or says it couldn't find it.")
    g, s = _graph()
    c1, c2, c3 = st.columns(3)
    c1.metric("Graph nodes", f"{s['nodes']:,}")
    c2.metric("Graph links", f"{s['edges']:,}")
    c3.metric("Node types", len(s["node_types"]))
    with st.expander("What's in the graph"):
        st.write({"nodes": s["node_types"], "links": s["edge_types"]})

    if not _has_key():
        st.info("Add an OpenRouter API key to use this tab: set `OPENROUTER_API_KEY` as an environment variable, "
                "or in `.streamlit/secrets.toml` (on Streamlit Cloud: app settings → Secrets).")
        return

    mode = st.radio("Answer with", ["GraphRAG (graph + text)", "Vector RAG only", "Compare both"], horizontal=True,
                    key="rag_mode")
    st.caption("Try: " + " · ".join(f"*{e}*" for e in EXAMPLES[:3]))
    pick = st.selectbox("Example questions", ["(type your own below)"] + EXAMPLES, key="rag_example")
    hist = st.session_state.setdefault("rag_history", [])
    question = st.chat_input("Ask about a market move, a sector, the Fed or earnings", key="rag_q")
    if not question and pick != "(type your own below)" and st.button("Ask this example", key="rag_go"):
        question = pick
    if question:
        from graphrag.agent import ask
        modes = {"GraphRAG (graph + text)": ["graphrag"], "Vector RAG only": ["vector"],
                 "Compare both": ["graphrag", "vector"]}[mode]
        with st.spinner("Retrieving and answering..."):
            try:
                hist.append({"q": question, "results": {m: ask(question, m) for m in modes}})
            except Exception as e:
                # Walk to the root exception: "Connection error." alone hides the real reason
                # (certificate, proxy, a bad character in the API key...).
                root, seen = e, set()
                while (root.__cause__ or root.__context__) and id(root) not in seen:
                    seen.add(id(root))
                    root = root.__cause__ or root.__context__
                st.error(f"The model call failed: {e}" + (f" (root cause: {type(root).__name__}: {root})" if root is not e else ""))
    for i, turn in enumerate(reversed(hist)):
        with st.chat_message("user"):
            st.write(turn["q"])
        with st.chat_message("assistant"):
            res = turn["results"]
            if len(res) == 1:
                _show_answer(next(iter(res.values())), g, f"{i}")
            else:
                a, b = st.columns(2)
                with a:
                    st.markdown("**GraphRAG**")
                    _show_answer(res["graphrag"], g, f"{i}g")
                with b:
                    st.markdown("**Vector RAG**")
                    _show_answer(res["vector"], g, f"{i}v")
