import subprocess
import logging

from .base import ToolBase


class SpeedTestTool(ToolBase):
    name = "speed_test"
    description = "测试网络带宽"

    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def execute(self, mode: str = "external"):
        if mode == "external":
            cmd = "speedtest-cli --simple"
        else:
            cmd = f"iperf3 -c {mode}" if mode != "external" else None

        if not cmd:
            return "错误：目前仅支持外网测速 (mode='external')"

        self.logger.info(f"执行网速测试: {cmd}")
        try:
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=120)
        except subprocess.TimeoutExpired:
            return "✗ 测速超时（超过120秒）"

        if result.returncode == 0:
            return f"网络测速结果:\n{result.stdout.strip()}"
        else:
            return f"✗ 测速失败: {result.stderr}"

    def get_parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "mode": {"type": "string", "description": "测速模式: external (外网)"}
            },
            "required": []
        }
