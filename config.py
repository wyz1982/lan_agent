import os

try:
    from dotenv import load_dotenv
    _env_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(_env_file):
        load_dotenv(_env_file)
except ImportError:
    pass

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

# === JWT 认证配置 ===
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "default_secret_key_change_in_production")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", 120))

# === 默认管理员账号 ===
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "lanagent123")

SERVER_IP = "192.168.1.84"
SERVER_PORT = 5000

DEVICE_DB = os.path.join(PROJECT_ROOT, "data", "devices.json")
RULES_DB = os.path.join(PROJECT_ROOT, "data", "rules.json")
MEMORY_DB = os.path.join(PROJECT_ROOT, "data", "memory.json")
KNOWLEDGE_DB = os.path.join(PROJECT_ROOT, "data", "knowledge.json")

LOG_FILE = os.path.join(PROJECT_ROOT, "logs", "lan_agent.log")
LOG_LEVEL = "INFO"

MAX_STEPS = 48
MAX_CONTEXT_TOKENS = 131072
LLM_MAX_TOKENS = 8192

COLD_DATA_DAYS = int(os.getenv("COLD_DATA_DAYS", "7"))
