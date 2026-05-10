import os
import subprocess
import json
import logging
import shutil
from datetime import datetime
from typing import List, Dict, Any

from .base import ToolBase

CONFIG_FILES = {
    "mihomo": "/etc/mihomo/config.yaml",
    "dnsmasq": "/etc/dnsmasq.conf",
    "nginx": "/etc/nginx/nginx.conf",
    "firewall": "/etc/iptables/rules.v4",
    "network": "/etc/NetworkManager/system-connections/",
}


class ConfigVersionTool(ToolBase):
    name = "config_version"
    description = "管理配置文件版本控制与回滚（备份/恢复/版本历史）"

    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.backup_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "backup")
        os.makedirs(self.backup_dir, exist_ok=True)

    def execute(self, action: str, service: str = "", version: str = ""):
        if action == "backup":
            return self._create_backup(service)
        elif action == "restore":
            return self._restore_backup(service, version)
        elif action == "list":
            return self._list_backups(service)
        elif action == "history":
            return self._get_history(service)
        elif action == "diff":
            return self._show_diff(service, version)
        elif action == "clean":
            return self._clean_old_backups()
        else:
            return f"错误: action 必须是 backup/restore/list/history/diff/clean"

    def _create_backup(self, service: str = "") -> str:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = os.path.join(self.backup_dir, timestamp)
        os.makedirs(backup_path, exist_ok=True)

        services = [service] if service else CONFIG_FILES.keys()
        backed_up = []

        for svc in services:
            source = CONFIG_FILES.get(svc)
            if not source:
                continue

            dest = os.path.join(backup_path, os.path.basename(source))
            
            try:
                if os.path.isdir(source):
                    shutil.copytree(source, dest)
                else:
                    shutil.copy2(source, dest)
                backed_up.append(svc)
            except Exception as e:
                self.logger.error(f"备份 {svc} 失败: {e}")

        if not backed_up:
            return "✗ 未找到可备份的配置文件"

        latest_link = os.path.join(self.backup_dir, "latest")
        if os.path.islink(latest_link):
            os.remove(latest_link)
        elif os.path.exists(latest_link):
            shutil.rmtree(latest_link)
        os.symlink(timestamp, latest_link)

        return f"✓ 配置备份成功\n  备份目录: {backup_path}\n  备份项目: {', '.join(backed_up)}"

    def _list_backups(self, service: str = "") -> str:
        backups = []
        for item in os.listdir(self.backup_dir):
            path = os.path.join(self.backup_dir, item)
            if os.path.isdir(path) and not os.path.islink(path):
                backups.append(item)
        
        backups.sort(reverse=True)

        if not backups:
            return "暂无配置备份"

        output = "配置备份列表:\n"
        for i, backup in enumerate(backups[:20], 1):
            dt = datetime.strptime(backup, "%Y%m%d_%H%M%S")
            output += f"  [{i}] {backup} ({dt.strftime('%Y-%m-%d %H:%M:%S')})\n"

        return output

    def _restore_backup(self, service: str, version: str = "") -> str:
        if not service:
            return "错误: 需要指定服务名 (mihomo/dnsmasq/nginx/firewall/network)"
        
        if version:
            backup_path = os.path.join(self.backup_dir, version)
        else:
            latest_link = os.path.join(self.backup_dir, "latest")
            if not os.path.exists(latest_link):
                return "错误: 未找到备份"
            backup_path = os.path.join(self.backup_dir, os.readlink(latest_link))

        if not os.path.exists(backup_path):
            return f"错误: 备份版本 '{version or 'latest'}' 不存在"

        source = CONFIG_FILES.get(service)
        if not source:
            return f"错误: 未知服务 '{service}'"

        backup_file = os.path.join(backup_path, os.path.basename(source))
        if not os.path.exists(backup_file):
            return f"错误: 备份中未找到 {service} 配置"

        try:
            if os.path.isdir(source):
                if os.path.exists(source):
                    shutil.rmtree(source)
                shutil.copytree(backup_file, source)
            else:
                shutil.copy2(backup_file, source)
            
            return f"✓ {service} 配置已恢复至版本 {os.path.basename(backup_path)}"
        except Exception as e:
            return f"✗ 恢复失败: {e}"

    def _get_history(self, service: str = "") -> str:
        backups = []
        for item in os.listdir(self.backup_dir):
            path = os.path.join(self.backup_dir, item)
            if os.path.isdir(path) and not os.path.islink(path):
                backups.append(item)
        
        backups.sort(reverse=True)

        if service:
            output = f"{service} 配置历史:\n"
        else:
            output = "所有配置备份历史:\n"

        for backup in backups[:10]:
            dt = datetime.strptime(backup, "%Y%m%d_%H%M%S")
            backup_path = os.path.join(self.backup_dir, backup)
            
            files = []
            for svc, src in CONFIG_FILES.items():
                backup_file = os.path.join(backup_path, os.path.basename(src))
                if os.path.exists(backup_file):
                    files.append(svc)
            
            output += f"  {backup} ({dt.strftime('%Y-%m-%d %H:%M:%S')})\n"
            output += f"    包含: {', '.join(files)}\n"

        return output

    def _show_diff(self, service: str, version: str) -> str:
        if not service or not version:
            return "错误: 需要指定 service 和 version"

        backup_path = os.path.join(self.backup_dir, version)
        if not os.path.exists(backup_path):
            return f"错误: 备份版本 '{version}' 不存在"

        source = CONFIG_FILES.get(service)
        backup_file = os.path.join(backup_path, os.path.basename(source))

        if not os.path.exists(source):
            return f"错误: 当前配置文件不存在: {source}"
        if not os.path.exists(backup_file):
            return f"错误: 备份中未找到 {service} 配置"

        try:
            result = subprocess.run(
                f"diff -u {backup_file} {source}",
                shell=True, capture_output=True, text=True, timeout=30
            )
            if result.returncode == 0:
                return "配置文件与备份版本相同，无差异"
            return f"配置差异 (备份 -> 当前):\n{result.stdout[:1000]}"
        except Exception as e:
            return f"比较失败: {e}"

    def _clean_old_backups(self) -> str:
        backups = []
        for item in os.listdir(self.backup_dir):
            path = os.path.join(self.backup_dir, item)
            if os.path.isdir(path) and not os.path.islink(path):
                backups.append(item)
        
        backups.sort(reverse=True)
        
        to_delete = backups[10:]
        count = 0
        
        for backup in to_delete:
            try:
                shutil.rmtree(os.path.join(self.backup_dir, backup))
                count += 1
            except Exception as e:
                self.logger.error(f"删除备份失败 {backup}: {e}")

        return f"✓ 已清理 {count} 个旧备份，保留最近 10 个"

    def get_parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["backup", "restore", "list", "history", "diff", "clean"],
                    "description": "操作类型"
                },
                "service": {
                    "type": "string",
                    "enum": ["mihomo", "dnsmasq", "nginx", "firewall", "network", ""],
                    "description": "服务名（为空时操作所有服务）"
                },
                "version": {
                    "type": "string",
                    "description": "备份版本号（格式: YYYYMMDD_HHMMSS，restore/diff时使用）"
                }
            },
            "required": ["action"]
        }
