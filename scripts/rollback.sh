#!/bin/bash
# LanAgent 配置回滚脚本
# 使用方式: sudo bash rollback.sh

BACKUP_DIR="/home/wxp/traeproj/lan_agent/backup/latest"

echo "=== LanAgent 配置回滚 ==="

# 检查备份目录
if [ ! -d "$BACKUP_DIR" ]; then
    echo "错误: 备份目录不存在 $BACKUP_DIR"
    echo "尝试查找最近的备份..."
    BACKUP_DIR=$(ls -d /home/wxp/traeproj/lan_agent/backup/* 2>/dev/null | sort -r | head -1)
    if [ -z "$BACKUP_DIR" ]; then
        echo "错误: 未找到任何备份"
        exit 1
    fi
    echo "使用备份: $BACKUP_DIR"
fi

# 停止相关服务
echo "1. 停止服务..."
systemctl stop dnsmasq mihomo nginx 2>/dev/null

# 恢复网络配置
echo "2. 恢复网络配置..."
if [ -f "$BACKUP_DIR/00-default-use-network-manager.yaml" ]; then
    cp "$BACKUP_DIR/00-default-use-network-manager.yaml" /etc/netplan/
    netplan apply
fi

# 恢复 dnsmasq
echo "3. 恢复 dnsmasq 配置..."
if [ -f "$BACKUP_DIR/dnsmasq.conf" ]; then
    cp "$BACKUP_DIR/dnsmasq.conf" /etc/dnsmasq.conf
fi

# 恢复 nginx
echo "4. 恢复 nginx 配置..."
if [ -f "$BACKUP_DIR/nginx.conf" ]; then
    cp "$BACKUP_DIR/nginx.conf" /etc/nginx/nginx.conf
fi

# 恢复 sysctl
echo "5. 恢复 sysctl 配置..."
if [ -f "$BACKUP_DIR/sysctl.conf" ]; then
    cp "$BACKUP_DIR/sysctl.conf" /etc/sysctl.conf
    sysctl -p
fi

# 恢复 iptables
echo "6. 恢复 iptables 规则..."
if [ -f "$BACKUP_DIR/iptables_backup.txt" ]; then
    iptables-restore < "$BACKUP_DIR/iptables_backup.txt"
fi

# 重启服务
echo "7. 重启服务..."
systemctl start dnsmasq mihomo nginx 2>/dev/null

echo "=== 回滚完成 ==="
echo "请验证网络连接是否正常"

# 显示网络状态
echo ""
echo "当前网络状态:"
ip addr show eth0 | grep inet
ip route show | grep default