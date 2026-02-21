"""
Multi-source news fetcher:
- Yahoo Finance (via yfinance)
- Google News RSS
- Investing.com (RSS + scraping)
- TheMarker RSS (Hebrew)
- Bizportal RSS (Hebrew)
- TASE (Israeli stocks)
"""
import feedparser
import requests
import yfinance as yf
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
from urllib.parse import quote
import time
import re

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9,he;q=0.8",
}

def fetch_yahoo_finance_news(ticker, name):
    """Fetch news from Yahoo Finance via yfinance library"""
    articles = []
    try:
        stock = yf.Ticker(ticker)
        news = stock.news or []
        for item in news[:8]:
            content = item.get("content", {})
            title = content.get("title", item.get("title", ""))
            summary = content.get("summary", item.get("summary", ""))
            pub_date = content.get("pubDate", "")
            url = ""
            # Try to get URL from nested structure
            click_through = content.get("clickThroughUrl", {})
            if isinstance(click_through, dict):
                url = click_through.get("url", "")
            if not url:
                url = item.get("link", "")
            if title:
                articles.append({
                    "source": "Yahoo Finance",
                    "title": title,
                    "summary": summary,
                    "url": url,
                    "published": pub_date,
                })
    except Exception as e:
        print(f"  [Yahoo Finance] Error for {ticker}: {e}")
    return articles


def fetch_google_news_rss(ticker, name, lang="en"):
    """Fetch from Google News RSS feed"""
    articles = []
    try:
        query = quote(f"{name} {ticker} stock" if lang == "en" else f"{name} מניה")
        hl = "iw" if lang == "he" else "en"
        gl = "IL" if lang == "he" else "US"
        url = f"https://news.google.com/rss/search?q={query}&hl={hl}&gl={gl}&ceid={gl}:{hl}"
        feed = feedparser.parse(url)
        for entry in feed.entries[:6]:
            articles.append({
                "source": "Google News",
                "title": entry.get("title", ""),
                "summary": entry.get("summary", ""),
                "url": entry.get("link", ""),
                "published": entry.get("published", ""),
            })
    except Exception as e:
        print(f"  [Google News] Error for {ticker}: {e}")
    return articles


def fetch_investing_com(ticker, name):
    """Fetch from Investing.com news search"""
    articles = []
    try:
        search_url = f"https://www.investing.com/search/?q={quote(name)}&tab=news"
        resp = requests.get(search_url, headers=HEADERS, timeout=10)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            news_items = soup.select("article.js-article-item, div.articleItem")[:6]
            for item in news_items:
                title_el = item.select_one("a.title, .articleItemTitle a")
                if not title_el:
                    continue
                title = title_el.get_text(strip=True)
                url = title_el.get("href", "")
                if url and not url.startswith("http"):
                    url = "https://www.investing.com" + url
                summary_el = item.select_one("p, .articleItemDescription")
                summary = summary_el.get_text(strip=True) if summary_el else ""
                time_el = item.select_one("time, .date")
                published = time_el.get_text(strip=True) if time_el else ""
                articles.append({
                    "source": "Investing.com",
                    "title": title,
                    "summary": summary,
                    "url": url,
                    "published": published,
                })
    except Exception as e:
        print(f"  [Investing.com] Error for {ticker}: {e}")

    # Also try Investing.com RSS
    try:
        rss_url = f"https://www.investing.com/rss/news_14.rss"  # Markets news
        feed = feedparser.parse(rss_url)
        name_lower = name.lower()
        ticker_lower = ticker.lower()
        for entry in feed.entries[:20]:
            title = entry.get("title", "")
            if name_lower in title.lower() or ticker_lower in title.lower():
                articles.append({
                    "source": "Investing.com RSS",
                    "title": title,
                    "summary": entry.get("summary", ""),
                    "url": entry.get("link", ""),
                    "published": entry.get("published", ""),
                })
    except Exception as e:
        print(f"  [Investing.com RSS] Error for {ticker}: {e}")

    return articles[:8]


def fetch_themarker(ticker, name):
    """Fetch from TheMarker (Hebrew financial news)"""
    articles = []
    try:
        url = f"https://www.themarker.com/rss/search?q={quote(name)}"
        feed = feedparser.parse(url)
        for entry in feed.entries[:6]:
            articles.append({
                "source": "TheMarker (מרקר)",
                "title": entry.get("title", ""),
                "summary": entry.get("summary", ""),
                "url": entry.get("link", ""),
                "published": entry.get("published", ""),
                "lang": "he"
            })
    except Exception as e:
        print(f"  [TheMarker] Error for {ticker}: {e}")

    # Try main RSS and filter
    try:
        feed = feedparser.parse("https://www.themarker.com/srv/rss/topic/the-capital-market")
        name_lower = name.lower()
        ticker_lower = ticker.lower()
        for entry in feed.entries[:30]:
            title = entry.get("title", "")
            summary = entry.get("summary", "")
            if name_lower in title.lower() or ticker_lower in title.lower() or \
               name_lower in summary.lower() or ticker_lower in summary.lower():
                articles.append({
                    "source": "TheMarker (מרקר)",
                    "title": title,
                    "summary": summary,
                    "url": entry.get("link", ""),
                    "published": entry.get("published", ""),
                    "lang": "he"
                })
    except Exception as e:
        pass

    return articles[:6]


