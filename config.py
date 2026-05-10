import os

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))


def _load_config():
    from core.secure_config import init_secure_config
    secure = init_secure_config(PROJECT_ROOT)
    return secure


_secure_config = None


def get_secure_config():
    global _secure_config
    if _secure_config is None:
        _secure_config = _load_config()
    return _secure_config


# === 敏感信息 ===
LLM_API_KEY = os.getenv("OPENAI_API_KEY", "")
LLM_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.deepseek.com")
LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-v4-flash")

# === 可选安全配置 ===
CONFIG_ENCRYPTION_KEY = os.getenv("CONFIG_ENCRYPTION_KEY", "")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")

SERVER_IP = "192.168.1.84"
SERVER_PORT = 5000

DEVICE_DB = os.path.join(PROJECT_ROOT, "data", "devices.json")
RULES_DB = os.path.join(PROJECT_ROOT, "data", "rules.json")
MEMORY_DB = os.path.join(PROJECT_ROOT, "data", "memory.json")
KNOWLEDGE_DB = os.path.join(PROJECT_ROOT, "data", "knowledge.json")

LOG_FILE = os.path.join(PROJECT_ROOT, "logs", "lan_agent.log")
LOG_LEVEL = "INFO"

MAX_STEPS = 24
MAX_CONTEXT_TOKENS = 16384
LLM_MAX_TOKENS = 4096
