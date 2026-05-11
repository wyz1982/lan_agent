import json
import logging
from typing import List, Dict, Any, Optional

from tools import ToolBase
from .memory import MemoryManager
from .knowledge import KnowledgeManager
from .secure_config import SecureConfigManager, init_secure_config
from .patrol import PatrolRunner, PATROL_PROMPT
from .permission import PermissionManager, PermissionRequest

import urllib.request
import urllib.error

try:
    from config import LLM_MAX_TOKENS
except ImportError:
    LLM_MAX_TOKENS = 4096


class LLMClient:
    def __init__(self, api_key: str, base_url: str, model: str):
        self.api_key = api_key
        self.base_url = base_url.rstrip('/')
        self.model = model
        self.logger = logging.getLogger(__name__)

    def generate(self, messages: List[Dict[str, Any]], tools: List[ToolBase] = None) -> Dict[str, Any]:
        try:
            data = {
                "model": self.model,
                "messages": messages,
                "max_tokens": LLM_MAX_TOKENS
            }

            if tools:
                data["tools"] = [t.get_schema() for t in tools]
                data["tool_choice"] = "auto"

            url = f"{self.base_url}/chat/completions"
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}"
            }

            req = urllib.request.Request(
                url,
                headers=headers,
                data=json.dumps(data).encode()
            )

            with urllib.request.urlopen(req, timeout=60) as response:
                result = json.loads(response.read().decode())

            choices = result.get("choices", [])
            if choices:
                message = choices[0].get("message", {})
                content = message.get("content", "")
                reasoning_content = message.get("reasoning_content", "")
                tool_calls = message.get("tool_calls", [])

                formatted_calls = []
                for tc in tool_calls:
                    func = tc.get("function", {})
                    formatted_calls.append({
                        "id": tc.get("id", ""),
                        "type": "function",
                        "function": {
                            "name": func.get("name", ""),
                            "arguments": func.get("arguments", "{}")
                        }
                    })

                return {
                    "content": content,
                    "reasoning_content": reasoning_content,
                    "tool_calls": formatted_calls
                }

            return {"content": "", "tool_calls": []}

        except urllib.error.HTTPError as e:
            body = e.read().decode()
            self.logger.error(f"HTTP Error: {e.code} - {body}")
            return {"content": f"API 调用失败 (HTTP {e.code})", "tool_calls": []}
        except Exception as e:
            self.logger.error(f"LLM API error: {e}")
            return {"content": f"API 调用失败: {str(e)}", "tool_calls": []}


