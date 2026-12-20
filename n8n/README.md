# GraphRAG V2.0 in n8n

The same GraphRAG app as `graphrag/`, rebuilt as four n8n workflows. Step-by-step guide: see the project's "Build GraphRAG V2.0 in n8n" doc.

| File | What it does |
| --- | --- |
| `workflows/1_load_graph.json` | Downloads `data/graph_nodes.json` and `data/graph_edges.json` and loads 2,470 nodes and 4,633 links into Neo4j (Query API) |
| `workflows/2_ingest_text.json` | Downloads `data/documents.json` (484 documents), splits them (900 / 120), embeds them through OpenRouter and stores them in n8n's Simple Vector Store |
| `workflows/3_graphrag_chat.json` | Chat Trigger, AI Agent (OpenRouter `openai/gpt-4.1-mini`) with 7 fixed graph tools, 1 read-only Cypher tool and the vector search tool |
| `workflows/4_vector_rag_chat.json` | The baseline: the same agent with only the vector search tool |
| `cypher.py` | The Cypher behind every graph tool (the workflows are generated from it by `build_workflows.py`) |
| `test_cypher.py` | Loads the graph into a Neo4j instance and runs every tool query |
| `run_n8n_eval.py` | Asks the 10 eval questions to workflows 3 and 4 and grades them -> `n8n_eval.md` |

Tested on n8n 3.6.8 (Docker) with Neo4j 2025 Community: GraphRAG 80% correct vs vector RAG 40% on the 10 questions ([`n8n_eval.md`](n8n_eval.md)).
