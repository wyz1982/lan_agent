import uuid
import time
import logging
from typing import Dict, Optional, List
from datetime import datetime

REQUEST_TIMEOUT = 600  # 10分钟超时

class PermissionRequest:
    def __init__(self, session_id: str, command: str, reason: str = ""):
        self.request_id = str(uuid.uuid4())[:8]
        self.session_id = session_id
        self.command = command
        self.reason = reason
        self.risk_level = self._calculate_risk(command)
        self.status = "pending"  # pending, approved, rejected, executing, completed, failed
        self.created_at = datetime.now().isoformat()
        self.approved_at = None
        self.executed_at = None
        self.result = None
        self.approver_ip = None

    def _calculate_risk(self, command: str) -> str:
        lower_cmd = command.lower()
        high_risk_patterns = [
            "sudo", "systemctl restart", "systemctl stop", "systemctl disable",
            "iptables", "nft ", "rm -rf", "chmod", "chown", "mkfs", "dd if=",
            "shutdown", "reboot", "poweroff", "init 0", "init 6"
        ]
        medium_risk_patterns = [
            "systemctl start", "systemctl enable", "cp ", "mv ", "mkdir",
            "rm ", "touch", "echo ", "> ", ">> "
        ]
        
        for pattern in high_risk_patterns:
            if pattern in lower_cmd:
                return "high"
        for pattern in medium_risk_patterns:
            if pattern in lower_cmd:
                return "medium"
        return "low"

    def to_dict(self):
        return {
            "request_id": self.request_id,
            "session_id": self.session_id,
            "command": self.command,
            "reason": self.reason,
            "risk_level": self.risk_level,
            "status": self.status,
            "created_at": self.created_at,
            "approved_at": self.approved_at,
            "executed_at": self.executed_at,
            "result": self.result,
        }


class PermissionManager:
    def __init__(self):
        self.requests: Dict[str, PermissionRequest] = {}
        self.logger = logging.getLogger(__name__)

    def create_request(self, session_id: str, command: str, reason: str = "") -> PermissionRequest:
        request = PermissionRequest(session_id, command, reason)
        self.requests[request.request_id] = request
        self.logger.info(f"创建权限请求: {request.request_id} - {command[:50]}")
        return request

    def get_request(self, request_id: str) -> Optional[PermissionRequest]:
        return self.requests.get(request_id)

    def get_pending_requests(self, session_id: Optional[str] = None) -> List[PermissionRequest]:
        now = time.time()
        result = []
        for req in self.requests.values():
            if req.status == "pending":
                created_time = datetime.fromisoformat(req.created_at).timestamp()
                if now - created_time < REQUEST_TIMEOUT:
                    if session_id is None or req.session_id == session_id:
                        result.append(req)
                else:
                    req.status = "cancelled"
                    self.logger.info(f"权限请求超时取消: {req.request_id}")
        return result

    def approve_request(self, request_id: str, approver_ip: str = "") -> bool:
        request = self.requests.get(request_id)
        if not request:
            return False
        if request.status != "pending":
            return False
        
        request.status = "approved"
        request.approved_at = datetime.now().isoformat()
        request.approver_ip = approver_ip
        self.logger.info(f"权限请求已批准: {request_id}")
        return True

    def reject_request(self, request_id: str) -> bool:
        request = self.requests.get(request_id)
        if not request:
            return False
        if request.status != "pending":
            return False
        
        request.status = "rejected"
        self.logger.info(f"权限请求已拒绝: {request_id}")
        return True

    def execute_request(self, request_id: str) -> Optional[PermissionRequest]:
        request = self.requests.get(request_id)
        if not request:
            return None
        if request.status != "approved":
            return None
        
        request.status = "executing"
        return request

    def complete_request(self, request_id: str, result: str, success: bool):
        request = self.requests.get(request_id)
        if not request:
            return
        request.status = "completed" if success else "failed"
        request.executed_at = datetime.now().isoformat()
        request.result = result
        self.logger.info(f"权限请求执行完成: {request_id} - {'成功' if success else '失败'}")

    def cleanup_expired(self):
        now = time.time()
        expired = []
        for req_id, req in self.requests.items():
            created_time = datetime.fromisoformat(req.created_at).timestamp()
            if now - created_time > REQUEST_TIMEOUT * 2:
                expired.append(req_id)
        for req_id in expired:
            del self.requests[req_id]
            self.logger.info(f"清理过期权限请求: {req_id}")

    def list_all(self) -> List[dict]:
        self.cleanup_expired()
        return [req.to_dict() for req in self.requests.values()]
