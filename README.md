# SkillAI — AI 技能中台

> 企业级 AI Skill 全生命周期管理平台：创建、编排、测试、发布、调用、监控。

## 功能概览

| 模块 | 功能 |
|------|------|
| **模型网关** | 统一接入 OpenAI / Claude / 通义千问 / Gemini / DeepSeek / 文心 / 智谱 / MiniMax 共 8 家提供商，OpenAI 兼容 API，智能路由 + 故障转移 |
| **技能管理** | Skill 注册、版本管理、模板市场、3 种执行类型（Prompt 模板 / API 调用 / 自定义代码） |
| **工作流引擎** | DAG 异步执行引擎 + React Flow 可视化编排器，6 种节点类型，变量传递，重试超时 |
| **Agent 框架** | ReAct Agent 运行器、4 种内置工具、对话管理、短期 + 长期记忆、多 Agent 编排（顺序/并行/层级） |
| **企业平台** | 多租户隔离、RBAC 4 级权限、API Key 管理、限流配额、告警规则 |
| **监控体系** | ECharts 可视化仪表盘、调用趋势、Token 消耗、费用分析、执行日志、模型分布 |

## 技术栈

| 层 | 技术 |
|----|------|
| 后端 | Python 3.12 + FastAPI + SQLAlchemy 2.0 (async) |
| 数据库 | PostgreSQL 16 + pgvector |
| 缓存/队列 | Redis 7 + Celery 5 |
| 前端 | React 18 + TypeScript + Ant Design 5 + React Flow 12 + ECharts |
| 构建工具 | Vite 5 |
| 部署 | Docker + docker-compose |

## 快速开始

### 1. 环境准备

```bash
cd skillAI

# 复制环境变量
cp .env.example .env
# 编辑 .env，设置 LLM API Key（至少配置一个模型提供商）
```

### 2. Docker Compose 一键启动

```bash
# 启动 PostgreSQL + Redis + Backend + Celery + Frontend
docker-compose up -d

# 等待服务就绪后，执行数据库迁移
docker-compose exec backend alembic upgrade head

# 加载种子数据（创建演示企业、用户、示例技能等）
docker-compose exec backend python -m scripts.seed
```

服务启动后：
- 前端界面: http://localhost:5173
- 后端 API: http://localhost:8000
- API 文档: http://localhost:8000/docs
- 默认账号: admin@skillai.com / admin123

### 3. 本地开发（不用 Docker）

```bash
# 终端 1 — PostgreSQL + Redis（需要本地安装或用 Docker 只启动基础设施）
docker-compose up -d postgres redis

# 终端 2 — 后端
cd backend
pip install -r requirements.txt
alembic upgrade head                # 数据库迁移
python -m scripts.seed              # 加载种子数据（首次）
uvicorn src.main:app --reload       # 启动 API 服务

# 终端 3 — Celery Worker
cd backend
celery -A src.celery_app worker --loglevel=info

# 终端 4 — 前端
cd frontend
npm install
npm run dev
```

### 4. API 测试

```bash
# 运行自动化 API 测试（需要后端运行中）
./scripts/test_api.sh
```

## 项目结构

