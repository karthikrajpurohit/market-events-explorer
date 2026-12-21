# Market Events Explorer

A lightweight Streamlit app that shows which news events moved the **S&P 500, Bitcoin, Ethereum and gold** over the last four years (Dec 2022 to Dec 2026), sorts those events into **federal government policy, court or litigation outcomes, world events and other public events**, and ranks which of the **11 S&P 500 sectors** gained most from each kind of event, leaving out moves near company earnings reports.

## V2.0: Ask the Data (GraphRAG)
V2.0 adds a chat tab that answers plain-English questions from a **knowledge graph** (2,470 nodes: companies, sectors, event days, asset moves, Fed decisions, earnings reports, headlines, causation flags; 4,633 links) and a **vector index** (727 chunks of headlines and notes in Chroma, hybrid dense + BM25). A LangGraph agent routes each question to the graph, the text or both, and answers with `[G#]` / `[D#]` citations, or says it couldn't find the answer.

- Design and framework fields: [`docs/V2_graphrag_framework.md`](docs/V2_graphrag_framework.md)
- GraphRAG vs vector RAG on 10 questions: [`docs/graphrag_eval.md`](docs/graphrag_eval.md), analysis in [`docs/graphrag_analysis.md`](docs/graphrag_analysis.md). **GraphRAG 85% correct vs vector RAG 40%**, both 100% faithful, 6.2s mean answer time.
- Project write-up: [`docs/V2_project_document.md`](docs/V2_project_document.md); demo script: [`docs/V2_video_script.md`](docs/V2_video_script.md)

![Ask the Data (GraphRAG)](docs/screenshots/graphrag_chat.png)

