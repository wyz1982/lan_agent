import os
import sys
import json
import uuid
import logging
import time
import hashlib
import re
import subprocess
from datetime import datetime, timedelta
from typing import Optional
from functools import wraps

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

try:
    import jwt
except ImportError:
    jwt = None

from flask import Flask, request, jsonify, send_from_directory

from channels import ChannelBase
from tools import (
    DeviceRegistry, WakeOnLanTool, PortMappingTool, NetworkScanTool,
    SpeedTestTool, DeviceManagementTool, SystemTool, CpolarTool,
    MihomoTool, NginxTool, DnsTool, FirewallTool, ServiceTool, LuckyTool,
    ConfigVersionTool, CommandTool,
)
from core import LLMClient, LanAgent, MemoryManager, KnowledgeManager, PatrolRunner, PermissionManager

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
USERS_DB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "users.json")
SESSIONS_DB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "sessions_index.json")

app = Flask(__name__, static_folder=STATIC_DIR, static_url_path="/static")


class ApiChannel(ChannelBase):
    name = "api"
    description = "REST API 通道"

    def __init__(
        self,
        llm_client: LLMClient,
        tools: list,
        memory_manager: MemoryManager,
        knowledge_manager: KnowledgeManager = None,
        max_steps: int = 10,
        host: str = "127.0.0.1",
        port: int = 5000,
        jwt_secret: str = "default_secret_key_change_in_production",
        jwt_algorithm: str = "HS256",
        jwt_expire_minutes: int = 120,
        admin_username: str = "admin",
        admin_password: str = "lanagent123",
        cold_data_days: int = 7,
    ):
        self.llm_client = llm_client
        self.tools = tools
        self.memory_manager = memory_manager
        self.knowledge_manager = knowledge_manager
        self.max_steps = max_steps
        self.host = host
        self.port = port
        self.jwt_secret = jwt_secret
        self.jwt_algorithm = jwt_algorithm
        self.jwt_expire_minutes = jwt_expire_minutes
        self.admin_username = admin_username
        self.admin_password = admin_password
        self.cold_data_days = cold_data_days
        self.logger = logging.getLogger(__name__)
        self._server = None
        self.patrol_runner = PatrolRunner(logger=self.logger)
        self.permission_manager = PermissionManager()
        self._init_users()

    def _init_users(self):
        os.makedirs(os.path.dirname(USERS_DB), exist_ok=True)
        if not os.path.exists(USERS_DB):
            password_hash = hashlib.sha256(self.admin_password.encode()).hexdigest()
            users = {
                self.admin_username: {
                    "password_hash": password_hash,
                    "created_at": datetime.now().isoformat(),
                }
            }
            with open(USERS_DB, "w") as f:
                json.dump(users, f, indent=2, ensure_ascii=False)
            self.logger.info(f"默认管理员账号已创建: {self.admin_username}")

    def _verify_password(self, username: str, password: str) -> bool:
        if not os.path.exists(USERS_DB):
            return False
        with open(USERS_DB, "r") as f:
            users = json.load(f)
        user = users.get(username)
        if not user:
            return False
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        return password_hash == user["password_hash"]

    def _generate_token(self, username: str) -> str:
        if jwt is None:
            self.logger.error("PyJWT 未安装，无法生成 token")
            return ""
        payload = {
            "username": username,
            "exp": int(time.time()) + self.jwt_expire_minutes * 60,
            "iat": int(time.time()),
        }
        return jwt.encode(payload, self.jwt_secret, algorithm=self.jwt_algorithm)

    def _verify_token(self, token: str) -> Optional[str]:
        if jwt is None:
            self.logger.warning("认证失败: PyJWT 未安装")
            return None
        try:
            payload = jwt.decode(token, self.jwt_secret, algorithms=[self.jwt_algorithm])
            return payload.get("username")
        except jwt.ExpiredSignatureError:
            self.logger.warning("认证失败: token已过期")
            return None
        except jwt.InvalidTokenError:
            self.logger.warning("认证失败: token无效(签名错误)")
            return None

    def _load_sessions_index(self) -> dict:
        if os.path.exists(SESSIONS_DB):
            try:
                with open(SESSIONS_DB, "r") as f:
                    return json.load(f)
            except Exception:
                return {}
        return {}

    def _save_sessions_index(self, index: dict):
        os.makedirs(os.path.dirname(SESSIONS_DB), exist_ok=True)
        with open(SESSIONS_DB, "w") as f:
            json.dump(index, f, indent=2, ensure_ascii=False)

    def _create_agent(self, session_id: str = "default") -> LanAgent:
        return LanAgent(
            self.llm_client,
            self.tools,
            memory_manager=self.memory_manager,
            knowledge_manager=self.knowledge_manager,
            max_steps=self.max_steps,
            session_id=session_id,
        )

    def _require_auth(self, f):
        @wraps(f)
        def decorated(*args, **kwargs):
            auth_header = request.headers.get("Authorization", "")
            token = auth_header[7:] if auth_header.startswith("Bearer ") else ""

            if not token:
                self.logger.warning(f"认证失败: 缺少token, path={request.path}")
                return jsonify({"error": "缺少认证token"}), 401

            username = self._verify_token(token)
            if not username:
                self.logger.warning(f"认证失败: token验证不通过, path={request.path}")
                return jsonify({"error": "token无效或已过期"}), 401

            return f(*args, **kwargs)
        return decorated

    def _get_or_create_log(self, date_str: str) -> dict:
        index = self._load_sessions_index()
        if date_str not in index:
            dt = datetime.strptime(date_str, "%Y-%m-%d")
            index[date_str] = {
                "type": "active",
                "title": dt.strftime("%Y年%m月%d日 巡检日志"),
                "created_at": dt.isoformat(),
                "updated_at": dt.isoformat(),
                "patrol_report": "",
                "summary": "",
            }
            self._save_sessions_index(index)
        return index[date_str]

    def _refresh_log_type(self, index: dict):
        changed = False
        for date_str, meta in index.items():
            if meta.get("type") == "active" and self.patrol_runner.is_session_cold(meta, self.cold_data_days):
                self.patrol_runner.mark_cold(meta)
                changed = True
                self.logger.info(f"日志 {date_str} 已转为冷数据")
        if changed:
            self._save_sessions_index(index)

    def start(self):
        self.logger.info(f"启动 REST API 通道: {self.host}:{self.port}")

        @app.route("/", methods=["GET"])
        def index():
            return send_from_directory(STATIC_DIR, "index.html")

        @app.route("/health", methods=["GET"])
        def health():
            return jsonify({"status": "ok", "service": "LanAgent"})

        @app.route("/api/auth/login", methods=["POST"])
        def login():
            data = request.get_json(silent=True)
            if not data or "username" not in data or "password" not in data:
                return jsonify({"error": "需要提供 username 和 password"}), 400

            username = data["username"].strip()
            password = data["password"].strip()

            if not username or not password:
                return jsonify({"error": "用户名和密码不能为空"}), 400

            if not self._verify_password(username, password):
                return jsonify({"error": "用户名或密码错误"}), 401

            token = self._generate_token(username)
            if not token:
                return jsonify({"error": "token生成失败"}), 500

            return jsonify({
                "token": token,
                "username": username,
                "expire_minutes": self.jwt_expire_minutes,
            })

        @app.route("/api/auth/verify", methods=["GET"])
        def verify():
            auth_header = request.headers.get("Authorization", "")
            token = auth_header[7:] if auth_header.startswith("Bearer ") else ""

            if not token:
                return jsonify({"valid": False}), 401

            username = self._verify_token(token)
            if not username:
                return jsonify({"valid": False}), 401

            return jsonify({"valid": True, "username": username})

        @app.route("/api/system-status", methods=["GET"])
        @self._require_auth
        def system_status():
            try:
                if HAS_PSUTIL:
                    cpu = round(psutil.cpu_percent(interval=0.3), 1)
                    mem = psutil.virtual_memory()
                    memory_used_gb = round(mem.used / (1024**3), 1)
                    memory_total_gb = round(mem.total / (1024**3), 1)
                    memory = f"{memory_used_gb}GB / {memory_total_gb}GB ({mem.percent}%)"

                    disk = psutil.disk_usage("/")
                    disk_used_gb = round(disk.used / (1024**3), 1)
                    disk_total_gb = round(disk.total / (1024**3), 1)
                    disk_str = f"{disk_used_gb}GB / {disk_total_gb}GB ({disk.percent}%)"

                    boot_time = time.time() - psutil.boot_time()
                    hours = int(boot_time // 3600)
                    minutes = int((boot_time % 3600) // 60)
                    uptime = f"{hours}小时{minutes}分钟"
                else:
                    uptime_info = os.popen("uptime -p").read().strip().replace("up ", "")
                    cpu = os.popen("top -bn1 | grep 'Cpu(s)' | awk '{print $2}'").read().strip()
                    try:
                        cpu = round(float(cpu), 1)
                    except:
                        cpu = "N/A"
                    mem_info = os.popen("free -h | grep Mem | awk '{print $3\"/\"$2}'").read().strip()
                    memory = mem_info or "N/A"
                    df_info = os.popen("df -h / | tail -1 | awk '{print $3\"/\"$2\" (\"$5\")\"}'").read().strip()
                    disk_str = df_info or "N/A"
                    uptime = uptime_info or "N/A"
            except Exception:
                cpu = "N/A"
                memory = "N/A"
                disk_str = "N/A"
                uptime = "N/A"

            return jsonify({
                "cpu": cpu,
                "memory": memory,
                "disk": disk_str,
                "uptime": uptime,
            })

        @app.route("/api/logs", methods=["GET"])
        @self._require_auth
        def list_logs():
            index = self._load_sessions_index()
            self._refresh_log_type(index)
            index = self._load_sessions_index()

            result = []
            for date_str, meta in sorted(index.items(), reverse=True):
                count = 0
                try:
                    count = len(self.memory_manager.get_session(date_str))
                except Exception:
                    pass
                result.append({
                    "date": date_str,
                    "type": meta.get("type", "active"),
                    "title": meta.get("title", date_str),
                    "patrol_report": meta.get("patrol_report", ""),
                    "summary": meta.get("summary", ""),
                    "message_count": count,
                    "created_at": meta.get("created_at", ""),
                    "updated_at": meta.get("updated_at", ""),
                })
            return jsonify({"logs": result})

        @app.route("/api/logs/<date_str>", methods=["GET"])
        @self._require_auth
        def get_log(date_str):
            index = self._load_sessions_index()
            meta = index.get(date_str, {})
            is_cold = self.patrol_runner.is_session_cold(meta, self.cold_data_days)

            messages = self.memory_manager.get_session(date_str)

            return jsonify({
                "date": date_str,
                "type": "cold" if is_cold else meta.get("type", "active"),
                "title": meta.get("title", date_str),
                "patrol_report": meta.get("patrol_report", ""),
                "summary": meta.get("summary", ""),
                "created_at": meta.get("created_at", ""),
                "updated_at": meta.get("updated_at", ""),
                "messages": messages if not is_cold else [],
                "can_chat": not is_cold,
            })

        @app.route("/api/logs/<date_str>/patrol", methods=["POST"])
        @self._require_auth
        def run_patrol(date_str):
            if date_str != datetime.now().strftime("%Y-%m-%d"):
                return jsonify({"error": "只能对当天的日志执行巡检"}), 400

            meta = self._get_or_create_log(date_str)
            if meta.get("patrol_report"):
                return jsonify({
                    "message": "今日已执行过巡检",
                    "session_id": date_str,
                    "patrol_report": meta["patrol_report"],
                })

            self.logger.info(f"开始执行 {date_str} 巡检任务")

            agent = self._create_agent(date_str)
            agent.load_session(date_str)

            patrol_prompt = self.patrol_runner.get_patrol_prompt()
            report = agent.chat(patrol_prompt)

            index = self._load_sessions_index()
            index[date_str]["patrol_report"] = report
            index[date_str]["updated_at"] = datetime.now().isoformat()
            self._save_sessions_index(index)

            self.logger.info(f"{date_str} 巡检完成")
            return jsonify({
                "session_id": date_str,
                "patrol_report": report,
            })

        @app.route("/api/logs/<date_str>/chat", methods=["POST"])
        @self._require_auth
        def log_chat(date_str):
            index = self._load_sessions_index()
            meta = index.get(date_str, {})
            is_cold = self.patrol_runner.is_session_cold(meta, self.cold_data_days)

            if is_cold:
                return jsonify({"error": "该日志已转为冷数据，不能继续对话"}), 403

            data = request.get_json(silent=True)
            if not data or "message" not in data:
                return jsonify({"error": "需要提供 message 字段"}), 400

            user_input = data["message"]

            if date_str not in index:
                self._get_or_create_log(date_str)

            agent = self._create_agent(date_str)
            agent.load_session(date_str)
            response = agent.chat(user_input)

            index = self._load_sessions_index()
            if date_str in index:
                index[date_str]["updated_at"] = datetime.now().isoformat()
                self._save_sessions_index(index)

            return jsonify({
                "response": response,
                "session_id": date_str,
            })

        @app.route("/api/services/ports", methods=["GET"])
        @self._require_auth
        def services_ports():
            result = {
                "services": [],
                "cpolar_tunnels": [],
                "nginx_sites": [],
                "iptables_rules": [],
                "updated_at": datetime.now().isoformat(),
            }

            services_known = [
                {"name": "LanAgent API", "port": 5000, "protocol": "http", "local": True},
                {"name": "Mihomo 面板", "port": 9090, "protocol": "http", "local": True},
                {"name": "Mihomo 代理", "port": 7890, "protocol": "socks5/http", "local": True},
                {"name": "Lucky 管理", "port": 16601, "protocol": "http", "local": True},
                {"name": "SSH", "port": 22, "protocol": "tcp", "local": True},
                {"name": "DNS (dnsmasq)", "port": 53, "protocol": "udp/tcp", "local": True},
            ]

            for svc in services_known:
                running = False
                svc_name_map = {"LanAgent API": None, "Mihomo 面板": "mihomo", "Mihomo 代理": "mihomo",
                               "Lucky 管理": "lucky", "SSH": "ssh", "DNS (dnsmasq)": "dnsmasq"}
                sn = svc_name_map.get(svc["name"])
                if sn:
                    try:
                        r = subprocess.run(["systemctl", "is-active", sn], capture_output=True, text=True, timeout=3)
                        running = r.stdout.strip() == "active"
                    except Exception:
                        pass
                else:
                    running = True
                svc["running"] = running
                svc["url"] = f"http://192.168.1.84:{svc['port']}" if svc["local"] else ""

            result["services"] = services_known

            try:
                raw = subprocess.run(
                    "sudo iptables -t nat -L PREROUTING -n --line-numbers 2>/dev/null",
                    shell=True, capture_output=True, text=True, timeout=5
                ).stdout
                for line in raw.split("\n"):
                    m = re.search(r"DNAT\s+tcp\s+.*?dpt:(\d+)\s+to:([\d.]+):(\d+)", line)
                    if m:
                        result["iptables_rules"].append({
                            "local_port": int(m.group(1)),
                            "target_ip": m.group(2),
                            "target_port": int(m.group(3)),
                            "protocol": "tcp",
                        })
            except Exception:
                pass

            try:
                raw = subprocess.run(
                    "curl -s http://127.0.0.1:4040/api/tunnels 2>/dev/null",
                    shell=True, capture_output=True, text=True, timeout=5
                ).stdout
                data = json.loads(raw)
                for t in data.get("tunnels", []):
                    result["cpolar_tunnels"].append({
                        "name": t.get("name", ""),
                        "public_url": t.get("public_url", ""),
                        "proto": t.get("proto", ""),
                        "config": t.get("config", {}),
                    })
            except Exception:
                pass

            try:
                sites_dir = "/etc/nginx/sites-enabled"
                if os.path.isdir(sites_dir):
                    for fn in os.listdir(sites_dir):
                        if fn.endswith(".conf") or not fn.endswith(".disabled"):
                            with open(os.path.join(sites_dir, fn)) as f:
                                content = f.read()
                            listens = re.findall(r"listen\s+(\d+)", content)
                            proxy = re.search(r"proxy_pass\s+https?://([\d.:]+)", content)
                            result["nginx_sites"].append({
                                "name": fn.replace(".conf", ""),
                                "ports": [int(p) for p in listens],
                                "proxy_to": proxy.group(1) if proxy else "",
                            })
            except Exception:
                pass

            return jsonify(result)

        @app.route("/api/tools", methods=["GET"])
        @self._require_auth
        def list_tools():
            tools_info = [
                {"name": t.name, "description": t.description, "schema": t.get_schema()}
                for t in self.tools
            ]
            return jsonify({"tools": tools_info})

        @app.route("/api/settings", methods=["GET"])
        @self._require_auth
        def get_settings():
            settings = {
                "max_context_tokens": self.memory_manager.max_context_tokens,
                "max_steps": self.max_steps,
                "cold_data_days": self.cold_data_days,
                "jwt_expire_minutes": self.jwt_expire_minutes,
            }
            return jsonify({"settings": settings})

        @app.route("/api/settings", methods=["PUT"])
        @self._require_auth
        def update_settings():
            data = request.get_json(silent=True)
            if not data:
                return jsonify({"error": "需要提供设置数据"}), 400

            if "max_context_tokens" in data:
                try:
                    self.memory_manager.max_context_tokens = int(data["max_context_tokens"])
                except ValueError:
                    return jsonify({"error": "max_context_tokens 必须是整数"}), 400

            if "max_steps" in data:
                try:
                    self.max_steps = int(data["max_steps"])
                except ValueError:
                    return jsonify({"error": "max_steps 必须是整数"}), 400

            return jsonify({
                "message": "设置更新成功",
                "settings": {
                    "max_context_tokens": self.memory_manager.max_context_tokens,
                    "max_steps": self.max_steps,
                    "cold_data_days": self.cold_data_days,
                    "jwt_expire_minutes": self.jwt_expire_minutes,
                }
            })

        @app.route("/api/permissions", methods=["GET"])
        @self._require_auth
        def list_permissions():
            requests = self.permission_manager.list_all()
            return jsonify({"requests": requests})

        @app.route("/api/permissions/pending", methods=["GET"])
        @self._require_auth
        def pending_permissions():
            session_id = request.args.get("session_id")
            requests = self.permission_manager.get_pending_requests(session_id)
            return jsonify({"requests": [r.to_dict() for r in requests]})

        @app.route("/api/permissions/<request_id>", methods=["GET"])
        @self._require_auth
        def get_permission(request_id):
            req = self.permission_manager.get_request(request_id)
            if not req:
                return jsonify({"error": "权限请求不存在"}), 404
            return jsonify(req.to_dict())

        @app.route("/api/permissions/<request_id>", methods=["PUT"])
        @self._require_auth
        def update_permission(request_id):
            data = request.get_json(silent=True)
            if not data or "action" not in data:
                return jsonify({"error": "需要提供 action 参数"}), 400

            action = data["action"].lower()
            if action == "approve":
                success = self.permission_manager.approve_request(request_id)
                if success:
                    return jsonify({"message": "权限请求已批准", "request_id": request_id})
                else:
                    return jsonify({"error": "无法批准请求，请求可能已过期或不存在"}), 400
            elif action == "reject":
                success = self.permission_manager.reject_request(request_id)
                if success:
                    return jsonify({"message": "权限请求已拒绝", "request_id": request_id})
                else:
                    return jsonify({"error": "无法拒绝请求，请求可能已过期或不存在"}), 400
            else:
                return jsonify({"error": "无效的 action，应为 approve 或 reject"}), 400

        @app.route("/api/permissions/<request_id>/execute", methods=["POST"])
        @self._require_auth
        def execute_permission(request_id):
            req = self.permission_manager.execute_request(request_id)
            if not req:
                return jsonify({"error": "无法执行请求，请求可能未批准或不存在"}), 400

            try:
                result = subprocess.run(
                    req.command,
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=60,
                    cwd="/home/wxp"
                )
                stdout = result.stdout.strip()
                stderr = result.stderr.strip()
                output_parts = []
                if stdout:
                    output_parts.append(stdout[:3000])
                if stderr:
                    output_parts.append(f"stderr:\n{stderr[:1000]}")
                if not output_parts:
                    output_parts.append(f"执行成功，无输出 (exit={result.returncode})")

                result_str = "\n".join(output_parts)
                success = result.returncode == 0
                self.permission_manager.complete_request(request_id, result_str, success)

                return jsonify({
                    "request_id": request_id,
                    "command": req.command,
                    "output": result_str,
                    "success": success,
                    "exit_code": result.returncode
                })
            except subprocess.TimeoutExpired:
                self.permission_manager.complete_request(request_id, "命令执行超时", False)
                return jsonify({"error": "命令执行超时", "request_id": request_id}), 500
            except Exception as e:
                self.permission_manager.complete_request(request_id, str(e), False)
                return jsonify({"error": f"命令执行失败: {e}", "request_id": request_id}), 500

        @app.route("/api/permissions/request", methods=["POST"])
        @self._require_auth
        def create_permission_request():
            data = request.get_json(silent=True)
            if not data or "command" not in data:
                return jsonify({"error": "需要提供 command 参数"}), 400

            session_id = data.get("session_id", "default")
            command = data["command"]
            reason = data.get("reason", "")

            req = self.permission_manager.create_request(session_id, command, reason)
            return jsonify({
                "message": "权限请求已创建",
                "request_id": req.request_id,
                "risk_level": req.risk_level,
                "command": req.command
            })

        @app.route("/api/terminal/execute", methods=["POST"])
        @self._require_auth
        def terminal_execute():
            data = request.get_json(silent=True)
            if not data or "command" not in data:
                return jsonify({"error": "需要提供 command 参数"}), 400

            command = data["command"]
            use_sudo = data.get("sudo", False)
            timeout = data.get("timeout", 30)

            if use_sudo and not command.startswith("sudo "):
                command = "sudo " + command

            try:
                result = subprocess.run(
                    command,
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    cwd="/home/wxp"
                )
                stdout = result.stdout.strip()
                stderr = result.stderr.strip()

                return jsonify({
                    "command": command,
                    "stdout": stdout[:3000],
                    "stderr": stderr[:1000],
                    "success": result.returncode == 0,
                    "exit_code": result.returncode
                })
            except subprocess.TimeoutExpired:
                return jsonify({"error": "命令执行超时", "command": command}), 500
            except Exception as e:
                return jsonify({"error": f"命令执行失败: {e}", "command": command}), 500

        from waitress import serve
        serve(app, host=self.host, port=self.port)

    def stop(self):
        self.logger.info("停止 REST API 通道")
        func = request.environ.get("werkzeug.server.shutdown")
        if func:
            func()


def create_app(
    llm_api_key: str,
    llm_base_url: str,
    llm_model: str,
    device_db: str,
    memory_db: str,
    knowledge_db: str = "",
    max_steps: int = 10,
    max_context_tokens: int = 8192,
    jwt_secret: str = "default_secret_key_change_in_production",
    jwt_algorithm: str = "HS256",
    jwt_expire_minutes: int = 120,
    admin_username: str = "admin",
    admin_password: str = "lanagent123",
    cold_data_days: int = 7,
):
    device_registry = DeviceRegistry(device_db)
    memory_manager = MemoryManager(memory_db, max_context_tokens=max_context_tokens)
    knowledge_manager = KnowledgeManager(knowledge_db) if knowledge_db else None
    if knowledge_manager:
        knowledge_manager.init_default_commands()

    tools = [
        WakeOnLanTool(device_registry),
        PortMappingTool(),
        NetworkScanTool(),
        SpeedTestTool(),
        DeviceManagementTool(device_registry),
        SystemTool(),
        CpolarTool(),
        MihomoTool(),
        NginxTool(),
        DnsTool(),
        FirewallTool(),
        ServiceTool(),
        LuckyTool(),
        ConfigVersionTool(),
        CommandTool(),
    ]

    llm_client = LLMClient(llm_api_key, llm_base_url, llm_model)

    return ApiChannel(
        llm_client=llm_client,
        tools=tools,
        memory_manager=memory_manager,
        knowledge_manager=knowledge_manager,
        max_steps=max_steps,
        jwt_secret=jwt_secret,
        jwt_algorithm=jwt_algorithm,
        jwt_expire_minutes=jwt_expire_minutes,
        admin_username=admin_username,
        admin_password=admin_password,
        cold_data_days=cold_data_days,
    )


def run_api():
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from config import (
        LLM_API_KEY, LLM_BASE_URL, LLM_MODEL,
        DEVICE_DB, MEMORY_DB, KNOWLEDGE_DB, MAX_STEPS, MAX_CONTEXT_TOKENS,
        SERVER_IP, SERVER_PORT,
        JWT_SECRET_KEY, JWT_ALGORITHM, JWT_EXPIRE_MINUTES,
        ADMIN_USERNAME, ADMIN_PASSWORD,
        COLD_DATA_DAYS,
    )

    channel = create_app(
        llm_api_key=LLM_API_KEY,
        llm_base_url=LLM_BASE_URL,
        llm_model=LLM_MODEL,
        device_db=DEVICE_DB,
        memory_db=MEMORY_DB,
        knowledge_db=KNOWLEDGE_DB,
        max_steps=MAX_STEPS,
        max_context_tokens=MAX_CONTEXT_TOKENS,
        jwt_secret=JWT_SECRET_KEY,
        jwt_algorithm=JWT_ALGORITHM,
        jwt_expire_minutes=JWT_EXPIRE_MINUTES,
        admin_username=ADMIN_USERNAME,
        admin_password=ADMIN_PASSWORD,
        cold_data_days=COLD_DATA_DAYS,
    )
    channel.host = "0.0.0.0"
    channel.port = SERVER_PORT
    channel.start()


if __name__ == "__main__":
    run_api()
