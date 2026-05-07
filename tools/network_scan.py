import subprocess
import logging

from .base import ToolBase


class NetworkScanTool(ToolBase):
    name = "network_scan"
    description = "扫描局域网内在线设备"

    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def execute(self, subnet: str = "192.168.1.0/24"):
        self.logger.info(f"执行网络扫描: {subnet}")
        cmd = "sudo arp-scan --localnet"
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)

        if result.returncode == 0:
            devices = self._parse_result(result.stdout)
            return self._format_output(devices)
        else:
            return f"✗ 扫描失败: {result.stderr}"

    def _parse_result(self, raw: str):
        devices = []
        for line in raw.strip().split('\n'):
            parts = line.split()
            if len(parts) >= 2 and self._is_ip(parts[0]):
                ip = parts[0]
                mac = parts[1]
                hostname = ' '.join(parts[2:]) if len(parts) > 2 else '未知'
                devices.append({"ip": ip, "mac": mac, "hostname": hostname})
        return devices

    def _is_ip(self, text: str) -> bool:
        parts = text.split('.')
        if len(parts) != 4:
            return False
        for p in parts:
            if not p.isdigit():
                return False
            val = int(p)
            if val < 0 or val > 255:
                return False
        return True

    def _format_output(self, devices):
        if not devices:
            return "未发现在线设备"
        output = "局域网设备扫描结果:\n"
        output += "┌────────────────┬─────────────────┬──────────────┐\n"
        output += "│ IP             │ MAC             │ 设备名        │\n"
        output += "├────────────────┼─────────────────┼──────────────┤\n"
        for dev in devices:
            output += f"│ {dev['ip']:15} │ {dev['mac']:16} │ {dev['hostname']:12} │\n"
        output += "└────────────────┴─────────────────┴──────────────┘\n"
        output += f"共发现 {len(devices)} 台设备"
        return output

    def get_parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "subnet": {"type": "string", "description": "子网地址，默认 192.168.1.0/24"}
            },
            "required": []
        }
