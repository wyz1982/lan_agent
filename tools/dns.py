import subprocess
import logging

from .base import ToolBase


class DnsTool(ToolBase):
    name = "dns_manage"
    description = "管理 dnsmasq DNS 缓存服务（状态/启停/日志/解析测试/配置）"

    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.dns_server = "192.168.1.77"

    def execute(self, action: str, domain: str = "",
                upstream: str = "", cache_size: int = 0):
        if action == "status":
            return self._get_status()
        elif action == "start":
            return self._run_systemctl("start", "启动")
        elif action == "stop":
            return self._run_systemctl("stop", "停止")
        elif action == "restart":
            return self._run_systemctl("restart", "重启")
        elif action == "test":
            return self._test_resolve(domain)
        elif action == "logs":
            return self._get_logs()
        elif action == "flush":
            return self._flush_cache()
        elif action == "stats":
            return self._get_stats()
        else:
            return f"错误: action 必须是 status/start/stop/restart/test/logs/flush/stats"

    def _get_status(self) -> str:
        try:
            result = subprocess.run(
                "systemctl is-active dnsmasq", shell=True, capture_output=True, text=True, timeout=5
            )
            running = result.stdout.strip() == "active"

            cache_sz = subprocess.run(
                "journalctl -u dnsmasq --no-pager 2>/dev/null | grep 'cache size' | tail -1",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()

            queries = subprocess.run(
                "grep -c 'query\\[' /var/log/dnsmasq.log 2>/dev/null || echo 0",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()

            output = "DNS 服务状态:\n"
            output += f"  运行状态: {'✓ 运行中' if running else '✗ 未运行'}\n"
            output += f"  监听地址: {self.dns_server}:53\n"
            output += f"  累计查询: {queries} 次\n"
            if cache_sz:
                output += f"  缓存信息: {cache_sz[-80:]}\n"
            output += "  上游 DNS: 223.5.5.5, 223.6.6.6, 119.29.29.29, 114.114.114.114\n"
            output += f"  使用方式: nslookup www.baidu.com {self.dns_server}\n"
            return output
        except Exception as e:
            return f"DNS 状态获取失败: {e}"

    def _run_systemctl(self, action: str, label: str) -> str:
        try:
            result = subprocess.run(
                f"sudo systemctl {action} dnsmasq",
                shell=True, capture_output=True, text=True, timeout=30
            )
            if result.returncode == 0:
                return f"✓ DNS 服务已{label}"
            return f"✗ DNS {label}失败: {result.stderr[:200]}"
        except Exception as e:
            return f"✗ DNS {label}出错: {e}"

    def _test_resolve(self, domain: str) -> str:
        if not domain:
            domain = "www.baidu.com"
        try:
            result = subprocess.run(
                f"nslookup {domain} {self.dns_server} 2>&1",
                shell=True, capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0:
                lines = result.stdout.strip().split("\n")
                ips = [l.split()[-1] for l in lines if "Address" in l and self.dns_server not in l]
                output = f"DNS 解析测试: {domain}\n"
                output += f"  使用 DNS 服务器: {self.dns_server}\n"
                output += "  解析结果:\n"
                for ip in ips[:5]:
                    output += f"    → {ip}\n"
                output += f"\n  完整响应:\n{result.stdout[:300]}"
                return output
            return f"解析失败:\n{result.stderr[:200]}"
        except Exception as e:
            return f"测试失败: {e}"

    def _get_logs(self) -> str:
        try:
            result = subprocess.run(
                "tail -30 /var/log/dnsmasq.log 2>/dev/null || journalctl -u dnsmasq -n 30 --no-pager 2>/dev/null",
                shell=True, capture_output=True, text=True, timeout=10
            )
            lines = result.stdout.strip().split("\n")
            if not lines or lines == [""]:
                return "暂无 DNS 日志"
            output = "DNS 最近查询:\n"
            for line in lines[-15:]:
                if "query" in line or "cached" in line:
                    parts = line.split()
                    ts = parts[0] if parts else ""
                    output += f"  {line[:120]}\n"
            if output.strip() == "DNS 最近查询:":
                output += "  (无查询记录)\n"
            return output
        except Exception as e:
            return f"日志获取失败: {e}"

    def _flush_cache(self) -> str:
        try:
            result = subprocess.run(
                "sudo systemctl restart dnsmasq",
                shell=True, capture_output=True, text=True, timeout=30
            )
            if result.returncode == 0:
                return "✓ DNS 缓存已清空（服务已重启）"
            return f"✗ 清空失败: {result.stderr[:200]}"
        except Exception as e:
            return f"清空缓存失败: {e}"

    def _get_stats(self) -> str:
        try:
            queries = subprocess.run(
                "grep -c 'query\\[' /var/log/dnsmasq.log 2>/dev/null || echo 0",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()

            cached = subprocess.run(
                "grep -c 'cached' /var/log/dnsmasq.log 2>/dev/null || echo 0",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()

            failed = subprocess.run(
                "grep -c 'failed' /var/log/dnsmasq.log 2>/dev/null || echo 0",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()

            top_domains = subprocess.run(
                r"grep -oP 'query\[\w+\] \K\S+' /var/log/dnsmasq.log 2>/dev/null | sort | uniq -c | sort -rn | head -10",
                shell=True, capture_output=True, text=True, timeout=10
            ).stdout.strip()

            output = "DNS 统计信息:\n"
            output += f"  总查询次数: {queries}\n"
            output += f"  缓存命中: {cached}\n"
            output += f"  查询失败: {failed}\n"
            if top_domains:
                output += "  最常查询域名:\n"
                for line in top_domains.split("\n")[:5]:
                    output += f"    {line}\n"
            return output
        except Exception as e:
            return f"统计获取失败: {e}"

    def get_parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["status", "start", "stop", "restart", "test", "logs", "flush", "stats"],
                    "description": "操作类型"
                },
                "domain": {
                    "type": "string",
                    "description": "要测试解析的域名（默认 www.baidu.com）"
                }
            },
            "required": ["action"]
        }
