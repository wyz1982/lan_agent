#!/bin/bash
# LanAgent auto-start script - runs on user login

PROJECT_DIR="/home/wxp/lan_agent"
PID_FILE="$PROJECT_DIR/logs/api.pid"

if [ -f "$PID_FILE" ]; then
    pid=$(cat "$PID_FILE")
    if kill -0 "$pid" 2>/dev/null; then
        echo "LanAgent API already running (PID: $pid)"
        exit 0
    fi
fi

echo "Starting LanAgent API..."
cd "$PROJECT_DIR"
nohup "$PROJECT_DIR/venv/bin/python" -c "
import sys
sys.path.insert(0, '$PROJECT_DIR')
from channels.api import run_api
run_api()
" >> "$PROJECT_DIR/logs/api.log" 2>&1 &
pid=$!
echo "$pid" > "$PID_FILE"
echo "LanAgent API started (PID: $pid)"
