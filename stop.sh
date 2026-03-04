#!/bin/bash
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="$SCRIPT_DIR/server.pid"

if [ -f "$PID_FILE" ]; then
  PID=$(cat "$PID_FILE")
  if kill "$PID" 2>/dev/null; then
    echo "Stopped server (PID $PID)"
  else
    echo "Process $PID not running"
  fi
  rm -f "$PID_FILE"
else
  # Fallback: find by port
  PID=$(lsof -ti :8000)
  if [ -z "$PID" ]; then
    echo "No server running on port 8000"
  else
    kill $PID && echo "Stopped server (PID $PID)"
  fi
fi
