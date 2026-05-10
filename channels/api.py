import os
import sys
import logging
import time
from typing import Optional

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

from flask import Flask, request, jsonify, send_from_directory

from channels import ChannelBase
from tools import (
    DeviceRegistry, WakeOnLanTool, PortMappingTool, NetworkScanTool,
    SpeedTestTool, DeviceManagementTool, SystemTool, CpolarTool,
    MihomoTool, NginxTool, DnsTool, FirewallTool, ServiceTool, LuckyTool,
    ConfigVersionTool, CommandTool,
)
from core import LLMClient, LanAgent, MemoryManager, KnowledgeManager

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")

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
        api_key: Optional[str] = None,
    ):
        self.llm_client = llm_client
        self.tools = tools
        self.memory_manager = memory_manager
        self.knowledge_manager = knowledge_manager
        self.max_steps = max_steps
        self.host = host
        self.port = port
        self.api_key = api_key
        self.logger = logging.getLogger(__name__)
        self._server = None

    def _create_agent(self, session_id: str = "default") -> LanAgent:
        return LanAgent(
            self.llm_client,
            self.tools,
            memory_manager=self.memory_manager,
            knowledge_manager=self.knowledge_manager,
            max_steps=self.max_steps,
            session_id=session_id,
        )

    def _check_auth(self):
        if not self.api_key:
            return None
        auth = request.headers.get("Authorization", "")
        if auth != f"Bearer {self.api_key}":
            return jsonify({"error": "未授权访问"}), 401
        return None

    def start(self):
        self.logger.info(f"启动 REST API 通道: {self.host}:{self.port}")

        @app.route("/", methods=["GET"])
        def index():
            return send_from_directory(STATIC_DIR, "index.html")

        @app.route("/health", methods=["GET"])
        def health():
            return jsonify({"status": "ok", "service": "LanAgent"})

        @app.route("/api/system-status", methods=["GET"])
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

        @app.route("/api/chat", methods=["POST"])
        def chat():
            auth_error = self._check_auth()
            if auth_error:
                return auth_error

            data = request.get_json(silent=True)
            if not data or "message" not in data:
                return jsonify({"error": "需要提供 message 字段"}), 400

            user_input = data["message"]
            session_id = data.get("session_id", "default")

            agent = self._create_agent(session_id)
            agent.load_session(session_id)
            response = agent.chat(user_input)

            return jsonify({
                "response": response,
                "session_id": session_id,
            })

        @app.route("/api/sessions", methods=["GET"])
        def list_sessions():
            auth_error = self._check_auth()
            if auth_error:
                return auth_error

            sessions = self.memory_manager.list_sessions()
            result = []
            for sid in sessions:
                count = len(self.memory_manager.get_session(sid))
                result.append({"id": sid, "message_count": count})
            return jsonify({"sessions": result})

        @app.route("/api/tools", methods=["GET"])
        def list_tools():
            auth_error = self._check_auth()
            if auth_error:
                return auth_error

            tools_info = [
                {"name": t.name, "description": t.description, "schema": t.get_schema()}
                for t in self.tools
            ]
            return jsonify({"tools": tools_info})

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
    api_key: Optional[str] = None,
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
        api_key=api_key,
    )


def run_api():
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from config import (
        LLM_API_KEY, LLM_BASE_URL, LLM_MODEL,
        DEVICE_DB, MEMORY_DB, KNOWLEDGE_DB, MAX_STEPS, MAX_CONTEXT_TOKENS,
        SERVER_IP, SERVER_PORT,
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
    )
    channel.host = "0.0.0.0"
    channel.port = SERVER_PORT
    channel.start()


if __name__ == "__main__":
    run_api()
