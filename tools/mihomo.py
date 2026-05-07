import subprocess
import json
import logging
import urllib.request

from .base import ToolBase

MIHOMO_API = "http://127.0.0.1:9090"
MIHOMO_SECRET = "lanagent"
MIHOMO_CONFIG_DIR = "/home/wxp/traeproj/clash/config"
MIHOMO_CONFIG_FILE = f"{MIHOMO_CONFIG_DIR}/config.yaml"


class MihomoTool(ToolBase):
    name = "mihomo_manage"
    description = "管理 mihomo 代理服务（查看状态/启动/停止/切换模式/配置管理）"

    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def execute(self, action: str, mode: str = "", config_path: str = ""):
        if action == "status":
            return self._get_status()
        elif action == "start":
            return self._run_systemctl("start", "启动")
        elif action == "stop":
            return self._run_systemctl("stop", "停止")
        elif action == "restart":
            return self._run_systemctl("restart", "重启")
        elif action == "mode":
            return self._switch_mode(mode)
        elif action == "reload":
            return self._reload_config()
        elif action == "logs":
            return self._get_logs()
        elif action == "test":
            return self._test_proxy()
        elif action == "tun":
            return self._toggle_tun(mode)
        elif action == "nodes":
            return self._list_nodes()
        else:
            return f"错误: action 必须是 status/start/stop/restart/mode/reload/logs/test/tun/nodes"

    def _request(self, path: str) -> dict:
        try:
            req = urllib.request.Request(f"{MIHOMO_API}{path}")
            req.add_header("Authorization", f"Bearer {MIHOMO_SECRET}")
            with urllib.request.urlopen(req, timeout=5) as resp:
                return json.loads(resp.read().decode())
        except Exception as e:
            self.logger.error(f"mihomo API 请求失败: {e}")
            return {}

    def _get_status(self) -> str:
        try:
            ver = self._request("/version")
            if not ver:
                return "✗ mihomo 服务未运行或 API 不可用"

            info = self._request("/proxies")
            proxies = info.get("proxies", {})
            groups = {k: v for k, v in proxies.items() if v.get("type") in ("Selector", "URLTest", "Fallback")}
            default = groups.get("Default Proxy", {})
            now_proxy = default.get("now", "N/A")

            config = self._request("/configs")
            mode_str = config.get("mode", "unknown")
            port = config.get("port", 7890)

            result = subprocess.run(
                "systemctl is-active mihomo", shell=True, capture_output=True, text=True, timeout=5
            )
            running = result.stdout.strip()

            output = f"mihomo 服务状态:\n"
            output += f"  运行状态: {'✓ 运行中' if running == 'active' else '✗ 未运行'}\n"
            output += f"  版本: {ver.get('version', 'N/A')}\n"
            output += f"  模式: {mode_str}\n"
            output += f"  HTTP 代理: 127.0.0.1:{port}\n"
            output += f"  当前策略: {now_proxy}\n"
            output += f"  策略组数: {len(groups)}\n"
            output += f"  API: {MIHOMO_API}\n"
            output += f"  面板: http://192.168.1.77:8080/mihomo/\n"
            return output
        except Exception as e:
            return f"mihomo 状态获取失败: {e}"

    def _run_systemctl(self, action: str, label: str) -> str:
        try:
            result = subprocess.run(
                f"sudo systemctl {action} mihomo",
                shell=True, capture_output=True, text=True, timeout=30
            )
            if result.returncode == 0:
                return f"✓ mihomo 已{label}"
            return f"✗ mihomo {label}失败: {result.stderr}"
        except Exception as e:
            return f"✗ mihomo {label}出错: {e}"

    def _switch_mode(self, mode: str) -> str:
        if mode not in ("rule", "global", "direct"):
            return "错误: mode 必须是 rule(规则)/global(全局)/direct(直连)"
        try:
            data = json.dumps({"mode": mode}).encode()
            req = urllib.request.Request(
                f"{MIHOMO_API}/configs", data=data,
                headers={"Authorization": f"Bearer {MIHOMO_SECRET}",
                         "Content-Type": "application/json"},
                method="PUT"
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                if resp.status == 204:
                    mode_labels = {"rule": "规则模式", "global": "全局模式", "direct": "直连模式"}
                    return f"✓ mihomo 已切换至 {mode_labels.get(mode, mode)}"
                return f"切换失败 (HTTP {resp.status})"
        except urllib.error.HTTPError as e:
            return f"切换失败 (HTTP {e.code})"
        except Exception as e:
            return f"切换失败: {e}"

    def _reload_config(self) -> str:
        try:
            with open(MIHOMO_CONFIG_FILE, "r") as f:
                content = f.read()
            data = json.dumps({"path": MIHOMO_CONFIG_FILE, "payload": content}).encode()
            req = urllib.request.Request(
                f"{MIHOMO_API}/configs", data=data,
                headers={"Authorization": f"Bearer {MIHOMO_SECRET}",
                         "Content-Type": "application/json"},
                method="PUT"
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                return "✓ mihomo 配置已热重载"
        except urllib.error.HTTPError as e:
            if e.code == 400:
                body = e.read().decode()
                return f"✗ 配置错误: {body[:200]}"
            return f"✗ 重载失败 (HTTP {e.code})"
        except Exception as e:
            return f"✗ 重载失败: {e}"

    def _get_logs(self) -> str:
        try:
            result = subprocess.run(
                "journalctl -u mihomo -n 30 --no-pager 2>/dev/null",
                shell=True, capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0 and result.stdout.strip():
                lines = result.stdout.strip().split("\n")
                output = "mihomo 最近 30 条日志:\n"
                for line in lines[-20:]:
                    parts = line.split(" ", 3)
                    if len(parts) >= 4:
                        ts = parts[0] + " " + parts[1]
                        msg = parts[3][:100]
                        output += f"  {ts} {msg}\n"
                return output
            return "暂无 mihomo 日志"
        except Exception as e:
            return f"日志获取失败: {e}"

    def _test_proxy(self) -> str:
        try:
            result = subprocess.run(
                "curl -x http://127.0.0.1:7890 -s -o /dev/null -w '%{http_code}' --connect-timeout 5 https://www.google.com",
                shell=True, capture_output=True, text=True, timeout=15
            )
            google = result.stdout.strip()
            result2 = subprocess.run(
                "curl -x http://127.0.0.1:7890 -s -o /dev/null -w '%{http_code}' --connect-timeout 5 https://www.baidu.com",
                shell=True, capture_output=True, text=True, timeout=15
            )
            baidu = result2.stdout.strip()

            output = "代理连通性测试:\n"
            output += f"  Google (墙外): {'✓ ' + google if google == '200' else '✗ ' + google}\n"
            output += f"  Baidu (墙内): {'✓ ' + baidu if baidu == '200' else '✗ ' + baidu}\n"
            output += "\n代理状态: "
            if google == "200" and baidu == "200":
                output += "✓ 正常"
            elif google != "200" and baidu == "200":
                output += "⚠ 代理不可用（墙内正常）"
            else:
                output += "✗ 网络异常"
            return output
        except Exception as e:
            return f"测试失败: {e}"

    def _toggle_tun(self, mode: str) -> str:
        if mode not in ("enable", "disable"):
            return "错误: mode 必须是 enable 或 disable"
        try:
            config = self._request("/configs")
            if not config:
                return "✗ 无法获取 mihomo 配置"
            tun_enabled = mode == "enable"
            data = json.dumps({"tun": {"enable": tun_enabled}}).encode()
            req = urllib.request.Request(
                f"{MIHOMO_API}/configs", data=data,
                headers={"Authorization": f"Bearer {MIHOMO_SECRET}",
                         "Content-Type": "application/json"},
                method="PATCH"
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                label = "已启用" if tun_enabled else "已禁用"
                return f"✓ TUN 模式{label}"
        except urllib.error.HTTPError as e:
            return f"TUN 切换失败 (HTTP {e.code}): {e.read().decode()[:100]}"
        except Exception as e:
            return f"TUN 切换失败: {e}"

    def _list_nodes(self) -> str:
        try:
            info = self._request("/proxies")
            proxies = info.get("proxies", {})
            nodes = {k: v for k, v in proxies.items() if v.get("type") == "Shadowsocks"}
            if not nodes:
                return "暂无代理节点信息"
            output = f"代理节点列表 ({len(nodes)} 个):\n"
            for name, node in sorted(nodes.items()):
                alive = "✓" if node.get("alive", False) else "✗"
                delay = node.get("history", [{}])[-1].get("delay", "?") if node.get("history") else "?"
                output += f"  {alive} {name:25s} 延迟: {delay}ms\n"
            return output
        except Exception as e:
            return f"节点信息获取失败: {e}"

    def get_parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["status", "start", "stop", "restart", "mode", "reload", "logs", "test", "tun", "nodes"],
                    "description": "操作类型"
                },
                "mode": {
                    "type": "string",
                    "enum": ["rule", "global", "direct", "enable", "disable"],
                    "description": "切换模式(rule/global/direct) 或 TUN 开关(enable/disable)"
                }
            },
            "required": ["action"]
        }
