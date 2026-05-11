# LanAgent 项目开发日志

> 基于大语言模型的智能网络管理助手

---

## v0.3.0 — 权限赋权与功能完善 (2026-05-11)

### ✨ 新增功能

#### 权限赋权机制
- **权限管理器 (`core/permission.py`)**: 新增 `PermissionManager` 和 `PermissionRequest` 类，管理权限请求的创建、批准、拒绝、执行和状态跟踪
- **风险等级评估**: 自动识别命令风险等级（高/中/低），基于命令模式匹配实现
- **状态流转管理**: 完整的权限请求生命周期 `Pending → Approved → Executing → Completed / Failed`
- **API 接口**:
  - `POST /api/permissions/request` — 创建权限请求
  - `POST /api/permissions/{id}/approve` — 批准权限请求
  - `POST /api/permissions/{id}/deny` — 拒绝权限请求
  - `GET /api/permissions/pending` — 获取待处理请求列表
  - `POST /api/terminal/execute` — 执行命令并实时输出

#### 前端权限交互
- **权限请求弹窗**: 模态对话框展示要执行的命令、执行原因、风险等级
- **风险等级标识**: 高/中/低三级风险标签，不同颜色区分
- **虚拟终端组件**: 批准后显示命令执行过程和结果输出
- **权限进度指示**: 完整的操作状态可视化

#### 端口映射服务管理界面
- **端口聚合页面**: 整合 iptables DNAT 规则、cpolar 隧道、Nginx 反向代理等多来源端口信息
- **映射展示**: 清晰展示服务名称、本地端口、映射状态、外部链接
- **快捷跳转**: 点击映射条目可直接访问对应服务
- **扩展预留**: 接口支持手动添加/删除/刷新映射状态等管理操作

### 🔧 功能增强

#### Markdown 渲染全面升级
- **完整语法解析**: 支持代码块、表格、列表、链接等完整 Markdown 语法
- **代码高亮**: 引入 Highlight.js，支持 Python/Bash/JavaScript/JSON/YAML/XML/HTML/CSS 等多语言
- **行号显示**: 代码块自动显示行号
- **一键复制**: 为代码块添加复制按钮，方便用户操作
- **性能优化**: 大量 Markdown 内容场景下保持界面流畅

#### 自动启动配置
- **登录自动启动**: 创建 `start-on-login.sh` 脚本，集成到 `.zshrc`，每次登录自动检查并启动服务
- **服务管理脚本**: 完善 `scripts/start-api.sh`，支持 start/stop/restart/status 命令

### 🐛 Bug 修复

- **启动脚本虚拟环境修复**: `start-api.sh` 中使用系统 `python3` 而非虚拟环境 Python，导致 `ModuleNotFoundError: No module named 'flask'`。修改为使用 `$PROJECT_DIR/venv/bin/python`
- **PyJWT 依赖缺失**: 虚拟环境中未安装 PyJWT 包，导致 `token生成失败`。在 `requirements.txt` 中添加并安装
- **服务崩溃恢复**: 系统重启后服务未自动启动，通过自动启动脚本解决

### 📝 项目文档

- **README.md 全面更新**: 新增功能特性说明、登录信息、Web UI 功能介绍、完整的 API 接口文档
- **CHANGELOG.md 创建**: 开始记录项目开发日志

### 🔧 技术细节

```python
# PermissionManager 核心流程
request = manager.create_request(session_id, command, reason)
# → status: "pending"

manager.approve_request(request_id)
# → status: "approved"

manager.execute_request(request_id)
# → status: "completed" | "failed"
```

---

## v0.2.0 — 巡检日志模式与认证系统 (2026-05-09 ~ 2026-05-10)

### ✨ 新增功能

#### JWT 身份认证系统
- **登录认证**: 基于用户名/密码的 JWT Token 认证
- **Token 验证**: `@_require_auth` 装饰器保护所有 API 接口
- **配置管理**: JWT 密钥、过期时间、管理员账号通过 `.env` 配置
- **认证接口**:
  - `POST /api/auth/login` — 登录获取 Token
  - `GET /api/auth/verify` — 验证 Token 有效性

#### 日志模式会话管理
- **按日期自动创建**: 每天系统自动创建一个会话（格式: `YYYY-MM-DD`）
- **网络巡检触发**: 新会话创建时自动触发 agent 对系统进行全面巡检
- **巡检简报生成**: agent 自动检查系统资源、网络服务、流量状况并生成简报
- **活跃期管理**: 会话创建后 7 天内保持活跃，用户可与 agent 讨论优化方案
- **冷数据处理**: 7 天后转为只读模式，对话关闭，仅可查看和引用

#### 网络巡检模块 (`core/patrol.py`)
- **巡检内容**: 系统资源（CPU、内存、磁盘）、网络服务状态、流量概况、防火墙规则、异常日志
- **自动触发**: 每日新建会话时自动执行
- **巡检报告**: 生成结构化的巡检简报，存入会话记录

