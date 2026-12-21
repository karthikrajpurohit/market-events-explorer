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
        fed = pd.read_sql("SELECT * FROM fed_rates", con, parse_dates=["date"])
        checks = pd.read_sql("SELECT * FROM context_checks", con, parse_dates=["date"])
    for df in (days, news, impact, checks):
        df["category"] = df["category"].replace(SHORT)
    impact["sector_label"] = impact.sector.replace(SECTOR_SHORT)
    impact["direction"] = impact.spx_ret.map(lambda r: "Sell-offs" if r < 0 else "Rallies")
    events = events.merge(days[["date", "category", "top_headline"]], on="date", how="left")
    return prices, rets, events, days, news, impact, fed, checks


prices, rets, events, days, news, impact, fed, checks = load()

# Typical daily move per asset (median of the rolling 60-day standard deviation), used to explain z-scores.
_wide = prices.pivot(index="date", columns="ticker", values="close")
TYPICAL = {ASSETS[t]: float(_wide[t].dropna().pct_change().rolling(60).std().median()) for t in ASSETS}

# ---------------- Sidebar filters
st.sidebar.header("Filters")
dmin, dmax = prices.date.min().date(), prices.date.max().date()
date_range = st.sidebar.date_input("Date range", (dmin, dmax), min_value=dmin, max_value=dmax)
start, end = (pd.Timestamp(d) for d in (date_range if len(date_range) == 2 else (dmin, dmax)))
asset_sel = st.sidebar.multiselect("Assets", list(ASSETS.values()), default=list(ASSETS.values()))
cat_sel = st.sidebar.multiselect("Event categories", CATS, default=CATS,
                                 help="Government policy = federal policy or announcements; Court outcome = litigation results.")
z_min = st.sidebar.slider("How unusual a move must be (z-score)", 2.5, 5.0, 2.5, 0.1,
                          help="2.5 means the day's move was at least 2.5 times bigger than a typical day for that asset. "
                               "Raise it to see only the biggest shocks.")
st.sidebar.caption(f"At {z_min:.1f}: S&P 500 moves of about ±{z_min * TYPICAL['S&P 500']:.1%}, "
                   f"Bitcoin about ±{z_min * TYPICAL['Bitcoin']:.1%} in a day.")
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
tab0, tab1, tab2, tab3, tab5, tab6, tab7, tab8, tab4 = st.tabs(["Summary", "Market Timeline", "Event Explorer", "Sector Impact",
                                                                "Cross-Asset & Fed", "Causation vs Correlation",
                                                                "Ask the Data (GraphRAG)", "Embedding & Chunking",
                                                                "Method & Data"])

