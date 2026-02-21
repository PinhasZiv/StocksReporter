"""
Stock News Reporter - Main Flask Application
"""
import os
import json
import threading
from datetime import datetime
from flask import Flask, render_template, jsonify, request
from apscheduler.schedulers.background import BackgroundScheduler
from news_fetcher import fetch_all_news
from analyzer import analyze_stocks
from config import load_config, save_config
from stock_universe import search_stocks, get_universe, get_universe_stats

app = Flask(__name__)
scheduler = BackgroundScheduler()

DATA_DIR = "data"
os.makedirs(DATA_DIR, exist_ok=True)

def get_today_file():
    return os.path.join(DATA_DIR, f"{datetime.now().strftime('%Y-%m-%d')}.json")

def run_daily_report(force=False):
    today_file = get_today_file()
    if os.path.exists(today_file) and not force:
        print(f"[{datetime.now()}] Report already exists for today, skipping.")
        return

    config = load_config()
    stocks = config.get("stocks", [])
    if not stocks:
        print("No stocks configured.")
        return

    print(f"[{datetime.now()}] Fetching news for {len(stocks)} stocks...")
    news_data = fetch_all_news(stocks)

    print(f"[{datetime.now()}] Analyzing with Claude AI...")
    analysis = analyze_stocks(news_data, config.get("anthropic_api_key", ""))

    result = {
        "date": datetime.now().strftime("%Y-%m-%d"),
        "generated_at": datetime.now().isoformat(),
        "stocks": analysis
    }

    with open(today_file, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"[{datetime.now()}] Report saved to {today_file}")

@app.route("/")
def index():
    # Show today's report by default
    today = datetime.now().strftime("%Y-%m-%d")
    report_file = os.path.join(DATA_DIR, f"{today}.json")
    report_data = None
    if os.path.exists(report_file):
        with open(report_file, "r", encoding="utf-8") as f:
            report_data = json.load(f)
    return render_template("index.html", report=report_data, today=today)

@app.route("/api/report")
def get_report():
    date = request.args.get("date", datetime.now().strftime("%Y-%m-%d"))
    report_file = os.path.join(DATA_DIR, f"{date}.json")
    if os.path.exists(report_file):
        with open(report_file, "r", encoding="utf-8") as f:
            return jsonify(json.load(f))
    return jsonify({"error": "No report for this date"}), 404

@app.route("/api/report/dates")
def get_dates():
    files = sorted([f.replace(".json", "") for f in os.listdir(DATA_DIR) if f.endswith(".json")], reverse=True)
    return jsonify(files)

@app.route("/api/refresh", methods=["POST"])
def refresh():
    thread = threading.Thread(target=run_daily_report, kwargs={"force": True})
    thread.daemon = True
    thread.start()
    return jsonify({"status": "started"})

@app.route("/api/config", methods=["GET"])
def get_config():
    config = load_config()
    safe = {k: v for k, v in config.items() if k != "anthropic_api_key"}
    safe["has_api_key"] = bool(config.get("anthropic_api_key"))
    return jsonify(safe)

@app.route("/api/config", methods=["POST"])
def update_config():
    data = request.json
    config = load_config()
    if "stocks" in data:
        config["stocks"] = data["stocks"]
    if "anthropic_api_key" in data:
        config["anthropic_api_key"] = data["anthropic_api_key"]
    if "report_time" in data:
        config["report_time"] = data["report_time"]
    save_config(config)
    reschedule(config.get("report_time", "08:00"))
    return jsonify({"status": "saved"})

@app.route("/api/stocks/search")
def stock_search():
    query = request.args.get("q", "").strip()
    exchange = request.args.get("exchange", None)  # "US", "TASE", or None for all
    if not query:
        return jsonify([])
    results = search_stocks(query, exchange_filter=exchange, limit=25)
    return jsonify(results)

@app.route("/api/stocks/universe/status")
def universe_status():
    return jsonify(get_universe_stats())

@app.route("/api/stocks/universe/refresh", methods=["POST"])
def universe_refresh():
    def _refresh():
        get_universe(force_refresh=True)
    thread = threading.Thread(target=_refresh)
    thread.daemon = True
    thread.start()
    return jsonify({"status": "refreshing"})

@app.route("/api/status")
def status():
    today_file = get_today_file()
    return jsonify({
        "report_exists_today": os.path.exists(today_file),
        "today": datetime.now().strftime("%Y-%m-%d"),
        "time": datetime.now().strftime("%H:%M:%S")
    })

def reschedule(time_str="08:00"):
    hour, minute = map(int, time_str.split(":"))
    scheduler.remove_all_jobs()
    scheduler.add_job(run_daily_report, "cron", hour=hour, minute=minute, id="daily_report")
    print(f"Scheduled daily report at {time_str}")
    if not scheduler.running:
        scheduler.start()

if __name__ == "__main__":
    config = load_config()
    reschedule(config.get("report_time", "08:00"))
    scheduler.start()

    # Pre-load stock universe in background on startup
    def _preload_universe():
        print("[Startup] Pre-loading stock universe...")
        get_universe()
        stats = get_universe_stats()
        print(f"[Startup] Universe ready: {stats.get('us_count',0)} US, {stats.get('tase_count',0)} TASE stocks")

    t = threading.Thread(target=_preload_universe)
    t.daemon = True
    t.start()

    print("🚀 Stock Reporter running at http://localhost:5000")
    app.run(debug=False, port=5000)
