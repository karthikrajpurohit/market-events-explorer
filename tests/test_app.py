"""Smoke tests: the app renders every tab and survives common filter changes."""
from pathlib import Path
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "streamlit_app.py")


def run(at=None):
    at = at or AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at


def test_renders_all_tabs():
    at = run()
    assert [t.label for t in at.tabs] == ["Summary", "Market Timeline", "Event Explorer", "Sector Impact", "Cross-Asset & Fed", "Causation vs Correlation", "Ask the Data (GraphRAG)", "Embedding & Chunking", "Method & Data"]
    ev_metric = [m for m in at.metric if m.label == "Event days"][0]
    assert int(ev_metric.value) > 50


def test_single_category_filter():
    at = run()
    at.sidebar.multiselect[1].set_value(["Government policy"]).run()
    assert not at.exception


def test_high_threshold_and_one_asset():
    at = run()
    at.sidebar.slider[0].set_value(4.0).run()
    at.sidebar.multiselect[0].set_value(["Gold"]).run()
    assert not at.exception


def test_empty_filters_do_not_crash():
    at = run()
    at.sidebar.multiselect[0].set_value([]).run()
    at.sidebar.multiselect[1].set_value([]).run()
    assert not at.exception


def test_search_and_hit_rate():
    at = run()
    at.text_input[0].set_value("tariff").run()
    at.radio(key="metric").set_value("Hit rate (% of events beating S&P 500)").run()
    assert not at.exception


def test_direction_split():
    at = run()
    at.radio(key="direction").set_value("Sell-offs").run()
    assert not at.exception
    at.radio(key="direction").set_value("Rallies").run()
    assert not at.exception


def test_cross_asset_tab_controls():
    at = run()
    assert "Cross-Asset & Fed" in [t.label for t in at.tabs]
    for label in ("5 trading days after",):
        at.radio(key="horizon").set_value(label).run()
        assert not at.exception
    for label in ("Monthly changes", "Daily changes"):
        at.radio(key="freq").set_value(label).run()
        assert not at.exception
    at.selectbox[0].set_value("Gold").run()
    assert not at.exception


def test_bubble_view_scale_toggle():
    at = run()
    at.radio(key="bub_y").set_value("Z-score").run()
    assert not at.exception
    at.text_input[0].set_value("Fed").run()
    assert not at.exception


def test_summary_inferences_present():
    at = run()
    text = " ".join(m.value for m in at.markdown)
    assert "most stable asset" in text
    at.sidebar.multiselect[0].set_value(["Bitcoin", "Gold"]).run()
    assert not at.exception


def test_causation_tab():
    at = run()
    flagged = [m for m in at.metric if m.label == "Don't fit their news"][0]
    assert int(flagged.value.split()[0]) > 10
    text = " ".join(m.value for m in at.markdown)
    assert "Crypto moves are the hardest" in text
    at.multiselect(key="cc_reasons").set_value(["Safe haven failed"]).run()
    assert not at.exception
    assert at.selectbox(key="cc_pick").value.split(" · ")[1] == "Gold"
    at.sidebar.multiselect[0].set_value(["Gold"]).run()  # tone chart has no assets left
    assert not at.exception


def test_classifier_regressions():
    """Election, trial-coverage and sports headlines must not be read as court outcomes."""
    import sys
    sys.path.insert(0, str(Path(APP).parent / "pipeline"))
    from classify import classify
    assert classify("Trump election victory cheers up crypto proponents")[0] == "Other public event"
    assert classify("Is Republic Services Underperforming the Industrials Sector?")[0] != "Court or litigation outcome"
    assert classify("Investors deliver a verdict on Donald Trump's economy")[0] != "Court or litigation outcome"
    assert classify("Judge rules Ripple's XRP is not a security")[0] == "Court or litigation outcome"
    assert classify("US wins Olympic gold medal in relay")[0] == "Off-topic (excluded)"
    assert classify("Trump trade war: companies hit by tariffs")[0] == "Federal government policy"


def test_graphrag_tab_without_key(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    at = run()
    assert any("Graph nodes" == m.label for m in at.metric)


def test_graph_queries():
    from graphrag import kg
    s = kg.stats()
    assert s["nodes"] >= 20 and s["node_types"]["FedDecision"] == 13
    hikes = kg.sector_reaction_to_fed("hike")
    assert hikes[0]["id"] == "sector:Industrials" and "7 Fed rate hikes" in hikes[-1]["fact"]
    cuts = kg.fed_decisions("cut", 2024)
    assert cuts[0]["fact"].startswith("3 Fed rate cuts") and len(cuts) == 4
    assert kg.event_detail("2024-12-18")[0]["id"] == "event:2024-12-18"


def test_corpus_chunks():
    from graphrag.corpus import build_documents, chunk_documents
    docs = build_documents()
    chunks = chunk_documents(docs)
    assert len(docs) == 484 and len(chunks) > len(docs)
    assert all(len(c.page_content) <= 1000 for c in chunks)


def test_embedding_tab_controls():
    at = run()
    at.radio(key="emb_view").set_value("Retrieval alone (right source in top 6)").run()
    assert not at.exception
    at.radio(key="emb_by").set_value("Embedding model").run()
    assert not at.exception
