# CLAUDE.md — SkillAI 项目开发指南

## 项目概述

SkillAI 是一个企业级 AI 技能中台产品，提供 AI Skill 的全生命周期管理。技术栈：Python FastAPI + React TypeScript + PostgreSQL + Redis。

## 开发命令

### 后端
```bash
cd backend
pip install -r requirements.txt           # 安装依赖
uvicorn src.main:app --reload --port 8000 # 启动开发服务器
alembic revision --autogenerate -m "desc" # 生成迁移
alembic upgrade head                      # 执行迁移
pytest                                    # 运行测试
```

### 前端
```bash
cd frontend
npm install     # 安装依赖
npm run dev     # 启动开发服务器 (port 5173)
npm run build   # 构建生产版本
```

### Docker
```bash
docker-compose up -d        # 启动所有服务
docker-compose logs -f backend  # 查看后端日志
docker-compose down         # 停止
```

## 架构要点

- **后端入口**: `backend/src/main.py` — FastAPI app factory, lifespan events, middleware chain
- **数据库**: `backend/src/database.py` — async SQLAlchemy engine + session
- **模型网关**: `backend/src/gateway/` — BaseProvider 抽象 → 各 Provider 适配器 → Router → Tracker
- **API 路由**: `backend/src/api/v1/` — 各模块路由通过 `router.py` 聚合
- **ORM 模型**: `backend/src/models/` — 所有模型在 `__init__.py` 导入以供 Alembic 发现
- **前端入口**: `frontend/src/main.tsx` — React app with Ant Design ConfigProvider
- **工作流编辑器**: `frontend/src/pages/Workflows/WorkflowEditor.tsx` — React Flow 画布

## 代码风格

- Python: 遵循 PEP 8, 使用 type hints, async/await 模式
- TypeScript: strict mode, 函数组件 + hooks
- 数据库操作一律通过 async SQLAlchemy session
- API 响应统一使用 `ApiResponse` 包装

## 环境变量

参考 `.env.example`，关键变量：
- `DATABASE_URL`: PostgreSQL 连接串
- `REDIS_URL`: Redis 连接串
- `SECRET_KEY`: JWT 签名密钥
- `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `TONGYI_API_KEY`: 默认 LLM 提供商密钥

## 多租户

所有业务数据通过 `tenant_id` 隔离。API 通过 JWT token 或 API Key 识别租户。认证流程：
1. `POST /auth/register` → 创建租户 + 管理员
2. `POST /auth/login` → 获取 JWT token
3. 请求头 `Authorization: Bearer <token>` 认证
4. 或 `Authorization: Bearer sk-xxx` 使用 API Key

## 开发阶段

当前处于 Phase 1 完成。后续阶段：
- Phase 2: Skill 执行引擎 (Celery 异步执行)
- Phase 3: DAG 工作流引擎 (拓扑排序 + 并行执行)
- Phase 4: Agent ReAct 引擎 + 记忆管理 (pgvector)
- Phase 5: RBAC 完善 + 监控仪表盘 + 告警
