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
    assert [t.label for t in at.tabs] == ["Summary", "Market Timeline", "Event Explorer", "Sector Impact", "Cross-Asset & Fed", "Method & Data"]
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
