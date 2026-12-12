"""Market Events Explorer: which news moved stocks, crypto and gold (Dec 2022 - Dec 2026)."""
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

DB = Path(__file__).parent / "data" / "market_events.db"
FULL = ["Federal government policy", "Court or litigation outcome", "World event", "Other public event"]
CATS = ["Government policy", "Court outcome", "World event", "Other public event"]
SHORT = dict(zip(FULL, CATS))
SECTOR_SHORT = {"Communication Services": "Comm. Services", "Consumer Discretionary": "Cons. Discretionary",
                "Consumer Staples": "Cons. Staples"}
CAT_COLORS = dict(zip(CATS, ["#257de0", "#f47230", "#00b894", "#8a8a8a"]))
ASSETS = {"^GSPC": "S&P 500", "BTC-USD": "Bitcoin", "ETH-USD": "Ethereum", "GC=F": "Gold"}
POS, NEG, MID = "#257de0", "#ec4647", "#efefef"

st.set_page_config(page_title="Market Events Explorer", layout="wide")


@st.cache_data
def load():
    with sqlite3.connect(DB) as con:
        prices = pd.read_sql("SELECT * FROM prices", con, parse_dates=["date"])
        rets = pd.read_sql("SELECT * FROM returns", con, parse_dates=["date"])
        events = pd.read_sql("SELECT * FROM asset_events", con, parse_dates=["date"])
        days = pd.read_sql("SELECT * FROM event_days", con, parse_dates=["date"])
        news = pd.read_sql("SELECT * FROM headlines", con, parse_dates=["date"])
        impact = pd.read_sql("SELECT * FROM sector_impact", con, parse_dates=["date"])
    for df in (days, news, impact):
        df["category"] = df["category"].replace(SHORT)
    impact["sector_label"] = impact.sector.replace(SECTOR_SHORT)
    impact["direction"] = impact.spx_ret.map(lambda r: "Sell-offs" if r < 0 else "Rallies")
    events = events.merge(days[["date", "category", "top_headline"]], on="date", how="left")
    return prices, rets, events, days, news, impact


prices, rets, events, days, news, impact = load()

# ---------------- Sidebar filters
st.sidebar.header("Filters")
dmin, dmax = prices.date.min().date(), prices.date.max().date()
date_range = st.sidebar.date_input("Date range", (dmin, dmax), min_value=dmin, max_value=dmax)
start, end = (pd.Timestamp(d) for d in (date_range if len(date_range) == 2 else (dmin, dmax)))
asset_sel = st.sidebar.multiselect("Assets", list(ASSETS.values()), default=list(ASSETS.values()))
cat_sel = st.sidebar.multiselect("Event categories", CATS, default=CATS,
                                 help="Government policy = federal policy or announcements; Court outcome = litigation results.")
z_min = st.sidebar.slider("Z-score threshold", 2.5, 5.0, 2.5, 0.1,
                          help="The dataset flags days with |z| of 2.5 or more. Raise it to see only bigger moves.")
excl = st.sidebar.checkbox("Exclude earnings windows", value=True,
                           help="Drop a sector from an event if one of its top 5 holdings reported within 2 trading days.")
st.sidebar.caption("Prebuilt dataset · prices via Yahoo Finance · news via GDELT")

ev = events[(events.date.between(start, end)) & (events.asset.isin(asset_sel))
            & (events.category.isin(cat_sel)) & (events.z.abs() >= z_min)]
ev_days = days[days.date.isin(ev.date)]
imp = impact[impact.date.isin(ev_days.date)]
if excl:
    imp = imp[~imp.earnings_excluded.astype(bool)]

st.title("Market Events Explorer")
st.caption("Which news moved the S&P 500, Bitcoin, Ethereum and gold, Dec 2022 to Dec 2026, "
           "and which S&P 500 sectors gained most.")
tab1, tab2, tab3, tab4 = st.tabs(["Market Timeline", "Event Explorer", "Sector Impact", "Method & Data"])

