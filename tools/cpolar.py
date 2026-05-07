import subprocess
import json
import logging

from .base import ToolBase


class CpolarTool(ToolBase):
    name = "cpolar_manage"
    description = "管理 cpolar 内网穿透服务"

    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def execute(self, action: str = "status"):
        if action == "status":
            return self._get_status()
        elif action == "start":
            return self._run_action("start", "启动")
        elif action == "stop":
            return self._run_action("stop", "停止")
        elif action == "restart":
            return self._run_action("restart", "重启")
        elif action == "enable":
            return self._run_action("enable", "启用开机自启")
        elif action == "disable":
            return self._run_action("disable", "禁用开机自启")
        else:
            return "错误：action 必须是 status, start, stop, restart, enable, disable"

    def _run_action(self, action: str, label: str):
        try:
            result = subprocess.run(
                f"sudo systemctl {action} cpolar",
                shell=True, capture_output=True, text=True, timeout=30
            )
            if result.returncode == 0:
                return f"✓ cpolar 已{label}"
            return f"✗ cpolar {label}失败: {result.stderr}"
        except subprocess.TimeoutExpired:
            return f"✗ cpolar {label}超时"
        except Exception as e:
            return f"✗ cpolar {label}出错: {e}"

    def _get_status(self):
        try:
            sysctl = subprocess.run(
                "systemctl is-active cpolar 2>/dev/null || echo inactive",
                shell=True, capture_output=True, text=True, timeout=10
            ).stdout.strip()

            enabled = subprocess.run(
                "systemctl is-enabled cpolar 2>/dev/null || echo disabled",
                shell=True, capture_output=True, text=True, timeout=10
            ).stdout.strip()

            tunnels = self._get_tunnels()

            status_icon = "✓" if sysctl == "active" else "✗"
            enabled_icon = "✓" if enabled == "enabled" else "✗"

            output = f"cpolar 服务状态:\n"
            output += f"  运行状态: {status_icon} {sysctl}\n"
            output += f"  开机自启: {enabled_icon} {enabled}\n"

            if tunnels:
                output += f"  活跃隧道:\n"
                for t in tunnels:
                    url = t.get("public_url", "N/A")
                    name = t.get("name", "unknown")
                    output += f"    {name}: {url}\n"
            else:
                output += "  活跃隧道: 无\n"

            return output.strip()
        except Exception as e:
            return f"cpolar 状态获取失败: {e}"

    def _get_tunnels(self):
        try:
            result = subprocess.run(
                "cpolar status 2>/dev/null || curl -s http://127.0.0.1:4040/api/tunnels 2>/dev/null",
                shell=True, capture_output=True, text=True, timeout=10
            )
            raw = result.stdout.strip()

            if not raw:
                return []

            if raw.startswith("{"):
                data = json.loads(raw)
                tunnels = data.get("tunnels", [])
                return [
                    {"name": t.get("name", ""), "public_url": t.get("public_url", "")}
                    for t in tunnels
                ]

            tunnels = []
            for line in raw.split('\n'):
                if '->' in line and ('tcp://' in line or 'http' in line):
                    parts = line.strip().split()
                    tunnels.append({"name": parts[0] if parts else "", "public_url": parts[-1] if parts else ""})
            return tunnels
        except Exception:
            return []

    def get_parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "操作类型: status（查看状态）, start, stop, restart, enable, disable"
                }
            },
            "required": []
        }
