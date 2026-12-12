"""Step 7: flag event days where the news does not explain the move.

A same-day headline is a correlation, not proof of cause. This step checks
every asset event (an asset's |z| >= 2.5 day) against its headlines and flags
it when the context does not fit. Reasons:

  TONE        A risk asset (S&P 500, Bitcoin, Ethereum) moved against the clear
              tone of the news: it rose on mostly bad news, or fell on mostly good news.
  SAFE_HAVEN  Gold fell sharply while stocks sold off or the world news was bad.
              Gold is supposed to be the safe place in that situation.
  NO_DRIVER   Crypto or gold made a big move, stocks did not, and no headline
              mentions the asset or its usual drivers (Fed, rates, inflation, dollar...).
  NO_NEWS     No headline that day matched any news category: there is no clear catalyst.
  EARNINGS    Three or more of the day's headlines are company earnings, so the S&P
              move is more likely earnings than the labelled event.
  REVERSED    The move was fully undone the next trading day, which looks more like
              noise or positioning than lasting news.

Writes table `context_checks` (one row per asset event, with tone and reasons).
"""
import re
import sqlite3
import pandas as pd
from config import DB_PATH

EXCLUDED = ("Company earnings (excluded)", "Off-topic (excluded)")
RISK = {"S&P 500", "Bitcoin", "Ethereum"}

# Tone of the news itself, not of the market: words such as "rally" or "plunge"
# describe the move and would make the check circular, so they are left out.
TARIFF_RELIEF = r"(pause[sd]?|delay\w*|exempt\w*|lift\w*|roll(s|ed)? back|truce|relief|cuts?|reduc\w+)\b.{0,40}\btariffs?|" \
                r"tariffs?\b.{0,40}\b(pause[sd]?|delay\w*|exemption\w*|relief|truce|deal)"
POSITIVE = (r"ceasefire|truce|peace|deal|agreement|stimulus|rate cuts?|cuts? (interest )?rates|dovish|soft landing|"
            r"inflation (cools|eases|slows)|cool(er|ing) inflation|approv\w+|upgrade[sd]?|bailout|rescue|lifeline|"
            r"inflows?|adoption|bitcoin reserve|record (inflows|demand)|optimism|boost\w*|easing")
NEGATIVE = (r"tariffs?|trade war|retaliat\w+|war|attacks? on|missiles?|invasion|airstrikes?|sanctions?|"
            r"rate hikes?|hikes? (interest )?rates|hawkish|hot(ter)? inflation|inflation (surges|jumps|rises|heats)|"
            r"recession|layoffs?|job cuts|shutdown|default|downgrade[sd]?|collapse[sd]?|crisis|contagion|"
            r"bankrupt\w*|lawsuit|sues|sued|crackdown|probe|indicted|hack(ed|s)?|scandal|outflows?|fears?|"
            r"turmoil|uncertainty|jitters")
# Phrases that flip a "good" word into bad news: "forget about rate cuts", "inflation cools less than expected".
DASHED = (r"(forget|far away|fewer|no|delay\w*|wait\w*|later|push(es)? back|dims?|fad(e|es|ing)|dashed|cautious|"
          r"stubborn|hot(ter)?)\b.{0,40}\b(rate cuts?|cut rates)|rate cuts?\b.{0,30}\b(fade|dashed|far away|delayed|unlikely)|"
          r"(cools?|eases?|slows?) less than|hot(ter)?(-than-expected)? (inflation|cpi)|stubborn inflation")
RX_RELIEF, RX_POS, RX_NEG, RX_DASHED = (re.compile(rf"\b(?:{p})\b", re.I)
                                        for p in (TARIFF_RELIEF, POSITIVE, NEGATIVE, DASHED))

