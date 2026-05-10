import os
import json
import base64
import logging
from pathlib import Path
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

try:
    from cryptography.fernet import Fernet
    HAS_CRYPTO = True
except ImportError:
    HAS_CRYPTO = False


class SecureConfigManager:
    def __init__(self, project_root: str, encryption_key: Optional[str] = None):
        self.project_root = Path(project_root)
        self.env_file = self.project_root / ".env"
        self.encrypted_file = self.project_root / "data" / ".secure_config"
        self._fernet = None

        if encryption_key and HAS_CRYPTO:
            try:
                self._fernet = Fernet(encryption_key.encode() if isinstance(encryption_key, str) else encryption_key)
            except Exception:
                logger.warning("加密密钥无效，将使用明文存储")

        self._load_dotenv()

    def _load_dotenv(self):
        try:
            from dotenv import load_dotenv
            load_dotenv(self.env_file)
        except ImportError:
            self._parse_env_file()

    def _parse_env_file(self):
        if not self.env_file.exists():
            return
        with open(self.env_file, 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, _, value = line.partition('=')
                    key = key.strip()
                    value = value.strip().strip('"').strip("'")
                    if key and not os.getenv(key):
                        os.environ[key] = value

    def get(self, key: str, default: str = "") -> str:
        value = os.getenv(key, "")
        if value:
            return value

        if self._fernet and self.encrypted_file.exists():
            try:
                with open(self.encrypted_file, 'r') as f:
                    data = json.load(f)
                encrypted = data.get(key)
                if encrypted:
                    decrypted = self._fernet.decrypt(encrypted.encode()).decode()
                    os.environ[key] = decrypted
                    return decrypted
            except Exception:
                logger.debug(f"解密密钥 '{key}' 失败，返回默认值")

        return default

    def set(self, key: str, value: str, encrypt: bool = True):
        if encrypt and self._fernet:
            data = {}
            if self.encrypted_file.exists():
                try:
                    with open(self.encrypted_file, 'r') as f:
                        data = json.load(f)
                except Exception:
                    data = {}
            encrypted = self._fernet.encrypt(value.encode()).decode()
            data[key] = encrypted
            self.encrypted_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.encrypted_file, 'w') as f:
                json.dump(data, f, indent=2)
            self.encrypted_file.chmod(0o600)
            os.environ[key] = value
        else:
            self._write_env(key, value)
            os.environ[key] = value

    def _write_env(self, key: str, value: str):
        lines = []
        found = False
        if self.env_file.exists():
            with open(self.env_file, 'r') as f:
                lines = f.readlines()
            for i, line in enumerate(lines):
                if line.strip().startswith(f"{key}=") or line.strip().startswith(f"export {key}="):
                    lines[i] = f"{key}={value}\n"
                    found = True
                    break

        if not found:
            lines.append(f"{key}={value}\n")

        with open(self.env_file, 'w') as f:
            f.writelines(lines)

    def delete(self, key: str):
        os.environ.pop(key, None)
        if self._fernet and self.encrypted_file.exists():
            try:
                with open(self.encrypted_file, 'r') as f:
                    data = json.load(f)
                data.pop(key, None)
                with open(self.encrypted_file, 'w') as f:
                    json.dump(data, f, indent=2)
            except Exception:
                pass

    def list_keys(self, show_values: bool = False) -> Dict[str, str]:
        result = {}
        sensitive_keys = {'OPENAI_API_KEY', 'CONFIG_ENCRYPTION_KEY', 'TELEGRAM_BOT_TOKEN', 'MIHOMO_SECRET'}
        for k, v in sorted(os.environ.items()):
            if any(p in k.upper() for p in ['API', 'SECRET', 'TOKEN', 'KEY', 'MODEL', 'BASE_URL', 'LLM']):
                if show_values:
                    result[k] = v
                else:
                    result[k] = f"{v[:4]}...{v[-4:]}" if len(v) > 10 and k in sensitive_keys else v
        return result

    def generate_encryption_key(self) -> str:
        if HAS_CRYPTO:
            return Fernet.generate_key().decode()
        return ""


def init_secure_config(project_root: str) -> SecureConfigManager:
    env_key = os.getenv("CONFIG_ENCRYPTION_KEY", "")
    return SecureConfigManager(project_root, encryption_key=env_key)
