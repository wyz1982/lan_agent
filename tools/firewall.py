import subprocess
import logging

from .base import ToolBase


class FirewallTool(ToolBase):
    name = "firewall_manage"
    description = "管理 iptables 防火墙规则（查看规则/开放端口/封禁IP/端口转发）"

    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def execute(self, action: str, port: int = 0, protocol: str = "tcp",
                source_ip: str = "", target_ip: str = "",
                target_port: int = 0, chain: str = "INPUT"):
        if action == "status":
            return self._get_status()
        elif action == "list":
            return self._list_rules(chain)
        elif action == "open-port":
            return self._open_port(port, protocol, source_ip)
        elif action == "close-port":
            return self._close_port(port, protocol)
        elif action == "block-ip":
            return self._block_ip(source_ip)
        elif action == "unblock-ip":
            return self._unblock_ip(source_ip)
        elif action == "nat-add":
            return self._add_nat(port, target_ip, target_port)
        elif action == "nat-delete":
            return self._delete_nat(port, target_ip, target_port)
        elif action == "save":
            return self._save_rules()
        else:
            return f"错误: action 必须是 status/list/open-port/close-port/block-ip/unblock-ip/nat-add/nat-delete/save"

    def _get_status(self) -> str:
        try:
            forward = subprocess.run(
                "sysctl net.ipv4.ip_forward 2>/dev/null | awk '{print $3}'",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()

            rules_count = subprocess.run(
                "sudo iptables -L INPUT -n --line-numbers 2>/dev/null | grep -c 'ACCEPT\\|DROP\\|REJECT' || echo 0",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()

            nat_count = subprocess.run(
                "sudo iptables -t nat -L PREROUTING -n 2>/dev/null | grep -c 'DNAT' || echo 0",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()

            blocked = subprocess.run(
                "sudo iptables -L INPUT -n 2>/dev/null | grep 'DROP' | grep -v 'policy' | wc -l",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()

            output = "防火墙状态:\n"
            output += f"  IP 转发: {'✓ 已开启' if forward == '1' else '✗ 未开启'}\n"
            output += f"  INPUT 规则数: {rules_count}\n"
            output += f"  NAT 转发规则: {nat_count}\n"
            output += f"  封禁 IP 数: {blocked}\n"
            return output
        except Exception as e:
            return f"防火墙状态获取失败: {e}"

    def _list_rules(self, chain: str = "INPUT") -> str:
        try:
            if chain == "nat":
                result = subprocess.run(
                    "sudo iptables -t nat -L PREROUTING -n --line-numbers 2>/dev/null",
                    shell=True, capture_output=True, text=True, timeout=5
                )
            else:
                result = subprocess.run(
                    f"sudo iptables -L {chain} -n --line-numbers -v 2>/dev/null",
                    shell=True, capture_output=True, text=True, timeout=5
                )
            if result.returncode == 0 and result.stdout.strip():
                return f"iptables {chain} 链规则:\n{result.stdout.rstrip()}"
            return f"{chain} 链无规则"
        except Exception as e:
            return f"规则查询失败: {e}"

    def _open_port(self, port: int, protocol: str, source_ip: str) -> str:
        if not port:
            return "错误: 需要指定端口号"
        source = f"-s {source_ip}" if source_ip else ""
        try:
            cmd = f"sudo iptables -A INPUT {source} -p {protocol} --dport {port} -j ACCEPT"
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                src = f" (来源: {source_ip})" if source_ip else ""
                return f"✓ 已开放 {protocol.upper()} 端口 {port}{src}"
            return f"✗ 操作失败: {result.stderr[:200]}"
        except Exception as e:
            return f"操作失败: {e}"

    def _close_port(self, port: int, protocol: str) -> str:
        if not port:
            return "错误: 需要指定端口号"
        try:
            result = subprocess.run(
                f"sudo iptables -D INPUT -p {protocol} --dport {port} -j ACCEPT 2>&1 || "
                f"sudo iptables -A INPUT -p {protocol} --dport {port} -j DROP",
                shell=True, capture_output=True, text=True, timeout=10
            )
            return f"✓ 已关闭 {protocol.upper()} 端口 {port}（已添加 DROP 规则）"
        except Exception as e:
            return f"操作失败: {e}"

    def _block_ip(self, source_ip: str) -> str:
        if not source_ip:
            return "错误: 需要指定 IP 地址"
        try:
            result = subprocess.run(
                f"sudo iptables -A INPUT -s {source_ip} -j DROP",
                shell=True, capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0:
                return f"✓ 已封禁 IP: {source_ip}"
            return f"✗ 封禁失败: {result.stderr[:200]}"
        except Exception as e:
            return f"操作失败: {e}"

    def _unblock_ip(self, source_ip: str) -> str:
        if not source_ip:
            return "错误: 需要指定 IP 地址"
        try:
            result = subprocess.run(
                f"sudo iptables -D INPUT -s {source_ip} -j DROP",
                shell=True, capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0:
                return f"✓ 已解封 IP: {source_ip}"
            return f"✗ 未找到该 IP 的封禁规则"
        except Exception as e:
            return f"操作失败: {e}"

    def _add_nat(self, local_port: int, target_ip: str, target_port: int) -> str:
        if not local_port or not target_ip or not target_port:
            return "错误: 需要 local_port, target_ip, target_port"
        try:
            cmd = f"sudo iptables -t nat -A PREROUTING -p tcp --dport {local_port} -j DNAT --to-destination {target_ip}:{target_port}"
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                return f"✓ 端口转发已添加: 0.0.0.0:{local_port} → {target_ip}:{target_port}"
            return f"✗ 添加失败: {result.stderr[:200]}"
        except Exception as e:
            return f"操作失败: {e}"

    def _delete_nat(self, local_port: int, target_ip: str, target_port: int) -> str:
        if not local_port or not target_ip or not target_port:
            return "错误: 需要 local_port, target_ip, target_port"
        try:
            cmd = f"sudo iptables -t nat -D PREROUTING -p tcp --dport {local_port} -j DNAT --to-destination {target_ip}:{target_port}"
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                return f"✓ 端口转发已删除: {local_port} → {target_ip}:{target_port}"
            return f"✗ 删除失败: {result.stderr[:200]}"
        except Exception as e:
            return f"操作失败: {e}"

    def _save_rules(self) -> str:
        try:
            result = subprocess.run(
                "sudo iptables-save | sudo tee /etc/iptables/rules.v4 > /dev/null 2>&1",
                shell=True, capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0:
                return "✓ 防火墙规则已持久化保存"
            return f"✗ 保存失败: {result.stderr[:200]}"
        except Exception as e:
            return f"保存失败: {e}"

    def get_parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["status", "list", "open-port", "close-port", "block-ip",
                             "unblock-ip", "nat-add", "nat-delete", "save"],
                    "description": "操作类型"
                },
                "port": {"type": "integer", "description": "端口号"},
                "protocol": {"type": "string", "enum": ["tcp", "udp"], "description": "协议类型"},
                "source_ip": {"type": "string", "description": "来源 IP 地址"},
                "target_ip": {"type": "string", "description": "转发目标 IP"},
                "target_port": {"type": "integer", "description": "转发目标端口"},
                "chain": {"type": "string", "enum": ["INPUT", "FORWARD", "nat"], "description": "规则链"}
            },
            "required": ["action"]
        }
