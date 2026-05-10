# LanAgent

基于大语言模型的智能软路由管理系统，提供自动化网络配置、故障诊断和系统优化能力。

## 功能特性

- 🤖 **AI 驱动** - 基于 DeepSeek LLM 的智能交互
- 🛡️ **沙箱安全** - 命令执行在 Firejail 隔离环境中
- 📡 **网络管理** - Mihomo 代理、DNSmasq、Lucky 内网穿透
- 📊 **系统监控** - 实时系统状态、网络诊断、性能分析
- 📚 **自我学习** - 错误记录、解决方案积累
- 🌐 **Web UI** - 美观的图形化界面
- 🔌 **API 接口** - 完整的 RESTful API

## 系统架构

### 核心服务

| 服务 | 端口 | 功能 |
|------|------|------|
| Mihomo | 9090 (API) | 透明代理与分流 |
| DNSmasq | 53 | DNS 缓存与解析 |
| Lucky | 16601 (Web) | 端口转发、DDNS、反向代理 |
| Cpolar | 4040 | 内网穿透 |
| LanAgent API | 5000 | 本系统 API 接口 |

### 目录结构

```
lan_agent/
├── .env                    # 环境变量配置
├── .env.example            # 配置模板
├── config.py               # 主配置文件
├── lan_agent.py           # CLI 入口
├── requirements.txt       # Python 依赖
├── core/                  # 核心模块
│   ├── __init__.py       # LLM 交互、Agent 循环
│   ├── knowledge.py      # 知识库管理、错误学习
│   ├── memory.py         # 对话记忆
│   └── secure_config.py  # 安全配置管理
├── tools/                 # 工具插件
│   ├── __init__.py
│   ├── base.py           # 工具基类
│   ├── command.py        # 命令执行（沙箱）
│   ├── mihomo.py         # Mihomo 管理
│   ├── lucky.py          # Lucky 管理
│   ├── cpolar.py         # Cpolar 管理
│   ├── dns.py            # DNS 管理
│   ├── nginx.py          # Nginx 管理
│   ├── firewall.py       # 防火墙管理
│   ├── service.py        # 系统服务管理
│   ├── port_mapping.py   # 端口转发
│   ├── network_scan.py   # 网络扫描
│   ├── speed_test.py     # 网速测试
│   ├── wol.py            # Wake-on-LAN
│   ├── system.py         # 系统信息
│   ├── device.py         # 设备管理
│   └── config_version.py # 配置版本控制
├── channels/             # 通信通道
│   ├── __init__.py
│   ├── api.py           # Web API
│   └── static/
│       └── index.html   # Web UI
├── scripts/             # 辅助脚本
│   ├── start.sh         # 启动 CLI
│   ├── start-api.sh     # 启动 API
│   ├── full-setup.sh    # 完整安装
│   ├── install.sh       # 安装脚本
│   └── rollback.sh      # 回滚脚本
├── docs/                # 文档
│   └── cli_reference.json # CLI 参考
├── data/                # 数据目录
├── logs/                # 日志目录
└── backup/              # 配置备份
```

## 快速开始

### 1. 环境要求

- Python 3.8+
- Linux 系统（推荐 Armbian/Debian/Ubuntu）
- 已安装：Firejail, Mihomo, DNSmasq, Lucky, Cpolar

### 2. 安装

```bash
# 克隆或进入项目目录
cd /home/wxp/lan_agent

# 安装 Python 依赖
pip3 install -r requirements.txt

# 复制配置文件
cp .env.example .env

# 编辑配置（设置 API Key）
nano .env
```

### 3. 配置

编辑 `.env` 文件：

```ini
# LLM API 配置
OPENAI_API_KEY=sk-xxxxxxxxxxxxxxxx
OPENAI_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-v4-flash

# 系统配置
LAN_AGENT_HOME=/home/wxp/lan_agent
CONFIG_DIR=/home/wxp/lan_agent/data
LOG_DIR=/home/wxp/lan_agent/logs
```

