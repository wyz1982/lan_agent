import subprocess
import logging

from .base import ToolBase, DeviceRegistry


class WakeOnLanTool(ToolBase):
    name = "wake_on_lan"
    description = "唤醒局域网内的指定主机"

    def __init__(self, device_registry: DeviceRegistry):
        self.device_registry = device_registry
        self.logger = logging.getLogger(__name__)

    def execute(self, mac_address: str = None, device_name: str = None, broadcast: str = "192.168.1.255"):
        if device_name:
            device = self.device_registry.get_by_name(device_name)
            if device:
                mac_address = device["mac"]
            else:
                return f"错误：未找到设备 '{device_name}'，请先注册设备"

        if not mac_address:
            return "错误：需要提供 MAC 地址或设备名称"

        mac_address = mac_address.upper()

        if not self._validate_mac(mac_address):
            return f"错误：MAC 地址格式无效 '{mac_address}'"

        cmd = f"wakeonlan -i {broadcast} {mac_address}"
        self.logger.info(f"执行 WOL: {cmd}")
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)

        if result.returncode == 0:
            return f"✓ 已向 MAC 地址 {mac_address} 发送唤醒信号"
        else:
            return f"✗ 唤醒失败: {result.stderr}"

    def _validate_mac(self, mac: str) -> bool:
        import re
        return bool(re.match(r'^([0-9A-F]{2}:){5}[0-9A-F]{2}$', mac))

    def get_parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "device_name": {"type": "string", "description": "设备名称（需预先注册）"},
                "mac_address": {"type": "string", "description": "MAC 地址（格式: AA:BB:CC:DD:EE:FF）"},
                "broadcast": {"type": "string", "description": "广播地址，默认 192.168.1.255"}
            },
            "required": []
        }