#### 前端界面重构
- **日志列表**: 侧边栏展示所有历史日志，按日期排序
- **状态标识**: 活跃/冷数据/已巡检/未巡检等多种状态标签
- **会话切换**: 点击日志条目快速切换对话
- **当日简报**: 每个日志条目清晰标识巡检状态

### 🔧 功能增强

- **会话数据模型**: `sessions_index.json` 存储会话索引，包含类型（active/cold）、巡检报告、消息数等信息
- **`.env` 配置加载**: `config.py` 增加 dotenv 自动加载
- **配置项扩展**: 新增 `COLD_DATA_DAYS` 配置项控制冷数据周期

### 🐛 Bug 修复

- **401 认证错误**: 重构认证层，移除 `_check_auth()` 对 API Key 模式的干扰，改为纯 JWT 认证
- **添加认证日志**: 在 `_verify_token` 中添加详细日志，输出 token 缺失/过期/无效 等具体原因
- **会话 ID 格式混乱**: 统一使用日期格式作为会话 ID，清理旧的 UUID 格式数据

### 📝 新增文件

- `core/patrol.py` — 网络巡检模块
- `test_api.sh` — API 测试脚本
- `.trae/documents/patrol_and_log_plan.md` — 功能设计文档

### ⚠️ 已知问题

- 沙箱环境（Firejail）限制过死，`sudo` 命令无法执行
- 高权限操作需要用户在 `/etc/sudoers` 中配置无密码执行

---

## v0.1.0 — 初始版本 (2026-05-09)

### ✨ 核心功能

#### AI 驱动智能交互
- 基于 DeepSeek LLM 的对话式网络管理
- Agent 循环支持多轮工具调用
- 流式对话输出

#### 沙箱安全机制
- Firejail 隔离环境执行命令
- 只读挂载系统目录
- 白名单机制限制命令
- 敏感文件访问禁止

#### 网络管理工具集
- **Mihomo 管理** (`tools/mihomo.py`): 透明代理与分流配置
- **DNS 管理** (`tools/dns.py`): DNSmasq 缓存与解析
- **Lucky 管理** (`tools/lucky.py`): 端口转发、DDNS、反向代理
- **Cpolar 管理** (`tools/cpolar.py`): 内网穿透隧道管理
- **Nginx 管理** (`tools/nginx.py`): 反向代理配置管理
- **防火墙管理** (`tools/firewall.py`): iptables 规则管理
- **端口转发** (`tools/port_mapping.py`): iptables DNAT 端口转发
- **设备管理** (`tools/device.py`): 设备注册表管理
- **网络扫描** (`tools/network_scan.py`): 局域网设备发现
- **Wake-on-LAN** (`tools/wol.py`): 局域网主机唤醒
- **系统工具** (`tools/system.py`): 系统状态查询
- **服务管理** (`tools/service.py`): 系统服务启停
- **速度测试** (`tools/speed_test.py`): 网络带宽测试
- **配置版本控制** (`tools/config_version.py`): 配置备份与回滚

#### 知识库与自我学习
- **错误记录**: 自动记录执行错误并积累解决方案
- **相似检索**: 相似错误自动检索历史解决方案
- **学习积累**: 每次修复记录到知识库

#### 基本 Web UI
- 简洁的浏览器交互界面
- 实时对话展示
- 基础 Markdown 渲染

### 🏗️ 项目架构

```
lan_agent/
├── config.py              # 主配置
├── core/                  # 核心模块
│   ├── __init__.py       # LLM 交互、Agent 循环
│   ├── memory.py         # 对话记忆管理
│   ├── knowledge.py      # 知识库管理
│   └── secure_config.py  # 安全配置
├── tools/                # 工具插件（14个工具）
├── channels/             # 通信通道
│   ├── api.py            # Flask REST API
│   └── static/           # 前端资源
├── scripts/              # 部署脚本
└── data/                 # 数据存储
```

### 🔧 技术栈

- **后端**: Python 3.10, Flask
- **LLM**: DeepSeek API (OpenAI 兼容接口)
- **沙箱**: Firejail
- **前端**: 原生 HTML/CSS/JavaScript
- **认证**: JWT (PyJWT)
- **部署**: Systemd / Shell 脚本

---

## 版本规划

### 后续计划

- [ ] **端口映射手动管理**: UI 支持手动添加/删除端口映射规则
- [ ] **巡检报告推送**: 巡检完成后通过通知渠道推送报告
- [ ] **多用户支持**: 基于角色的访问控制 (RBAC)
- [ ] **操作审计面板**: Web 界面查看命令执行历史
- [ ] **配置模板**: 预置常见网络场景的配置模板
- [ ] **监控告警**: 集成 Prometheus/Grafana 等监控体系

---

*LanAgent - 让网络管理更智能*
