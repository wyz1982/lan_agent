#!/bin/bash
# scripts/start-api.sh - LanAgent REST API 启动/停止/重启脚本

set -e

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PID_FILE="$PROJECT_DIR/logs/api.pid"
LOG_FILE="$PROJECT_DIR/logs/api.log"

mkdir -p "$PROJECT_DIR/logs"

export PYTHONPATH="$PROJECT_DIR:$PYTHONPATH"

cmd_start() {
    if [ -f "$PID_FILE" ]; then
        pid=$(cat "$PID_FILE")
        if kill -0 "$pid" 2>/dev/null; then
            echo "API 服务已在运行 (PID: $pid)"
            exit 0
        fi
        rm -f "$PID_FILE"
    fi

    echo "启动 LanAgent REST API..."
    nohup "$PROJECT_DIR/venv/bin/python" -c "
import sys
sys.path.insert(0, '$PROJECT_DIR')
from channels.api import run_api
run_api()
" >> "$LOG_FILE" 2>&1 &
    pid=$!
    echo "$pid" > "$PID_FILE"
    echo "已启动 (PID: $pid)"

    sleep 2
    if kill -0 "$pid" 2>/dev/null; then
        echo "✓ API 启动成功"
    else
        echo "✗ API 启动失败，查看日志: tail -f $LOG_FILE"
        rm -f "$PID_FILE"
    fi
}

cmd_stop() {
    if [ ! -f "$PID_FILE" ]; then
        echo "未找到运行中的 API 进程"
        return
    fi
    pid=$(cat "$PID_FILE")
    echo "停止 API 服务 (PID: $pid)..."
    kill "$pid" 2>/dev/null || true
    rm -f "$PID_FILE"
    echo "✓ 已停止"
}

cmd_status() {
    if [ -f "$PID_FILE" ]; then
        pid=$(cat "$PID_FILE")
        if kill -0 "$pid" 2>/dev/null; then
            echo "API 服务运行中 (PID: $pid)"
            return
        fi
        rm -f "$PID_FILE"
    fi
    echo "API 服务未运行"
}

case "${1:-status}" in
    start)   cmd_start  ;;
    stop)    cmd_stop   ;;
    restart) cmd_stop; sleep 1; cmd_start ;;
    status)  cmd_status ;;
    *)
        echo "用法: $0 {start|stop|restart|status}"
        exit 1
        ;;
esac
