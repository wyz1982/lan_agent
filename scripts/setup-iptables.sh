#!/bin/bash
# LanAgent iptables 透明代理配置脚本
# 使用方式: sudo bash setup-iptables.sh

echo "=== 配置 iptables 透明代理 ==="

# 清空现有规则
iptables -F
iptables -t nat -F

# 允许回环接口
iptables -A INPUT -i lo -j ACCEPT
iptables -A OUTPUT -o lo -j ACCEPT

# 允许已建立的连接
iptables -A INPUT -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT
iptables -A OUTPUT -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT

# 允许局域网访问
iptables -A INPUT -s 192.168.1.0/24 -j ACCEPT

# 允许DNS查询
iptables -A INPUT -p udp --dport 53 -j ACCEPT
iptables -A INPUT -p tcp --dport 53 -j ACCEPT

# 允许代理端口
iptables -A INPUT -p tcp --dport 7890 -j ACCEPT  # SOCKS5
iptables -A INPUT -p tcp --dport 7891 -j ACCEPT  # HTTP
iptables -A INPUT -p tcp --dport 7892 -j ACCEPT  # 透明代理

# 允许Web管理端口
iptables -A INPUT -p tcp --dport 80 -j ACCEPT
iptables -A INPUT -p tcp --dport 443 -j ACCEPT
iptables -A INPUT -p tcp --dport 9090 -j ACCEPT  # mihomo面板

# 透明代理规则（仅对网关指向本设备的流量生效）
iptables -t nat -A PREROUTING -i eth0 -p tcp --dport 80 -j REDIRECT --to-port 7892
iptables -t nat -A PREROUTING -i eth0 -p tcp --dport 443 -j REDIRECT --to-port 7892

# 允许SSH访问
iptables -A INPUT -p tcp --dport 22 -j ACCEPT

# 设置默认策略
iptables -P INPUT DROP
iptables -P OUTPUT ACCEPT
iptables -P FORWARD ACCEPT

echo "=== iptables 配置完成 ==="
echo "规则列表:"
iptables -t nat -L -n