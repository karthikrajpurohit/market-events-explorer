"""Write the four importable n8n workflow files from the Cypher and prompts in this folder.

    python n8n/build_workflows.py            -> n8n/workflows/*.json
"""
import json
import uuid
from pathlib import Path

from cypher import CONSTRAINT, LOAD_EDGES, LOAD_NODES, RESET, RUN_CYPHER_DESCRIPTION, TOOLS

HERE = Path(__file__).resolve().parent
OUT = HERE / "workflows"
RAW = "https://raw.githubusercontent.com/karthikrajpurohit/market-events-explorer/main/n8n/data"
NEO4J_URL_PLACEHOLDER = "https://YOUR-AURA-HOST.databases.neo4j.io/db/neo4j/query/v2"
CRED_OPENROUTER = {"openRouterApi": {"id": "", "name": "OpenRouter"}}
CRED_EMBED = {"openAiApi": {"id": "", "name": "OpenRouter (embeddings)"}}
CRED_NEO4J = {"httpBasicAuth": {"id": "", "name": "Neo4j Aura"}}
MEMORY_KEY = "market_events"
CHAT_MODEL = "openai/gpt-4.1-mini"
EMBED_MODEL = "openai/text-embedding-3-small"

ROUTING_AND_ANSWER_PROMPT = """You answer questions about a market-events dataset (Dec 2022 - Dec 2026): big moves in the S&P 500, Bitcoin, Ethereum and Gold, the news on those days, 11 S&P 500 sectors, 55 companies and their earnings dates, and 13 Fed rate decisions.

HOW TO RETRIEVE
- Questions that count, rank, average, filter, list every, or link things ("which sectors...", "how many...", "after each Fed hike...", "which companies reported near...") -> use the GRAPH tools.
- "Why did X move on <date>" or "what did the news say" -> use the market_news_search tool (headlines and notes), and event_detail for that date.
- Mixed questions -> use both. Call several tools if the question has several parts.
- Dates are YYYY-MM-DD. Assets: S&P 500, Bitcoin, Ethereum, Gold.

HOW TO ANSWER
1. Use ONLY facts returned by the tools in this conversation. Every factual sentence ends with a citation in square brackets: the graph id it came from (e.g. [fomc:2024-12-18], [sector:Energy], [move:2024-08-05:Ethereum]) or the source of the text chunk (e.g. [news:2024-08-05]).
2. Use exact numbers and dates from the tool results. If a tool returns a count, use it.
3. If the tools do not return the answer, reply exactly: "I couldn't find this in the market events data." and nothing else. If they answer only part, answer that part and say what is missing.
4. Same-day news shows correlation, not proven cause: say "coincided with" or "headlines point to", never "caused".
5. Be concise: 2-6 sentences, or a short list for rankings."""

VECTOR_ONLY_PROMPT = """You answer questions about a market-events dataset (Dec 2022 - Dec 2026) using ONLY the market_news_search tool.
Search it for every question (you may search more than once with different wording).
1. Use ONLY facts in the returned chunks. Every factual sentence ends with the chunk's source in square brackets, e.g. [news:2024-08-05].
2. Use exact numbers and dates from the chunks.
3. If the chunks do not contain the answer, reply exactly: "I couldn't find this in the market events data." and nothing else.
4. Same-day news shows correlation, not proven cause: say "coincided with", never "caused".
5. Be concise: 2-6 sentences, or a short list."""

NEWS_TOOL_DESCRIPTION = ("Semantic search over the market-events text: news headlines (with URLs) for each big-move day, notes on each "
                         "asset move (tone, causation flags, next-day move), sector reactions, Fed decision notes and company earnings "
                         "calendars. Each result carries its source id, e.g. news:2024-08-05. Put dates and asset names in the query.")


def node(name, type_, version, params, pos, creds=None):
    n = {"parameters": params, "id": str(uuid.uuid5(uuid.NAMESPACE_URL, name + type_)), "name": name, "type": type_,
         "typeVersion": version, "position": pos}
    if creds:
        n["credentials"] = creds
    return n


def neo4j_post(name, statement_expr, pos, url_expr):
    """HTTP Request node that sends one Cypher statement to the Neo4j Query API."""
    return node(name, "n8n-nodes-base.httpRequest", 4.2, {
        "method": "POST", "url": url_expr,
        "authentication": "genericCredentialType", "genericAuthType": "httpBasicAuth",
        "sendHeaders": True, "headerParameters": {"parameters": [{"name": "Accept", "value": "application/json"}]},
        "sendBody": True, "specifyBody": "json", "jsonBody": statement_expr, "options": {"timeout": 120000}}, pos, CRED_NEO4J)


def js(s):
    return json.dumps(s)


def workflow(name, nodes, connections):
    return {"name": name, "nodes": nodes, "connections": connections, "settings": {"executionOrder": "v1"}, "pinData": {}}


def main_conn(*names):
    """Chain nodes left to right on their main outputs."""
    return {a: {"main": [[{"node": b, "type": "main", "index": 0}]]} for a, b in zip(names, names[1:])}