def fetch_bizportal(ticker, name):
    """Fetch from Bizportal (Hebrew financial news)"""
    articles = []
    try:
        search_url = f"https://www.bizportal.co.il/search/results?q={quote(name)}"
        resp = requests.get(search_url, headers=HEADERS, timeout=10)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            items = soup.select("article, .article-preview, .news-item")[:6]
            for item in items:
                title_el = item.select_one("h2 a, h3 a, .title a")
                if not title_el:
                    continue
                title = title_el.get_text(strip=True)
                url = title_el.get("href", "")
                if url and not url.startswith("http"):
                    url = "https://www.bizportal.co.il" + url
                articles.append({
                    "source": "Bizportal (ביזפורטל)",
                    "title": title,
                    "summary": "",
                    "url": url,
                    "published": "",
                    "lang": "he"
                })
    except Exception as e:
        print(f"  [Bizportal] Error for {ticker}: {e}")
    return articles


def fetch_tase_news(ticker, name):
    """Fetch from TASE (Tel Aviv Stock Exchange) official data"""
    articles = []
    try:
        # TASE has a public API for company news
        # Search for company by name
        search_url = f"https://api.tase.co.il/api/company/search?q={quote(name)}&lang=He"
        resp = requests.get(search_url, headers=HEADERS, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            companies = data.get("Companies", [])
            if companies:
                company_id = companies[0].get("CompanyId")
                news_url = f"https://api.tase.co.il/api/company/{company_id}/news?lang=He"
                news_resp = requests.get(news_url, headers=HEADERS, timeout=10)
                if news_resp.status_code == 200:
                    news_data = news_resp.json()
                    for item in (news_data.get("News") or [])[:6]:
                        articles.append({
                            "source": "TASE (בורסה תל אביב)",
                            "title": item.get("Title", ""),
                            "summary": item.get("Summary", ""),
                            "url": item.get("Url", ""),
                            "published": item.get("PublishDate", ""),
                            "lang": "he"
                        })
    except Exception as e:
        print(f"  [TASE] Error for {ticker}: {e}")
    return articles


def fetch_stock_price(ticker, exchange):
    """Fetch current price and basic info"""
    try:
        # For TASE stocks, add .TA suffix
        yf_ticker = ticker + ".TA" if exchange == "TASE" else ticker
        stock = yf.Ticker(yf_ticker)
        info = stock.info
        hist = stock.history(period="5d")

        price = info.get("currentPrice") or info.get("regularMarketPrice")
        prev_close = info.get("previousClose") or info.get("regularMarketPreviousClose")

        change_pct = None
        if price and prev_close and prev_close != 0:
            change_pct = round(((price - prev_close) / prev_close) * 100, 2)

        return {
            "price": price,
            "currency": info.get("currency", "USD"),
            "change_pct": change_pct,
            "market_cap": info.get("marketCap"),
            "52w_high": info.get("fiftyTwoWeekHigh"),
            "52w_low": info.get("fiftyTwoWeekLow"),
            "pe_ratio": info.get("trailingPE"),
            "volume": info.get("volume"),
            "sector": info.get("sector", ""),
        }
    except Exception as e:
        print(f"  [Price] Error for {ticker}: {e}")
        return {}


def fetch_all_news(stocks):
    """Fetch news from all sources for all stocks"""
    results = []

    for stock in stocks:
        ticker = stock["ticker"]
        name = stock["name"]
        exchange = stock.get("exchange", "NASDAQ")
        lang = stock.get("lang", "en")
        is_israeli = exchange == "TASE" or lang == "he"

        print(f"  Fetching: {ticker} ({name})...")

        articles = []

        # Always fetch Yahoo Finance and Google News
        articles += fetch_yahoo_finance_news(ticker, name)
        articles += fetch_google_news_rss(ticker, name, lang)
        articles += fetch_investing_com(ticker, name)

        # Hebrew sources for Israeli stocks
        if is_israeli:
            articles += fetch_themarker(ticker, name)
            articles += fetch_bizportal(ticker, name)
            articles += fetch_tase_news(ticker, name)

        # Deduplicate by title similarity
        seen_titles = set()
        unique_articles = []
        for a in articles:
            title_key = re.sub(r'\W+', '', a["title"].lower())[:50]
            if title_key and title_key not in seen_titles:
                seen_titles.add(title_key)
                unique_articles.append(a)

        # Fetch price data
        price_data = fetch_stock_price(ticker, exchange)

        results.append({
            "ticker": ticker,
            "name": name,
            "exchange": exchange,
            "lang": lang,
            "price_data": price_data,
            "articles": unique_articles,
            "article_count": len(unique_articles),
        })

        time.sleep(1)  # Be polite to servers

    return results
