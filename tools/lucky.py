import os
import subprocess
import json
import logging
import urllib.request

from .base import ToolBase

LUCKY_API_URL = "http://127.0.0.1:16601"
LUCKY_OPEN_TOKEN = os.getenv("LUCKY_OPEN_TOKEN", "lghK34O0EU6V84eSW60GvWr5zCSqHqMK")


class LuckyTool(ToolBase):
    name = "lucky_manage"
    description = "管理 Lucky 内网穿透服务（状态/DDNS/端口转发/API调用）"

    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def execute(self, action: str, **kwargs):
        if action == "status":
            return self._get_status()
        elif action == "start":
            return self._run_systemctl("start", "启动")
        elif action == "stop":
            return self._run_systemctl("stop", "停止")
        elif action == "restart":
            return self._run_systemctl("restart", "重启")
        elif action == "logs":
            return self._get_logs()
        elif action == "ddns":
            return self._manage_ddns(kwargs.get("sub_action", "list"))
        elif action == "portforward":
            return self._manage_portforward(kwargs.get("sub_action", "list"), kwargs)
        elif action == "api":
            return self._call_api(kwargs.get("endpoint", ""), kwargs.get("method", "GET"), kwargs.get("data", ""))
        elif action == "version":
            return self._get_version()
        else:
            return f"错误: action 必须是 status/start/stop/restart/logs/ddns/portforward/api/version"

    def _request(self, endpoint: str, method: str = "GET", data: dict = None) -> dict:
        try:
            url = f"{LUCKY_API_URL}/{endpoint.lstrip('/')}"
            req = urllib.request.Request(url, method=method)
            req.add_header("openToken", LUCKY_OPEN_TOKEN)
            req.add_header("Content-Type", "application/json")

            if data:
                req.data = json.dumps(data).encode()

            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status == 204:
                    return {"success": True}
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            body = e.read().decode() if e.code != 404 else ""
            self.logger.error(f"Lucky API 请求失败 ({e.code}): {body}")
            return {"error": f"HTTP {e.code}", "message": body[:200]}
        except Exception as e:
            self.logger.error(f"Lucky API 请求失败: {e}")
            return {"error": str(e)}

    def _get_status(self) -> str:
        try:
            result = subprocess.run(
                "systemctl is-active lucky", shell=True, capture_output=True, text=True, timeout=5
            )
            running = result.stdout.strip() == "active"

            version = self._request("api/system/version")
            ddns = self._request("api/ddns/list")
            portforwards = self._request("api/portforward/list")

            output = "Lucky 服务状态:\n"
            output += f"  运行状态: {'✓ 运行中' if running else '✗ 未运行'}\n"
            if version:
                output += f"  版本: {version.get('version', 'N/A')}\n"
            if ddns:
                ddns_count = len(ddns.get("data", [])) if isinstance(ddns.get("data"), list) else 0
                output += f"  DDNS 记录数: {ddns_count}\n"
            if portforwards:
                pf_count = len(portforwards.get("data", [])) if isinstance(portforwards.get("data"), list) else 0
                output += f"  端口转发数: {pf_count}\n"
            output += f"  API 地址: {LUCKY_API_URL}\n"
            return output
        except Exception as e:
            return f"Lucky 状态获取失败: {e}"

    def _get_version(self) -> str:
        result = self._request("api/system/version")
        if "error" in result:
            return f"获取版本失败: {result['error']}"
        return f"Lucky 版本信息:\n  版本: {result.get('version', 'N/A')}\n  编译时间: {result.get('buildTime', 'N/A')}"

    def _run_systemctl(self, action: str, label: str) -> str:
        try:
            result = subprocess.run(
                f"sudo systemctl {action} lucky",
                shell=True, capture_output=True, text=True, timeout=30
            )
            if result.returncode == 0:
                return f"✓ Lucky 已{label}"
            return f"✗ Lucky {label}失败: {result.stderr[:200]}"
        except Exception as e:
            return f"✗ Lucky {label}出错: {e}"

    def _get_logs(self) -> str:
        try:
            result = subprocess.run(
                "journalctl -u lucky -n 30 --no-pager 2>/dev/null",
                shell=True, capture_output=True, text=True, timeout=10
            )
            lines = result.stdout.strip().split("\n")
            if not lines or lines == [""]:
                return "暂无 Lucky 日志"
            output = "Lucky 最近日志:\n"
            for line in lines[-15:]:
                parts = line.split(" ", 3)
                if len(parts) >= 4:
                    msg = parts[3][:120]
                    output += f"  {msg}\n"
            return output
        except Exception as e:
            return f"日志获取失败: {e}"

    def _manage_ddns(self, sub_action: str) -> str:
        if sub_action == "list":
            result = self._request("api/ddns/list")
            if "error" in result:
                return f"获取 DDNS 列表失败: {result['error']}"
            ddns_list = result.get("data", [])
            if not ddns_list:
                return "暂无 DDNS 记录"
            output = "DDNS 记录列表:\n"
            for ddns in ddns_list:
                status = "✓" if ddns.get("enabled") else "✗"
                output += f"  {status} {ddns.get('domain', 'N/A')} -> {ddns.get('currentIp', 'N/A')}\n"
            return output
        elif sub_action == "refresh":
            result = self._request("api/ddns/refresh", method="POST")
            if "error" in result:
                return f"刷新 DDNS 失败: {result['error']}"
            return "✓ DDNS 刷新请求已发送"
        else:
            return f"错误: ddns 的 sub_action 必须是 list 或 refresh"

    def _manage_portforward(self, sub_action: str, kwargs: dict) -> str:
        if sub_action == "list":
            result = self._request("api/portforward/list")
            if "error" in result:
                return f"获取端口转发列表失败: {result['error']}"
            pf_list = result.get("data", [])
            if not pf_list:
                return "暂无端口转发规则"
            output = "端口转发规则列表:\n"
            for pf in pf_list:
                status = "✓" if pf.get("enable") else "✗"
                proto = pf.get("protocol", "TCP")
                output += f"  {status} {proto} {pf.get('listenPort', 'N/A')} -> {pf.get('targetIp', 'N/A')}:{pf.get('targetPort', 'N/A')}\n"
            return output
        elif sub_action == "add":
            data = {
                "name": kwargs.get("name", "lanagent-forward"),
                "protocol": kwargs.get("protocol", "TCP"),
                "listenPort": kwargs.get("local_port"),
                "targetIp": kwargs.get("target_ip"),
                "targetPort": kwargs.get("target_port"),
                "enable": True
            }
            if not data["listenPort"] or not data["targetIp"] or not data["targetPort"]:
                return "错误: 添加端口转发需要提供 local_port, target_ip, target_port"
            result = self._request("api/portforward/add", method="POST", data=data)
            if "error" in result:
                return f"添加端口转发失败: {result['error']}"
            return f"✓ 端口转发已添加: {data['listenPort']} -> {data['targetIp']}:{data['targetPort']}"
        elif sub_action == "delete":
            pf_id = kwargs.get("id")
            if not pf_id:
                return "错误: 删除端口转发需要提供 id"
            result = self._request(f"api/portforward/delete/{pf_id}", method="DELETE")
            if "error" in result:
                return f"删除端口转发失败: {result['error']}"
            return f"✓ 端口转发规则已删除 (ID: {pf_id})"
        else:
            return f"错误: portforward 的 sub_action 必须是 list/add/delete"

    def _call_api(self, endpoint: str, method: str, data_str: str) -> str:
        if not endpoint:
            return "错误: 需要提供 API endpoint"
        try:
            data = json.loads(data_str) if data_str else None
        except json.JSONDecodeError:
            return f"错误: 无效的 JSON 数据: {data_str}"

        result = self._request(endpoint, method=method.upper(), data=data)
        if "error" in result:
            return f"API 调用失败: {result['error']}"
        return f"API 调用成功:\n{json.dumps(result, indent=2, ensure_ascii=False)[:1000]}"

    def get_parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["status", "start", "stop", "restart", "logs", "ddns", "portforward", "api", "version"],
                    "description": "操作类型"
                },
                "sub_action": {
                    "type": "string",
                    "description": "子操作: ddns/list/refresh, portforward/list/add/delete"
                },
                "name": {"type": "string", "description": "规则名称"},
                "protocol": {"type": "string", "enum": ["TCP", "UDP"], "description": "协议类型"},
                "local_port": {"type": "integer", "description": "监听端口"},
                "target_ip": {"type": "string", "description": "目标 IP"},
                "target_port": {"type": "integer", "description": "目标端口"},
                "id": {"type": "integer", "description": "规则 ID（删除时使用）"},
                "endpoint": {"type": "string", "description": "API 端点路径"},
                "method": {"type": "string", "enum": ["GET", "POST", "PUT", "DELETE"], "description": "HTTP 方法"},
                "data": {"type": "string", "description": "请求数据（JSON 字符串）"}
            },
            "required": ["action"]
        }