### 4. 运行

#### CLI 模式

```bash
cd /home/wxp/lan_agent
python3 lan_agent.py
```

#### API 模式

```bash
cd /home/wxp/lan_agent
./scripts/start-api.sh start
```

访问 http://127.0.0.1:5000 查看 Web UI。

## 可用工具

| 工具 | 功能 |
|------|------|
| `wake_on_lan` | 局域网主机唤醒 |
| `port_mapping` | iptables 端口转发 |
| `network_scan` | 局域网设备扫描 |
| `speed_test` | 网络带宽测试 |
| `device_management` | 设备注册表管理 |
| `system_info` | 系统状态查询 |
| `cpolar_manage` | Cpolar 内网穿透管理 |
| `mihomo_manage` | Mihomo VPN 代理管理 |
| `nginx_manage` | Nginx 反向代理管理 |
| `dns_manage` | DNSmasq 管理 |
| `firewall_manage` | 防火墙规则管理 |
| `service_manage` | 系统服务启停 |
| `lucky_manage` | Lucky 内网穿透管理 |
| `config_version` | 配置版本控制与回滚 |
| `run_command` | 沙箱环境执行命令 |

## 安全特性

### 沙箱隔离

所有命令执行通过 Firejail 沙箱：
- 只读挂载系统目录
- 白名单机制限制命令
- 敏感文件访问禁止
- 物理设备访问隔离

### 命令审计

所有执行的命令记录到 `logs/command_audit.log`，包含：
- 时间戳
- 命令内容
- 执行状态
- 沙箱状态

### 错误学习

系统自动记录执行错误并积累解决方案：
- 相似错误自动检索
- 解决方案历史查询
- 错误统计与分析

## 开发指南

### 添加新工具

在 `tools/` 目录下创建新文件，继承 `ToolBase`：

```python
from .base import ToolBase

class MyTool(ToolBase):
    name = "my_tool"
    description = "工具描述"

    def execute(self, param1, param2="default"):
        # 工具逻辑
        return "执行结果"

    def get_parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "param1": {"type": "string"},
                "param2": {"type": "string"}
            },
            "required": ["param1"]
        }
```

在 `tools/__init__.py` 中注册新工具。

## 配置文档

详细配置说明请参考：

- [开发准则.md](./开发准则.md) - 开发规范与架构约束
- [网络配置指南.md](./网络配置指南.md) - 网络服务配置
- [lucky接口说明.md](./lucky接口说明.md) - Lucky API 文档

## 常见问题

### Q: Firejail 未安装怎么办？

A: `CommandTool` 会自动检测并降级到直接执行模式，但建议安装以获得更好的安全性：

```bash
sudo apt update
sudo apt install -y firejail firejail-profiles
```

### Q: API 调用失败？

A: 检查：
1. `.env` 文件中的 API Key 是否正确
2. 网络连接是否正常
3. Mihomo 代理是否工作正常

### Q: 如何查看日志？

A:

```bash
# 查看 LanAgent 日志
tail -f logs/lan_agent.log

# 查看 API 日志
tail -f logs/api.log

# 查看命令审计日志
tail -f logs/command_audit.log
```

## 维护与更新

### 备份配置

```bash
# 创建配置备份
python3 -c "from tools import ConfigVersionTool; t = ConfigVersionTool(); t.execute('backup', '手动备份')"
```

### 回滚配置

```bash
# 查看备份
python3 -c "from tools import ConfigVersionTool; t = ConfigVersionTool(); print(t.execute('list'))"

# 回滚到指定版本
python3 -c "from tools import ConfigVersionTool; t = ConfigVersionTool(); t.execute('rollback', id=1)"
```

## 许可证

本项目仅供学习和研究使用。

## 贡献

欢迎提交 Issue 和 Pull Request！

---

**Made with ❤️ for LanAgent**
