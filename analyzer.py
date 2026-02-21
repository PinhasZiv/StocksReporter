"""
Stock Analyzer — Multi-provider AI with automatic fallback chain:
    1. Groq (Llama 3)               — free tier (very fast, generous limits)
    2. Ollama (local)               — fully free, runs on your PC
    3. Placeholder                  — raw news, no analysis

Configure in .env:
  CLAUDE_API_KEY=sk-ant-...
  GEMINI_API_KEY=AIza...          (get free at aistudio.google.com)
  GROQ_API_KEY=gsk_...            (get free at console.groq.com)
  OLLAMA_MODEL=gemma3             (default, install from ollama.com)
  OLLAMA_URL=http://localhost:11434
"""
import json
import re
import requests
from config import load_env

ANALYSIS_PROMPT = """You are a professional financial analyst. Analyze the news below and return ONLY a valid JSON object — no markdown, no extra text, just raw JSON.

Stock: {name} ({ticker}) | Exchange: {exchange} | Price: {price_info}

News ({count} articles):
{articles_text}

Return exactly this JSON structure:
{{
  "sentiment": "bullish|bearish|neutral",
  "sentiment_score": <integer -10 to 10>,
  "summary": "<2-3 sentence summary of key news>",
  "key_developments": ["<item>", "<item>", "<item>"],
  "risks": ["<risk>", "<risk>"],
  "opportunities": ["<opportunity>", "<opportunity>"],
  "price_outlook": "<short-term outlook based on this news>",
  "recommendation": "strong_buy|buy|hold|sell|strong_sell",
  "confidence": <integer 1-10>,
  "analyst_note": "<one sentence professional take>",
  "hebrew_summary": "<Hebrew summary if Israeli stock, else empty string>",
  "ai_provider": ""
}}"""


def format_price_info(price_data):
    if not price_data or not price_data.get("price"):
        return "unavailable"
    price = price_data.get("price")
    currency = price_data.get("currency", "USD")
    change = price_data.get("change_pct")
    change_str = f" ({'+' if change >= 0 else ''}{change}%)" if change is not None else ""
    return f"{currency} {price}{change_str}"


def format_articles(articles):
    if not articles:
        return "No news articles found."
    lines = []
    for i, a in enumerate(articles[:15], 1):
        lines.append(f"{i}. [{a.get('source','')}] {a.get('title','')}")
        if a.get("summary"):
            lines.append(f"   {a['summary'][:300]}")
        lines.append("")
    return "\n".join(lines)


def extract_json(raw: str) -> dict:
    """Robustly extract JSON from a model response."""
    raw = raw.strip()
    # Strip markdown fences
    raw = re.sub(r"^```(?:json)?", "", raw, flags=re.MULTILINE).strip()
    raw = re.sub(r"```$", "", raw, flags=re.MULTILINE).strip()
    try:
        return json.loads(raw)
    except Exception:
        pass
    # Find first {...} block
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if m:
        try:
            return json.loads(m.group())
        except Exception:
            pass
    return {}




# ── Provider: Groq (free, fast Llama) ────────────────────────────────────────

def analyze_with_groq(prompt: str, api_key: str) -> dict:
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    body = {
        "model": "llama-3.3-70b-versatile",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
        "max_tokens": 1024,
    }
    resp = requests.post(url, json=body, headers=headers, timeout=30)
    resp.raise_for_status()
    text = resp.json()["choices"][0]["message"]["content"]
    return extract_json(text)


# ── Provider: Ollama (local) ──────────────────────────────────────────────────

def analyze_with_ollama(prompt: str, base_url: str, model: str) -> dict:
    url = f"{base_url.rstrip('/')}/api/generate"
    body = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.3, "num_predict": 1024}
    }
    resp = requests.post(url, json=body, timeout=120)
    resp.raise_for_status()
    return extract_json(resp.json().get("response", ""))


# ── Main ──────────────────────────────────────────────────────────────────────

def analyze_stocks(stocks_data, api_key):
    env = load_env()
    groq_key     = env.get("GROQ_API_KEY") or ""
    ollama_url   = env.get("OLLAMA_URL", "http://localhost:11434")
    ollama_model = env.get("OLLAMA_MODEL", "gemma3")

    providers = _detect_providers(groq_key, ollama_url, ollama_model)
    if providers:
        print(f"  [Analyzer] Provider chain: {' → '.join(providers)}")
    else:
        print("  [Analyzer] No AI provider — showing raw news only")

    results = []
    for stock in stocks_data:
        print(f"  Analyzing: {stock['ticker']}...")
        prompt = ANALYSIS_PROMPT.format(
            name=stock["name"], ticker=stock["ticker"], exchange=stock["exchange"],
            price_info=format_price_info(stock["price_data"]),
            count=len(stock["articles"]),
            articles_text=format_articles(stock["articles"]),
        )
        analysis = _try_providers(prompt, providers, groq_key, ollama_url, ollama_model)
        results.append({**stock, "analysis": analysis})

    return results


def _detect_providers(groq_key, ollama_url, ollama_model):
    available = []
    if groq_key:
        available.append("groq")
    try:
        r = requests.get(f"{ollama_url.rstrip('/')}/api/tags", timeout=3)
        if r.status_code == 200:
            models = [m["name"] for m in r.json().get("models", [])]
            match = next((m for m in models if ollama_model in m), None)
            if match:
                available.append(f"ollama:{match.split(':')[0]}")
            elif models:
                fallback = models[0].split(":")[0]
                available.append(f"ollama:{fallback}")
                print(f"  [Analyzer] Ollama: '{ollama_model}' not found, using '{fallback}'")
    except Exception:
        pass
    return available


def _try_providers(prompt, providers, groq_key, ollama_url, ollama_model):
    for provider in providers:
        try:
            result = {}
            if provider == "groq":
                result = analyze_with_groq(prompt, groq_key)
                if result:
                    result["ai_provider"] = "Groq Llama 3.3 70B"

            elif provider.startswith("ollama:"):
                model = provider.split(":", 1)[1]
                result = analyze_with_ollama(prompt, ollama_url, model)
                if result:
                    result["ai_provider"] = f"Ollama ({model})"

            if result:
                return result

        except Exception as e:
            print(f"  [Analyzer] {provider} failed: {e} — trying next...")
            continue

    return _placeholder_analysis()


def _placeholder_analysis():
    return {
        "sentiment": "neutral",
        "sentiment_score": 0,
        "summary": "No AI provider available. Get a free key: GEMINI_API_KEY from aistudio.google.com, or GROQ_API_KEY from console.groq.com",
        "key_developments": [],
        "risks": [],
        "opportunities": [],
        "price_outlook": "N/A",
        "recommendation": "hold",
        "confidence": 0,
        "analyst_note": "Add a free API key to your .env file to enable AI analysis.",
        "hebrew_summary": "",
        "ai_provider": "None"
    }