# ---------------- Tab 1: timeline
with tab1:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Event days", f"{ev_days.date.nunique()}")
    spx = ev[ev.asset == "S&P 500"]
    if len(spx):
        big = spx.loc[spx.ret.abs().idxmax()]
        c2.metric("Largest S&P 500 move", f"{big.ret:+.1%}", big.date.strftime("%b %d, %Y"), delta_color="off")
    else:
        c2.metric("Largest S&P 500 move", "None")
    if len(ev_days):
        mc = ev_days.category.value_counts()
        c3.metric("Most common category", mc.index[0].replace("Government", "Gov."), f"{mc.iloc[0]} of {len(ev_days)} days",
                  delta_color="off", help=mc.index[0])
    if len(imp):
        best = imp.groupby("sector_label").excess_ret.mean().sort_values(ascending=False)
        c4.metric("Top sector overall", best.index[0], f"{best.iloc[0]:+.2%} vs S&P 500 per event")

    shown = [t for t, n in ASSETS.items() if n in asset_sel]
    st.markdown("Event category: " + " &nbsp; ".join(
        f"<span style='color:{CAT_COLORS[c]};font-size:1.2rem'>●</span> {c}" for c in CATS), unsafe_allow_html=True)
    if shown:
        fig = make_subplots(rows=len(shown), cols=1, shared_xaxes=True, vertical_spacing=0.06,
                            subplot_titles=[f"{ASSETS[t]} (start = 100)" for t in shown])
        for i, t in enumerate(shown, start=1):
            s = prices[(prices.ticker == t) & prices.date.between(start, end)].set_index("date").close
            if s.empty:
                continue
            idx = s / s.iloc[0] * 100
            fig.add_trace(go.Scatter(x=idx.index, y=idx.values, mode="lines", line=dict(color="#555555", width=1.5),
                                     name=ASSETS[t], showlegend=False,
                                     hovertemplate="%{x|%b %d, %Y}<br>%{y:.1f}<extra></extra>"), row=i, col=1)
            e = ev[ev.ticker == t]
            for cat in CATS:
                ee = e[e.category == cat]
                if ee.empty:
                    continue
                y = idx.reindex(ee.date).values
                fig.add_trace(go.Scatter(
                    x=ee.date, y=y, mode="markers", name=cat, legendgroup=cat, showlegend=(i == 1),
                    marker=dict(color=CAT_COLORS[cat], size=9, line=dict(color="white", width=2)),
                    customdata=list(zip(ee.ret, ee.z, ee.top_headline.fillna("No headline found"))),
                    hovertemplate="<b>%{x|%b %d, %Y}</b> · " + cat +
                                  "<br>Move %{customdata[0]:+.1%} (z = %{customdata[1]:.1f})"
                                  "<br>%{customdata[2]}<extra></extra>"), row=i, col=1)
        fig.update_layout(height=230 * len(shown) + 60, margin=dict(l=10, r=10, t=40, b=10),
                          showlegend=False, hovermode="closest",
                          plot_bgcolor="white")
        fig.update_xaxes(gridcolor="#eeeeee")
        fig.update_yaxes(gridcolor="#eeeeee")
        st.plotly_chart(fig, use_container_width=True)
        st.caption("Each marker is an event day for that asset, coloured by news category. Hover for the move and top headline.")

# ---------------- Tab 2: explorer
with tab2:
    q = st.text_input("Search headlines", placeholder="e.g. tariff, Fed, court, Israel")
    table = ev_days.copy()
    if q:
        hit = news[news.title.str.contains(q, case=False, na=False)].date.unique()
        table = table[table.date.isin(hit)]
    table = table.sort_values("date", ascending=False)
    show = table.assign(Date=table.date.dt.strftime("%Y-%m-%d"), Move=table.lead_ret * 100,
                        Z=table.lead_z.round(1))[["Date", "category", "lead_asset", "Move", "top_headline", "Z", "trigger_assets"]]
    show.columns = ["Date", "Category", "Lead asset", "Move", "Top headline", "Z", "All assets flagged"]
    st.caption(f"{len(show)} event days. Click a row to see its headlines and sector moves.")
    left, right = st.columns([1.5, 1])
    with left:
        sel = st.dataframe(show, hide_index=True, use_container_width=True, height=520,
                           on_select="rerun", selection_mode="single-row",
                           column_config={"Date": st.column_config.TextColumn(width="small"),
                                          "Category": st.column_config.TextColumn(width="medium"),
                                          "Lead asset": st.column_config.TextColumn(width="small"),
                                          "Move": st.column_config.NumberColumn(format="%+.1f%%", width="small"),
                                          "Top headline": st.column_config.TextColumn(width="large"),
                                          "Z": st.column_config.NumberColumn(width="small")})
        st.download_button("Download CSV", show.to_csv(index=False), "event_days.csv", "text/csv")
    with right:
        rows = sel.selection.rows if sel and sel.selection else []
        if not len(table):
            st.info("No events match the filters.")
        else:
            pick = table.iloc[rows[0]] if rows else table.iloc[0]
            d = pick.date
            st.subheader(f"{d:%b %d, %Y}")
            st.markdown(f"<span style='background:{CAT_COLORS[pick.category]}22;border:1px solid {CAT_COLORS[pick.category]};"
                        f"border-radius:12px;padding:2px 10px;font-size:0.85rem'>{pick.category}</span>", unsafe_allow_html=True)
            moves = rets[rets.date == d].set_index("asset").ret
            st.write(" · ".join(f"**{a}** {moves[a]:+.1%}" for a in ASSETS.values() if a in moves))
            st.markdown("**Headlines (day before and day of)**")
            for _, h in news[news.date == d].iterrows():
                st.markdown(f"- [{h.title}]({h.url}) · {h.domain} · _{h.category}_")
            si = impact[impact.date == d].sort_values("excess_ret")
            if len(si):
                colors = ["#cccccc" if x else (POS if v > 0 else NEG)
                          for v, x in zip(si.excess_ret, si.earnings_excluded.astype(bool))]
                f2 = go.Figure(go.Bar(x=si.excess_ret * 100, y=si.sector_label, orientation="h", marker_color=colors,
                                      hovertemplate="%{y}: %{x:+.2f}%<extra></extra>"))
                f2.update_layout(title="Sector return vs S&P 500, day before to day after (%)", height=380,
                                 margin=dict(l=10, r=10, t=40, b=10), plot_bgcolor="white")
                f2.update_xaxes(gridcolor="#eeeeee", zerolinecolor="#999999")
                st.plotly_chart(f2, use_container_width=True)
                st.caption("Grey bars: sector skipped because a top-5 holding reported earnings within 2 trading days.")
            else:
                st.caption("No sector data: this event fell outside stock trading days at the edge of the data.")

