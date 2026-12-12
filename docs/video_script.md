# Build video script (about 8.5 minutes)

Record with OBS Studio (free) or Loom. Use 1080p, one screen, and your microphone. Keep each scene short; cut between scenes.

| # | Time | Show on screen | Say |
| --- | --- | --- | --- |
| 1 | 0:00 to 0:30 | The running app, Market Timeline tab | "This is Market Events Explorer. It shows which news moved the S&P 500, Bitcoin, Ethereum and gold over four years, and which S&P 500 sectors gained most." |
| 2 | 0:30 to 1:15 | The Claude project thread: your first prompt describing the app | "I started by describing the app and asking Claude for a lightweight stack. It recommended Streamlit, yfinance, GDELT, pandas, SQLite and Plotly, and asked me five questions." |
| 3 | 1:15 to 1:45 | Your answers prompt, then the plan doc | "I answered: free tools first, the 11 GICS sectors, a one-time prebuilt dataset. Then I asked for a plan and wireframes before any code." |
| 4 | 1:45 to 2:15 | The wireframes canvas, clicking between the 4 screens | "These wireframes fixed the four screens: timeline, event explorer, sector impact, and method." |
| 5 | 2:15 to 3:15 | GitHub repo: `pipeline/` folder, `config.py`, then `detect_events.py` | "The pipeline runs once. It downloads prices, flags days where the move is 2.5 standard deviations from normal, pulls headlines from GDELT, classifies them, and computes sector returns versus the S&P 500, skipping sectors whose big companies reported earnings that week." |
| 6 | 3:15 to 3:45 | Plan doc execution log rows on the GDELT rate limit | "One real problem: GDELT's search API rate-limited us, so we switched to GDELT's bulk files, which have the same news with no limit." |
| 7 | 3:45 to 4:30 | `docs/validation_report.md` | "We validated it: prices match published closes, every event day but one has news, labels match my hand labels on well-known events, and sector moves match textbook expectations, like banks falling after Silicon Valley Bank." |
| 8 | 4:30 to 5:45 | App demo: hover a marker; Event Explorer, click Apr 9 2025; Sector Impact, switch to Sell-offs | "Hovering shows the move and headline. Clicking an event shows all headlines and sector bars. In Sector Impact, defensive sectors like Consumer Staples win sell-offs, while tech wins rallies." |
| 8b | 5:45 to 6:30 | Prompt asking for the z-score explainer and Fed tab; then the Cross-Asset & Fed tab | "I then asked for a plain-English z-score explanation and a new tab. The 4x4 matrix shows how each kind of news moved each asset; below it are Fed hikes and cuts with each asset's reaction, and correlations with interest rates." |
| 8c | 6:30 to 7:15 | Summary tab: stability heatmap, then the Inferences list | "Finally I asked for a summary. The S&P 500 is the most stable asset when news hits, Bitcoin the least. Gold held up best in stock sell-offs, crypto amplified them, and Consumer Staples led sectors on sell-off days." |
| 8d | 7:15 to 8:15 | Your prompt about election days labelled as court outcomes; `docs/classification_validation.md`; then the Causation vs Correlation tab, hovering a red dot in the "bad news, price rose" corner and opening Jan 12 2024 Bitcoin | "When I checked, election days were labelled as court outcomes. Claude hand-labelled 41 days, fixed the rules on half of them and tested on the other half: accuracy went from 70 to 85 percent. Then this tab: a third of big moves don't fit their news. Bitcoin fell 7.6 percent the day after its ETF approval, a classic sell-the-news. So the labels show what was in the news, not proof of what moved the price." |
| 9 | 8:15 to 8:30 | Method & Data tab | "The method and limits are in the app itself. Thanks for watching." |

## Before you record
1. `pip install -r requirements.txt`, then `streamlit run streamlit_app.py`.
2. Open the project thread, the plan doc, the wireframes and the GitHub repo in separate browser tabs, in scene order.
3. Close notifications and unrelated tabs.
