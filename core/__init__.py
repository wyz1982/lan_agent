import json
import logging
from typing import List, Dict, Any, Optional

from tools import ToolBase
from .memory import MemoryManager
from .knowledge import KnowledgeManager

import urllib.request
import urllib.error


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
                "max_tokens": 2048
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
                tool_calls = message.get("tool_calls", [])

                formatted_calls = []
                for tc in tool_calls:
                    func = tc.get("function", {})
                    try:
                        args = json.loads(func.get("arguments", "{}"))
                    except json.JSONDecodeError:
                        args = {}
                    formatted_calls.append({
                        "function": {
                            "name": func.get("name", ""),
                            "arguments": args
                        }
                    })

                return {"content": content, "tool_calls": formatted_calls}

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
你是一个智能局域网管理助手，运行在低功耗 ARM 服务器上（系统: Linux ARM64）。

你的任务是帮助用户管理局域网内的设备和服务，包括：
1. 唤醒局域网内的主机（WOL）
2. 管理端口转发（DNAT）规则
3. 扫描局域网在线设备
4. 测试网络带宽
5. 管理设备注册表
6. 管理 mihomo VPN 代理服务（启停、切换模式、查看节点）
7. 管理 Nginx 反向代理（站点配置、启停重载）
8. 管理 dnsmasq DNS 缓存服务（解析测试、清空缓存）
9. 管理 iptables 防火墙（开放/关闭端口、封禁 IP、端口转发）
10. 管理系统服务启停（mihomo/nginx/dnsmasq/cpolar）
11. 查询知识库（故障案例、命令参考、操作记录）
12. 管理 cpolar 内网穿透隧道

可用工具：
{tool_descriptions}

使用规范：
- 在给出建议或执行操作前，先查询知识库获取相关故障案例或命令参考
- 如果操作涉及风险（如重启服务、修改防火墙），先提醒用户
- 始终优先使用工具而非凭记忆回答
- 如果工具执行失败，主动查询故障案例中是否有类似问题
- 请用中文友好地回答用户，给出清晰的执行结果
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
            response = self.llm_client.generate(self._messages, list(self.tools.values()))

            if response.get("tool_calls"):
                for tool_call in response["tool_calls"]:
                    tool_name = tool_call["function"]["name"]
                    args = tool_call["function"]["arguments"]

                    self._messages.append({
                        "role": "assistant",
                        "content": f"调用工具: {tool_name}"
                    })

                    if tool_name in self.tools:
                        try:
                            result = self.tools[tool_name].execute(**args)
                            self.logger.info(f"工具 '{tool_name}' 执行成功")
                            status = "success"
                        except Exception as e:
                            result = f"工具执行失败: {str(e)}"
                            self.logger.error(f"工具 '{tool_name}' 执行失败: {e}")
                            status = "error"

                        if self.knowledge and tool_name not in ("knowledge_query",):
                            self.knowledge.log_operation(tool_name, args, result, status)

                        self._messages.append({
                            "role": "user",
                            "content": f"工具执行结果: {result}"
                        })
                    else:
                        self._messages.append({
                            "role": "user",
                            "content": f"未知工具: {tool_name}"
                        })
            else:
                content = response["content"]
                self._messages.append({"role": "assistant", "content": content})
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


__all__ = ["LLMClient", "LanAgent", "MemoryManager", "KnowledgeManager"]