DRIVERS = {
    "Bitcoin": r"bitcoin|btc|crypto\w*|ether|ethereum|coinbase|binance|stablecoins?|etfs?|tokens?|blockchain|"
               r"miners?|saylor|microstrategy|sec|fed|powell|rates?|inflation|cpi|tariffs?|dollar|treasur\w+|yields?|liquidity",
    "Gold": r"gold|bullion|precious|silver|fed|powell|rates?|inflation|cpi|dollar|yields?|treasur\w+|war|"
            r"safe[- ]haven|central banks?|tariffs?|geopolitic\w*",
}
DRIVERS["Ethereum"] = DRIVERS["Bitcoin"]
RX_DRIVERS = {a: re.compile(rf"\b(?:{p})\b", re.I) for a, p in DRIVERS.items()}

LABELS = {
    "TONE": "Moved against the tone of the news",
    "SAFE_HAVEN": "Safe haven failed",
    "NO_DRIVER": "No news about this asset",
    "NO_NEWS": "No clear catalyst in the news",
    "EARNINGS": "Earnings, not the labelled event",
    "REVERSED": "Reversed the next day",
}


# Hand-written context for well-known flagged events (from public reporting), shown in the app
# so a reader can see what the headlines missed. Only events up to mid-2025 are annotated.
NOTES = {
    ("2023-03-13", "Bitcoin"): "Regulators guaranteed SVB deposits on Sunday night and the USDC stablecoin regained its peg; "
                               "some investors also bought bitcoin as an alternative to banks.",
    ("2023-03-12", "Bitcoin"): "Weekend rebound as markets priced in a rescue of SVB depositors, announced that evening.",
    ("2023-06-06", "Bitcoin"): "A rebound after the previous day's drop on the SEC's Binance lawsuit; the Coinbase suit was "
                               "already expected.",
    ("2023-10-23", "Bitcoin"): "Traders bet on an imminent spot bitcoin ETF after BlackRock's fund appeared on the DTCC list; "
                               "the war headlines were background.",
    ("2023-10-23", "Ethereum"): "Moved with bitcoin on spot ETF hopes; the war headlines were background.",
    ("2024-01-12", "Bitcoin"): "A classic 'sell the news' drop the day after spot bitcoin ETFs started trading, "
                               "with outflows from the Grayscale fund.",
    ("2024-08-02", "S&P 500"): "A weak jobs report raised recession fears that outweighed rate-cut hopes; bad economic news "
                               "was bad for stocks.",
    ("2025-03-02", "Bitcoin"): "President Trump announced a US strategic crypto reserve that Sunday; the sampled headlines "
                               "were about tariffs.",
    ("2025-03-02", "Ethereum"): "President Trump announced a US strategic crypto reserve that Sunday; the sampled headlines "
                                "were about tariffs.",
    ("2025-05-08", "Ethereum"): "Ethereum's Pectra network upgrade went live the day before, and a US-UK trade deal lifted "
                                "risk appetite.",
    ("2025-10-12", "Ethereum"): "A rebound after the record crypto liquidation on October 10, which followed a new China "
                                "tariff threat.",
}


def tone(title: str) -> int:
    """+1 good news, -1 bad news, 0 neutral or mixed."""
    if RX_DASHED.search(title):
        return -1
    if RX_RELIEF.search(title):
        return 1
    p, n = len(RX_POS.findall(title)), len(RX_NEG.findall(title))
    return (p > n) - (n > p)


def words(titles, rx):
    found = [m.group(0).lower() for t in titles for m in rx.finditer(t)]
    return ", ".join(pd.Series(found).value_counts().index[:4]) if found else ""