# ---------------- Tab 3: sector impact
with tab3:
    mc1, mc2 = st.columns(2)
    metric = mc1.radio("Metric", ["Average excess return (%)", "Hit rate (% of events beating S&P 500)"], horizontal=True)
    direction = mc2.radio("Market direction", ["All events", "Sell-offs", "Rallies"], horizontal=True,
                          help="Sell-offs: S&P 500 fell from the day before to the day after the event. "
                               "Defensive sectors tend to win sell-offs and lose rallies.")
    if direction != "All events":
        imp = imp[imp.direction == direction]
    if imp.empty:
        st.info("No sector data for these filters.")
    else:
        g = imp.groupby(["category", "sector_label"]).excess_ret
        m = (g.mean() * 100) if metric.startswith("Average") else (g.apply(lambda s: (s > 0).mean() * 100))
        n = imp.groupby("category").date.nunique()
        grid = m.unstack("sector_label").reindex([c for c in CATS if c in m.index.get_level_values(0)])
        if metric.startswith("Average"):
            solid = grid.loc[[c for c in grid.index if n.get(c, 0) >= 5]]
            ref = solid if len(solid) else grid
            lim = max(float(np.nanpercentile(np.abs(ref.values), 95)), 0.5)  # outliers in thin rows don't wash out colour
            zmin, zmax, mid = -lim, lim, 0
        else:
            zmin, zmax, mid = 0, 100, 50
        heat = go.Figure(go.Heatmap(
            z=grid.values, x=grid.columns,
            y=[f"{c} ({n.get(c, 0)} events{', low confidence' if n.get(c, 0) < 5 else ''})" for c in grid.index],
            colorscale=[[0, NEG], [0.5, MID], [1, POS]], zmin=zmin, zmax=zmax, zmid=mid,
            text=grid.round(1).values, texttemplate="%{text}", xgap=2, ygap=2,
            hovertemplate="%{y}<br>%{x}: %{z:.2f}<extra></extra>"))
        heat.update_layout(height=360, margin=dict(l=10, r=10, t=10, b=10))
        heat.update_yaxes(autorange="reversed")
        heat.update_xaxes(tickangle=-30)
        st.plotly_chart(heat, use_container_width=True)
        st.caption("Blue = sector beat the S&P 500 around these events; red = lagged it.")
        st.subheader("Top 3 winning sectors per category")
        cols = st.columns(len(grid.index))
        avg = (imp.groupby(["category", "sector_label"]).excess_ret.mean() * 100)
        for col, cat in zip(cols, grid.index):
            top3 = avg[cat].sort_values(ascending=False).head(3)
            col.markdown(f"**{cat}**  \n" + "  \n".join(f"{i}. {s}: {v:+.2f}%" for i, (s, v) in enumerate(top3.items(), 1)))
            col.caption(f"{n.get(cat, 0)} events")

# ---------------- Tab 4: method
with tab4:
    st.markdown("""
### How the dataset was built
1. **Prices.** Daily closes for the S&P 500, the 11 SPDR sector ETFs, Bitcoin, Ethereum and gold futures from Yahoo Finance (Dec 2022 to Dec 2026).
2. **Event days.** A day counts when an asset's daily return is 2.5 or more standard deviations away from its average over the previous 60 trading days.
3. **News.** English headlines from GDELT for the day before and the day of each event, filtered to market topics; up to 10 per day.
4. **Categories.** Each headline is labelled Government policy (federal policy or announcements), Court outcome (litigation results), World event, or Other public event using transparent keyword rules. Company-earnings headlines are tagged and ignored. The day takes the most common specific label when at least 2 headlines carry it.
5. **Earnings filter.** A sector is skipped for an event if any of its top 5 holdings reported earnings within 2 trading days.
6. **Sector winners.** Sector ETF return minus S&P 500 return, from the close before the event to the close after it. Weekend crypto events map to the next stock trading day.

### Limits
- Same-day news shows correlation, not proof of cause.
- Keyword labels can be wrong; every headline is shown so you can judge.
- Top-5 holdings are a fixed recent snapshot.
""")
    st.caption(f"{len(prices):,} price rows · {len(days)} event days · {len(news):,} headlines")
