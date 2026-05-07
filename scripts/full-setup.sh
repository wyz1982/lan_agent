#!/bin/bash
# LanAgent 完整配置脚本
# 使用方式: sudo bash full-setup.sh

echo "=== LanAgent 软路由完整配置 ==="
echo ""

# 1. 创建备份
echo "1. 创建配置备份..."
BACKUP_DIR="/home/wxp/traeproj/lan_agent/backup/$(date +%Y%m%d_%H%M%S)"
mkdir -p "$BACKUP_DIR"
cp /etc/dnsmasq.conf "$BACKUP_DIR/" 2>/dev/null || true
cp /etc/nginx/nginx.conf "$BACKUP_DIR/" 2>/dev/null || true
cp /etc/sysctl.conf "$BACKUP_DIR/" 2>/dev/null || true
cp /etc/netplan/*.yaml "$BACKUP_DIR/" 2>/dev/null || true
cp /etc/systemd/system/mihomo.service "$BACKUP_DIR/" 2>/dev/null || true
iptables-save > "$BACKUP_DIR/iptables_backup.txt" 2>/dev/null || true
ip addr show > "$BACKUP_DIR/network_info.txt"
ip route show > "$BACKUP_DIR/routing_info.txt"
ln -sf "$BACKUP_DIR" /home/wxp/traeproj/lan_agent/backup/latest
echo "   备份已保存: $BACKUP_DIR"

# 2. 配置静态IP
echo ""
echo "2. 配置静态IP..."
cp /home/wxp/traeproj/lan_agent/configs/network-static.yaml /etc/netplan/01-lanagent-static.yaml
netplan apply
echo "   静态IP配置完成: 192.168.1.77/24"

# 3. 配置内核参数
echo ""
echo "3. 配置内核参数..."
cp /home/wxp/traeproj/lan_agent/configs/sysctl.conf /etc/sysctl.conf
sysctl -p
echo "   IP转发已开启"

# 4. 配置 dnsmasq
echo ""
echo "4. 配置 dnsmasq..."
cp /home/wxp/traeproj/lan_agent/configs/dnsmasq.conf /etc/dnsmasq.conf
systemctl restart dnsmasq
echo "   dnsmasq 已重启"

# 5. 配置 iptables
echo ""
echo "5. 配置 iptables..."
bash /home/wxp/traeproj/lan_agent/scripts/setup-iptables.sh

# 6. 验证配置
echo ""
echo "=== 配置验证 ==="
echo ""
echo "网络配置:"
ip addr show eth0 | grep inet
echo ""
echo "路由配置:"
ip route show | grep default
echo ""
echo "服务状态:"
systemctl is-active dnsmasq mihomo nginx
echo ""
echo "=== 配置完成 ==="
echo ""
echo "下一步操作:"
echo "1. 将主路由器DHCP的DNS设置为: 192.168.1.77"
echo "2. 需要代理的设备可设置网关为: 192.168.1.77"
echo "3. 或在设备上配置SOCKS5代理: 192.168.1.77:7890"
echo ""
echo "回滚命令: sudo bash /home/wxp/traeproj/lan_agent/scripts/rollback.sh"