#!/bin/bash
# Stock Reporter Launcher
cd "$(dirname "$0")"

echo "🚀 Stock Intelligence Reporter"
echo "================================"

# Check Python
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 not found. Please install Python 3.9+"
    exit 1
fi

# Install dependencies if needed
if [ ! -d "venv" ]; then
    echo "📦 Creating virtual environment..."
    python3 -m venv venv
fi

source venv/bin/activate

echo "📦 Installing/checking dependencies..."
pip install -r requirements.txt -q

echo ""
echo "✅ Starting server at http://localhost:5000"
echo "   Press Ctrl+C to stop"
echo ""

python3 app.py