def main():
    with sqlite3.connect(DB_PATH) as con:
        events = pd.read_sql("SELECT date, asset, ticker, ret, z FROM asset_events", con)
        rets = pd.read_sql("SELECT date, asset, ret, z FROM returns", con)
        news = pd.read_sql("SELECT date, title, category, score FROM headlines", con)
        days = pd.read_sql("SELECT date, category, top_headline FROM event_days", con)

    news["tone"] = news.title.map(tone)
    rets = rets.sort_values(["asset", "date"])
    rets["next_ret"] = rets.groupby("asset").ret.shift(-1)
    spx = rets[rets.asset == "S&P 500"].set_index("date")
    events = events.merge(rets[["date", "asset", "next_ret"]], on=["date", "asset"], how="left")
    events = events.merge(days, on="date", how="left")

    rows = []
    for e in events.itertuples():
        day = news[news.date == e.date]
        rel = day[~day.category.isin(EXCLUDED)]
        pos, neg = int((rel.tone > 0).sum()), int((rel.tone < 0).sum())
        net = pos - neg
        against, support = (neg, pos) if e.ret > 0 else (pos, neg)
        # Flag only when the news clearly points the other way: at least 2 headlines against the
        # move and none for it, or at least 5 against and only one for it.
        mismatch = (against >= 2 and support == 0) or (against >= 5 and support <= 1)
        spx_ret = spx.ret.get(e.date, 0.0)
        spx_z = spx.z.get(e.date, 0.0)
        up = e.ret > 0
        move = f"{e.asset} {'rose' if up else 'fell'} {abs(e.ret):.1%}"
        codes, text = [], []

        if e.asset in RISK and mismatch:
            codes.append("TONE")
            if up:
                text.append(f"{move}, but {neg} of the day's headlines were bad news "
                            f"({words(rel.title[rel.tone < 0], RX_NEG)}) and only {pos} good.")
            else:
                text.append(f"{move}, but {pos} of the day's headlines were good news "
                            f"({words(rel.title[rel.tone > 0], RX_POS)}) and only {neg} bad.")
        if e.asset == "Gold" and not up and (spx_ret < -0.01 or (e.category == "World event" and net < 0)):
            codes.append("SAFE_HAVEN")
            why = f"the S&P 500 fell {abs(spx_ret):.1%} the same day" if spx_ret < -0.01 else "the world news was bad"
            text.append(f"{move} while {why}. Investors usually buy gold in that situation, so the news does not explain it "
                        f"(forced selling to cover losses elsewhere, or a stronger dollar, are more likely).")
        if e.asset in RX_DRIVERS and abs(spx_z if pd.notna(spx_z) else 0) < 2 and not day.empty \
                and not day.title.str.contains(RX_DRIVERS[e.asset]).any():
            codes.append("NO_DRIVER")
            text.append(f"{move}, stocks did not move much, and none of the {len(day)} headlines mention {e.asset.lower()} "
                        f"or the usual drivers (Fed, rates, inflation, dollar). The labelled news is probably a coincidence.")
        if day.empty or (rel.score > 0).sum() == 0:
            codes.append("NO_NEWS")
            text.append("No headline that day matched a news category, so there is no clear catalyst to credit.")
        n_earn = int((day.category == "Company earnings (excluded)").sum())
        if e.asset == "S&P 500" and n_earn >= 3:
            codes.append("EARNINGS")
            text.append(f"{n_earn} of the day's headlines are company earnings: the move is more likely earnings-driven.")
        if pd.notna(e.next_ret) and (e.next_ret > 0) != up and abs(e.next_ret) >= 0.75 * abs(e.ret):
            codes.append("REVERSED")
            text.append(f"The next trading day it moved {e.next_ret:+.1%}, undoing most of the move: "
                        f"that looks like noise or positioning, not lasting news.")

        rows.append({"date": e.date, "asset": e.asset, "ret": e.ret, "z": e.z, "next_ret": e.next_ret,
                     "category": e.category, "top_headline": e.top_headline,
                     "n_headlines": len(rel), "good_news": pos, "bad_news": neg, "tone": net,
                     "good_words": words(rel.title[rel.tone > 0], RX_POS),
                     "bad_words": words(rel.title[rel.tone < 0], RX_NEG),
                     "spx_ret_same_day": spx_ret,
                     "note": NOTES.get((e.date, e.asset), "") if codes else "",
                     "reasons": "|".join(codes), "reason_text": " ".join(text), "n_reasons": len(codes)})

    out = pd.DataFrame(rows)
    with sqlite3.connect(DB_PATH) as con:
        out.to_sql("context_checks", con, if_exists="replace", index=False)
    flagged = out[out.n_reasons > 0]
    print(f"{len(flagged)} of {len(out)} asset events flagged")
    print(flagged.reasons.str.split("|").explode().map(LABELS).value_counts())
    print(flagged.groupby("asset").size())


if __name__ == "__main__":
    main()
