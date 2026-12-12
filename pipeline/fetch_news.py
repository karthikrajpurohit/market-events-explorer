"""Step 3: headlines for each event day from GDELT's free bulk files (GKG 2.0).

GDELT's search API allows only one request every 5 seconds per IP and often
rate-limits shared machines, so this reads GDELT's raw 15-minute GKG files
instead (data.gdeltproject.org, no key, no rate limit).

For each event day we sample one 15-minute file every 2 hours across the day
before and the day of (24 files), keep English articles from major news and
crypto outlets whose titles mention markets, and rank headlines by how many
other headlines share their key words, so the dominant story of the day
rises to the top.
"""
import csv
import html
import io
import re
import sqlite3
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pandas as pd
import requests
from config import DB_PATH, HEADLINES_PER_DAY
from classify import classify

csv.field_size_limit(10**9)
BASE = "https://data.gdeltproject.org/gdeltv2/{}.gkg.csv.zip"

OUTLETS = """reuters.com apnews.com cnbc.com bloomberg.com bnnbloomberg.ca wsj.com ft.com marketwatch.com
finance.yahoo.com yahoo.com cnn.com bbc.com bbc.co.uk nytimes.com washingtonpost.com foxbusiness.com
foxnews.com coindesk.com cointelegraph.com theblock.co decrypt.co barrons.com investing.com
businessinsider.com axios.com theguardian.com forbes.com fortune.com npr.org politico.com thehill.com
nbcnews.com cbsnews.com abcnews.go.com usatoday.com economist.com kitco.com morningstar.com
fxstreet.com benzinga.com thestreet.com seekingalpha.com investopedia.com aljazeera.com
cnbctv18.com scmp.com japantimes.co.jp""".split()
DOMAINS = re.compile(r"(^|\.)(" + "|".join(re.escape(d) for d in OUTLETS) + r")$", re.I)
MARKET = re.compile(
    r"stocks?|wall street|dow|s&p|nasdaq|markets?|shares|bitcoin|crypto|ether(eum)?|\bgold\b|\bfed\b|"
    r"federal reserve|treasur|yields?|tariffs?|rates?|inflation|oil|recession|sell-?off|rally|plunge|"
    r"surge|tumble|soar|slump|investors?|market crash|sec\b|etf|bank|tariff|powell|opec|ripple|xrp|coinbase|"
    r"binance|economy|economic|futures|bonds?|dollar|recession|jobs report|payrolls|cpi", re.I)
JUNK = re.compile(
    r"(out|under)performs? (the )?(market|competitors)|quotes and news summary|stock price, quote|"
    r"market (size|share|forecast|growth|report|analysis|outlook|trends?|to (reach|expand|grow|witness))|"
    r"\bcagr\b|usd \d|\d{4}-\d{4}|industry (analysis|forecast)|price prediction|mortgage rates today|"
    r"stock (rises|falls|drops|gains)[^:]{0,20}(monday|tuesday|wednesday|thursday|friday)|"
    r"\(nasdaq:|\(nyse:|stocks? to buy|should you buy|best .* stocks|market: (global|a global|the)|"
    r"global (insights|trends)|strategy guide|^\[latest\]|market the .* market", re.I)
STOP = set("""a an the of to in on for and or with at by from as is are was were be been it its this that
after over into amid up down new says say said will could would may might than more most about vs how why
what who when where your you we our they their his her us he she not no just us""".split())


def slots(day):
    out = []
    for back in (1, 0):
        d = day - timedelta(days=back)
        for h in range(0, 24, 2):
            out.append(d.replace(hour=h, minute=0).strftime("%Y%m%d%H%M%S"))
    return out


def read_file(stamp):
    try:
        r = requests.get(BASE.format(stamp), timeout=120)
        if r.status_code != 200:
            return []
        z = zipfile.ZipFile(io.BytesIO(r.content))
        text = z.read(z.namelist()[0]).decode("latin-1")
    except Exception:
        return []
    rows = []
    for row in csv.reader(io.StringIO(text), delimiter="\t"):
        if len(row) < 27:
            continue
        domain, url = row[3], row[4]
        m = re.search(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>", row[26])
        if not m or not DOMAINS.search(domain):
            continue
        title = re.sub(r"\s+", " ", html.unescape(m.group(1))).strip()
        title = re.sub(r" By (Investing\.com|Reuters|Bloomberg)$", "", title)
        title = re.split(r" [|\-–] (?=[A-Z][\w. ]{1,30}$)", title)[0]  # drop " | Reuters" style suffixes
        if len(title) < 30 or not MARKET.search(title) or JUNK.search(title):
            continue
        rows.append({"title": title, "url": url, "domain": domain, "seendate": stamp})
    return rows


def words(t):
    return {w for w in re.findall(r"[a-z0-9&']+", t.lower()) if w not in STOP and len(w) > 2}


def rank(arts):
    df = pd.DataFrame(arts).drop_duplicates("title")
    if df.empty:
        return df
    ws = [words(t) for t in df.title]
    freq = Counter(w for s in ws for w in s)
    # Popularity: how many other headlines share this one's words.
    df["score"] = [sum(freq[w] - 1 for w in s) / (len(s) ** 0.5 or 1) for s in ws]
    # Prefer headlines that name a cause (policy, court, world event) over generic market wrap-ups.
    df["score"] *= [1 + 0.25 * classify(t)[1] for t in df.title]
    wmap = dict(zip(df.index, ws))
    df = df.sort_values("score", ascending=False)
    kept, seen = [], []
    for i, r in df.iterrows():
        s = wmap[i]
        if any(len(s & o) / max(len(s | o), 1) > 0.5 for o in seen):
            continue  # near-duplicate of a kept headline
        seen.append(s)
        kept.append(r)
        if len(kept) == HEADLINES_PER_DAY:
            break
    return pd.DataFrame(kept)


def main():
    with sqlite3.connect(DB_PATH) as con:
        days = pd.read_sql("SELECT date FROM event_days", con)
    out = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for d in days.date:
            day = datetime.strptime(d, "%Y-%m-%d")
            arts = [a for rows in pool.map(read_file, slots(day)) for a in rows]
            top = rank(arts)
            if not top.empty:
                top.insert(0, "date", d)
                out.append(top.drop(columns="score"))
            print(d, len(arts), "articles ->", len(top), flush=True)
    news = pd.concat(out, ignore_index=True)
    with sqlite3.connect(DB_PATH) as con:
        news.to_sql("headlines", con, if_exists="replace", index=False)
    print("headlines:", len(news), "days with news:", news.date.nunique())


if __name__ == "__main__":
    main()
