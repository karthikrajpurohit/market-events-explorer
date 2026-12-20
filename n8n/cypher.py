"""Cypher used by the n8n workflows. build_workflows.py writes these into the workflow JSON;
test_cypher.py runs them against a Neo4j instance through the Query API."""

RESET = "MATCH (n) CALL (n) { DETACH DELETE n } IN TRANSACTIONS OF 1000 ROWS"
CONSTRAINT = "CREATE CONSTRAINT entity_id IF NOT EXISTS FOR (x:Entity) REQUIRE x.id IS UNIQUE"
LOAD_NODES = ("UNWIND $nodes AS n MERGE (x:Entity {id: n.id}) SET x += n.props, x.type = n.type, x:$(n.type) "
              "RETURN count(x) AS nodes_loaded")
LOAD_EDGES = ("UNWIND $edges AS e MATCH (a:Entity {id: e.from}) MATCH (b:Entity {id: e.to}) "
              "CREATE (a)-[r:$(e.type)]->(b) SET r += e.props RETURN count(r) AS links_loaded")

# ---- graph tools for the AI Agent (read-only). $-parameters come from the model via $fromAI().
TOOLS = {
    "fed_decisions": {
        "description": "List Fed (FOMC) rate decisions with each asset's decision-day move. direction: hike, cut or any. year: e.g. 2024, or 0 for all years.",
        "params": {"direction": ("string", "hike, cut or any"), "year": ("number", "a year such as 2024, or 0 for all")},
        "cypher": ("MATCH (f:FedDecision) WHERE ($direction = 'any' OR f.direction = $direction) "
                   "AND ($year = 0 OR f.date STARTS WITH toString(toInteger($year))) "
                   "OPTIONAL MATCH (f)-[r:FED_REACTION]->(a:Asset) "
                   "WITH f, collect(a.name + ' ' + toString(round(r.ret * 100, 1)) + '%') AS asset_moves ORDER BY f.date "
                   "WITH collect({id: f.id, date: f.date, direction: f.direction, change_bp: f.change_bp, target: f.target, asset_moves: asset_moves}) AS rows "
                   "RETURN size(rows) AS count, rows"),
    },
    "sector_reaction_to_fed": {
        "description": "Average decision-day return of each S&P 500 sector minus the S&P 500 across all Fed hikes or cuts, best to worst, with how often it beat the index. direction: hike or cut.",
        "params": {"direction": ("string", "hike or cut")},
        "cypher": ("MATCH (f:FedDecision {direction: $direction})-[r:FED_REACTION]->(s:Sector) "
                   "RETURN s.id AS id, s.name AS sector, round(avg(r.excess_ret) * 100, 2) AS avg_vs_sp500_pct, "
                   "sum(CASE WHEN r.excess_ret > 0 THEN 1 ELSE 0 END) AS beat_index, count(r) AS decisions "
                   "ORDER BY avg_vs_sp500_pct DESC"),
    },
    "event_detail": {
        "description": "Everything linked to one big-move day (YYYY-MM-DD): asset moves and next-day moves, causation flags, Fed decisions in the 5 trading days before, sector reactions best to worst, earnings nearby and headlines with URLs.",
        "params": {"date": ("string", "the day as YYYY-MM-DD")},
        "cypher": ("MATCH (e:EventDay {date: $date}) "
                   "OPTIONAL MATCH (m:AssetMove)-[:ON_DAY]->(e) OPTIONAL MATCH (m)-[:FLAGGED]->(fl:Flag) "
                   "WITH e, collect(DISTINCT {id: m.id, move: m.asset + ' ' + toString(round(m.ret * 100, 1)) + '%, next day ' + toString(round(m.next_ret * 100, 1)) + '%'}) AS moves, collect(DISTINCT fl.description) AS flags "
                   "OPTIONAL MATCH (f:FedDecision)-[p:PRECEDED]->(e) "
                   "WITH e, moves, flags, collect(f.id + ' ' + f.direction + ', ' + toString(p.trading_days) + ' trading days before') AS fed_before "
                   "OPTIONAL MATCH (e)-[sr:SECTOR_REACTION]->(s:Sector) "
                   "WITH e, moves, flags, fed_before, s, sr ORDER BY sr.excess_ret DESC "
                   "WITH e, moves, flags, fed_before, collect(s.name + ' ' + toString(round(sr.excess_ret * 100, 1)) + '%' + CASE WHEN sr.earnings_excluded THEN ' (earnings nearby)' ELSE '' END) AS sectors_best_to_worst "
                   "OPTIONAL MATCH (r:EarningsReport)-[:NEAR_EVENT]->(e) "
                   "WITH e, moves, flags, fed_before, sectors_best_to_worst, collect(r.ticker + ' ' + r.date) AS earnings_nearby "
                   "OPTIONAL MATCH (h:Headline)-[:REPORTED_ON]->(e) "
                   "RETURN e.id AS id, e.category AS category, moves, flags, fed_before, sectors_best_to_worst, earnings_nearby, "
                   "collect({id: h.id, title: h.title, url: h.url})[0..8] AS headlines"),
    },
    "earnings_near_events": {
        "description": "Companies (top-5 holdings of each sector ETF) that reported earnings within 2 trading days of a big-move day. sector: e.g. Technology, or empty for all. year: e.g. 2024, or 0 for all.",
        "params": {"sector": ("string", "a sector name such as Technology, or empty for all"), "year": ("number", "a year such as 2024, or 0 for all")},
        "cypher": ("MATCH (c:Company)-[:IN_SECTOR]->(s:Sector) MATCH (r:EarningsReport)-[:REPORTED]->(c) MATCH (r)-[:NEAR_EVENT]->(e:EventDay) "
                   "WHERE ($sector = '' OR toLower(s.name) = toLower($sector)) AND ($year = 0 OR e.date STARTS WITH toString(toInteger($year))) "
                   "WITH c, s, e ORDER BY e.date "
                   "RETURN c.id AS id, s.name AS sector, collect(DISTINCT e.date) AS near_event_days ORDER BY id"),
    },
    "fed_then_event": {
        "description": "Big-move days that came 0-5 trading days after a Fed rate decision, with what moved. direction: hike, cut or any.",
        "params": {"direction": ("string", "hike, cut or any")},
        "cypher": ("MATCH (f:FedDecision)-[p:PRECEDED]->(e:EventDay) WHERE $direction = 'any' OR f.direction = $direction "
                   "OPTIONAL MATCH (m:AssetMove)-[:ON_DAY]->(e) "
                   "RETURN f.id AS fed_decision, f.direction AS direction, e.id AS event_day, p.trading_days AS trading_days_after, "
                   "collect(m.asset + ' ' + toString(round(m.ret * 100, 1)) + '%') AS moves ORDER BY fed_decision, event_day"),
    },
    "flagged_moves": {
        "description": "Big moves the headlines do NOT explain. flag: TONE, NO_DRIVER, NO_NEWS, REVERSED, SAFE_HAVEN, EARNINGS or ANY. asset: S&P 500, Bitcoin, Ethereum, Gold, or empty for all.",
        "params": {"flag": ("string", "TONE, NO_DRIVER, NO_NEWS, REVERSED, SAFE_HAVEN, EARNINGS or ANY"), "asset": ("string", "S&P 500, Bitcoin, Ethereum, Gold, or empty")},
        "cypher": ("MATCH (m:AssetMove)-[:FLAGGED]->(fl:Flag) WHERE ($flag = 'ANY' OR fl.name = toUpper($flag)) AND ($asset = '' OR m.asset = $asset) "
                   "WITH m, fl ORDER BY m.date "
                   "WITH collect({id: m.id, date: m.date, asset: m.asset, move_pct: round(m.ret * 100, 1), reason: fl.description}) AS rows "
                   "RETURN size(rows) AS count, rows"),
    },
    "find_events": {
        "description": "Find big-move days filtered by asset (S&P 500, Bitcoin, Ethereum, Gold or empty), direction (up, down or any), news category (Federal government policy, Court or litigation outcome, World event, Other public event, or empty) and date range (YYYY-MM-DD, or empty). Largest moves first.",
        "params": {"asset": ("string", "S&P 500, Bitcoin, Ethereum, Gold or empty"), "direction": ("string", "up, down or any"),
                   "category": ("string", "a news category or empty"), "start": ("string", "YYYY-MM-DD or empty"), "end": ("string", "YYYY-MM-DD or empty")},
        "cypher": ("MATCH (m:AssetMove)-[:ON_DAY]->(e:EventDay) "
                   "WHERE ($asset = '' OR m.asset = $asset) AND ($direction = 'any' OR ($direction = 'up' AND m.ret > 0) OR ($direction = 'down' AND m.ret < 0)) "
                   "AND ($category = '' OR toLower(e.category) CONTAINS toLower($category)) AND ($start = '' OR m.date >= $start) AND ($end = '' OR m.date <= $end) "
                   "WITH m, e ORDER BY abs(m.z) DESC "
                   "WITH collect({id: m.id, date: m.date, asset: m.asset, move_pct: round(m.ret * 100, 1), z: round(m.z, 1), category: e.category, top_headline: e.top_headline}) AS rows "
                   "RETURN size(rows) AS count, rows[0..15] AS largest"),
    },
}

