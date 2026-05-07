import os

# === 敏感信息 ===
# 请在环境变量中设置API密钥，或修改以下默认值
LLM_API_KEY = os.getenv("OPENAI_API_KEY", "")
LLM_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.deepseek.com")
LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-v4-flash")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")

SERVER_IP = "192.168.1.77"
SERVER_PORT = 5000

DEVICE_DB = "/home/wxp/traeproj/lan_agent/data/devices.json"
RULES_DB = "/home/wxp/traeproj/lan_agent/data/rules.json"
MEMORY_DB = "/home/wxp/traeproj/lan_agent/data/memory.json"
KNOWLEDGE_DB = "/home/wxp/traeproj/lan_agent/data/knowledge.json"

LOG_FILE = "/home/wxp/traeproj/lan_agent/logs/lan_agent.log"
LOG_LEVEL = "INFO"

MAX_STEPS = 10
MAX_CONTEXT_TOKENS = 8192
