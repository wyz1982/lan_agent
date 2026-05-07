import subprocess
import logging

from .base import ToolBase


class PortMappingTool(ToolBase):
    name = "port_mapping"
    description = "管理 iptables 端口转发规则"

    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def execute(self, action: str, local_port: int, target_ip: str, target_port: int):
        if action not in ["add", "delete"]:
            return "错误：action 必须是 'add' 或 'delete'"

        if action == "add":
            cmd = f"sudo iptables -t nat -A PREROUTING -p tcp --dport {local_port} -j DNAT --to-destination {target_ip}:{target_port}"
        else:
            cmd = f"sudo iptables -t nat -D PREROUTING -p tcp --dport {local_port} -j DNAT --to-destination {target_ip}:{target_port}"

        self.logger.info(f"执行端口映射: {cmd}")
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)

        if result.returncode == 0:
            save_cmd = "sudo iptables-save | sudo tee /etc/iptables/rules.v4 > /dev/null 2>&1"
            subprocess.run(save_cmd, shell=True)
            return f"✓ 端口映射已{'添加' if action == 'add' else '删除'}: 0.0.0.0:{local_port} → {target_ip}:{target_port}"
        else:
            return f"✗ 操作失败: {result.stderr}"

    def get_parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "description": "操作类型: add 或 delete"},
                "local_port": {"type": "integer", "description": "本地监听端口"},
                "target_ip": {"type": "string", "description": "目标主机 IP"},
                "target_port": {"type": "integer", "description": "目标端口"}
            },
            "required": ["action", "local_port", "target_ip", "target_port"]
        }