Setup: create an API key at [openrouter.ai](https://openrouter.ai), then either `export OPENROUTER_API_KEY=...` or put `OPENROUTER_API_KEY = "..."` in `.streamlit/secrets.toml` (on Streamlit Cloud: app settings, Secrets). The graph (`data/knowledge_graph.json`) and Chroma index (`data/chroma/`) ship in the repo. To rebuild them and rerun the comparison:
```bash
python -m graphrag.kg            # build the knowledge graph
python -m graphrag.vector_store  # chunk, embed and store the text in Chroma
python -m eval.run_eval          # 10 questions, both systems -> docs/graphrag_eval.md
python -m graphrag.agent graphrag "Which sectors did best on Fed hike days?"
```
Models default to `openai/gpt-4.1-mini` and `openai/text-embedding-3-small`; override with `CHAT_MODEL` / `EMBED_MODEL`.

### Embedding & Chunking experiment
The **Embedding & Chunking** tab compares 4 embedding models (OpenAI 3-small and 3-large, Gemini embedding-001, BGE-M3) × 3 chunk sizes (400, 900, 1600 characters) across all four builds: LangChain vector RAG, LangGraph GraphRAG, n8n vector RAG and n8n GraphRAG. GraphRAG wins in every setup (79% vs 38% in Python, 76% vs 41% in n8n). Larger chunks help a little. The embedding model changes the answers by less than the run-to-run noise, though Gemini retrieves best on its own. Write-up: [`docs/embedding_chunking_experiment.md`](docs/embedding_chunking_experiment.md).
```bash
python -m eval.embed_chunk_grid   # Python builds: retrieval set + 10 questions per setup -> eval/grid_results.json
python n8n/run_n8n_grid.py        # n8n builds against a local n8n + Neo4j -> n8n/n8n_grid_results.json
python -m eval.grid_report        # -> docs/embedding_chunking_experiment.md
```

![Embedding & Chunking tab](docs/screenshots/embedding_chunking_tab.png)

## Screens
| Tab | What it shows |
| --- | --- |
| Summary | How stable each asset is under each news type (event-day move vs its normal day), sell-off vs rally behaviour, and written inferences generated from the data |
| Market Timeline | Price index per asset with event markers coloured by category; hover for the move and top headline |
| Event Explorer | Bubble chart with one column per asset, events sorted from biggest gain to biggest drop (click a bubble to open it); searchable table of event days; detail panel with headlines and sector bars |
| Sector Impact | Heatmap of average sector return vs the S&P 500 by event category; top 3 sectors per category |
| Cross-Asset & Fed | 4x4 matrix of news category x asset (up vs down days and net effect), Fed rate hikes and cuts with each asset's reaction, and correlations among the assets and with interest rates |
| Causation vs Correlation | Big moves where the headlines don't explain the move: price went against the tone of the news, gold failed as a safe haven, no news about the asset, earnings-driven days, and moves reversed the next day. Includes a tone-vs-move chart and a flagged-events table with explanations |
| Method & Data | How the dataset was built, and its limits |

## Stack
Streamlit · pandas · SQLite · Plotly · yfinance (prices, earnings dates) · GDELT GKG 2.0 bulk files (news) · FRED (Fed rates, 2-year yield). Everything is free; no API keys.

## Run the app
Use a fresh environment so the packages don't clash with older ones (for example in base Anaconda, where an old numpy can break a newer pandas with `numpy.core.multiarray failed to import`).

With Anaconda (Windows: open Anaconda Prompt):
```bash
conda create -n market-events python=3.11 -y
conda activate market-events
pip install -r requirements.txt
streamlit run streamlit_app.py
```
Or with plain Python:
```bash
python -m venv .venv
.venv\Scripts\activate        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```
The prebuilt dataset is in `data/market_events.db`, so the app needs no network.

## Put it online (free public link)
1. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with GitHub.
2. Click **Create app**, then **Deploy a public app from GitHub**.
3. Repository `karthikrajpurohit/market-events-explorer`, branch `main`, main file `streamlit_app.py`.
4. Optional: set a custom URL such as `market-events-explorer`, then click **Deploy**. The first build takes a few minutes.

The dataset ships in the repo, so the app needs no secrets or API keys. If the repo is private, Streamlit asks for permission to read it.

## Rebuild the dataset (one time)
```bash
pip install -r requirements-pipeline.txt
cd pipeline
python fetch_prices.py     # 1. daily closes for 15 tickers
python detect_events.py    # 2. z-score event days (|z| >= 2.5 vs prior 60 days)
python fetch_news.py       # 3. GDELT headlines from bulk GKG files, day before + day of (~8 min)
python fetch_earnings.py   # 4. earnings dates for each sector ETF's top 5 holdings
python classify.py         # 5. keyword classification into 4 categories
python sector_impact.py    # 6. sector excess returns, earnings windows excluded
python fetch_fed.py        # 7. Fed target rate, effective rate, 2-year yield from FRED
python context_check.py    # 8. flag moves the news doesn't explain (causation vs correlation)
```
Settings (dates, tickers, thresholds) live in `pipeline/config.py`.

## Method
1. **Event days:** daily return z-score against the previous 60 trading days; |z| of 2.5 or more on any of the four assets.
2. **News:** up to 10 English GDELT headlines per event day, from the day before and the day of.
3. **Classification:** weighted keyword rules per category (with word boundaries, specific court terms, and election / public-event rules); a day takes the most common label carried by at least 2 headlines. Validated on 41 hand-labelled days with a dev/test split (see below).
4. **Earnings filter:** a sector is skipped for an event if any of its top 5 holdings reported within 2 trading days.
5. **Sector winners:** sector ETF return minus S&P 500 return, from the close before to the close after the event.
6. **Causation check:** each big move is compared with its own headlines (tone, mentions of the asset and its drivers, gold's safe-haven role, earnings, next-day reversal). 56 of 174 moves are flagged as not explained by the news.

## Limits
Same-day news shows correlation, not proof of cause; the Causation vs Correlation tab lists the clearest mismatches, but passing those checks does not prove cause either. Keyword labels can be wrong, so every headline is shown. Top-5 holdings are a fixed recent snapshot.

## Tests and validation
```bash
pip install pytest
pytest -q tests                 # app renders every tab and survives filter changes
cd pipeline && python validate.py   # data and outcome checks -> docs/validation_report.md
python validate_labels.py           # classifier vs hand labels -> docs/classification_validation.md
```
Results from the shipped dataset are in [`docs/validation_report.md`](docs/validation_report.md): prices match published closes, 120 of 121 event days have headlines, labels agree with blind hand labels on 85% of held-out days (up from 70% before the rules were fixed; [`docs/classification_validation.md`](docs/classification_validation.md)), and sector moves match finance expectations on all 5 textbook events checked, and Fed rate changes match all 11 published FOMC decisions from Dec 2022 to Dec 2025.

## Screenshots
![Summary](docs/screenshots/summary.png)
![Market Timeline](docs/screenshots/timeline.png)
![Event Explorer](docs/screenshots/explorer.png)
![Sector Impact](docs/screenshots/sector_impact.png)
![Causation vs Correlation](docs/screenshots/causation.png)

## Project docs
- [`docs/validation_report.md`](docs/validation_report.md): data and outcome validation
- [`docs/classification_validation.md`](docs/classification_validation.md): how the event labels were tested (hand labels, dev/test split, confusion matrix)
- [`docs/walkthrough.mp4`](docs/walkthrough.mp4): 3-minute video from the first prompt to the finished app
- [`docs/chat_log.md`](docs/chat_log.md): the full prompt and response log
- [`docs/video_script.md`](docs/video_script.md): scene-by-scene script for recording a narrated version
![Cross-Asset & Fed](docs/screenshots/cross_asset_fed.png)
![Event Explorer bubbles](docs/screenshots/explorer_bubbles.png)
