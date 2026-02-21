"""
Stock Universe Manager
- US stocks: NASDAQ FTP via ftplib
- TASE stocks: scraped from TASE website (full list) + yfinance validation
- Smart search: fuzzy on ticker/name, serial number contains/starts-with
- Single in-memory load, never re-fetches on search
"""
import json
import os
import re
import time
import ftplib
import csv
import threading
import requests
from bs4 import BeautifulSoup

CACHE_FILE = "data/stock_universe.json"
CACHE_MAX_AGE_DAYS = 7

_universe_cache = None
_loading = False

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "he-IL,he;q=0.9,en-US;q=0.8,en;q=0.7",
    "Referer": "https://market.tase.co.il/",
}


# ── US Stocks via FTP ─────────────────────────────────────────────────────────

def fetch_us_stocks_ftp():
    stocks = []
    try:
        ftp = ftplib.FTP("ftp.nasdaqtrader.com", timeout=20)
        ftp.login("anonymous", "")
        ftp.cwd("SymbolDirectory")
        for filename, default_exchange in [("nasdaqlisted.txt", "NASDAQ"), ("otherlisted.txt", "NYSE/AMEX")]:
            lines = []
            ftp.retrlines(f"RETR {filename}", lines.append)
            reader = csv.DictReader(lines, delimiter="|")
            for row in reader:
                symbol = (row.get("Symbol") or row.get("ACT Symbol") or "").strip()
                if not symbol or "File Creation" in symbol:
                    continue
                if any(c in symbol for c in ["^", "$", ".", "+"]):
                    continue
                name = (row.get("Security Name") or row.get("Company Name") or "").strip()
                exch_code = row.get("Exchange", "").strip()
                exchange = {"N": "NYSE", "Q": "NASDAQ", "A": "AMEX", "P": "NYSE Arca", "Z": "BATS"}.get(exch_code, default_exchange)
                # Try to extract CUSIP or equivalent identifier
                serial = (row.get("CUSIP") or row.get("Identifier") or row.get("ID") or row.get("Security") or "").strip()
                if symbol and name:
                    stocks.append({
                        "ticker": symbol,
                        "name": name,
                        "name_en": name,
                        "exchange": exchange,
                        "lang": "en",
                        "country": "US",
                        "serial": serial
                    })
        ftp.quit()
        print(f"  [Universe] FTP: {len(stocks)} US stocks")
    except Exception as e:
        print(f"  [Universe] FTP error: {e}")
    return stocks


# ── TASE Stocks ───────────────────────────────────────────────────────────────

def fetch_tase_stocks():
    """
    Fetch the full TASE securities list from the official Excel file.
    """

    import csv
    stocks = {}
    csv_path = os.path.join("data", "TA_Stocks.csv")
    try:
        with open(csv_path, newline='', encoding='utf-8') as csvfile:
            # Skip metadata/header lines
            for _ in range(2):
                next(csvfile)
            header = next(csvfile).strip().split(',')
            header = [h.strip() for h in header]
            reader = csv.DictReader(csvfile, fieldnames=header)
            for row in reader:
                ticker = str(row.get("Symbol (English)", "")).strip()
                name_he = str(row.get("Name (Hebrew)", "")).strip()
                name_en = str(row.get("Name (English)", "")).strip()
                serial = str(row.get("Security No", "")).strip()
                if ticker and name_he:
                    stocks[ticker] = {
                        "ticker": ticker,
                        "name": name_he,
                        "name_en": name_en,
                        "exchange": "TASE",
                        "lang": "he",
                        "country": "IL",
                        "serial": serial
                    }
        print(f"  [Universe] TASE CSV: {len(stocks)} stocks")
    except Exception as e:
        print(f"  [Universe] TASE CSV error: {e}")

    # Always merge in the expanded seed list (guarantees key stocks are present)
    for s in TASE_EXPANDED_SEED:
        key = s["ticker"]
        if key not in stocks:
            stocks[key] = s
        else:
            # Enrich existing entry with serial if we have it
            if s.get("serial") and not stocks[key].get("serial"):
                stocks[key]["serial"] = s["serial"]
            if s.get("name_en") and not stocks[key].get("name_en"):
                stocks[key]["name_en"] = s["name_en"]

    result = list(stocks.values())
    print(f"  [Universe] TASE total: {len(result)} stocks")
    return result


