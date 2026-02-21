
# 📈 Stock Intelligence Daily Reporter

A local web app that fetches news from multiple sources (Yahoo Finance, Google News, Investing.com, TheMarker, Bizportal, TASE) and uses Groq and Ollama AI to generate daily briefings and analysis for your stock portfolio.

---

## 🚀 Quick Start


### 1. Install Python (if not already)
```bash
# Ubuntu/Debian
sudo apt install python3 python3-venv python3-pip
```


### 2. Run the app
```bash
chmod +x start.sh
./start.sh
```


Then open your browser at: **http://localhost:5000**

---

## ⚙️ First-Time Setup


1. Click **⚙ SETTINGS** in the top right
2. Enter your **Groq API key** (get one at https://console.groq.com) or ensure Ollama is running locally
3. Configure your **stocks** (ticker, name, exchange, language)
4. Set your preferred **daily report time**
5. Click **SAVE SETTINGS**
6. Click **↻ REFRESH** to generate your first report

---

## 📡 News Sources


| Source | Coverage |
|--------|----------|
| Yahoo Finance | US + dual-listed stocks |
| Google News RSS | Broad coverage, English + Hebrew |
| Investing.com | Financial news, RSS + scraping |
| TheMarker (מרקר) | Hebrew financial news |
| Bizportal (ביזפורטל) | Hebrew business news |
| TASE API | Official Tel Aviv Stock Exchange data |

---

## 🗂️ Project Structure

```
stock-reporter/
├── app.py              # Flask web server
├── news_fetcher.py     # Multi-source news fetching
├── analyzer.py         # Groq/Ollama AI analysis
├── config.py           # Configuration management
├── config.json         # Your settings (auto-created)
├── requirements.txt    # Python dependencies
├── start.sh            # Linux launcher
├── templates/
│   └── index.html      # Dashboard UI
└── data/
    └── YYYY-MM-DD.json # Daily reports (cached)
```

---

## 🕐 Automatic Daily Reports


The app automatically runs a report every day at your configured time (default 08:00).
The server must be running for this to work. To run it always-on, you can:

**Option A: Add to startup (systemd)**
```bash
# Create a service file
sudo nano /etc/systemd/system/stock-reporter.service
```
```
[Unit]
Description=Stock Intelligence Reporter
After=network.target

[Service]
Type=simple
User=YOUR_USERNAME
WorkingDirectory=/path/to/stock-reporter
ExecStart=/path/to/stock-reporter/venv/bin/python app.py
Restart=always

[Install]
WantedBy=multi-user.target
```
```bash
sudo systemctl enable stock-reporter
sudo systemctl start stock-reporter
```

**Option B: Add to crontab (simpler)**
```bash
crontab -e
# Add: @reboot cd /path/to/stock-reporter && ./start.sh
```

---


## 🔑 API Keys Needed

| Service | Where to Get | Cost |
|---------|-------------|------|
| **Groq API** | https://console.groq.com | Free |
| **Ollama** | https://ollama.com | Free (local)

NewsAPI is optional — the app uses free RSS feeds and scraping by default.

---

## 💡 Tips


- Reports are **cached daily** — refreshing on the same day re-runs analysis
- TASE stocks should use the Hebrew (`he`) language setting for TheMarker/Bizportal
- For TASE stocks on Yahoo Finance, the app automatically appends `.TA` to tickers
- If Investing.com blocks scraping, the app gracefully falls back to other sources
- If new report creation fails, the app automatically falls back to showing the last existing report