```
skillAI/
├── backend/
│   ├── src/
│   │   ├── main.py              # FastAPI 入口
│   │   ├── config.py             # 配置管理 (pydantic-settings)
│   │   ├── database.py           # 异步数据库连接
│   │   ├── celery_app.py         # Celery 异步任务配置
│   │   ├── models/               # ORM 模型 (tenant, skill, workflow, agent, execution, alert)
│   │   ├── schemas/              # Pydantic 请求/响应模型
│   │   ├── api/v1/               # API 路由 (auth, skills, workflows, agents, models, monitor, health)
│   │   ├── services/             # 业务逻辑层
│   │   ├── engine/               # 执行引擎
│   │   │   ├── skill_runner.py   #   Skill 运行器 (Prompt/API/Code)
│   │   │   ├── workflow/         #   DAG 工作流引擎
│   │   │   │   ├── executor.py   #     拓扑排序 + 并行执行
│   │   │   │   ├── nodes.py      #     6 种节点类型
│   │   │   │   └── context.py    #     变量传递上下文
│   │   │   └── agent/            #   Agent 引擎
│   │   │       ├── runner.py     #     ReAct 运行器
│   │   │       ├── memory.py     #     短期 + 长期记忆
│   │   │       ├── tool_registry.py  # 内置工具 (HTTP/Code/Text/Search)
│   │   │       └── orchestrator.py   # 多 Agent 编排
│   │   ├── gateway/              # 模型网关
│   │   │   ├── providers/        # 8 个 Provider 适配器
│   │   │   ├── router.py         # 模型路由
│   │   │   ├── balancer.py       # 负载均衡 + 故障转移
│   │   │   └── tracker.py        # Token 计费追踪
│   │   └── core/                 # 安全、权限、租户、配额
│   ├── tests/                    # 单元测试 + 集成测试
│   ├── alembic/                  # 数据库迁移
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/client.ts         # API 客户端 (Axios)
│   │   ├── components/Layout/    # 侧边栏 + 顶部导航
│   │   ├── pages/
│   │   │   ├── Dashboard/        # ECharts 可视化仪表盘
│   │   │   ├── Skills/           # 技能管理 (创建/版本/调用)
│   │   │   ├── Workflows/        # 工作流管理 + React Flow 编排器
│   │   │   ├── Agents/           # Agent 管理 + ReAct 对话界面
│   │   │   ├── Models/           # 模型提供商 + 模型列表
│   │   │   ├── Monitor/          # 监控中心 (趋势图 + 执行历史)
│   │   │   └── Login/            # 登录/注册
│   │   └── App.tsx               # 路由配置
│   └── package.json
├── scripts/
│   ├── seed.py                   # 种子数据脚本
│   ├── test_api.sh               # API 自动化测试
│   └── init-db.sql               # 数据库初始化 (pgvector)
├── docker-compose.yml
├── .env.example
├── CLAUDE.md
└── README.md
```

## API 文档

启动后端后访问：
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

### 核心 API

| 路径 | 说明 |
|------|------|
| `POST /api/v1/auth/register` | 注册租户 + 管理员 |
| `POST /api/v1/auth/login` | 登录获取 JWT |
| `POST /api/v1/auth/api-keys` | 创建 API Key |
| `GET /health/detailed` | 健康检查 (DB + Redis) |
| `GET/POST /api/v1/models/providers` | 模型提供商管理 |
| `GET /api/v1/models/available` | 可用模型列表 |
| `POST /api/v1/models/chat/completions` | 统一 Chat API (SSE 流式) |
| `CRUD /api/v1/skills` | 技能管理 + 版本 + 调用 |
| `CRUD /api/v1/workflows` | 工作流管理 + DAG 执行 |
| `CRUD /api/v1/agents` | Agent 管理 + ReAct 对话 |
| `GET /api/v1/monitor/dashboard` | 监控仪表盘数据 |
| `GET /api/v1/monitor/executions` | 执行历史 |
| `GET /api/v1/monitor/metrics` | 时序指标 |

## 支持的 AI 模型

| 提供商 | 模型 |
|--------|------|
| OpenAI | GPT-4o, GPT-4o Mini, GPT-4 Turbo, o1 |
| Anthropic | Claude Sonnet 4, Claude Opus 4, Claude Haiku 4.5 |
| 通义千问 | Qwen Turbo, Qwen Plus, Qwen Max |
| Google | Gemini 2.0 Flash, Gemini 1.5 Pro |
| DeepSeek | DeepSeek Chat, DeepSeek Reasoner |
| 百度文心 | ERNIE 4.0, ERNIE 3.5, ERNIE Speed |
| 智谱 GLM | GLM-4 Plus, GLM-4 Flash, GLM-4 Long |
| MiniMax | MiniMax Text 01, ABAB 6.5s |

## 开发阶段

- [x] **Phase 1**: 项目骨架 + 模型网关
- [x] **Phase 2**: Skill 执行引擎 + Celery 异步任务
- [x] **Phase 3**: DAG 工作流引擎 + 可视化编排器
- [x] **Phase 4**: Agent ReAct 引擎 + 记忆管理 + 多 Agent 编排
- [x] **Phase 5**: 企业级功能 + 监控仪表盘 + 告警 + 部署工具

## License

MIT