def _parse_tase_item(item, stocks):
    """Parse a TASE API response item into our stock dict."""
    ticker = (item.get("symbol") or item.get("Symbol") or item.get("ticker") or "").strip()
    name_he = (item.get("companyNameHe") or item.get("nameHe") or item.get("name") or
               item.get("Name") or "").strip()
    name_en = (item.get("companyNameEn") or item.get("nameEn") or "").strip()
    serial = str(item.get("securityId") or item.get("id") or item.get("SecurityId") or "").strip()
    name = name_he or name_en or ticker
    if ticker or serial:
        key = ticker or serial
        stocks[key] = {
            "ticker": ticker, "name": name, "name_en": name_en,
            "exchange": "TASE", "lang": "he", "country": "IL", "serial": serial
        }

# ── Cache & Universe ──────────────────────────────────────────────────────────

def cache_is_fresh():
    if not os.path.exists(CACHE_FILE):
        return False
    return (time.time() - os.path.getmtime(CACHE_FILE)) < CACHE_MAX_AGE_DAYS * 86400


def load_cache():
    with open(CACHE_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_cache(data):
    os.makedirs("data", exist_ok=True)
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def get_universe(force_refresh=False):
    global _universe_cache, _loading

    if _universe_cache is not None and not force_refresh:
        return _universe_cache

    if not force_refresh and cache_is_fresh():
        _universe_cache = load_cache()
        return _universe_cache

    if _loading:
        # Another thread is loading; return seed-only data immediately
        return {"us": [], "tase": TASE_EXPANDED_SEED, "updated": 0}

    _loading = True
    try:
        print("[Universe] Downloading stock lists...")
        us = fetch_us_stocks_ftp()
        tase = fetch_tase_stocks()
        print(f"[Universe] Done: {len(us)} US, {len(tase)} TASE")
        universe = {"us": us, "tase": tase, "updated": time.time()}
        save_cache(universe)
        _universe_cache = universe
        return universe
    finally:
        _loading = False


def get_universe_stats():
    u = _universe_cache
    if u is None and os.path.exists(CACHE_FILE):
        u = load_cache()
    if not u:
        return {"loaded": False}
    return {
        "loaded": True,
        "us_count": len(u.get("us", [])),
        "tase_count": len(u.get("tase", [])),
        "age_hours": round((time.time() - u.get("updated", 0)) / 3600, 1),
        "cache_fresh": cache_is_fresh()
    }


# ── Search ────────────────────────────────────────────────────────────────────

def search_stocks(query, exchange_filter=None, limit=30):
    """
    Smart search across ticker, name (Hebrew + English), and serial number.
    - Partial ticker: "EL" -> ELAL, ELIG, ...
    - Partial name: "el al" -> El Al Israel Airlines
    - Serial (any digits): "1081" -> stocks with serial containing 1081
    """
    if not query:
        return []

    # Use memory cache; fall back to seed if universe not loaded yet
    u = _universe_cache
    if u is None:
        if os.path.exists(CACHE_FILE):
            u = load_cache()
        else:
            u = {"us": [], "tase": TASE_EXPANDED_SEED}

    ef = (exchange_filter or "").upper()
    all_stocks = []
    if ef in ("", "US", "NASDAQ", "NYSE", "AMEX"):
        all_stocks += u.get("us", [])
    if ef in ("", "TASE", "IL"):
        all_stocks += u.get("tase", [])

    q = query.strip()
    q_lower = q.lower()
    q_digits = re.sub(r'\D', '', q)  # digits only, for serial search
    is_serial_query = bool(q_digits) and len(q_digits) >= 3 and re.match(r'^\d+$', q.strip())

    scored = []
    for s in all_stocks:
        ticker   = s.get("ticker", "")
        name     = s.get("name", "")
        name_en  = s.get("name_en", "")
        serial   = s.get("serial", "")
        t_low    = ticker.lower()
        n_low    = name.lower()
        ne_low   = name_en.lower()

        score = 0

        if is_serial_query and serial:
            if serial == q_digits:
                score = 120
            elif serial.startswith(q_digits):
                score = 100
            elif q_digits in serial:
                score = 70

        if not score:
            if t_low == q_lower:
                score = 110
            elif t_low.startswith(q_lower):
                score = 90
            elif q_lower in t_low:
                score = 50

        if not score:
            if n_low.startswith(q_lower) or ne_low.startswith(q_lower):
                score = 75
            elif q_lower in n_low or q_lower in ne_low:
                score = 55

        # Also try word-boundary matching in name (e.g. "al" matches "El Al")
        if not score:
            words = re.split(r'\s+', n_low + " " + ne_low)
            if any(w.startswith(q_lower) for w in words):
                score = 45

        if score:
            scored.append((score, ticker, s))

    scored.sort(key=lambda x: (-x[0], x[1]))
    return [s for _, _, s in scored[:limit]]
