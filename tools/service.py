import subprocess
import logging

from .base import ToolBase

SERVICES = {
    "mihomo": "/etc/systemd/system/mihomo.service",
    "nginx": "/lib/systemd/system/nginx.service",
    "dnsmasq": "/lib/systemd/system/dnsmasq.service",
    "cpolar": "/etc/systemd/system/cpolar.service",
}


class ServiceTool(ToolBase):
    name = "service_manage"
    description = "管理系统服务启停（mihomo/nginx/dnsmasq/cpolar 等）"

    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def execute(self, action: str, service_name: str = ""):
        if action == "list":
            return self._list_services()
        elif action == "status":
            return self._service_status(service_name)
        elif action == "start":
            return self._run_action(service_name, "start", "启动")
        elif action == "stop":
            return self._run_action(service_name, "stop", "停止")
        elif action == "restart":
            return self._run_action(service_name, "restart", "重启")
        elif action == "enable":
            return self._run_action(service_name, "enable", "启用开机自启")
        elif action == "disable":
            return self._run_action(service_name, "disable", "禁用开机自启")
        elif action == "logs":
            return self._get_logs(service_name)
        elif action == "all":
            return self._all_status()
        else:
            return f"错误: action 必须是 list/status/start/stop/restart/enable/disable/logs/all"

    def _list_services(self) -> str:
        output = "可管理服务列表:\n"
        for name, path in SERVICES.items():
            exists = "✓" if self._check_service(name) else "✗"
            active = self._check_active(name)
            output += f"  {exists} {name:10s} [{active}] {path}\n"
        return output

    def _service_status(self, service_name: str) -> str:
        if not service_name:
            return self._all_status()
        if service_name not in SERVICES:
            all_svc = ", ".join(SERVICES.keys())
            return f"错误: 不支持的服务 '{service_name}'，可选: {all_svc}"

        try:
            active = subprocess.run(
                f"systemctl is-active {service_name} 2>/dev/null",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()

            enabled = subprocess.run(
                f"systemctl is-enabled {service_name} 2>/dev/null",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()

            pid = subprocess.run(
                f"systemctl show -p MainPID {service_name} 2>/dev/null | cut -d= -f2",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()

            memory = subprocess.run(
                f"systemctl show -p MemoryCurrent {service_name} 2>/dev/null | cut -d= -f2",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()

            uptime = subprocess.run(
                f"systemctl show -p ActiveEnterTimestamp {service_name} 2>/dev/null | cut -d= -f2",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()

            icon = "✓" if active == "active" else "✗"
            mem_str = f"{int(memory) // 1024 // 1024}MB" if memory and memory != "0" else "N/A"

            output = f"服务 [{service_name}] 状态:\n"
            output += f"  运行: {icon} {active}\n"
            output += f"  自启: {'✓' if enabled == 'enabled' else '✗'} {enabled}\n"
            output += f"  PID: {pid if pid and pid != '0' else 'N/A'}\n"
            output += f"  内存: {mem_str}\n"
            if uptime:
                output += f"  启动时间: {uptime[:19]}\n"
            output += f"  配置: {SERVICES.get(service_name, 'N/A')}\n"
            return output
        except Exception as e:
            return f"状态查询失败: {e}"

    def _run_action(self, service_name: str, action: str, label: str) -> str:
        if not service_name:
            return "错误: 需要指定服务名"
        if service_name not in SERVICES:
            return f"错误: 不支持的服务 '{service_name}'"
        try:
            result = subprocess.run(
                f"sudo systemctl {action} {service_name}",
                shell=True, capture_output=True, text=True, timeout=30
            )
            if result.returncode == 0:
                return f"✓ {service_name} 已{label}"
            return f"✗ {service_name} {label}失败: {result.stderr[:200]}"
        except Exception as e:
            return f"✗ {service_name} {label}出错: {e}"

    def _get_logs(self, service_name: str) -> str:
        if not service_name:
            return "错误: 需要指定服务名"
        if service_name not in SERVICES:
            return f"错误: 不支持的服务 '{service_name}'"
        try:
            result = subprocess.run(
                f"journalctl -u {service_name} -n 30 --no-pager 2>/dev/null",
                shell=True, capture_output=True, text=True, timeout=10
            )
            lines = result.stdout.strip().split("\n")
            if not lines or lines == [""]:
                return f"{service_name} 暂无日志"
            output = f"{service_name} 最近日志:\n"
            for line in lines[-15:]:
                parts = line.split(" ", 3)
                if len(parts) >= 4:
                    msg = parts[3][:120]
                    output += f"  {msg}\n"
            return output
        except Exception as e:
            return f"日志获取失败: {e}"

    def _all_status(self) -> str:
        output = "所有服务状态:\n"
        for name in SERVICES:
            active = self._check_active(name)
            enabled = self._check_enabled(name)
            icon = "✓" if active == "active" else "✗"
            output += f"  {icon} {name:12s} [{active:8s}] 自启:{enabled}\n"
        return output

    def _check_service(self, name: str) -> bool:
        return name in SERVICES

    def _check_active(self, name: str) -> str:
        try:
            return subprocess.run(
                f"systemctl is-active {name} 2>/dev/null",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()
        except Exception:
            return "unknown"

    def _check_enabled(self, name: str) -> str:
        try:
            return subprocess.run(
                f"systemctl is-enabled {name} 2>/dev/null",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()
        except Exception:
            return "unknown"

    def get_parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["list", "status", "start", "stop", "restart", "enable", "disable", "logs", "all"],
                    "description": "操作类型"
                },
                "service_name": {
                    "type": "string",
                    "enum": list(SERVICES.keys()),
                    "description": "服务名: mihomo/nginx/dnsmasq/cpolar"
                }
            },
            "required": ["action"]
        }