# ---------------- Tab 0: summary
with tab0:
    st.subheader("How stable is each asset when news hits?")
    st.caption("Stability = how big an asset's move is on event days compared with its own normal day. "
               "1.0x means the news barely moved it; 3.0x means it moved three times more than usual. "
               "Uses every event day in the current filters.")
    sx = rets[rets.date.isin(ev_days.date)].merge(ev_days[["date", "category"]], on="date")
    sx = sx[sx.asset.isin(asset_sel)].assign(absz=lambda d: d.z.abs(), absret=lambda d: d.ret.abs() * 100)
    if sx.empty:
        st.info("No events match the filters.")
    else:
        a_order = [a for a in ASSETS.values() if a in sx.asset.unique()]
        c_order = [c for c in CATS if c in sx.category.unique()]
        overall = sx.groupby("asset").agg(shock=("absz", "mean"), move=("absret", "mean"),
                                          up=("ret", lambda r: (r > 0).mean() * 100), worst=("ret", lambda r: r.min() * 100),
                                          n=("ret", "size")).reindex(a_order)
        k = st.columns(len(a_order))
        for col, a in zip(k, a_order):
            o = overall.loc[a]
            col.metric(a, f"{o.shock:.1f}x normal", f"avg move ±{o.move:.1f}%, worst {o.worst:.1f}%", delta_color="off")

        cell = sx.groupby(["category", "asset"]).agg(shock=("absz", "mean"), move=("absret", "mean"),
                                                     sd=("ret", lambda r: r.std() * 100),
                                                     up=("ret", lambda r: (r > 0).mean() * 100),
                                                     worst=("ret", lambda r: r.min() * 100), best=("ret", lambda r: r.max() * 100),
                                                     n=("ret", "size"))
        grid = cell.shock.unstack("asset").reindex(index=c_order, columns=a_order)
        ngrid = cell.n.unstack("asset").reindex(index=c_order, columns=a_order)
        mgrid = cell.move.unstack("asset").reindex(index=c_order, columns=a_order)
        txt = [[(f"<b>{grid.iat[i, j]:.1f}x</b><br>±{mgrid.iat[i, j]:.1f}% avg<br>{int(ngrid.iat[i, j])} days"
                 + (" · few" if ngrid.iat[i, j] < 8 else "")) if pd.notna(grid.iat[i, j]) else ""
                for j in range(len(a_order))] for i in range(len(c_order))]
        sfig = go.Figure(go.Heatmap(
            z=grid.values, x=a_order, y=c_order, text=txt, texttemplate="%{text}", textfont=dict(size=13),
            colorscale=[[0, "#cce3fd"], [0.5, "#519ced"], [1, "#0e3d7e"]], zmin=1, zmax=max(3.0, float(np.nanmax(grid.values))),
            xgap=3, ygap=3, colorbar=dict(title="Move vs<br>normal day"), hoverinfo="skip"))
        sfig.update_layout(height=430, margin=dict(l=10, r=10, t=10, b=10))
        sfig.update_yaxes(autorange="reversed")
        sfig.update_xaxes(side="top", tickfont=dict(size=14))
        st.plotly_chart(sfig, width="stretch")
        st.caption("Lighter = more stable. Darker = that kind of news shakes the asset more than usual. "
                   "Cells marked 'few' rest on fewer than 8 days.")

        with st.expander("Stability details: spread, up/down share, best and worst day"):
            det = cell.reset_index().rename(columns={
                "category": "Category", "asset": "Asset", "shock": "Move vs normal (x)", "move": "Avg size of move (%)",
                "sd": "Spread of moves (std, %)", "up": "Up days (%)", "worst": "Worst day (%)", "best": "Best day (%)", "n": "Days"})
            st.dataframe(det.round(2), hide_index=True, width="stretch")

        # Sell-off behaviour: how each asset moved on event days when the S&P 500 fell hard.
        wide_ev = sx.pivot_table(index="date", columns="asset", values="ret")
        st.markdown("**When stocks sold off hard (S&P 500 down 1.5% or more on an event day), what did the others do?**")
        so = wide_ev[wide_ev.get("S&P 500", pd.Series(dtype=float)) < -0.015] if "S&P 500" in wide_ev else wide_ev.iloc[0:0]
        ra = wide_ev[wide_ev.get("S&P 500", pd.Series(dtype=float)) > 0.015] if "S&P 500" in wide_ev else wide_ev.iloc[0:0]
        if len(so):
            pf = go.Figure()
            pf.add_trace(go.Bar(x=a_order, y=[so[a].mean() * 100 if a in so else np.nan for a in a_order],
                                name=f"Sell-off days ({len(so)})", marker_color=NEG, hovertemplate="%{x}: %{y:+.2f}%<extra></extra>"))
            if len(ra):
                pf.add_trace(go.Bar(x=a_order, y=[ra[a].mean() * 100 if a in ra else np.nan for a in a_order],
                                    name=f"Rally days ({len(ra)})", marker_color=POS, hovertemplate="%{x}: %{y:+.2f}%<extra></extra>"))
            pf.update_layout(barmode="group", height=300, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white",
                             yaxis_title="Average move (%)", legend=dict(orientation="h", y=1.12, x=0))
            pf.update_yaxes(gridcolor="#eeeeee", zerolinecolor="#999999")
            st.plotly_chart(pf, width="stretch")

        # ---- Inferences, written from the numbers above so they stay true under any filter
        st.subheader("Inferences")
        notes = []
        most, least = overall.shock.idxmin(), overall.shock.idxmax()
        notes.append(f"**{most} is the most stable asset when news breaks**: on event days it moves {overall.shock[most]:.1f}x its "
                     f"normal day, against {overall.shock[least]:.1f}x for **{least}**, the least stable.")
        if {"Bitcoin", "S&P 500"} <= set(a_order):
            ratio = overall.move["Bitcoin"] / overall.move["S&P 500"]
            notes.append(f"In plain % terms crypto swings far more: Bitcoin's average event-day move (±{overall.move['Bitcoin']:.1f}%) "
                         f"is about {ratio:.0f}x the S&P 500's (±{overall.move['S&P 500']:.1f}%)"
                         + (f", and Ethereum's is ±{overall.move['Ethereum']:.1f}%." if "Ethereum" in a_order else "."))
        cat_shock = sx.groupby("category").absz.mean().reindex(c_order)
        cat_n = sx.groupby("category").date.nunique().reindex(c_order)
        big_cat = cat_shock.idxmax()
        notes.append(f"**{big_cat} news produces the biggest shocks** overall ({cat_shock[big_cat]:.1f}x normal across assets). "
                     f"**{cat_n.idxmax()}** is the most frequent trigger ({cat_n.max()} of {cat_n.sum()} event days).")
        sens = []
        for a in a_order:
            g = grid[a].where(ngrid[a] >= 8).dropna()
            if len(g) >= 2 and g.max() - g.min() >= 0.2:
                sens.append(f"{a} reacts most to **{g.idxmax()}** news ({g.max():.1f}x vs {g.min():.1f}x for {g.idxmin()})")
        if sens:
            notes.append("Sensitivity differs by news type: " + "; ".join(sens) + ". "
                         + "Other assets react about equally to the main news types.")
        else:
            notes.append("Among the well-sampled news types, each asset reacts about equally; the asset matters more than the news type.")
        if len(so) and {"Gold", "S&P 500"} <= set(so.columns) and so.mean().idxmax() == "Gold":
            g_so, s_so = so["Gold"].mean() * 100, so["S&P 500"].mean() * 100
            crypto = [a for a in ("Bitcoin", "Ethereum") if a in so.columns]
            c_txt = ", ".join(f"{a} {so[a].mean() * 100:+.1f}%" for a in crypto)
            notes.append(f"**Gold held up best in stock sell-offs**: on {len(so)} hard sell-off days the S&P 500 averaged {s_so:+.1f}% "
                         f"while gold averaged {g_so:+.1f}%" + (f" and crypto fell harder ({c_txt})." if crypto else ".")
                         + " Gold behaved as a cushion, though it did not reliably rise.")
            if crypto and abs(s_so) > 0:
                amp = np.mean([abs(so[a].mean() * 100) for a in crypto]) / abs(s_so)
                notes.append(f"Crypto amplified stock-market fear: on those days it fell about {amp:.1f}x as much as the S&P 500, "
                             "so it behaved like a high-risk asset, not a safe haven.")
        imp_dir = imp.copy()
        if len(imp_dir):
            for dname, lbl in (("Sell-offs", "sell-offs"), ("Rallies", "rallies")):
                t = imp_dir[imp_dir.direction == dname].groupby("sector_label").excess_ret.mean()
                if len(t):
                    notes.append(f"Among S&P 500 sectors, **{t.idxmax()}** did best in event-day {lbl} "
                                 f"({t.max() * 100:+.2f}% vs the index), and **{t.idxmin()}** did worst ({t.min() * 100:+.2f}%).")
        thin = [c for c in c_order if cat_n[c] < 8]
        if thin:
            notes.append(f"Caution: {' and '.join(thin)} {'has' if len(thin) == 1 else 'have'} fewer than 8 event days{'' if len(thin) == 1 else ' each'}, so read their numbers as hints, not findings.")
        notes.append("These are same-day associations between news and prices, not proof that the news caused the move.")
        st.markdown("\n".join(f"{i}. {n}" for i, n in enumerate(notes, 1)))