# ------------------------------------------------------------------ 1. load the graph into Neo4j
def wf_load_graph():
    url = "={{ $('Settings').first().json.neo4j_url }}"
    nodes = [
        node("Start", "n8n-nodes-base.manualTrigger", 1, {}, [0, 0]),
        node("Settings", "n8n-nodes-base.set", 3.4, {"assignments": {"assignments": [
            {"id": "u1", "name": "neo4j_url", "value": NEO4J_URL_PLACEHOLDER, "type": "string"},
            {"id": "u2", "name": "data_url", "value": RAW, "type": "string"}]}, "options": {}}, [220, 0]),
        neo4j_post("Clear graph", "=" + "{{ " + f"JSON.stringify({{ statement: {js(RESET)} }})" + " }}", [440, 0], url),
        neo4j_post("Create constraint", "=" + "{{ " + f"JSON.stringify({{ statement: {js(CONSTRAINT)} }})" + " }}", [660, 0], url),
        node("Download nodes", "n8n-nodes-base.httpRequest", 4.2, {
            "url": "={{ $('Settings').first().json.data_url }}/graph_nodes.json", "options": {"response": {"response": {"responseFormat": "json"}}}}, [880, 0]),
        neo4j_post("Load nodes", "=" + "{{ " + f"JSON.stringify({{ statement: {js(LOAD_NODES)}, parameters: {{ nodes: $json.nodes }} }})" + " }}", [1100, 0], url),
        node("Download links", "n8n-nodes-base.httpRequest", 4.2, {
            "url": "={{ $('Settings').first().json.data_url }}/graph_edges.json", "options": {"response": {"response": {"responseFormat": "json"}}}}, [1320, 0]),
        neo4j_post("Load links", "=" + "{{ " + f"JSON.stringify({{ statement: {js(LOAD_EDGES)}, parameters: {{ edges: $json.edges }} }})" + " }}", [1540, 0], url),
    ]
    names = [n["name"] for n in nodes]
    return workflow("GraphRAG V2.0 - 1 Load knowledge graph into Neo4j", nodes, main_conn(*names))


# ------------------------------------------------------------------ 2. chunk, embed and store the text
def embeddings(pos):
    return node("Embeddings (OpenRouter)", "@n8n/n8n-nodes-langchain.embeddingsOpenAi", 1.2, {
        "model": f"={EMBED_MODEL}", "options": {"baseURL": "https://openrouter.ai/api/v1", "batchSize": 128}}, pos, CRED_EMBED)


def wf_ingest():
    nodes = [
        node("Start", "n8n-nodes-base.manualTrigger", 1, {}, [0, 0]),
        node("Download documents", "n8n-nodes-base.httpRequest", 4.2, {"url": f"{RAW}/documents.json", "options": {"response": {"response": {"responseFormat": "json"}}}}, [220, 0]),
        node("One item per document", "n8n-nodes-base.splitOut", 1, {"fieldToSplitOut": "documents", "options": {}}, [440, 0]),
        node("Store in vector store", "@n8n/n8n-nodes-langchain.vectorStoreInMemory", 1.4, {
            "mode": "insert", "memoryKey": {"__rl": True, "mode": "list", "value": MEMORY_KEY}, "clearStore": True}, [700, 0]),
        node("Document loader", "@n8n/n8n-nodes-langchain.documentDefaultDataLoader", 1.1, {
            "jsonMode": "expressionData", "jsonData": "={{ $json.text }}", "textSplittingMode": "custom",
            "options": {"metadata": {"metadataValues": [
                {"name": "source", "value": "={{ $json.source }}"}, {"name": "doc_type", "value": "={{ $json.doc_type }}"},
                {"name": "date", "value": "={{ $json.date }}"}, {"name": "title", "value": "={{ $json.title }}"}]}}}, [780, 220]),
        node("Recursive splitter 900/120", "@n8n/n8n-nodes-langchain.textSplitterRecursiveCharacterTextSplitter", 1, {
            "chunkSize": 900, "chunkOverlap": 120, "options": {}}, [860, 420]),
        embeddings([620, 220]),
    ]
    conn = main_conn("Start", "Download documents", "One item per document", "Store in vector store")
    conn["Document loader"] = {"ai_document": [[{"node": "Store in vector store", "type": "ai_document", "index": 0}]]}
    conn["Recursive splitter 900/120"] = {"ai_textSplitter": [[{"node": "Document loader", "type": "ai_textSplitter", "index": 0}]]}
    conn["Embeddings (OpenRouter)"] = {"ai_embedding": [[{"node": "Store in vector store", "type": "ai_embedding", "index": 0}]]}
    return workflow("GraphRAG V2.0 - 2 Chunk, embed and store the text", nodes, conn)