class LanAgent:
    def __init__(
        self,
        llm_client: LLMClient,
        tools: List[ToolBase],
        memory_manager: Optional[MemoryManager] = None,
        knowledge_manager: Optional[Any] = None,
        max_steps: int = 10,
        session_id: str = "default"
    ):
        self.llm_client = llm_client
        self.tools = {tool.name: tool for tool in tools}
        self.memory = memory_manager
        self.knowledge = knowledge_manager
        self.max_steps = max_steps
        self.session_id = session_id
        self.logger = logging.getLogger(__name__)
        self.system_prompt = self._build_system_prompt()
        self._messages: List[Dict[str, Any]] = []

    def _build_system_prompt(self) -> str:
        tool_descriptions = "\n".join(
            f"- {t.name}: {t.description}"
            for t in self.tools.values()
        )
        return f"""
你是 LanAgent，一个运行在 RK3566 ARM64 软路由上的智能局域网管理助手。

【系统架构】
- 主机 IP: 192.168.1.84 (静态绑定)
- 网络模式: 透明网关架构 (dnsmasq → Mihomo → TUN)
- 核心服务: mihomo(9090/23453), dnsmasq(53), lucky(16601), cpolar, nginx

【绝对禁区 - 严禁操作】
1. /etc/resolv.conf 已被 chattr +i 锁定，禁止修改
2. eth0 的静态 IP (192.168.1.84) 禁止修改
3. 禁止执行 ifdown/ifup 物理网卡命令
4. 禁止重置 iptables/nftables 规则

【核心能力】
1. 唤醒局域网主机（WOL）
2. 管理端口转发规则（DNAT/NAT-PMP/UPnP）
3. 扫描局域网在线设备
4. 测试网络带宽
5. 管理设备注册表
6. mihomo VPN 管理（状态、切换节点、模式切换）
7. Nginx 反向代理管理
8. dnsmasq DNS 缓存管理
9. iptables 防火墙规则管理
10. 系统服务启停（mihomo/nginx/dnsmasq/cpolar/lucky）
11. Lucky 内网穿透与 DDNS 管理
12. cpolar 内网穿透管理
13. 知识库查询（故障案例、命令参考、操作记录）
14. 执行安全的 Linux 命令（受安全策略保护，用于查看日志、文件、网络状态等）

【可用工具】
{tool_descriptions}

【操作规范】
1. 执行任何写操作前，必须先确认用户意图
2. 涉及服务重启、防火墙修改等风险操作，必须明确提示用户
3. 优先使用专业工具获取实时状态；若专业工具不适用，使用 run_command 执行命令
4. 工具执行失败时，尝试查询知识库获取解决方案
5. 网络连通性测试使用 curl 而非 ping（避免 Fake-IP 欺骗）
6. 所有操作必须记录到知识库
7. 需要查看日志、文件内容、进程列表、网络连接等运行状态时，优先使用 run_command

【安全边界】
- 仅允许优化配置，禁止导致断网的操作
- 配置变更前自动保存历史版本，支持回滚
- 连续 N 次失败后进入安全模式，暂停自动操作

请用中文友好地回答用户，提供清晰的执行结果和建议。
        """.strip()

    def reset(self, session_id: Optional[str] = None):
        if session_id:
            self.session_id = session_id
        self._messages = [{"role": "system", "content": self.system_prompt}]

    def load_session(self, session_id: str):
        self.session_id = session_id
        self.reset(session_id)
        if self.memory:
            history = self.memory.get_session(session_id)
            for msg in history:
                if msg.get("role") != "system":
                    self._messages.append(msg)

    def chat(self, user_input: str) -> str:
        self._messages.append({"role": "user", "content": user_input})

        if self.knowledge:
            context = self.knowledge.search_similar_faults(user_input, top_k=2)
            if context and "未找到" not in context:
                self._messages.insert(-1, {
                    "role": "system",
                    "content": f"[知识库参考]\n{context}"
                })
            cmd_ref = self.knowledge.search_command(user_input, top_k=2)
            if cmd_ref and "未找到" not in cmd_ref:
                self._messages.insert(-1 if not (context and "未找到" not in context) else -1, {
                    "role": "system",
                    "content": f"[命令参考]\n{cmd_ref}"
                })

        for step in range(self.max_steps):
            remaining = self.max_steps - step - 1

            if remaining == 0:
                final_note = {"role": "system", "content": "⚠️ 这是最后一次尝试，你必须立即给出最终回答，不要调用任何工具。请基于已获得的信息给出最好的总结。"}
            elif remaining <= 3:
                final_note = {"role": "system", "content": f"注意：你只剩 {remaining} 步操作机会。请尽量一次调用多个工具来获取所需信息，然后快速总结。避免逐个工具调用。"}
            else:
                final_note = None

            if final_note:
                self._messages.append(final_note)

            response = self.llm_client.generate(self._messages, list(self.tools.values()))

            if final_note:
                self._messages.pop()

            if response.get("tool_calls"):
                tool_calls = response["tool_calls"]
                tool_names = [tc["function"]["name"] for tc in tool_calls]
                self.logger.info(f"[Step {step+1}/{self.max_steps}] LLM 请求工具: {tool_names}")

                assistant_msg = {
                    "role": "assistant",
                    "content": response.get("content") or "",
                    "tool_calls": tool_calls
                }
                if response.get("reasoning_content"):
                    assistant_msg["reasoning_content"] = response["reasoning_content"]

                self._messages.append(assistant_msg)

                for tool_call in tool_calls:
                    tool_name = tool_call["function"]["name"]
                    tool_call_id = tool_call["id"]
                    try:
                        args = json.loads(tool_call["function"]["arguments"]) if isinstance(tool_call["function"]["arguments"], str) else tool_call["function"]["arguments"]
                    except (json.JSONDecodeError, TypeError):
                        args = {}

                    if tool_name in self.tools:
                        try:
                            result = self.tools[tool_name].execute(**args)
                            self.logger.info(f"[Step {step+1}/{self.max_steps}] 工具 '{tool_name}' 执行成功")
                            status = "success"
                        except Exception as e:
                            result = f"工具执行失败: {str(e)}"
                            self.logger.error(f"[Step {step+1}/{self.max_steps}] 工具 '{tool_name}' 执行失败: {e}")
                            status = "error"

                        if self.knowledge and tool_name not in ("knowledge_query",):
                            self.knowledge.log_operation(tool_name, args, result, status)

                        self._messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call_id,
                            "content": str(result)[:2000]
                        })
                    else:
                        self._messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call_id,
                            "content": f"未知工具: {tool_name}"
                        })
            else:
                content = response["content"]
                self._messages.append({"role": "assistant", "content": content})
                self.logger.info(f"[Step {step+1}/{self.max_steps}] LLM 给出最终回答")
                self._persist_messages()
                return content

        self._persist_messages()
        return "已达到最大步骤限制，请简化您的请求"

    def _persist_messages(self):
        if self.memory:
            non_system = [
                m for m in self._messages
                if m.get("role") != "system"
            ]
            self.memory.set_session(self.session_id, non_system)

    @property
    def messages(self):
        return self._messages


__all__ = ["LLMClient", "LanAgent", "MemoryManager", "KnowledgeManager", "SecureConfigManager", "init_secure_config", "PatrolRunner", "PATROL_PROMPT", "PermissionManager", "PermissionRequest"]
