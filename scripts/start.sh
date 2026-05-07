#!/bin/bash
# scripts/start.sh - LanAgent 启动/停止/重启脚本

set -e

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
CONFIG_FILE="$PROJECT_DIR/config.py"
PID_FILE="$PROJECT_DIR/logs/lan_agent.pid"
LOG_FILE="$PROJECT_DIR/logs/lan_agent.log"

mkdir -p "$PROJECT_DIR/logs"

export PYTHONPATH="$PROJECT_DIR:$PYTHONPATH"

cmd_start() {
    if [ -f "$PID_FILE" ]; then
        pid=$(cat "$PID_FILE")
        if kill -0 "$pid" 2>/dev/null; then
            echo "LanAgent 已在运行 (PID: $pid)"
            exit 0
        fi
        rm -f "$PID_FILE"
    fi

    echo "启动 LanAgent (Shell CLI 模式)..."
    nohup python3 "$PROJECT_DIR/lan_agent.py" >> "$LOG_FILE" 2>&1 &
    pid=$!
    echo "$pid" > "$PID_FILE"
    echo "已启动 (PID: $pid)"

    sleep 1
    if kill -0 "$pid" 2>/dev/null; then
        echo "✓ 启动成功"
    else
        echo "✗ 启动失败，查看日志: tail -f $LOG_FILE"
        rm -f "$PID_FILE"
    fi
}

cmd_stop() {
    if [ ! -f "$PID_FILE" ]; then
        echo "未找到运行中的进程"
        return
    fi
    pid=$(cat "$PID_FILE")
    echo "停止 LanAgent (PID: $pid)..."
    kill "$pid" 2>/dev/null || true
    rm -f "$PID_FILE"
    echo "✓ 已停止"
}

cmd_status() {
    if [ -f "$PID_FILE" ]; then
        pid=$(cat "$PID_FILE")
        if kill -0 "$pid" 2>/dev/null; then
            echo "LanAgent 运行中 (PID: $pid)"
            return
        fi
        rm -f "$PID_FILE"
    fi
    echo "LanAgent 未运行"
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