# ------------------------------------------------------------------ 3 + 4. chat workflows
def graph_tool(tool_name, spec, pos):
    params = ", ".join(
        f"{p}: $fromAI({js(p)}, {js(desc)}, {js(kind)})" for p, (kind, desc) in spec["params"].items())
    body = "={{ " + f"JSON.stringify({{ statement: {js(spec['cypher'])}, parameters: {{ {params} }}, accessMode: 'Read' }})" + " }}"
    return node(tool_name, "n8n-nodes-base.httpRequestTool", 4.2, {
        "toolDescription": spec["description"], "method": "POST", "url": "={{ $('Settings').first().json.neo4j_url }}",
        "authentication": "genericCredentialType", "genericAuthType": "httpBasicAuth",
        "sendHeaders": True, "headerParameters": {"parameters": [{"name": "Accept", "value": "application/json"}]},
        "sendBody": True, "specifyBody": "json", "jsonBody": body, "options": {}}, pos, CRED_NEO4J)


def run_cypher_tool(pos):
    body = ("={{ JSON.stringify({ statement: $fromAI('cypher', 'one read-only Cypher query, ending in LIMIT 50', 'string'), accessMode: 'Read' }) }}")
    return node("run_cypher", "n8n-nodes-base.httpRequestTool", 4.2, {
        "toolDescription": RUN_CYPHER_DESCRIPTION, "method": "POST", "url": "={{ $('Settings').first().json.neo4j_url }}",
        "authentication": "genericCredentialType", "genericAuthType": "httpBasicAuth",
        "sendHeaders": True, "headerParameters": {"parameters": [{"name": "Accept", "value": "application/json"}]},
        "sendBody": True, "specifyBody": "json", "jsonBody": body, "options": {}}, pos, CRED_NEO4J)


def chat_workflow(name, title, system_prompt, with_graph):
    nodes = [
        node("When chat message received", "@n8n/n8n-nodes-langchain.chatTrigger", 1.3, {
            "public": True, "mode": "hostedChat",
            "initialMessages": "Ask me why a market moved, or which sectors, events or companies fit a pattern.",
            "options": {"title": title, "subtitle": "Market Events Explorer V2.0", "responseMode": "lastNode"}}, [0, 0]),
        node("Settings", "n8n-nodes-base.set", 3.4, {"assignments": {"assignments": [
            {"id": "u1", "name": "neo4j_url", "value": NEO4J_URL_PLACEHOLDER, "type": "string"}]},
            "includeOtherFields": True, "options": {}}, [220, 0]),
        node("AI Agent", "@n8n/n8n-nodes-langchain.agent", 2.2, {
            "promptType": "define", "text": "={{ $json.chatInput }}",
            "options": {"systemMessage": system_prompt, "maxIterations": 8}}, [480, 0]),
        node("OpenRouter Chat Model", "@n8n/n8n-nodes-langchain.lmChatOpenRouter", 1, {
            "model": CHAT_MODEL, "options": {"temperature": 0, "maxTokens": 1200}}, [300, 260], CRED_OPENROUTER),
        node("Simple Memory", "@n8n/n8n-nodes-langchain.memoryBufferWindow", 1.3, {"contextWindowLength": 6}, [440, 260]),
        node("market_news_search", "@n8n/n8n-nodes-langchain.vectorStoreInMemory", 1.4, {
            "mode": "retrieve-as-tool", "toolDescription": NEWS_TOOL_DESCRIPTION,
            "memoryKey": {"__rl": True, "mode": "list", "value": MEMORY_KEY}, "topK": 6, "includeDocumentMetadata": True}, [600, 260]),
        embeddings([600, 460]),
    ]
    conn = main_conn("When chat message received", "Settings", "AI Agent")
    conn["OpenRouter Chat Model"] = {"ai_languageModel": [[{"node": "AI Agent", "type": "ai_languageModel", "index": 0}]]}
    conn["Simple Memory"] = {"ai_memory": [[{"node": "AI Agent", "type": "ai_memory", "index": 0}]]}
    conn["Embeddings (OpenRouter)"] = {"ai_embedding": [[{"node": "market_news_search", "type": "ai_embedding", "index": 0}]]}
    tool_names = ["market_news_search"]
    if with_graph:
        x = 780
        for tool_name, spec in TOOLS.items():
            nodes.append(graph_tool(tool_name, spec, [x, 260]))
            tool_names.append(tool_name)
            x += 160
        nodes.append(run_cypher_tool([x, 260]))
        tool_names.append("run_cypher")
    for t in tool_names:
        conn[t] = {"ai_tool": [[{"node": "AI Agent", "type": "ai_tool", "index": 0}]]}
    return workflow(name, nodes, conn)


def main():
    OUT.mkdir(exist_ok=True)
    files = {
        "1_load_graph.json": wf_load_graph(),
        "2_ingest_text.json": wf_ingest(),
        "3_graphrag_chat.json": chat_workflow("GraphRAG V2.0 - 3 GraphRAG chat", "Ask the market data (GraphRAG)",
                                              ROUTING_AND_ANSWER_PROMPT, True),
        "4_vector_rag_chat.json": chat_workflow("GraphRAG V2.0 - 4 Vector RAG chat (baseline)", "Ask the market data (vector RAG)",
                                                VECTOR_ONLY_PROMPT, False),
    }
    for f, wf in files.items():
        (OUT / f).write_text(json.dumps(wf, indent=1))
        print("wrote", OUT / f, len(wf["nodes"]), "nodes")


if __name__ == "__main__":
    main()
