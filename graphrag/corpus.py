"""Turn the V1 database into a text corpus of source documents for vector RAG.

Five document types, each with a stable source id used for citations:
  news:<date>       event-day news briefing: the day's market moves and every headline (with URL)
  move:<date>:<a>   analyst note on one asset's big move: headline tone, causation flags, next-day move
  sectors:<date>    sector reaction on an event day (excess return vs S&P 500, earnings exclusions)
  fomc:<date>       FOMC rate decision note: size, new range, 2-year yield, asset and sector reactions
  earnings:<tkr>    company earnings calendar: sector ETF and report dates in the study window
"""
import html
import re

import pandas as pd
from langchain_core.documents import Document

from .data import ASSETS, REASON_TEXT, SECTORS, TOP_HOLDINGS, fmt_pct, load

_WS = re.compile(r"\s+")


def clean(text: str) -> str:
    """Decode HTML entities, drop markup and collapse whitespace (GDELT titles carry all three)."""
    text = html.unescape(str(text or ""))
    text = re.sub(r"<[^>]+>", " ", text)
    return _WS.sub(" ", text).strip()


def _doc(source: str, doc_type: str, date: str, title: str, body: str, **meta) -> Document:
    meta = {k: v for k, v in meta.items() if v is not None}
    return Document(page_content=f"{title}\n{body}",
                    metadata={"source": source, "doc_type": doc_type, "date": date or "", "title": title, **meta})


def build_documents() -> list[Document]:
    t = load()
    docs: list[Document] = []
    moves = t["asset_events"]

    # 1. News briefings, one per event day.
    for _, d in t["event_days"].iterrows():
        m = moves[moves.date == d.date].sort_values("z", key=abs, ascending=False)
        move_txt = "; ".join(f"{r.asset} {fmt_pct(r.ret)} (z {r.z:+.1f})" for r in m.itertuples())
        heads = t["headlines"][t["headlines"].date == d.date]
        lines = [f"- {clean(h.title)} ({h.domain}) {h.url}" for h in heads.itertuples()]
        body = (f"Date: {d.date}. Big moves: {move_txt}. News category: {d.category}.\n"
                f"Headlines from the day before and the day of:\n" + ("\n".join(lines) or "- none found"))
        docs.append(_doc(f"news:{d.date}", "news", d.date, f"News briefing for {d.date}", body,
                         category=d.category, assets=d.trigger_assets))

    # 2. Analyst notes on each asset move.
    for c in t["context_checks"].itertuples():
        flags = [REASON_TEXT[x] for x in str(c.reasons or "").split("|") if x in REASON_TEXT]
        verdict = ("Flagged as NOT explained by the news: " + "; ".join(flags) + ". " + clean(c.reason_text)
                   if flags else "Not flagged: the headlines are consistent with the move.")
        body = (f"On {c.date}, {c.asset} moved {fmt_pct(c.ret)} (z-score {c.z:+.1f}); the S&P 500 moved "
                f"{fmt_pct(c.spx_ret_same_day)} that day and {c.asset} moved {fmt_pct(c.next_ret)} the next day. "
                f"News category: {c.category}. Top headline: {clean(c.top_headline)}. "
                f"{c.n_headlines} headlines: {c.good_news} positive-sounding ({c.good_words or 'none'}), "
                f"{c.bad_news} negative-sounding ({c.bad_words or 'none'}), tone score {c.tone:+d}. {verdict}")
        docs.append(_doc(f"move:{c.date}:{c.asset}", "move", c.date, f"{c.asset} move on {c.date}", body,
                         asset=c.asset, category=c.category))

    # 3. Sector reactions per event day.
    for date, g in t["sector_impact"].groupby("date"):
        g = g.sort_values("excess_ret", ascending=False)
        parts = [f"{r.sector} ({r.etf}) {fmt_pct(r.excess_ret)}" + (" [excluded: earnings nearby]" if r.earnings_excluded else "")
                 for r in g.itertuples()]
        body = (f"Sector returns minus the S&P 500 ({fmt_pct(g.spx_ret.iloc[0])}) from the close before to the close "
                f"after the {date} event, best to worst: " + "; ".join(parts) + f". News category: {g.category.iloc[0]}.")
        docs.append(_doc(f"sectors:{date}", "sectors", date, f"Sector reaction to the {date} event", body,
                         category=g.category.iloc[0]))

    # 4. FOMC decisions.
    for _, f in t["fed_decisions"].iterrows():
        assets = "; ".join(f"{a} {fmt_pct(f.get('ret_' + a))}" for a in ASSETS.values())
        xs = sorted(((s, f.get("xs_" + s)) for s in SECTORS.values()), key=lambda p: -(p[1] or -9))
        sectors = "; ".join(f"{s} {fmt_pct(v)}" for s, v in xs)
        verb = "raised" if f["direction"] == "hike" else "cut"
        body = (f"On {f['decision_date']} the FOMC {verb} the federal funds target by {abs(f['change_bp'])} basis points "
                f"to {f['target_lower']:.2f}-{f['target_upper']:.2f}% (a rate {f['direction']}). The 2-year Treasury "
                f"yield was {f['yield_2y']:.2f}%. Decision-day moves: {assets}. Sector returns minus the S&P 500 "
                f"that day, best to worst: {sectors}.")
        docs.append(_doc(f"fomc:{f['decision_date']}", "fomc", f["decision_date"],
                         f"FOMC rate {f['direction']} on {f['decision_date']}", body, direction=f["direction"]))

    # 5. Earnings calendars.
    for etf, tickers in TOP_HOLDINGS.items():
        for tk in tickers:
            dates = sorted(t["earnings"][t["earnings"].ticker == tk].date.unique())
            body = (f"{tk} is a top-5 holding of the {SECTORS[etf]} sector ETF ({etf}). Earnings report dates "
                    f"between Dec 2022 and Dec 2026: {', '.join(dates) or 'none recorded'}.")
            docs.append(_doc(f"earnings:{tk}", "earnings", "", f"{tk} earnings calendar", body,
                             ticker=tk, sector=SECTORS[etf]))
    return docs


def chunk_documents(docs: list[Document], chunk_size: int | None = None, chunk_overlap: int | None = None) -> list[Document]:
    """Recursive split on line breaks first, so each headline stays whole; every chunk keeps its doc title.
    chunk_size / chunk_overlap default to the values in config.py (eval/embed_chunk_grid.py varies them)."""
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    from .config import CHUNK_OVERLAP, CHUNK_SIZE

    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size or CHUNK_SIZE,
                                              chunk_overlap=CHUNK_OVERLAP if chunk_overlap is None else chunk_overlap,
                                              separators=["\n", ". ", "; ", " "])
    chunks = []
    for d in docs:
        parts = splitter.split_text(d.page_content)
        for i, p in enumerate(parts):
            text = p if i == 0 else f"{d.metadata['title']} (continued)\n{p}"
            chunks.append(Document(page_content=text,
                                   metadata={**d.metadata, "chunk": i, "chunk_id": f"{d.metadata['source']}#{i}"}))
    return chunks


if __name__ == "__main__":
    docs = build_documents()
    chunks = chunk_documents(docs)
    print(pd.Series([d.metadata["doc_type"] for d in docs]).value_counts().to_string())
    print(len(docs), "documents ->", len(chunks), "chunks")
    print(chunks[0].page_content[:600])
