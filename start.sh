#!/bin/bash
# ============================================================
# CatalogGen — Local startup script
# Usage:
#   ./start.sh           # local only (localhost:8000)
#   ./start.sh --host    # accessible on local network (0.0.0.0:8000)
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# ---- Python environment ----
# Recreate venv if pip is missing (can happen after macOS Python updates)
if [ ! -d ".venv" ] || ! .venv/bin/pip --version &>/dev/null; then
  echo "🐍 Creating virtual environment..."
  rm -rf .venv
  python3 -m venv .venv
fi

echo "📦 Installing dependencies..."
.venv/bin/pip install -q -r requirements.txt

# ---- Env file ----
if [ ! -f ".env" ]; then
  echo "📝 Creating .env from .env.example (please edit it to add your Gemini API key)"
  cp .env.example .env
fi

# ---- Create directories ----
mkdir -p uploads generated data

# ---- Determine host ----
HOST="127.0.0.1"
if [[ "$1" == "--host" || "$1" == "-h" ]]; then
  HOST="0.0.0.0"
fi

# ---- Start server in background ----
LOG="$SCRIPT_DIR/server.log"
nohup .venv/bin/uvicorn app.main:app --host "$HOST" --port 8000 > "$LOG" 2>&1 &
PID=$!
echo $PID > "$SCRIPT_DIR/server.pid"

echo ""
echo "✅ CatalogGen started (PID $PID)"
echo "   http://${HOST}:8000"
echo "   Logs: tail -f $LOG"
echo "   Stop: ./stop.sh"
echo ""
