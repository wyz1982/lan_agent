import subprocess
import logging

from .base import ToolBase


class SystemTool(ToolBase):
    name = "system_info"
    description = "查看系统运行状态（CPU/内存/磁盘/网络/运行时间）"

    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def execute(self, info_type: str = "all"):
        if info_type == "cpu":
            return self._get_cpu_info()
        elif info_type == "memory":
            return self._get_memory_info()
        elif info_type == "disk":
            return self._get_disk_info()
        elif info_type == "uptime":
            return self._get_uptime()
        elif info_type == "network":
            return self._get_network_info()
        elif info_type == "all":
            parts = [
                self._get_cpu_info(),
                self._get_memory_info(),
                self._get_disk_info(),
                self._get_uptime(),
                self._get_network_info(),
            ]
            return "\n---\n".join(parts)
        else:
            return f"错误：不支持的查询类型 '{info_type}'，可选：cpu, memory, disk, uptime, network, all"

    def _get_cpu_info(self):
        try:
            result = subprocess.run(
                "top -bn1 | grep 'Cpu(s)' | awk '{print $2+$4}'",
                shell=True, capture_output=True, text=True, timeout=10
            )
            usage = result.stdout.strip()
            model = subprocess.run(
                "cat /proc/cpuinfo | grep 'model name' | head -1 | cut -d: -f2",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()
            cores = subprocess.run(
                "nproc",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()
            temp = subprocess.run(
                "cat /sys/class/thermal/thermal_zone0/temp 2>/dev/null || echo 'N/A'",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()
            if temp and temp != 'N/A':
                temp = f"{int(temp) / 1000:.1f}°C"
            return f"CPU: {usage}% | {cores} 核 | {model} | 温度: {temp}"
        except Exception as e:
            return f"CPU 信息获取失败: {e}"

    def _get_memory_info(self):
        try:
            result = subprocess.run(
                "free -h | grep Mem",
                shell=True, capture_output=True, text=True, timeout=5
            )
            parts = result.stdout.split()
            if len(parts) >= 3:
                total, used, free = parts[1], parts[2], parts[3]
                return f"内存: 总计 {total} | 已用 {used} | 剩余 {free}"
            return f"内存: {result.stdout.strip()}"
        except Exception as e:
            return f"内存信息获取失败: {e}"

    def _get_disk_info(self):
        try:
            result = subprocess.run(
                "df -h / | tail -1",
                shell=True, capture_output=True, text=True, timeout=5
            )
            parts = result.stdout.split()
            if len(parts) >= 4:
                total, used, avail, pct = parts[1], parts[2], parts[3], parts[4]
                return f"磁盘: 总计 {total} | 已用 {used} | 可用 {avail} | 使用率 {pct}"
            return f"磁盘: {result.stdout.strip()}"
        except Exception as e:
            return f"磁盘信息获取失败: {e}"

    def _get_uptime(self):
        try:
            result = subprocess.run(
                "uptime -p",
                shell=True, capture_output=True, text=True, timeout=5
            )
            uptime_str = result.stdout.strip().replace('up ', '')
            load = subprocess.run(
                "cat /proc/loadavg | awk '{print $1, $2, $3}'",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()
            return f"运行时间: {uptime_str} | 负载: {load}"
        except Exception as e:
            return f"运行时间获取失败: {e}"

    def _get_network_info(self):
        try:
            interfaces = subprocess.run(
                "ip -o link show | awk -F': ' '{print $2}' | grep -v lo",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip().split('\n')
            parts = []
            for iface in interfaces:
                if not iface:
                    continue
                rx = subprocess.run(
                    f"cat /sys/class/net/{iface}/statistics/rx_bytes 2>/dev/null || echo 0",
                    shell=True, capture_output=True, text=True, timeout=5
                ).stdout.strip()
                tx = subprocess.run(
                    f"cat /sys/class/net/{iface}/statistics/tx_bytes 2>/dev/null || echo 0",
                    shell=True, capture_output=True, text=True, timeout=5
                ).stdout.strip()
                ip_addr = subprocess.run(
                    f"ip -4 addr show {iface} 2>/dev/null | grep inet | awk '{{print $2}}' | head -1",
                    shell=True, capture_output=True, text=True, timeout=5
                ).stdout.strip()
                rx_hr = self._format_bytes(int(rx)) if rx.isdigit() else 'N/A'
                tx_hr = self._format_bytes(int(tx)) if tx.isdigit() else 'N/A'
                ip_part = f" [{ip_addr}]" if ip_addr else ""
                parts.append(f"  {iface}{ip_part}: 收 {rx_hr} / 发 {tx_hr}")
            return "网络接口:\n" + "\n".join(parts) if parts else "未发现网络接口（除 lo 外）"
        except Exception as e:
            return f"网络信息获取失败: {e}"

    def _format_bytes(self, n: int) -> str:
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if n < 1024:
                return f"{n:.1f} {unit}"
            n /= 1024
        return f"{n:.1f} PB"

    def get_parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "info_type": {
                    "type": "string",
                    "description": "查询类型: cpu, memory, disk, uptime, network, all（默认）"
                }
            },
            "required": []
        }
