"""Load the graph into a Neo4j instance through the Query API and run every tool query.
Usage: python n8n/test_cypher.py https://localhost:7474 neo4j <password>   (Aura: https://<host>)"""
import json
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cypher import CONSTRAINT, LOAD_EDGES, LOAD_NODES, RESET, TOOLS  # noqa: E402

base, user, pw = sys.argv[1:4]
DATA = Path(__file__).resolve().parent / "data"


def q(statement, **params):
    r = requests.post(f"{base}/db/neo4j/query/v2", auth=(user, pw), json={"statement": statement, "parameters": params},
                      headers={"Accept": "application/json"}, timeout=120)
    if r.status_code >= 300:
        raise SystemExit(f"{r.status_code}: {r.text[:500]}")
    d = r.json()["data"]
    return [dict(zip(d["fields"], v)) for v in d["values"]]


if "--load" in sys.argv:
    print(q(RESET), q(CONSTRAINT))
    print(q(LOAD_NODES, nodes=json.loads((DATA / "graph_nodes.json").read_text())["nodes"]))
    print(q(LOAD_EDGES, edges=json.loads((DATA / "graph_edges.json").read_text())["edges"]))
samples = {"fed_decisions": {"direction": "cut", "year": 2024}, "sector_reaction_to_fed": {"direction": "hike"},
           "event_detail": {"date": "2024-12-18"}, "earnings_near_events": {"sector": "Technology", "year": 2024},
           "fed_then_event": {"direction": "cut"}, "flagged_moves": {"flag": "SAFE_HAVEN", "asset": "Gold"},
           "find_events": {"asset": "Gold", "direction": "down", "category": "", "start": "", "end": ""}}
for name, args in samples.items():
    print("==", name, args)
    print(json.dumps(q(TOOLS[name]["cypher"], **args), default=str)[:900])
