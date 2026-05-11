import logging
from datetime import datetime, timedelta
from typing import Optional


PATROL_PROMPT = """请对当前系统进行一次全面的网络巡检，依次检查以下项目：

1. 系统资源状态：使用 system_info 工具查看 CPU、内存、磁盘使用率
2. 网络服务状态：依次检查 mihomo_manage(查看代理状态)、lucky_manage(查看内网穿透和DDNS状态)、cpolar_manage(查看状态)、nginx_manage(查看状态)、dns_manage(查看DNS服务状态)
3. 服务运行状态：使用 service_manage 查看关键服务(mihomo, dnsmasq, lucky, cpolar)是否运行
4. 防火墙状态：使用 firewall_manage 查看当前防火墙规则
5. 设备在线状态：使用 network_scan 扫描局域网设备在线情况

巡检完成后，生成一份简洁的巡检简报，格式如下：

## 📋 每日巡检报告 - YYYY-MM-DD

### 系统资源
| 项目 | 状态 |
|------|------|
| CPU  | x%   |
| 内存 | xxGB / xxGB (x%) |
| 磁盘 | xxGB / xxGB (x%) |

### 网络服务
| 服务 | 状态 | 备注 |
|------|------|------|
| Mihomo 代理 | ✅/❌ | ... |
| DNSmasq    | ✅/❌ | ... |
| Lucky 穿透 | ✅/❌ | ... |
| Cpolar      | ✅/❌ | ... |
| Nginx       | ✅/❌ | ... |

### 设备在线
列出在线设备列表

### 异常与告警
如有异常，列出详情和建议

### 总体评估
一句话总结
"""


class PatrolRunner:
    def __init__(self, logger: Optional[logging.Logger] = None):
        self.logger = logger or logging.getLogger(__name__)

    def get_patrol_prompt(self, today: Optional[datetime] = None) -> str:
        if today is None:
            today = datetime.now()
        date_str = today.strftime("%Y-%m-%d")
        prompt = PATROL_PROMPT.replace("YYYY-MM-DD", date_str)
        return prompt

    def is_session_cold(self, session_meta: dict, cold_days: int = 7) -> bool:
        if session_meta.get("type") == "cold":
            return True
        created_str = session_meta.get("created_at", "")
        if not created_str:
            return False
        try:
            created = datetime.fromisoformat(created_str)
            return datetime.now() - created > timedelta(days=cold_days)
        except Exception:
            return False

    def mark_cold(self, session_meta: dict) -> dict:
        session_meta["type"] = "cold"
        if not session_meta.get("summary"):
            session_meta["summary"] = "对话数据已归档为只读"
        return session_meta
