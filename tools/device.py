from .base import ToolBase, DeviceRegistry


class DeviceManagementTool(ToolBase):
    name = "device_management"
    description = "管理设备注册表"

    def __init__(self, device_registry: DeviceRegistry):
        self.device_registry = device_registry

    def execute(self, action: str, name: str = None, ip: str = None, mac: str = None, description: str = ""):
        if action == "list":
            return self._list_devices()
        elif action == "add":
            return self._add_device(name, ip, mac, description)
        elif action == "delete":
            return self._delete_device(name)
        elif action == "query":
            return self._query_device(name)
        else:
            return "错误：action 必须是 list, add, delete 或 query"

    def _list_devices(self):
        devices = self.device_registry.list_all()
        if not devices:
            return "暂无已注册设备"
        output = "已注册设备列表:\n"
        output += "┌────────────┬────────────────┬─────────────────┬──────────────┐\n"
        output += "│ 设备名      │ IP             │ MAC             │ 描述          │\n"
        output += "├────────────┼────────────────┼─────────────────┼──────────────┤\n"
        for dev_name, info in devices.items():
            desc = info.get('description', '')
            output += f"│ {dev_name:10} │ {info['ip']:15} │ {info['mac']:16} │ {desc:12} │\n"
        output += "└────────────┴────────────────┴─────────────────┴──────────────┘"
        return output

    def _add_device(self, name, ip, mac, description):
        if not name or not ip or not mac:
            return "错误：添加设备需要提供 name, ip, mac 参数"
        self.device_registry.register(name, ip, mac, description)
        return f"✓ 设备 '{name}' 已注册"

    def _delete_device(self, name):
        if not name:
            return "错误：删除设备需要提供 name 参数"
        if self.device_registry.delete(name):
            return f"✓ 设备 '{name}' 已删除"
        else:
            return f"✗ 未找到设备 '{name}'"

    def _query_device(self, name):
        if not name:
            return "错误：查询设备需要提供 name 参数"
        device = self.device_registry.get_by_name(name)
        if device:
            return f"设备 '{name}' 信息:\nIP: {device['ip']}\nMAC: {device['mac']}\n描述: {device.get('description', '')}"
        else:
            return f"未找到设备 '{name}'"

    def get_parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "description": "操作类型: list, add, delete, query"},
                "name": {"type": "string", "description": "设备名称"},
                "ip": {"type": "string", "description": "设备 IP 地址"},
                "mac": {"type": "string", "description": "设备 MAC 地址"},
                "description": {"type": "string", "description": "设备描述"}
            },
            "required": ["action"]
        }
