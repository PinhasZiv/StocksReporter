"""
Stock Universe Manager
Downloads and caches the full list of:
- US stocks (NASDAQ, NYSE, AMEX) from NASDAQ FTP
- Israeli stocks (TASE) from TASE public API
"""
import json
import os
import time
import requests
import csv
import io

CACHE_FILE = "data/stock_universe.json"
CACHE_MAX_AGE_DAYS = 7  # Refresh weekly

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; StockReporter/1.0)",
}


def cache_is_fresh():
    if not os.path.exists(CACHE_FILE):
        return False
    age = time.time() - os.path.getmtime(CACHE_FILE)
    return age < CACHE_MAX_AGE_DAYS * 86400


def load_cache():
    with open(CACHE_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_cache(data):
    os.makedirs("data", exist_ok=True)
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def fetch_us_stocks():
    """
    Fetch all US-listed stocks from NASDAQ trader FTP.
    Returns list of {ticker, name, exchange, lang}
    """
    stocks = []
    urls = [
        ("https://ftp.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt", "NASDAQ"),
        ("https://ftp.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt", "NYSE"),
    ]

    for url, default_exchange in urls:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=15)
            resp.raise_for_status()
            lines = resp.text.strip().split("\n")
            reader = csv.DictReader(lines, delimiter="|")
            for row in reader:
                # Skip test symbols, ETF notes, file creation line
                symbol = row.get("Symbol", "").strip()
                if not symbol or symbol.startswith("File Creation"):
                    continue
                # Skip symbols with special chars (warrants, rights, units etc)
                if any(c in symbol for c in ["^", "$", ".", "+"]):
                    continue
                # Skip ETFs if desired (keep them for now)
                name = (row.get("Security Name") or row.get("Security Name") or
                        row.get("ETF") or "").strip()
                # Determine real exchange for otherlisted
                exchange = row.get("Exchange", default_exchange).strip()
                exchange_map = {"N": "NYSE", "Q": "NASDAQ", "A": "AMEX",
                                "P": "NYSE Arca", "Z": "BATS", "V": "IEX"}
                exchange = exchange_map.get(exchange, exchange or default_exchange)

                if symbol and name:
                    stocks.append({
                        "ticker": symbol,
                        "name": name,
                        "exchange": exchange,
                        "lang": "en",
                        "country": "US"
                    })
        except Exception as e:
            print(f"  [Universe] Error fetching {url}: {e}")

    return stocks


def fetch_tase_stocks():
    """
    Fetch all TASE-listed companies from TASE public API.
    Returns list of {ticker, name, exchange, lang}
    """
    stocks = []
    try:
        # TASE public API - securities list
        url = "https://api.tase.co.il/api/security/list?lang=He"
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        securities = data.get("Securities") or data.get("securities") or []
        for s in securities:
            ticker = (s.get("Symbol") or s.get("symbol") or "").strip()
            name_he = (s.get("NameHe") or s.get("nameHe") or s.get("Name") or "").strip()
            name_en = (s.get("NameEn") or s.get("nameEn") or "").strip()
            name = name_he or name_en
            if ticker and name:
                stocks.append({
                    "ticker": ticker,
                    "name": name,
                    "name_en": name_en,
                    "exchange": "TASE",
                    "lang": "he",
                    "country": "IL"
                })
    except Exception as e:
        print(f"  [Universe] TASE API error: {e}")
        # Fallback: try English endpoint
        try:
            url = "https://api.tase.co.il/api/security/list?lang=En"
            resp = requests.get(url, headers=HEADERS, timeout=15)
            data = resp.json()
            securities = data.get("Securities") or data.get("securities") or []
            for s in securities:
                ticker = (s.get("Symbol") or s.get("symbol") or "").strip()
                name = (s.get("Name") or s.get("name") or "").strip()
                if ticker and name:
                    stocks.append({
                        "ticker": ticker,
                        "name": name,
                        "exchange": "TASE",
                        "lang": "he",
                        "country": "IL"
                    })
        except Exception as e2:
            print(f"  [Universe] TASE fallback error: {e2}")

    return stocks


def get_universe(force_refresh=False):
    """Get the full stock universe, using cache if fresh."""
    if not force_refresh and cache_is_fresh():
        return load_cache()

    print("[Universe] Downloading stock lists...")
    us = fetch_us_stocks()
    tase = fetch_tase_stocks()
    print(f"[Universe] Got {len(us)} US stocks, {len(tase)} TASE stocks")

    universe = {"us": us, "tase": tase, "updated": time.time()}
    save_cache(universe)
    return universe


def search_stocks(query, exchange_filter=None, limit=30):
    """
    Search the universe for stocks matching the query.
    Searches both ticker and name.
    """
    if not query or len(query) < 1:
        return []

    universe = get_universe()
    query_lower = query.lower().strip()

    all_stocks = []
    if exchange_filter in (None, "US", "NASDAQ", "NYSE", "AMEX"):
        all_stocks += universe.get("us", [])
    if exchange_filter in (None, "TASE", "IL"):
        all_stocks += universe.get("tase", [])
    if not exchange_filter:
        all_stocks = universe.get("us", []) + universe.get("tase", [])

    # Score matches: exact ticker > starts-with ticker > starts-with name > contains name
    results = []
    for s in all_stocks:
        ticker = s["ticker"].lower()
        name = s["name"].lower()
        name_en = s.get("name_en", "").lower()

        if ticker == query_lower:
            score = 100
        elif ticker.startswith(query_lower):
            score = 80
        elif name.startswith(query_lower) or name_en.startswith(query_lower):
            score = 60
        elif query_lower in name or query_lower in name_en:
            score = 40
        elif query_lower in ticker:
            score = 30
        else:
            continue

        results.append((score, s))

    results.sort(key=lambda x: (-x[0], x[1]["ticker"]))
    return [s for _, s in results[:limit]]


def get_universe_stats():
    """Return stats about the cached universe."""
    if not os.path.exists(CACHE_FILE):
        return {"loaded": False}
    u = load_cache()
    import datetime
    age_hours = (time.time() - u.get("updated", 0)) / 3600
    return {
        "loaded": True,
        "us_count": len(u.get("us", [])),
        "tase_count": len(u.get("tase", [])),
        "age_hours": round(age_hours, 1),
        "cache_fresh": cache_is_fresh()
    }
