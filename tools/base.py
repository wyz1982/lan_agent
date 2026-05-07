import json
import os
from datetime import datetime


class DeviceRegistry:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.devices = self.load()

    def load(self):
        if os.path.exists(self.db_path):
            try:
                with open(self.db_path, 'r') as f:
                    return json.load(f)
            except:
                return {}
        return {}

    def save(self):
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        with open(self.db_path, 'w') as f:
            json.dump(self.devices, f, indent=2, ensure_ascii=False)

    def register(self, name: str, ip: str, mac: str, description: str = ""):
        self.devices[name] = {
            "ip": ip,
            "mac": mac,
            "description": description,
            "registered_at": datetime.now().isoformat()
        }
        self.save()

    def get_by_name(self, name: str):
        return self.devices.get(name)

    def get_by_ip(self, ip: str):
        for name, info in self.devices.items():
            if info.get("ip") == ip:
                return name, info
        return None, None

    def get_by_mac(self, mac: str):
        for name, info in self.devices.items():
            if info.get("mac", "").lower() == mac.lower():
                return name, info
        return None, None

    def list_all(self):
        return self.devices

    def delete(self, name: str):
        if name in self.devices:
            del self.devices[name]
            self.save()
            return True
        return False


class ToolBase:
    name = "base_tool"
    description = "Base tool"

    def execute(self, **kwargs):
        raise NotImplementedError("Subclasses must implement execute method")

    def get_parameters(self) -> dict:
        return {}

    def get_schema(self):
        params = self.get_parameters()
        if not params:
            params = {"type": "object", "properties": {}}
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": params
            }
        }
