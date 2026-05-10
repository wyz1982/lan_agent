import json
import os
import logging
import subprocess
import hashlib
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional


class KnowledgeManager:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.logger = logging.getLogger(__name__)
        self._data = self._load()
        self._init_collections()

    def _init_collections(self):
        if "devices" not in self._data:
            self._data["devices"] = {}
        if "services" not in self._data:
            self._data["services"] = {}
        if "fault_cases" not in self._data:
            self._data["fault_cases"] = []
        if "operations" not in self._data:
            self._data["operations"] = []
        if "commands" not in self._data:
            self._data["commands"] = []
        self._save()

    def _load(self) -> dict:
        if os.path.exists(self.db_path):
            try:
                with open(self.db_path, "r") as f:
                    return json.load(f)
            except Exception as e:
                self.logger.warning(f"知识库加载失败: {e}")
                return {}
        return {}

    def _save(self):
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        with open(self.db_path, "w") as f:
            json.dump(self._data, f, indent=2, ensure_ascii=False)

    def get_summary(self) -> str:
        d = self._data
        return (
            f"知识库统计:\n"
            f"  设备拓扑: {len(d.get('devices', {}))} 条\n"
            f"  服务配置: {len(d.get('services', {}))} 条\n"
            f"  故障案例: {len(d.get('fault_cases', []))} 条\n"
            f"  操作记录: {len(d.get('operations', []))} 条\n"
            f"  命令参考: {len(d.get('commands', []))} 条"
        )

    # === 设备拓扑管理 ===
    def upsert_device(self, name: str, ip: str, mac: str = "",
                      device_type: str = "unknown", ports: List[int] = None,
                      uplink: str = "", vlan: str = "", description: str = ""):
        now = datetime.now().isoformat()
        if name in self._data["devices"]:
            self._data["devices"][name].update({
                "ip": ip, "mac": mac, "device_type": device_type,
                "ports": ports or [], "uplink": uplink, "vlan": vlan,
                "description": description, "updated_at": now
            })
        else:
            self._data["devices"][name] = {
                "ip": ip, "mac": mac, "device_type": device_type,
                "ports": ports or [], "uplink": uplink, "vlan": vlan,
                "description": description,
                "registered_at": now, "updated_at": now
            }
        self._save()
        return f"✓ 设备 '{name}' 已记录"

    def get_device(self, name: str) -> Optional[Dict]:
        return self._data["devices"].get(name)

    def query_device_by_ip(self, ip: str) -> Optional[Dict]:
        for name, info in self._data["devices"].items():
            if info.get("ip") == ip:
                return {name: info}
        return None

    def scan_and_update_devices(self) -> str:
        try:
            result = subprocess.run(
                "sudo arp-scan --localnet 2>/dev/null",
                shell=True, capture_output=True, text=True, timeout=30
            )
            if result.returncode != 0:
                return "扫描失败"
            found = []
            for line in result.stdout.strip().split("\n"):
                parts = line.split()
                if len(parts) >= 2 and self._is_ip(parts[0]):
                    ip, mac = parts[0], parts[1]
                    name = parts[2] if len(parts) > 2 else f"device_{ip.replace('.', '_')}"
                    self.upsert_device(name, ip, mac, device_type="discovered")
                    found.append(f"{name} ({ip})")
            return f"✓ 扫描完成，发现 {len(found)} 台设备:\n" + "\n".join(f"  - {d}" for d in found)
        except Exception as e:
            return f"扫描失败: {e}"

    def get_topology(self) -> str:
        devices = self._data["devices"]
        if not devices:
            return "暂无设备拓扑信息"
        output = "局域网设备拓扑:\n"
        for name, info in devices.items():
            ip = info.get("ip", "N/A")
            mac = info.get("mac", "N/A")
            dtype = info.get("device_type", "unknown")
            uplink = info.get("uplink", "")
            uplink_str = f" → {uplink}" if uplink else ""
            output += f"  [{dtype:12s}] {name:15s} IP:{ip:15s} MAC:{mac}{uplink_str}\n"
        return output

    def _is_ip(self, text: str) -> bool:
        parts = text.split(".")
        if len(parts) != 4:
            return False
        for p in parts:
            if not p.isdigit() or not (0 <= int(p) <= 255):
                return False
        return True

    # === 服务配置管理 ===
    def upsert_service_config(self, service_name: str, config: Dict):
        now = datetime.now().isoformat()
        if service_name in self._data["services"]:
            old = self._data["services"][service_name]
            if "history" not in old:
                old["history"] = []
            old["history"].append({
                "config": old.get("config", {}),
                "saved_at": old.get("updated_at", now)
            })
            if len(old["history"]) > 10:
                old["history"] = old["history"][-10:]
            old["config"] = config
            old["updated_at"] = now
        else:
            self._data["services"][service_name] = {
                "config": config,
                "history": [],
                "created_at": now,
                "updated_at": now
            }
        self._save()
        return f"✓ 服务 '{service_name}' 配置已保存"

    def get_service_config(self, service_name: str) -> Optional[Dict]:
        return self._data["services"].get(service_name)

    def get_config_history(self, service_name: str) -> List[Dict]:
        svc = self._data["services"].get(service_name)
        if svc:
            return svc.get("history", [])
        return []

    def rollback_service_config(self, service_name: str, version: int = -1) -> str:
        svc = self._data["services"].get(service_name)
        if not svc:
            return f"服务 '{service_name}' 不存在"
        history = svc.get("history", [])
        if not history:
            return "没有可回滚的历史版本"
        if version == -1:
            target = history[-1]
        elif 0 <= version < len(history):
            target = history[version]
        else:
            return f"版本索引无效，可用版本: 0-{len(history) - 1}"
        svc["config"] = target["config"]
        svc["updated_at"] = datetime.now().isoformat()
        self._save()
        return f"✓ 服务 '{service_name}' 已回滚至 {target.get('saved_at', '历史版本')}"

    # === 故障案例管理 ===
    def record_fault(self, symptom: str, root_cause: str, resolution: str,
                     tools_used: List[str] = None, commands: List[str] = None):
        case = {
            "symptom": symptom,
            "root_cause": root_cause,
            "resolution": resolution,
            "tools_used": tools_used or [],
            "commands": commands or [],
            "occurred_at": datetime.now().isoformat(),
            "hit_count": 0
        }
        self._data["fault_cases"].append(case)
        if len(self._data["fault_cases"]) > 200:
            self._data["fault_cases"] = self._data["fault_cases"][-200:]
        self._save()
        return f"✓ 故障案例已记录: {symptom[:40]}..."

    def search_similar_faults(self, query: str, top_k: int = 3) -> str:
        cases = self._data["fault_cases"]
        if not cases:
            return "暂无故障案例记录"

        query_lower = query.lower()
        scored = []
        for i, case in enumerate(cases):
            symptom = case.get("symptom", "").lower()
            root_cause = case.get("root_cause", "").lower()
            resolution = case.get("resolution", "").lower()
            text = f"{symptom} {root_cause} {resolution}"
            score = 0
            for keyword in query.split():
                if len(keyword) <= 2 and keyword in text:
                    score += 1
                elif len(keyword) > 2:
                    count = text.count(keyword)
                    score += count
            query_chars = set(query_lower)
            overlap = len(query_chars & set(text))
            score += overlap * 0.5
            if score > 0:
                scored.append((score, case))

        scored.sort(key=lambda x: -x[0])
        matched = scored[:top_k]

        if not matched:
            return "未找到相似的故障案例"

        output = f"找到 {len(matched)} 个相似故障案例:\n\n"
        for i, (_, case) in enumerate(matched, 1):
            output += f"[案例 {i}]\n"
            output += f"  症状: {case.get('symptom', 'N/A')}\n"
            output += f"  根因: {case.get('root_cause', 'N/A')}\n"
            output += f"  解决方案: {case.get('resolution', 'N/A')}\n"
            if case.get("commands"):
                output += f"  命令:\n"
                for cmd in case["commands"]:
                    output += f"    $ {cmd}\n"
            output += "\n"
            case["hit_count"] = case.get("hit_count", 0) + 1
        self._save()
        return output

    # === 操作日志 ===
    def log_operation(self, tool_name: str, params: Dict, result: str, status: str = "success"):
        log = {
            "tool_name": tool_name,
            "params": params,
            "result": result[:200] if result else "",
            "status": status,
            "timestamp": datetime.now().isoformat()
        }
        self._data["operations"].append(log)
        if len(self._data["operations"]) > 1000:
            self._data["operations"] = self._data["operations"][-1000:]
        self._save()

        if status == "error":
            self.record_fault(
                symptom=f"工具 '{tool_name}' 执行失败: {params}",
                root_cause=result[:100] if result else "未知错误",
                resolution="请检查服务状态和参数",
                tools_used=[tool_name]
            )

    def get_operation_history(self, tool_name: str = None, limit: int = 20) -> str:
        ops = self._data["operations"]
        if tool_name:
            ops = [o for o in ops if o.get("tool_name") == tool_name]
        ops = ops[-limit:]

        if not ops:
            return "暂无操作记录"

        output = f"最近 {len(ops)} 条操作记录:\n"
        for o in reversed(ops):
            ts = o.get("timestamp", "")[11:19]
            tool = o.get("tool_name", "?")
            status = o.get("status", "?")
            params = o.get("params", {})
            icon = "✓" if status == "success" else "✗"
            output += f"  {icon} [{ts}] {tool} {json.dumps(params)} -> {status}\n"
        return output

    # === 命令参考 ===
    def upsert_command(self, command: str, scenario: str,
                       params: str = "", notes: str = "", service: str = ""):
        self._data["commands"].append({
            "command": command,
            "scenario": scenario,
            "params": params,
            "notes": notes,
            "service": service,
            "added_at": datetime.now().isoformat()
        })
        self._save()
        return f"✓ 命令已添加: {command}"

    def init_default_commands(self):
        default_commands = [
            ("systemctl start mihomo", "启动 mihomo 代理服务", "", "", "mihomo"),
            ("systemctl stop mihomo", "停止 mihomo 代理服务", "", "", "mihomo"),
            ("systemctl restart mihomo", "重启 mihomo 代理服务", "", "", "mihomo"),
            ("systemctl status mihomo", "查看 mihomo 服务状态", "", "", "mihomo"),
            ("journalctl -u mihomo -n 50 --no-pager", "查看 mihomo 最近 50 条日志", "", "", "mihomo"),
            ("curl -x http://127.0.0.1:7890 -s -o /dev/null -w '%{http_code}' https://www.google.com",
             "测试 mihomo HTTP 代理是否工作", "", "", "mihomo"),
            ("curl -s -H 'Authorization: Bearer lanagent' http://127.0.0.1:9090/proxies",
             "查看 mihomo 代理节点状态", "", "", "mihomo"),
            ("systemctl restart nginx", "重启 Nginx", "", "", "nginx"),
            ("nginx -t", "测试 Nginx 配置文件语法", "", "", "nginx"),
            ("systemctl reload nginx", "热重载 Nginx 配置", "", "", "nginx"),
            ("systemctl restart dnsmasq", "重启 dnsmasq DNS 服务", "", "", "dnsmasq"),
            ("nslookup www.baidu.com 192.168.1.77", "测试本地 DNS 解析", "", "", "dnsmasq"),
            ("dig @192.168.1.77 www.baidu.com", "详细查询 DNS 解析", "", "", "dnsmasq"),
            ("sudo iptables -L INPUT -n --line-numbers", "查看 INPUT 链规则", "", "", "iptables"),
            ("sudo iptables -t nat -L PREROUTING -n", "查看 NAT 转发规则", "", "", "iptables"),
            ("sudo iptables-save", "导出当前 iptables 规则", "", "", "iptables"),
            ("ss -tlnp", "查看所有监听端口", "", "", "network"),
            ("cpolar status", "查看 cpolar 隧道状态", "", "", "cpolar"),
            ("systemctl status cpolar", "查看 cpolar 服务状态", "", "", "cpolar"),
            ("free -h", "查看内存使用", "", "", "system"),
            ("df -h", "查看磁盘使用", "", "", "system"),
            ("top -bn1 | head -20", "查看进程资源占用", "", "", "system"),
        ]
        count = 0
        for cmd, scenario, params, notes, service in default_commands:
            exists = any(c.get("command") == cmd for c in self._data["commands"])
            if not exists:
                self._data["commands"].append({
                    "command": cmd, "scenario": scenario,
                    "params": params, "notes": notes, "service": service,
                    "added_at": datetime.now().isoformat()
                })
                count += 1
        self._save()
        return f"✓ 已初始化 {count} 条默认命令参考"

    def search_command(self, query: str, top_k: int = 5) -> str:
        cmds = self._data["commands"]
        if not cmds:
            return "暂无命令参考"
        query_lower = query.lower()
        scored = []
        for cmd in cmds:
            text = f"{cmd.get('scenario', '')} {cmd.get('command', '')} {cmd.get('service', '')} {cmd.get('notes', '')}".lower()
            score = 0
            for keyword in query.split():
                if len(keyword) <= 2 and keyword in text:
                    score += 1
                elif len(keyword) > 2:
                    score += text.count(keyword)
            query_chars = set(query_lower)
            overlap = len(query_chars & set(text))
            score += overlap * 0.3
            if score > 0:
                scored.append((score, cmd))
        scored.sort(key=lambda x: -x[0])
        matched = scored[:top_k]

        if not matched:
            return f"未找到与 '{query}' 相关的命令"

        output = f"找到 {len(matched)} 条相关命令:\n"
        for _, cmd in matched:
            output += f"\n  [{cmd.get('service', '通用')}] {cmd.get('scenario', '')}\n"
            output += f"    $ {cmd.get('command', '')}\n"
            if cmd.get("notes"):
                output += f"    说明: {cmd.get('notes', '')}\n"
        return output

    # === 错误记录与自我学习 ===
    def record_error(
        self,
        query: str,
        tool_name: str,
        error_message: str,
        resolution: str = ""
    ) -> str:
        if "error_cases" not in self._data:
            self._data["error_cases"] = []

        error_entry = {
            "timestamp": datetime.now().isoformat(),
            "query": query[:200],
            "tool": tool_name,
            "error": error_message[:500],
            "resolution": resolution,
            "resolved": bool(resolution),
            "error_hash": hashlib.md5(error_message.encode()).hexdigest()[:8]
        }

        self._data["error_cases"].append(error_entry)

        if len(self._data["error_cases"]) > 500:
            self._data["error_cases"] = self._data["error_cases"][-500:]

        self._save()
        return f"✓ 错误已记录 (hash: {error_entry['error_hash']})"

    def search_similar_errors(self, query: str, top_k: int = 3) -> str:
        if "error_cases" not in self._data:
            return "暂无历史错误记录"

        errors = self._data["error_cases"]
        if not errors:
            return "暂无历史错误记录"

        keywords = set(query.lower().split())
        scored = []

        for e in errors:
            score = 0
            error_text = e.get("error", "").lower()
            query_text = e.get("query", "").lower()

            for kw in keywords:
                if len(kw) > 2:
                    score += error_text.count(kw) * 2
                    score += query_text.count(kw)
                elif kw in error_text or kw in query_text:
                    score += 1

            if score > 0:
                scored.append((score, e))

        scored.sort(reverse=True, key=lambda x: x[0])
        matched = scored[:top_k]

        if not matched:
            return "未找到相似错误"

        output = f"找到 {len(matched)} 个相似错误案例:\n\n"
        for i, (_, e) in enumerate(matched, 1):
            status = "✓ 已解决" if e.get("resolved") else "⚠ 未解决"
            output += f"[错误 {i}] {status}\n"
            output += f"  问题: {e.get('query', 'N/A')[:80]}\n"
            output += f"  工具: {e.get('tool', 'N/A')}\n"
            output += f"  错误: {e.get('error', 'N/A')[:100]}\n"
            if e.get("resolution"):
                output += f"  解决: {e.get('resolution', 'N/A')[:100]}\n"
            output += f"  时间: {e.get('timestamp', 'N/A')[:19]}\n\n"

        return output

    def update_resolution(self, error_hash: str, resolution: str) -> str:
        if "error_cases" not in self._data:
            return "错误案例库不存在"

        for e in self._data["error_cases"]:
            if e.get("error_hash") == error_hash:
                e["resolution"] = resolution
                e["resolved"] = True
                e["resolved_at"] = datetime.now().isoformat()
                self._save()
                return f"✓ 错误案例 {error_hash} 已更新解决方案"

        return f"未找到错误案例 {error_hash}"

    def get_unresolved_errors(self, limit: int = 10) -> str:
        if "error_cases" not in self._data:
            return "暂无错误记录"

        unresolved = [e for e in self._data["error_cases"] if not e.get("resolved")]

        if not unresolved:
            return "所有错误已解决 ✓"

        unresolved = unresolved[-limit:]

        output = f"待解决的错误 ({len(unresolved)} 条):\n\n"
        for i, e in enumerate(unresolved, 1):
            output += f"[{i}] {e.get('error_hash', '?')}\n"
            output += f"    问题: {e.get('query', 'N/A')[:60]}\n"
            output += f"    错误: {e.get('error', 'N/A')[:80]}\n"
            output += f"    时间: {e.get('timestamp', 'N/A')[:19]}\n\n"

        return output

    def get_error_stats(self) -> str:
        if "error_cases" not in self._data:
            return "暂无错误统计"

        errors = self._data["error_cases"]
        total = len(errors)
        resolved = sum(1 for e in errors if e.get("resolved"))
        unresolved = total - resolved

        tool_counts = {}
        for e in errors:
            tool = e.get("tool", "unknown")
            tool_counts[tool] = tool_counts.get(tool, 0) + 1

        output = "错误统计:\n"
        output += f"  总计: {total} 条\n"
        output += f"  已解决: {resolved} 条\n"
        output += f"  待解决: {unresolved} 条\n\n"
        output += "按工具分类:\n"
        for tool, count in sorted(tool_counts.items(), key=lambda x: -x[1])[:10]:
            output += f"  {tool}: {count} 条\n"

        return output


__all__ = ["KnowledgeManager"]
