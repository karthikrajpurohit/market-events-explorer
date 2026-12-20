"""LangGraph flow: route a question to the knowledge graph, the text index, or both, then answer with citations.

    START -> route -> {graph | text | both} -> generate -> END

* route     : the LLM picks where the answer lives (structured output).
* graph     : the LLM calls typed graph queries (tool calling over networkx) for up to 3 rounds.
* text      : hybrid dense + BM25 retrieval over the Chroma index.
* generate  : answers only from the numbered context, cites [G#] graph facts and [D#] text chunks,
              and refuses with a fixed "not found" message when the context does not cover the question.

`mode="vector"` runs the plain vector RAG baseline (text retrieval -> generate) used in the comparison.
"""
import json
import re
import time
from typing import Literal, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from . import kg
from .config import get_llm
from .vector_store import hybrid_search

NOT_FOUND = "I couldn't find this in the market events data."
MAX_TOOL_ROUNDS = 3

ROUTER_PROMPT = """You route questions about a market-events dataset (Dec 2022 - Dec 2026) to the right store.

The KNOWLEDGE GRAPH holds structured links: 4 assets (S&P 500, Bitcoin, Ethereum, Gold), 11 S&P sectors,
55 companies (top-5 holdings per sector ETF) and their earnings dates, 121 big-move event days with news
category, 174 asset moves with causation flags, 13 Fed rate decisions with asset and sector reactions,
and which Fed decisions or earnings reports came near which event days.
The TEXT INDEX holds news headlines (with URLs) per event day and written notes on each move, sector
reaction, Fed decision and company earnings calendar.

Choose:
- "graph" for counting, ranking, aggregating, filtering or multi-hop questions (which sectors / how many /
  list every / after each Fed hike / which companies reported near ...).
- "text" for "why did X move on <date>", what the news said, or wording/headline questions.
- "both" when it needs structured facts AND the news explanation, or when unsure."""

GRAPH_PROMPT = """Answer-gathering step. Call the graph query tools needed to collect facts for the question.
Dates are YYYY-MM-DD. Assets: S&P 500, Bitcoin, Ethereum, Gold. Categories: Federal government policy,
Court or litigation outcome, World event, Other public event. Call several tools if the question has several
parts. Do not answer the question yourself; stop calling tools once you have the facts."""

ANSWER_PROMPT = """You answer questions about market moves using ONLY the numbered context below.
Rules:
1. Every factual sentence ends with citations like [G2] or [D1][D3]. Cite only ids that appear in the context.
2. Use exact numbers and dates from the context; do not compute new statistics unless the arithmetic is shown.
3. If the context does not contain the answer, reply exactly: "{not_found}" and nothing else.
   If it answers only part, answer that part and say what is missing.
4. Same-day news shows correlation, not proven cause: say "coincided with" or "headlines point to",
   not "caused", unless the context says so.
5. Be concise: 2-6 sentences, or a short list for rankings.

Context:
{context}"""


class Route(BaseModel):
    route: Literal["graph", "text", "both"] = Field(description="Where the answer most likely lives.")
    reason: str = Field(description="One short sentence.")


class State(TypedDict, total=False):
    question: str
    mode: str
    route: str
    route_reason: str
    graph_facts: list
    tool_calls: list
    docs: list
    answer: str
    citations: list
    found: bool
    timings: dict


def _tools():
    return [StructuredTool.from_function(f) for f in kg.GRAPH_TOOLS]


def route_node(state: State) -> State:
    t0 = time.time()
    r = get_llm().with_structured_output(Route).invoke(
        [SystemMessage(ROUTER_PROMPT), HumanMessage(state["question"])])
    return {"route": r.route, "route_reason": r.reason, "timings": {**state.get("timings", {}), "route": time.time() - t0}}


