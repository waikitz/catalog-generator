#!/bin/bash
PORT=8000
PID=$(lsof -ti :$PORT)
if [ -z "$PID" ]; then
  echo "No server running on port $PORT"
else
  kill $PID && echo "Stopped server (PID $PID)"
fi