# ---------------- Tab 1: timeline
with tab1:
    with st.expander("What counts as an event day? (the z-score, in plain English)"):
        st.markdown(f"""
Every asset has a normal amount of daily wiggle. The **z-score** asks: *how many "normal days" big was today's move?*

- We measure normal using the asset's own last 60 trading days, so a calm month and a wild month are judged fairly.
- **z = 1** is an ordinary day. **z = 2.5** is a move 2.5 times bigger than usual. Textbook statistics say that should happen
  about 1 day in 80; real markets have more surprises, and in this data it happened about 1 day in {1 / (rets.z.abs() >= 2.5).mean():.0f} per asset.
- Plus or minus does not matter: a big drop and a big jump both count.

What 2.5 means for each asset on a typical day:

| Asset | Typical daily move | A 2.5 z-score day is about |
| --- | --- | --- |
""" + "\n".join(f"| {a} | ±{v:.1%} | ±{2.5 * v:.1%} |" for a, v in TYPICAL.items()) + """

So a 5% Bitcoin day may be ordinary, while a 2% S&P 500 day is news. Use the slider in the sidebar to show only bigger shocks.
""")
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
        st.plotly_chart(fig, width="stretch")
        st.caption("Each marker is an event day for that asset, coloured by news category. Hover for the move and top headline.")

