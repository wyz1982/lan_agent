import subprocess
import logging

from .base import ToolBase

NGINX_SITES_AVAILABLE = "/etc/nginx/sites-available"
NGINX_SITES_ENABLED = "/etc/nginx/sites-enabled"


class NginxTool(ToolBase):
    name = "nginx_manage"
    description = "管理 Nginx 反向代理服务（状态/启停/配置/站点管理）"

    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def execute(self, action: str, site_name: str = "", port: int = 0,
                target: str = "", domain: str = ""):
        if action == "status":
            return self._get_status()
        elif action == "start":
            return self._run_systemctl("start", "启动")
        elif action == "stop":
            return self._run_systemctl("stop", "停止")
        elif action == "restart":
            return self._run_systemctl("restart", "重启")
        elif action == "reload":
            return self._reload()
        elif action == "test":
            return self._test_config()
        elif action == "logs":
            return self._get_logs()
        elif action == "list-sites":
            return self._list_sites()
        elif action == "add-site":
            return self._add_site(site_name, port, target, domain)
        else:
            return f"错误: action 必须是 status/start/stop/restart/reload/test/logs/list-sites/add-site"

    def _get_status(self) -> str:
        try:
            result = subprocess.run(
                "systemctl is-active nginx", shell=True, capture_output=True, text=True, timeout=5
            )
            running = result.stdout.strip() == "active"

            result2 = subprocess.run(
                "systemctl is-enabled nginx", shell=True, capture_output=True, text=True, timeout=5
            )
            enabled = result2.stdout.strip() == "enabled"

            sites = self._list_sites_raw()
            procs = subprocess.run(
                "ps aux | grep 'nginx:' | grep -v grep | wc -l",
                shell=True, capture_output=True, text=True, timeout=5
            ).stdout.strip()

            output = "Nginx 服务状态:\n"
            output += f"  运行状态: {'✓ 运行中' if running else '✗ 未运行'}\n"
            output += f"  开机自启: {'✓ 已启用' if enabled else '✗ 未启用'}\n"
            output += f"  进程数: {procs}\n"
            output += f"  活跃站点: {len(sites)}\n"
            for s in sites:
                port_info = self._get_site_port(s)
                output += f"    {s}: {port_info}\n"
            return output
        except Exception as e:
            return f"Nginx 状态获取失败: {e}"

    def _run_systemctl(self, action: str, label: str) -> str:
        try:
            result = subprocess.run(
                f"sudo systemctl {action} nginx",
                shell=True, capture_output=True, text=True, timeout=30
            )
            if result.returncode == 0:
                return f"✓ Nginx 已{label}"
            return f"✗ Nginx {label}失败: {result.stderr[:200]}"
        except Exception as e:
            return f"✗ Nginx {label}出错: {e}"

    def _reload(self) -> str:
        try:
            test = subprocess.run("sudo nginx -t", shell=True, capture_output=True, text=True, timeout=10)
            if test.returncode != 0:
                return f"✗ 配置错误:\n{test.stderr[:300]}"
            result = subprocess.run("sudo systemctl reload nginx", shell=True, capture_output=True, text=True, timeout=30)
            if result.returncode == 0:
                return "✓ Nginx 配置已热重载"
            return f"✗ 重载失败: {result.stderr[:200]}"
        except Exception as e:
            return f"✗ 重载出错: {e}"

    def _test_config(self) -> str:
        try:
            result = subprocess.run(
                "sudo nginx -t", shell=True, capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0:
                return "✓ Nginx 配置语法正确"
            else:
                return f"✗ 配置错误:\n{result.stderr[:300]}"
        except Exception as e:
            return f"测试失败: {e}"

    def _get_logs(self) -> str:
        try:
            result = subprocess.run(
                "journalctl -u nginx -n 30 --no-pager 2>/dev/null",
                shell=True, capture_output=True, text=True, timeout=10
            )
            lines = result.stdout.strip().split("\n")
            if not lines or lines == [""]:
                return "暂无 Nginx 日志"
            output = "Nginx 最近日志:\n"
            for line in lines[-15:]:
                parts = line.split(" ", 3)
                if len(parts) >= 4:
                    msg = parts[3][:120] if len(parts) > 3 else line
                    output += f"  {msg}\n"
            return output
        except Exception as e:
            return f"日志获取失败: {e}"

    def _list_sites_raw(self) -> list:
        try:
            result = subprocess.run(
                f"ls -la {NGINX_SITES_ENABLED}/ 2>/dev/null | grep '^-' | awk '{{print $NF}}' || ls {NGINX_SITES_AVAILABLE}/ 2>/dev/null",
                shell=True, capture_output=True, text=True, timeout=5
            )
            return [s for s in result.stdout.strip().split("\n") if s and not s.startswith("total")]
        except Exception:
            return []

    def _list_sites(self) -> str:
        sites = self._list_sites_raw()
        if not sites:
            return "暂无已配置站点"
        output = "Nginx 站点列表:\n"
        for s in sites:
            port_info = self._get_site_port(s)
            output += f"  {s:20s} {port_info}\n"
        return output

    def _get_site_port(self, site: str) -> str:
        try:
            result = subprocess.run(
                f"grep 'listen' {NGINX_SITES_AVAILABLE}/{site} 2>/dev/null | head -3",
                shell=True, capture_output=True, text=True, timeout=5
            )
            ports = [line.strip().rstrip(";") for line in result.stdout.split("\n") if line.strip()]
            return ", ".join(ports) if ports else "N/A"
        except Exception:
            return "N/A"

    def _add_site(self, site_name: str, port: int, target: str, domain: str) -> str:
        if not site_name or not port or not target:
            return "错误: 需要 site_name(站点名), port(监听端口), target(目标地址, 如 127.0.0.1:5000)"
        config = f"""server {{
    listen {port};
    server_name {domain or "_"};

    location / {{
        proxy_pass http://{target};
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }}
}}
"""
        filepath = f"/tmp/nginx-{site_name}.conf"
        with open(filepath, "w") as f:
            f.write(config)

        try:
            cp = subprocess.run(
                f"sudo cp {filepath} {NGINX_SITES_AVAILABLE}/{site_name} && "
                f"sudo ln -sf {NGINX_SITES_AVAILABLE}/{site_name} {NGINX_SITES_ENABLED}/ && "
                f"sudo nginx -t",
                shell=True, capture_output=True, text=True, timeout=10
            )
            if cp.returncode == 0:
                subprocess.run("sudo systemctl reload nginx", shell=True, timeout=10)
                return f"✓ 站点 '{site_name}' 已添加 (端口 {port} → {target})"
            return f"✗ 配置错误:\n{cp.stderr[:300]}"
        except Exception as e:
            return f"添加站点失败: {e}"

    def get_parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["status", "start", "stop", "restart", "reload", "test", "logs", "list-sites", "add-site"],
                    "description": "操作类型"
                },
                "site_name": {"type": "string", "description": "站点配置文件名"},
                "port": {"type": "integer", "description": "监听端口(add-site时需要)"},
                "target": {"type": "string", "description": "代理目标地址，如 127.0.0.1:5000(add-site时需要)"},
                "domain": {"type": "string", "description": "域名(可选)"}
            },
            "required": ["action"]
        }
