import json
import os
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional


class MemoryManager:
    def __init__(self, db_path: str, max_context_tokens: int = 8192):
        self.db_path = db_path
        self.max_context_tokens = max_context_tokens
        self.logger = logging.getLogger(__name__)
        self._sessions: Dict[str, List[Dict[str, Any]]] = {}
        self._load()

    def _load(self):
        if os.path.exists(self.db_path):
            try:
                with open(self.db_path, 'r') as f:
                    self._sessions = json.load(f)
            except Exception as e:
                self.logger.warning(f"记忆文件加载失败，使用空数据: {e}")
                self._sessions = {}
        else:
            self._sessions = {}

    def _save(self):
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        with open(self.db_path, 'w') as f:
            json.dump(self._sessions, f, indent=2, ensure_ascii=False)

    def get_session(self, session_id: str = "default") -> List[Dict[str, Any]]:
        return self._sessions.get(session_id, [])

    def set_session(self, session_id: str, messages: List[Dict[str, Any]]):
        self._sessions[session_id] = messages
        self._save()

    def append_message(self, session_id: str, message: Dict[str, Any]):
        if session_id not in self._sessions:
            self._sessions[session_id] = []
        self._sessions[session_id].append(message)
        self._prune(session_id)
        self._save()

    def clear_session(self, session_id: str):
        if session_id in self._sessions:
            del self._sessions[session_id]
            self._save()

    def list_sessions(self) -> List[str]:
        return list(self._sessions.keys())

    def compress_session(self, session_id: str) -> Optional[dict]:
        messages = self._sessions.get(session_id, [])
        if not messages:
            return None

        patrol_report = ""
        user_messages = []
        assistant_messages = []

        for msg in messages:
            content = msg.get("content", "")
            role = msg.get("role", "")
            if role == "user":
                user_messages.append(content)
            elif role == "assistant":
                assistant_messages.append(content)
                if "巡检" in content or "检查" in content:
                    patrol_report = content[:2000]

        user_summary = "；".join(user_messages[-5:])[:500] if user_messages else "无对话"
        assistant_summary = "；".join(assistant_messages[-5:])[:500] if assistant_messages else "无回复"

        summary_parts = []
        if patrol_report:
            summary_parts.append(f"[巡检报告]{patrol_report[:300]}")
        summary_parts.append(f"[用户对话]{user_summary}")
        summary_parts.append(f"[助手建议]{assistant_summary}")

        return {
            "patrol_report": patrol_report,
            "user_summary": user_summary,
            "assistant_summary": assistant_summary,
            "compressed_summary": "\n".join(summary_parts),
            "message_count": len(messages),
            "compressed_at": datetime.now().isoformat(),
        }

    def _prune(self, session_id: str):
        messages = self._sessions.get(session_id)
        if not messages:
            return

        total = sum(len(m.get("content", "")) for m in messages)
        if total <= self.max_context_tokens:
            return

        kept = [messages[0]] if messages and messages[0].get("role") == "system" else []
        for msg in messages[1:]:
            kept.append(msg)

        while len(kept) > 1:
            total = sum(len(m.get("content", "")) for m in kept)
            if total <= self.max_context_tokens:
                break
            kept.pop(1) if len(kept) > 1 else None

        self._sessions[session_id] = kept
        self.logger.info(f"会话 '{session_id}' 已裁剪至 {len(kept)} 条消息")
