#!/bin/bash
# install.sh - LanAgent 智能局域网管理助手 安装脚本

set -e

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "=========================================="
echo "  LanAgent 智能局域网管理助手"
echo "  安装脚本 v1.0"
echo "=========================================="

# 检查 root 权限
if [ "$(id -u)" != "0" ]; then
    echo "需要以 root 用户运行 (sudo ./install.sh)"
    exit 1
fi

echo ""
echo "[1/5] 更新系统软件包..."
apt-get update -qq

echo "[2/5] 安装系统依赖..."
apt-get install -y -qq \
    python3-pip python3-venv \
    wakeonlan arp-scan \
    iptables iptables-persistent \
    speedtest-cli iperf3 \
    net-tools dnsutils > /dev/null 2>&1

echo "[3/5] 安装 Python 依赖..."
pip3 install -q -r "$PROJECT_DIR/requirements.txt"

echo "[4/5] 设置目录权限..."
chmod +x "$PROJECT_DIR/lan_agent.py"
chmod +x "$PROJECT_DIR/scripts/"*.sh
chown -R wxp:wxp "$PROJECT_DIR"

echo "[5/5] 创建 systemd 服务..."
cat > /etc/systemd/system/lan-agent.service << 'SERVICEEOF'
[Unit]
Description=LanAgent - AI 局域网管理助手 (CLI)
After=network.target

[Service]
Type=simple
User=wxp
WorkingDirectory=/home/wxp/traeproj/lan_agent
ExecStart=/usr/bin/python3 /home/wxp/traeproj/lan_agent/lan_agent.py
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
SERVICEEOF

cat > /etc/systemd/system/lan-agent-api.service << 'SERVICEEOF'
[Unit]
Description=LanAgent - REST API 服务
After=network.target
After=lan-agent.service

[Service]
Type=simple
User=wxp
WorkingDirectory=/home/wxp/traeproj/lan_agent
ExecStart=/usr/bin/python3 /home/wxp/traeproj/lan_agent/channels/api.py
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
SERVICEEOF

systemctl daemon-reload

echo ""
echo "=========================================="
echo "  安装完成！"
echo "=========================================="
echo ""
echo "使用方式："
echo ""
echo "  1. 设置环境变量 OPENAI_API_KEY"
echo "     export OPENAI_API_KEY='your-api-key'"
echo ""
echo "  2. Shell CLI 模式："
echo "     python3 lan_agent.py"
echo ""
echo "  3. REST API 模式："
echo "     python3 channels/api.py"
echo ""
echo "  4. 管理脚本："
echo "     ./scripts/start.sh {start|stop|restart|status}"
echo "     ./scripts/start-api.sh {start|stop|restart|status}"
echo ""
echo "  5. 注册设备示例："
echo '     python3 -c "
from tools import DeviceRegistry
db = DeviceRegistry(\"/home/wxp/traeproj/lan_agent/data/devices.json\")
db.register(\"wxpserver\", \"192.168.1.74\", \"AA:BB:CC:DD:EE:FF\", \"文件服务器\")
db.register(\"router\", \"192.168.1.1\", \"11:22:33:44:55:66\", \"主路由器\")
print(\"设备注册完成\")
"'
echo ""