RUN_CYPHER_DESCRIPTION = (
    "Run your own READ-ONLY Cypher query when no other graph tool fits. Never write (no CREATE, MERGE, SET, DELETE). "
    "Schema: every node has label Entity plus its type, and properties id and type. "
    "(:Company {name})-[:IN_SECTOR]->(:Sector {name, etf}); (:EarningsReport {ticker, date})-[:REPORTED]->(:Company); "
    "(:EarningsReport)-[:NEAR_EVENT {trading_days}]->(:EventDay {date, category, lead_asset, lead_ret, max_abs_z, top_headline}); "
    "(:EventDay)-[:CLASSIFIED_AS]->(:Category {name}); (:EventDay)-[:SECTOR_REACTION {excess_ret, sector_ret, earnings_excluded}]->(:Sector); "
    "(:AssetMove {date, asset, ret, z, next_ret, tone, note})-[:OF_ASSET]->(:Asset {name, ticker}); (:AssetMove)-[:ON_DAY]->(:EventDay); "
    "(:AssetMove)-[:FLAGGED]->(:Flag {name, description}); (:Headline {date, title, url, domain})-[:REPORTED_ON]->(:EventDay); "
    "(:FedDecision {date, direction, change_bp, target, yield_2y})-[:FED_REACTION {ret}]->(:Asset); "
    "(:FedDecision)-[:FED_REACTION {excess_ret}]->(:Sector); (:FedDecision)-[:PRECEDED {trading_days}]->(:EventDay). "
    "Returns are fractions (0.012 = 1.2%). Dates are YYYY-MM-DD strings. Always LIMIT 50."
)
