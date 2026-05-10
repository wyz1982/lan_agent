import subprocess
import logging
import os
import json
import hashlib
from datetime import datetime
from typing import Optional

from .base import ToolBase

SANDBOX_ENABLED = True
SANDBOX_PROFILE = "/etc/firejail/lanagent.profile"
SANDBOX_NETFILTER = "/etc/firejail/lanagent.net"
FIREJAIL_PATH = "/usr/bin/firejail"

AUDIT_LOG = "/home/wxp/lan_agent/logs/command_audit.log"

HIGH_RISK_PATTERNS = [
    "systemctl restart",
    "systemctl stop",
    "systemctl disable",
    "iptables",
    "nft ",
    "ip route",
    "ip addr",
    "nmcli",
    "kill ",
    "killall",
    "pkill",
]

BLOCKED_PATTERNS = [
    "chattr -i",
    "chattr +i",
    "rm -rf /",
    "rm -rf /*",
    "mkfs",
    "dd if=",
    "> /dev/sd",
    "ifdown eth",
    "ifup eth",
    "shutdown",
    "reboot",
    "halt",
    "poweroff",
    "init 0",
    "init 6",
    "iptables -F",
    "iptables -X",
    ":(){ :|:& };:",
]


class CommandTool(ToolBase):
    name = "run_command"
    description = "在沙箱环境中安全执行 Linux 命令（支持审计和双重校验）"

    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self._check_sandbox()
        self._init_audit_log()

    def _check_sandbox(self):
        global SANDBOX_ENABLED
        if not os.path.exists(FIREJAIL_PATH):
            self.logger.warning("Firejail 未安装，沙箱模式禁用")
            SANDBOX_ENABLED = False
        elif not os.path.exists(SANDBOX_PROFILE):
            self.logger.warning(f"沙箱配置文件不存在: {SANDBOX_PROFILE}")
            SANDBOX_ENABLED = False
        else:
            self.logger.info(f"沙箱模式已启用，配置文件: {SANDBOX_PROFILE}")
            SANDBOX_ENABLED = True

    def _init_audit_log(self):
        os.makedirs(os.path.dirname(AUDIT_LOG), exist_ok=True)
        if not os.path.exists(AUDIT_LOG):
            with open(AUDIT_LOG, 'w') as f:
                f.write("# LanAgent Command Audit Log\n")

    def execute(
        self,
        command: str,
        timeout: int = 30,
        sandbox: bool = True,
        confirm: bool = False,
        reason: str = ""
    ) -> str:
        if not command or not command.strip():
            return "错误: 命令不能为空"

        cmd_clean = command.strip()

        block_reason = self._check_blocked(cmd_clean)
        if block_reason:
            self._audit_log(cmd_clean, "BLOCKED", block_reason)
            return f"❌ 安全策略拦截: {block_reason}"

        is_high_risk = self._is_high_risk(cmd_clean)
        if is_high_risk and not confirm:
            self._audit_log(cmd_clean, "PENDING", "等待用户确认")
            return (
                f"⚠️ 该命令被标记为高风险操作:\n"
                f"  命令: {cmd_clean}\n"
                f"  风险类型: {is_high_risk}\n\n"
                f"如需执行，请设置 confirm=true 并提供 reason 说明原因。"
            )

        self._audit_log(cmd_clean, "EXECUTING", reason or "用户请求")

        if sandbox and SANDBOX_ENABLED:
            result = self._execute_in_sandbox(cmd_clean, timeout)
        else:
            result = self._execute_direct(cmd_clean, timeout)

        status = "SUCCESS" if "✗" not in result else "FAILED"
        self._audit_log(cmd_clean, status, result[:200])

        return result

    def _execute_in_sandbox(self, command: str, timeout: int) -> str:
        mins, secs = divmod(timeout, 60)
        hours, mins = divmod(mins, 60)
        timeout_str = f"{hours:02d}:{mins:02d}:{secs:02d}"

        wrapped_cmd = [
            "sudo",
            FIREJAIL_PATH,
            f"--profile={SANDBOX_PROFILE}",
            f"--timeout={timeout_str}",
            "--quiet",
            "--",
            "bash", "-c", command
        ]

        self.logger.info(f"[沙箱模式] 执行: {command}")

        try:
            result = subprocess.run(
                wrapped_cmd,
                capture_output=True,
                text=True,
                timeout=timeout + 10,
                cwd="/home/wxp"
            )
            return self._format_output(result)
        except subprocess.TimeoutExpired:
            return f"✗ 沙箱执行超时（>{timeout}秒）"
        except Exception as e:
            self.logger.error(f"沙箱执行失败: {e}")
            return f"✗ 沙箱执行失败: {e}"

    def _execute_direct(self, command: str, timeout: int) -> str:
        self.logger.warning(f"[降级模式] 直接执行: {command}")

        try:
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd="/home/wxp"
            )
            return self._format_output(result)
        except subprocess.TimeoutExpired:
            return f"✗ 命令执行超时（>{timeout}秒）"
        except Exception as e:
            return f"✗ 命令执行失败: {e}"

    def _format_output(self, result: subprocess.CompletedProcess) -> str:
        stdout = result.stdout.strip()
        stderr = result.stderr.strip()

        output_parts = []
        if stdout:
            output_parts.append(stdout[:2000])
        if stderr:
            output_parts.append(f"stderr:\n{stderr[:500]}")

        if not output_parts:
            output_parts.append(f"执行成功，无输出 (exit={result.returncode})")

        return "\n".join(output_parts)

    def _check_blocked(self, command: str) -> str:
        lower_cmd = command.lower()
        for pattern in BLOCKED_PATTERNS:
            if pattern in lower_cmd:
                return f"命中禁止模式 '{pattern}'"

        blocked_files = [
            "/etc/resolv.conf",
            "/etc/NetworkManager/system-connections",
            "/etc/shadow",
        ]
        parts = command.split()
        first_cmd = parts[0] if parts else ""
        for f in blocked_files:
            if f in command and first_cmd not in ("cat", "head", "tail", "less", "more"):
                return f"禁止修改受保护文件 '{f}'"

        return ""

    def _is_high_risk(self, command: str) -> Optional[str]:
        lower_cmd = command.lower()
        for pattern in HIGH_RISK_PATTERNS:
            if pattern in lower_cmd:
                return f"包含高风险操作 '{pattern}'"
        return None

    def _audit_log(self, command: str, status: str, note: str):
        timestamp = datetime.now().isoformat()
        cmd_hash = hashlib.md5(command.encode()).hexdigest()[:8]
        log_entry = {
            "timestamp": timestamp,
            "command": command[:100],
            "cmd_hash": cmd_hash,
            "status": status,
            "note": note[:200],
            "sandbox": SANDBOX_ENABLED
        }
        try:
            with open(AUDIT_LOG, 'a') as f:
                f.write(json.dumps(log_entry, ensure_ascii=False) + "\n")
        except Exception as e:
            self.logger.error(f"审计日志写入失败: {e}")

    def get_parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "要执行的 Linux 命令"
                },
                "timeout": {
                    "type": "integer",
                    "description": "超时秒数，默认 30"
                },
                "sandbox": {
                    "type": "boolean",
                    "description": "是否使用沙箱，默认 true"
                },
                "confirm": {
                    "type": "boolean",
                    "description": "高风险命令需要用户确认"
                },
                "reason": {
                    "type": "string",
                    "description": "执行原因说明（高风险命令必填）"
                }
            },
            "required": ["command"]
        }