# ---------------- Tab 2: explorer
with tab2:
    q = st.text_input("Search headlines", placeholder="e.g. tariff, Fed, court, Israel")
    table = ev_days.copy()
    if q:
        hit = news[news.title.str.contains(q, case=False, na=False)].date.unique()
        table = table[table.date.isin(hit)]
    table = table.sort_values("date", ascending=False)

    # ---- Bubble view: one column per asset, biggest gains at the top, biggest drops at the bottom
    bub = ev[ev.date.isin(table.date)].copy()
    picked_date = None
    if len(bub):
        bc1, bc2 = st.columns([2, 1])
        bc1.markdown("**Every event by asset, from biggest gain (top) to biggest drop (bottom)**")
        yaxis_mode = bc2.radio("Vertical scale", ["Move (%)", "Z-score"], horizontal=True, key="bub_y",
                               help="Move (%) shows the real size of each day's move. Z-score puts all assets on the same "
                                    "scale, so a calm asset's shock is as visible as a volatile one's.")
        cols_order = [a for a in ASSETS.values() if a in bub.asset.unique()]
        bub["y"] = bub.ret * 100 if yaxis_mode == "Move (%)" else bub.z
        bub = bub.sort_values(["asset", "y"], ascending=[True, False])
        # Spread bubbles sideways inside their column so close values don't hide each other.
        offsets = np.array([0, -0.22, 0.22, -0.11, 0.11, -0.33, 0.33])
        bub["rank"] = bub.groupby("asset").cumcount()
        bub["x"] = bub.asset.map({a: i for i, a in enumerate(cols_order)}) + offsets[bub["rank"] % len(offsets)]
        bfig = go.Figure()
        for cat in CATS:
            b = bub[bub.category == cat]
            if b.empty:
                continue
            bfig.add_trace(go.Scatter(
                x=b.x, y=b.y, mode="markers", name=cat,
                marker=dict(color=CAT_COLORS[cat], size=(b.z.abs() * 6).clip(10, 38), opacity=0.8,
                            line=dict(color="white", width=1.5)),
                customdata=np.stack([b.date.dt.strftime("%Y-%m-%d"), b.asset, b.ret * 100, b.z,
                                     b.top_headline.fillna("No headline found").str.slice(0, 110)], axis=-1),
                hovertemplate="<b>%{customdata[1]} · %{customdata[0]}</b><br>Move %{customdata[2]:+.1f}% "
                              "(z = %{customdata[3]:.1f})<br>" + cat + "<br>%{customdata[4]}<extra></extra>"))
        # Label the single biggest gain and drop in each column.
        ann = []
        for a in cols_order:
            ba = bub[bub.asset == a]
            for r, pos in ((ba.iloc[0], "top"), (ba.iloc[-1], "bottom")):
                ann.append(dict(x=r.x, y=r.y, text=f"{r.date:%b %d, %Y}", showarrow=False, font=dict(size=11, color="#555555"),
                                yshift=22 if pos == "top" else -22))
        bfig.add_hline(y=0, line_color="#999999", line_width=1)
        bfig.update_layout(
            height=600, margin=dict(l=10, r=10, t=40, b=50), plot_bgcolor="white", annotations=ann,
            legend=dict(orientation="h", yanchor="top", y=-0.03, x=0, title_text="Category: "), dragmode=False,
            xaxis=dict(tickmode="array", tickvals=list(range(len(cols_order))), ticktext=cols_order, side="top",
                       range=[-0.6, len(cols_order) - 0.4], showgrid=False, tickfont=dict(size=14)),
            yaxis=dict(title=yaxis_mode, gridcolor="#eeeeee", zeroline=False))
        for i in range(1, len(cols_order)):
            bfig.add_vline(x=i - 0.5, line_color="#e5e5e5", line_width=1)
        chosen = st.plotly_chart(bfig, width="stretch", on_select="rerun", selection_mode="points", key="bubbles")
        pts = chosen.selection.points if chosen and chosen.selection else []
        if pts:
            picked_date = pd.Timestamp(pts[0]["customdata"][0])
        st.caption("Bubble size = how unusual the move was (z-score). Click a bubble to open that day below; hover for the headline.")

    show = table.assign(Date=table.date.dt.strftime("%Y-%m-%d"), Move=table.lead_ret * 100,
                        Z=table.lead_z.round(1))[["Date", "category", "lead_asset", "Move", "top_headline", "Z", "trigger_assets"]]
    show.columns = ["Date", "Category", "Lead asset", "Move", "Top headline", "Z", "All assets flagged"]
    st.caption(f"{len(show)} event days. Click a row (or a bubble above) to see its headlines and sector moves.")
    left, right = st.columns([1.5, 1])
    with left:
        sel = st.dataframe(show, hide_index=True, width="stretch", height=520,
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
            if picked_date is not None and (table.date == picked_date).any():
                pick = table[table.date == picked_date].iloc[0]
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
                st.plotly_chart(f2, width="stretch")
                st.caption("Grey bars: sector skipped because a top-5 holding reported earnings within 2 trading days.")
            else:
                st.caption("No sector data: this event fell outside stock trading days at the edge of the data.")

# ---------------- Tab 3: sector impact
with tab3:
    mc1, mc2 = st.columns(2)
    metric = mc1.radio("Metric", ["Average excess return (%)", "Hit rate (% of events beating S&P 500)"], horizontal=True, key="metric")
    direction = mc2.radio("Market direction", ["All events", "Sell-offs", "Rallies"], horizontal=True, key="direction",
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
        st.plotly_chart(heat, width="stretch")
        st.caption("Blue = sector beat the S&P 500 around these events; red = lagged it.")
        st.subheader("Top 3 winning sectors per category")
        cols = st.columns(len(grid.index))
        avg = (imp.groupby(["category", "sector_label"]).excess_ret.mean() * 100)
        for col, cat in zip(cols, grid.index):
            top3 = avg[cat].sort_values(ascending=False).head(3)
            col.markdown(f"**{cat}**  \n" + "  \n".join(f"{i}. {s}: {v:+.2f}%" for i, (s, v) in enumerate(top3.items(), 1)))
            col.caption(f"{n.get(cat, 0)} events")

# ---------------- Tab 5: cross-asset and Fed
with tab5:
    st.subheader("How each kind of news moved each asset")
    st.caption("Every event day in the filters, and each asset's move that same day. Stocks and gold don't trade on weekends, "
               "so weekend events count only for crypto.")
    ev_ret = rets[rets.date.isin(ev_days.date)].merge(ev_days[["date", "category"]], on="date")
    ev_ret = ev_ret[ev_ret.asset.isin(asset_sel)]
    if ev_ret.empty:
        st.info("No events match the filters.")
    else:
        cats = [c for c in CATS if c in ev_ret.category.unique()]
        assets = [a for a in ASSETS.values() if a in ev_ret.asset.unique()]
        net = np.full((len(cats), len(assets)), np.nan)
        text = [["" for _ in assets] for _ in cats]
        rows_out = []
        for i, c in enumerate(cats):
            for j, a in enumerate(assets):
                r = ev_ret[(ev_ret.category == c) & (ev_ret.asset == a)].ret * 100
                if r.empty:
                    continue
                up, dn = r[r > 0], r[r < 0]
                strength = up.sum() / abs(dn.sum()) if len(dn) and dn.sum() != 0 else np.inf
                net[i, j] = r.mean()
                text[i][j] = (f"▲ {len(up)} days, avg {up.mean():+.1f}%<br>▼ {len(dn)} days, avg {dn.mean():+.1f}%"
                              f"<br><b>net {r.mean():+.2f}% per event</b>" if len(up) and len(dn) else
                              f"{len(r)} days, avg {r.mean():+.1f}%") + ("<br><i>few events</i>" if len(r) < 8 else "")
                rows_out.append({"Category": c, "Asset": a, "Up days": len(up), "Down days": len(dn),
                                 "Avg up move (%)": round(up.mean(), 2) if len(up) else None,
                                 "Avg down move (%)": round(dn.mean(), 2) if len(dn) else None,
                                 "Up vs down strength": round(strength, 2) if np.isfinite(strength) else None,
                                 "Net avg per event (%)": round(r.mean(), 2)})
        lim = max(np.nanmax(np.abs(net)), 0.5)
        mfig = go.Figure(go.Heatmap(z=net, x=assets, y=cats, text=text, texttemplate="%{text}", textfont=dict(size=12),
                                    colorscale=[[0, NEG], [0.5, MID], [1, POS]], zmin=-lim, zmax=lim, zmid=0, xgap=3, ygap=3,
                                    colorbar=dict(title="Net avg<br>move %"), hoverinfo="skip"))
        mfig.update_layout(height=470, margin=dict(l=10, r=10, t=10, b=10))
        mfig.update_yaxes(autorange="reversed")
        mfig.update_xaxes(side="top")
        st.plotly_chart(mfig, width="stretch")
        st.caption("Blue cells: that kind of news pushed the asset up on balance; red: down. "
                   "Up vs down strength in the table = total of up moves ÷ total of down moves (above 1 means the good days outweighed the bad). "
                   "Cells marked 'few events' rest on fewer than 8 days, so read them as hints.")
        with st.expander("Show the numbers"):
            st.dataframe(pd.DataFrame(rows_out), hide_index=True, width="stretch")

    st.divider()
    st.subheader("Fed interest rate changes and what followed")
    f = fed.sort_values("date").copy()
    f["target_upper"] = f.target_upper.ffill()
    eff = f.dropna(subset=["target_upper"])
    chg = eff[eff.target_upper.diff().fillna(0) != 0].copy()
    # FRED dates a change on the day it takes effect; the announcement is the previous business day.
    chg["announced"] = chg.date - pd.offsets.BDay(1)
    chg["move_bp"] = (eff.target_upper.diff().loc[chg.index] * 100).round()
    chg["type"] = np.where(chg.move_bp > 0, "Hike", "Cut")

    rfig = go.Figure()
    rfig.add_trace(go.Scatter(x=f.date, y=f.target_upper, name="Fed target (upper)", line=dict(color="#191919", width=2, shape="hv")))
    rfig.add_trace(go.Scatter(x=f.date, y=f.yield_2y, name="2-year Treasury yield", line=dict(color="#8a8a8a", width=1.5)))
    for t, col in (("Hike", NEG), ("Cut", POS)):
        cc = chg[chg.type == t]
        rfig.add_trace(go.Scatter(x=cc.announced, y=cc.target_upper, mode="markers", name=f"Rate {t.lower()}",
                                  marker=dict(color=col, size=11, symbol="triangle-up" if t == "Hike" else "triangle-down",
                                              line=dict(color="white", width=1.5)),
                                  customdata=cc.move_bp, hovertemplate="%{x|%b %d, %Y}: %{customdata:+.0f} bp<extra></extra>"))
    rfig.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10), yaxis_title="Rate (%)", plot_bgcolor="white",
                       legend=dict(orientation="h", y=1.12, x=0))
    rfig.update_xaxes(gridcolor="#eeeeee")
    rfig.update_yaxes(gridcolor="#eeeeee")
    st.plotly_chart(rfig, width="stretch")
    st.caption(f"{(chg.type == 'Hike').sum()} hikes and {(chg.type == 'Cut').sum()} cuts between Dec 2022 and Dec 2026. "
               "Source: St. Louis Fed (FRED).")

    horizon = st.radio("Measure the move over", ["Announcement day", "5 trading days after"], horizontal=True, key="horizon")
    study = []
    for _, c in chg.iterrows():
        row = {"Announced": c.announced.date(), "Decision": f"{c.type} {abs(c.move_bp):.0f} bp", "type": c.type}
        for t, a in ASSETS.items():
            s_ = _wide[t].dropna()
            i = s_.index.searchsorted(c.announced)
            if i < 1 or i >= len(s_):
                continue
            j = i if horizon == "Announcement day" else min(i + 5, len(s_) - 1)
            row[a] = (s_.iloc[j] / s_.iloc[i - 1] - 1) * 100
        study.append(row)
    study = pd.DataFrame(study)
    if len(study):
        avg = study.groupby("type")[list(ASSETS.values())].mean()
        bfig = go.Figure()
        for t, col in (("Hike", NEG), ("Cut", POS)):
            if t in avg.index:
                n_t = int((study.type == t).sum())
                bfig.add_trace(go.Bar(x=list(ASSETS.values()), y=avg.loc[t].values, name=f"{t}s ({n_t})", marker_color=col,
                                      hovertemplate="%{x}: %{y:+.2f}%<extra></extra>"))
        bfig.update_layout(barmode="group", height=320, margin=dict(l=10, r=10, t=30, b=10), plot_bgcolor="white",
                           yaxis_title="Average move (%)", title=f"Average move after a rate decision ({horizon.lower()})",
                           legend=dict(orientation="h", y=1.1, x=0.6))
        bfig.update_yaxes(gridcolor="#eeeeee", zerolinecolor="#999999")
        st.plotly_chart(bfig, width="stretch")
        with st.expander("Every rate decision"):
            st.dataframe(study.drop(columns="type").round(2), hide_index=True, width="stretch",
                         column_config={a: st.column_config.NumberColumn(format="%+.2f%%") for a in ASSETS.values()})
        st.caption("Few decisions (about a dozen), so treat these averages as indicative, not proof.")

    st.divider()
    st.subheader("Correlations between the assets and interest rates")
    freq = st.radio("Compare", ["Weekly changes", "Monthly changes", "Daily changes"], horizontal=True, key="freq",
                    help="Correlation runs from -1 (always move opposite) to +1 (always move together). 0 means no link.")
    rule = {"Daily changes": None, "Weekly changes": "W-FRI", "Monthly changes": "ME"}[freq]
    lv = _wide[list(ASSETS)].rename(columns=ASSETS)
    lv = lv[lv["S&P 500"].notna()].ffill()
    rates = f.set_index("date")[["effective", "yield_2y"]].ffill().reindex(lv.index).ffill()
    if rule:
        lv, rates = lv.resample(rule).last(), rates.resample(rule).last()
    chgdf = lv.pct_change().join(rates.diff().rename(columns={"effective": "Fed funds rate (change)",
                                                               "yield_2y": "2-yr yield (change)"})).dropna()
    corr = chgdf.corr()
    cfig = go.Figure(go.Heatmap(z=corr.values, x=corr.columns, y=corr.index, zmin=-1, zmax=1, zmid=0,
                                colorscale=[[0, NEG], [0.5, MID], [1, POS]], text=corr.round(2).values,
                                texttemplate="%{text}", xgap=2, ygap=2, hovertemplate="%{y} vs %{x}: %{z:.2f}<extra></extra>"))
    cfig.update_layout(height=430, margin=dict(l=10, r=10, t=10, b=10))
    cfig.update_yaxes(autorange="reversed")
    st.plotly_chart(cfig, width="stretch")
    st.caption(f"Based on {len(chgdf)} {freq.split()[0].lower()} periods. Asset columns are price returns; rate columns are "
               "changes in the rate. The Fed funds rate changes only at decisions, so its correlations are weak by design; "
               "the 2-year yield shows the market's day-to-day view of Fed policy.")

    pair = st.selectbox("Rolling 90-day correlation with the S&P 500", ["Bitcoin", "Ethereum", "Gold"])
    d = _wide[["^GSPC"]].join(_wide[[k for k, v in ASSETS.items() if v == pair]]).dropna().pct_change().dropna()
    roll = d.iloc[:, 0].rolling(90).corr(d.iloc[:, 1]).dropna()
    lfig = go.Figure(go.Scatter(x=roll.index, y=roll.values, line=dict(color=POS, width=2),
                                hovertemplate="%{x|%b %Y}: %{y:.2f}<extra></extra>"))
    lfig.update_layout(height=260, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white", yaxis=dict(range=[-1, 1]))
    lfig.update_yaxes(gridcolor="#eeeeee", zerolinecolor="#999999")
    lfig.update_xaxes(gridcolor="#eeeeee")
    st.plotly_chart(lfig, width="stretch")
    st.caption(f"How closely {pair} has moved with the S&P 500 over the previous 90 trading days.")

# ---------------- Tab 4: method
# ---------------- Tab 6: causation vs correlation
REASONS = {
    "TONE": ("Moved against the tone of the news", "It rose on mostly bad news, or fell on mostly good news."),
    "SAFE_HAVEN": ("Safe haven failed", "Gold fell while stocks sold off or world news was bad."),
    "NO_DRIVER": ("No news about this asset", "Crypto or gold moved alone and no headline mentions it or its usual drivers."),
    "NO_NEWS": ("No clear catalyst", "No headline matched any news category."),
    "EARNINGS": ("Earnings, not the labelled event", "Most of the day's headlines were company earnings."),
    "REVERSED": ("Reversed the next day", "The move was undone the next trading day: noise more than news."),
}
with tab6:
    st.subheader("When the news doesn't explain the move")
    st.markdown(
        "The app links each big move to the headlines of the same day. That shows the two happened **together**; "
        "it does not prove the news **caused** the move. This tab checks each move against its own headlines and "
        "flags the ones where the story doesn't fit, for example Bitcoin jumping on a day of tariff and war headlines. "
        "For those days, read the label as *what was in the news*, not *why the price moved*.")
    ck = checks[checks.date.between(start, end) & checks.asset.isin(asset_sel) & checks.category.isin(cat_sel)
                & (checks.z.abs() >= z_min)].copy()
    if ck.empty:
        st.info("No events match the filters.")
    else:
        ck["flagged"] = ck.n_reasons > 0
        ck["Why it doesn't fit"] = ck.reasons.fillna("").map(
            lambda r: ", ".join(REASONS[c][0] for c in r.split("|") if c))
        fl = ck[ck.flagged]
        k1, k2, k3 = st.columns(3)
        k1.metric("Big moves checked", len(ck))
        k2.metric("Don't fit their news", f"{len(fl)} ({len(fl) / len(ck):.0%})")
        share = ck.groupby("asset").flagged.mean().reindex([a for a in ASSETS.values() if a in ck.asset.unique()])
        k3.metric("Least explained by news", f"{share.idxmax()} ({share.max():.0%})",
                  help="The asset with the largest share of its big moves flagged.")

        left, right = st.columns([3, 2])
        with left:
            st.markdown("**Headline tone vs the move** (S&P 500, Bitcoin, Ethereum)")
            st.caption("Each dot is one big move. Right = more good-news headlines, left = more bad-news headlines. "
                       "Red dots went the opposite way to clearly one-sided news. Grey dots in the shaded corners had mixed news "
                       "(at least one headline supported the move), so they are not flagged. Gold is left out because it often "
                       "rises on bad news; it has its own safe-haven check.")
            sc = ck[ck.asset != "Gold"].copy()
            if sc.empty:
                st.info("Pick at least one of S&P 500, Bitcoin or Ethereum.")
            else:
                rng = np.random.default_rng(0)
                sc["against"] = sc.reasons.fillna("").str.contains("TONE")
                sc["x"] = sc.tone + rng.uniform(-0.3, 0.3, len(sc))
                sc["y"] = sc.ret * 100
                xm = max(3.0, float(sc.tone.abs().max()) + 1)
                ym = max(3.0, float(sc.y.abs().max()) * 1.1)
                tf = go.Figure()
                for x0, x1, y0, y1 in [(0, xm, -ym, 0), (-xm, 0, 0, ym)]:
                    tf.add_shape(type="rect", x0=x0, x1=x1, y0=y0, y1=y1, fillcolor="#fdecec", line_width=0, layer="below")
                tf.add_annotation(x=xm * 0.95, y=-ym * 0.95, text="good news, price fell", showarrow=False,
                                  xanchor="right", yanchor="bottom", font=dict(color="#555555", size=11))
                tf.add_annotation(x=-xm * 0.95, y=ym * 0.95, text="bad news, price rose", showarrow=False,
                                  xanchor="left", yanchor="top", font=dict(color="#555555", size=11))
                symbols = {"S&P 500": "circle", "Bitcoin": "diamond", "Ethereum": "square"}
                for a in [a for a in symbols if a in sc.asset.unique()]:
                    for flag, col, nm in [(False, "#8a8a8a", "fits or mixed"), (True, NEG, "against the news")]:
                        d = sc[(sc.asset == a) & (sc.against == flag)]
                        if d.empty:
                            continue
                        tf.add_trace(go.Scatter(
                            x=d.x, y=d.y, mode="markers", name=f"{a}: {nm}", marker=dict(
                                color=col, symbol=symbols[a], size=11, line=dict(color="white", width=1.5)),
                            customdata=np.stack([d.date.dt.strftime("%b %d, %Y"), d.good_news, d.bad_news,
                                                 d.top_headline.fillna("").str.slice(0, 90)], axis=-1),
                            hovertemplate=f"<b>{a}</b> %{{customdata[0]}}<br>Move %{{y:+.1f}}%<br>"
                                          "Good-news headlines %{customdata[1]}, bad-news %{customdata[2]}"
                                          "<br>%{customdata[3]}<extra></extra>"))
                tf.add_hline(y=0, line_color="#999999", line_width=1)
                tf.add_vline(x=0, line_color="#999999", line_width=1)
                tf.update_layout(height=430, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white",
                                 xaxis=dict(title="Headline tone (good minus bad headlines)", range=[-xm, xm], gridcolor="#eeeeee", zeroline=False),
                                 yaxis=dict(title="Move that day (%)", range=[-ym, ym], gridcolor="#eeeeee", zeroline=False),
                                 legend=dict(orientation="h", y=-0.2))
                st.plotly_chart(tf, width="stretch")
        with right:
            st.markdown("**Why moves were flagged**")
            st.caption("A move can have more than one reason.")
            rc = fl.reasons.str.split("|").explode().value_counts()
            rc = rc.reindex([c for c in REASONS if c in rc.index])
            if rc.empty:
                st.info("No flagged moves in the filters.")
            else:
                rf = go.Figure(go.Bar(x=rc.values, y=[REASONS[c][0] for c in rc.index], orientation="h",
                                      marker_color="#ec4647", text=rc.values, textposition="outside",
                                      customdata=[REASONS[c][1] for c in rc.index],
                                      hovertemplate="%{y}: %{x}<br>%{customdata}<extra></extra>"))
                rf.update_layout(height=300, margin=dict(l=10, r=30, t=10, b=10), plot_bgcolor="white",
                                 yaxis=dict(autorange="reversed"),
                                 xaxis=dict(gridcolor="#eeeeee", title="Flagged moves", range=[0, rc.max() * 1.25]))
                st.plotly_chart(rf, width="stretch")
            st.markdown("**Share of each asset's moves flagged**")
            st.dataframe(pd.DataFrame({"Asset": share.index, "Flagged": [f"{v:.0%}" for v in share.values],
                                       "Moves": ck.groupby("asset").size().reindex(share.index).values}),
                         hide_index=True, width="stretch")

        st.markdown("**What this suggests**")
        crypto = ck[ck.asset.isin(["Bitcoin", "Ethereum"])]
        notes = []
        if len(crypto):
            notes.append(f"**Crypto moves are the hardest to pin on the news:** {crypto.flagged.mean():.0%} of Bitcoin and "
                         "Ethereum moves don't fit their headlines, often because the real trigger was crypto-specific "
                         "(an ETF decision, a liquidation wave, a network upgrade) and didn't make the general news sample.")
        if "TONE" in rc.index:
            notes.append(f"**{rc['TONE']} moves went the opposite way to the news.** Markets react to news versus what was "
                         "expected: a long-awaited ETF approval can trigger selling, and an already-feared lawsuit can mark the bottom.")
        if "SAFE_HAVEN" in rc.index:
            notes.append(f"**Gold failed as a safe haven {rc['SAFE_HAVEN']} times.** In sharp sell-offs investors sometimes "
                         "sell gold to raise cash, so gold falling on a bad day is not caused by the headline.")
        if "REVERSED" in rc.index:
            notes.append(f"**{rc['REVERSED']} moves were undone the next day,** which points to positioning or noise "
                         "rather than news that changed the outlook.")
        for n in notes:
            st.markdown(f"- {n}")

        st.markdown("**Flagged moves**")
        pick = st.multiselect("Show reasons", [REASONS[c][0] for c in REASONS],
                              default=[REASONS[c][0] for c in REASONS], key="cc_reasons")
        codes = [c for c in REASONS if REASONS[c][0] in pick]
        keep = fl.reasons.map(lambda r: any(c in r.split("|") for c in codes)).astype(bool)
        tbl = fl[keep].sort_values("z", key=abs, ascending=False)
        st.dataframe(pd.DataFrame({
            "Date": tbl.date.dt.date, "Asset": tbl.asset, "Move": (tbl.ret * 100).round(1).astype(str) + "%",
            "News label": tbl.category, "Why it doesn't fit": tbl["Why it doesn't fit"],
            "What else happened": tbl.note.fillna(""),
            "Good / bad headlines": tbl.good_news.astype(str) + " / " + tbl.bad_news.astype(str), "Top headline": tbl.top_headline}),
            hide_index=True, width="stretch")
        st.caption("'What else happened' is a hand-written note from public reporting, added for well-known events up to mid-2025.")

        if len(tbl):
            opts = [f"{r.date:%Y-%m-%d} · {r.asset} · {r.ret:+.1%}" for r in tbl.itertuples()]
            sel = st.selectbox("Look at one flagged move", opts, key="cc_pick")
            r = tbl.iloc[opts.index(sel)]
            st.markdown(f"**Why it was flagged:** {r.reason_text}")
            if r.note:
                st.markdown(f"**What else happened:** {r.note}")
            hl = news[news.date == r.date]
            st.dataframe(hl[["title", "category"]].rename(columns={"title": "Headline", "category": "Category"}),
                         hide_index=True, width="stretch")
            st.caption(f"Headline tone: {r.good_news} good-news ({r.good_words or 'none'}), "
                       f"{r.bad_news} bad-news ({r.bad_words or 'none'}).")


with tab7:
    from graphrag_tab import render as render_graphrag
    render_graphrag()


with tab8:
    from embedding_tab import render as render_embedding
    render_embedding()

with tab4:
    st.markdown("""
### How the dataset was built
1. **Prices.** Daily closes for the S&P 500, the 11 SPDR sector ETFs, Bitcoin, Ethereum and gold futures from Yahoo Finance (Dec 2022 to Dec 2026).
2. **Event days.** A day counts when an asset's daily return is 2.5 or more standard deviations away from its average over the previous 60 trading days.
3. **News.** English headlines from GDELT for the day before and the day of each event, filtered to market topics; up to 10 per day.
4. **Categories.** Each headline is labelled Government policy (federal policy or announcements), Court outcome (lawsuits and rulings), World event, or Other public event (elections, scandals, outages, AI news...) using transparent keyword rules. Company-earnings and sports headlines are tagged and ignored. The day takes the most common label when at least 2 headlines carry it.
   *Validated* against 41 hand-labelled days with a dev/test split: accuracy on the held-out half rose from 70% to 85% after fixing the rules (see `docs/classification_validation.md`).
5. **Earnings filter.** A sector is skipped for an event if any of its top 5 holdings reported earnings within 2 trading days.
6. **Sector winners.** Sector ETF return minus S&P 500 return, from the close before the event to the close after it. Weekend crypto events map to the next stock trading day.

7. **Fed rates.** Fed funds target (upper limit), effective rate and 2-year Treasury yield from the St. Louis Fed (FRED). A rate decision is dated on the business day before FRED shows the new target.
8. **Causation check.** Each big move is compared with its own headlines: their tone (good vs bad news), whether any mention the asset or its usual drivers, gold's safe-haven role, earnings, and whether the move reversed the next day. Moves that don't fit are listed in the Causation vs Correlation tab.

### Limits
- Same-day news shows correlation, not proof of cause. The Causation vs Correlation tab lists the moves where the news clearly doesn't fit, but a move that passes those checks is still not proven to be caused by the news.
- Headline tone uses a keyword list, so sarcasm or complex stories can be misread.
- Keyword labels can be wrong; every headline is shown so you can judge.
- Top-5 holdings are a fixed recent snapshot.
""")
    st.caption(f"{len(prices):,} price rows · {len(days)} event days · {len(news):,} headlines")
