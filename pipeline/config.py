"""Shared settings for the one-time data build."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "market_events.db"

START = "2022-12-01"
END = "2026-12-12"

ASSETS = {
    "^GSPC": "S&P 500",
    "BTC-USD": "Bitcoin",
    "ETH-USD": "Ethereum",
    "GC=F": "Gold",
}

SECTORS = {
    "XLK": "Technology",
    "XLC": "Communication Services",
    "XLY": "Consumer Discretionary",
    "XLP": "Consumer Staples",
    "XLE": "Energy",
    "XLF": "Financials",
    "XLV": "Health Care",
    "XLI": "Industrials",
    "XLB": "Materials",
    "XLRE": "Real Estate",
    "XLU": "Utilities",
}

# Top 5 holdings per sector ETF (approximate weights, 2025-2026).
SECTOR_TOP_HOLDINGS = {
    "XLK": ["NVDA", "MSFT", "AAPL", "AVGO", "ORCL"],
    "XLC": ["META", "GOOGL", "GOOG", "NFLX", "TMUS"],
    "XLY": ["AMZN", "TSLA", "HD", "MCD", "BKNG"],
    "XLP": ["COST", "WMT", "PG", "KO", "PM"],
    "XLE": ["XOM", "CVX", "COP", "WMB", "EOG"],
    "XLF": ["BRK-B", "JPM", "V", "MA", "BAC"],
    "XLV": ["LLY", "JNJ", "ABBV", "UNH", "MRK"],
    "XLI": ["GE", "RTX", "CAT", "UBER", "HON"],
    "XLB": ["LIN", "SHW", "ECL", "APD", "NEM"],
    "XLRE": ["PLD", "AMT", "WELL", "EQIX", "SPG"],
    "XLU": ["NEE", "SO", "DUK", "CEG", "VST"],
}

Z_WINDOW = 60          # rolling window (trading days) for mean/std
Z_THRESHOLD = 2.5      # |z| at or above this marks an event day
EARNINGS_WINDOW = 2    # trading days either side of an earnings report
HEADLINES_PER_DAY = 10

CATEGORIES = [
    "Federal government policy",
    "Court or litigation outcome",
    "World event",
    "Other public event",
]