def graph_node(state: State) -> State:
    t0 = time.time()
    tools = {t.name: t for t in _tools()}
    llm = get_llm().bind_tools(list(tools.values()))
    msgs = [SystemMessage(GRAPH_PROMPT), HumanMessage(state["question"])]
    facts, calls = [], []
    for _ in range(MAX_TOOL_ROUNDS):
        ai = llm.invoke(msgs)
        msgs.append(ai)
        if not ai.tool_calls:
            break
        for tc in ai.tool_calls:
            try:
                out = tools[tc["name"]].invoke(tc["args"])
            except Exception as e:  # bad arguments from the model: report back so it can retry
                out = [{"id": "error", "fact": f"Tool error: {e}"}]
            calls.append({"tool": tc["name"], "args": tc["args"], "n_facts": len(out)})
            facts.extend(x for x in out if x["id"] not in ("none", "error"))
            msgs.append(ToolMessage(json.dumps(out)[:6000], tool_call_id=tc["id"]))
    seen, uniq = set(), []
    for f in facts:
        if f["fact"] not in seen:
            seen.add(f["fact"])
            uniq.append(f)
    return {"graph_facts": uniq[:40], "tool_calls": calls,
            "timings": {**state.get("timings", {}), "graph": time.time() - t0}}


def text_node(state: State) -> State:
    t0 = time.time()
    docs = hybrid_search(state["question"])
    return {"docs": [{"text": d.page_content, **d.metadata} for d in docs],
            "timings": {**state.get("timings", {}), "text": time.time() - t0}}


def both_node(state: State) -> State:
    out = graph_node(state)
    out.update(text_node({**state, **out}))
    return out


def _context(state: State) -> tuple[str, dict]:
    lines, ref = [], {}
    for i, f in enumerate(state.get("graph_facts") or [], 1):
        lines.append(f"[G{i}] {f['fact']}")
        ref[f"G{i}"] = {"kind": "graph", "id": f["id"], "text": f["fact"]}
    for i, d in enumerate(state.get("docs") or [], 1):
        lines.append(f"[D{i}] (source {d['source']}) {d['text']}")
        url = next(iter(re.findall(r"https?://\S+", d["text"])), None)
        ref[f"D{i}"] = {"kind": "text", "id": d["chunk_id"], "title": d["title"], "text": d["text"], "url": url}
    return "\n".join(lines), ref


def generate_node(state: State) -> State:
    t0 = time.time()
    context, ref = _context(state)
    if not context:
        return {"answer": NOT_FOUND, "citations": [], "found": False,
                "timings": {**state.get("timings", {}), "generate": 0.0}}
    msg = get_llm().invoke([SystemMessage(ANSWER_PROMPT.format(not_found=NOT_FOUND, context=context)),
                            HumanMessage(state["question"])])
    answer = msg.content.strip()
    used = sorted(set(re.findall(r"\[([GD]\d+)\]", answer)), key=lambda x: (x[0], int(x[1:])))
    found = NOT_FOUND.lower()[:30] not in answer.lower()
    return {"answer": answer, "citations": [{"ref": u, **ref[u]} for u in used if u in ref], "found": found,
            "timings": {**state.get("timings", {}), "generate": time.time() - t0}}


def _pick(state: State) -> str:
    return state["route"]


def build_app(mode: str = "graphrag"):
    g = StateGraph(State)
    g.add_node("generate", generate_node)
    g.add_node("text", text_node)
    if mode == "vector":
        g.add_edge(START, "text")
    else:
        g.add_node("route", route_node)
        g.add_node("graph", graph_node)
        g.add_node("both", both_node)
        g.add_edge(START, "route")
        g.add_conditional_edges("route", _pick, {"graph": "graph", "text": "text", "both": "both"})
        g.add_edge("graph", "generate")
        g.add_edge("both", "generate")
    g.add_edge("text", "generate")
    g.add_edge("generate", END)
    return g.compile()


_APPS = {}


def ask(question: str, mode: str = "graphrag") -> dict:
    """Run one question. mode is "graphrag" (routed graph + text) or "vector" (text-only baseline)."""
    if mode not in _APPS:
        _APPS[mode] = build_app(mode)
    t0 = time.time()
    out = _APPS[mode].invoke({"question": question, "mode": mode, "timings": {}})
    out["latency_s"] = round(time.time() - t0, 2)
    if mode == "vector":
        out["route"] = "text"
    return out


if __name__ == "__main__":
    import sys
    res = ask(" ".join(sys.argv[2:]), sys.argv[1]) if len(sys.argv) > 2 else ask("Which sectors reacted best to Fed rate hikes?")
    print(json.dumps({k: res.get(k) for k in ("route", "tool_calls", "answer", "citations", "latency_s")}, indent=1, default=str))
