"""Seed script — creates initial data for development."""

import asyncio
import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from src.core.security import hash_password
from src.database import async_session_factory
from src.models import (
    Agent, ApiKey, Execution, Model, ModelProvider,
    Skill, SkillTemplate, SkillVersion, Tenant, User, Workflow, WorkflowVersion,
)


async def seed():
    async with async_session_factory() as db:
        # Check if data already exists
        result = await db.execute(select(Tenant).limit(1))
        if result.scalar_one_or_none():
            print("Database already seeded, skipping.")
            return

        print("🌱 Seeding database...")

        # ── Tenant ─────────────────────────────────────────
        tenant = Tenant(
            name="演示企业",
            plan="enterprise",
            quota=1000000,
            tokens_quota=100000000,
            settings={"allowed_models": ["gpt-4o", "claude-sonnet-4-6", "qwen-max"]},
        )
        db.add(tenant)
        await db.flush()
        print(f"  ✅ Tenant: {tenant.name} ({tenant.id})")

        # ── Admin User ─────────────────────────────────────
        admin = User(
            tenant_id=tenant.id,
            email="admin@skillai.com",
            password_hash=hash_password("admin123"),
            name="系统管理员",
            role="admin",
        )
        db.add(admin)
        await db.flush()
        print(f"  ✅ User: {admin.email} (password: admin123)")

        # ── Developer User ─────────────────────────────────
        dev = User(
            tenant_id=tenant.id,
            email="dev@skillai.com",
            password_hash=hash_password("dev123"),
            name="开发者",
            role="developer",
        )
        db.add(dev)
        await db.flush()
        print(f"  ✅ User: {dev.email} (password: dev123)")

        # ── API Key ────────────────────────────────────────
        from src.core.security import generate_api_key
        raw_key, key_hash, key_prefix = generate_api_key()
        api_key = ApiKey(
            tenant_id=tenant.id,
            name="默认 API Key",
            key_hash=key_hash,
            key_prefix=key_prefix,
            permissions={"skills": ["read", "invoke"], "workflows": ["read", "run"], "agents": ["read", "chat"]},
        )
        db.add(api_key)
        await db.flush()
        print(f"  ✅ API Key: {raw_key} (save this!)")

        # ── Model Providers ────────────────────────────────
        providers_data = [
            ("OpenAI", "openai", "gpt-4o"),
            ("Anthropic Claude", "anthropic", "claude-sonnet-4-6"),
            ("通义千问", "tongyi", "qwen-max"),
        ]
        for name, ptype, default_model in providers_data:
            provider = ModelProvider(
                tenant_id=tenant.id, name=name, provider_type=ptype,
                status="active", priority=10,
            )
            db.add(provider)
            await db.flush()

            # Add default models
            from src.api.v1.models import PROVIDER_CLASSES
            cls = PROVIDER_CLASSES.get(ptype)
            if cls:
                try:
                    adapter = cls()
                    models_info = await adapter.list_models()
                    for info in models_info:
                        model = Model(
                            provider_id=provider.id,
                            model_id=info.model_id,
                            display_name=info.display_name,
                            capabilities=info.capabilities,
                            pricing=info.pricing,
                            max_tokens=info.max_tokens,
                            context_window=info.context_window,
                            is_default=(info.model_id == default_model),
                        )
                        db.add(model)
                except Exception as e:
                    print(f"  ⚠️  Could not load models for {name}: {e}")

            print(f"  ✅ Provider: {name}")

        await db.flush()

        # ── Sample Skills ──────────────────────────────────
        skills_data = [
            ("文本摘要生成器", "将长文本自动生成精炼摘要", "api", "文本处理"),
            ("情感分析", "分析文本的情感倾向（正面/负面/中性）", "api", "文本分析"),
            ("代码审查助手", "自动审查代码并提供建议", "prompt", "开发工具"),
            ("报告生成器", "根据数据自动生成分析报告", "workflow", "数据报告"),
            ("智能客服", "多轮对话客服机器人", "agent", "客服"),
        ]
        for name, desc, stype, category in skills_data:
            skill = Skill(
                tenant_id=tenant.id, name=name, description=desc,
                type=stype, category=category, status="published",
                created_by=admin.id, current_version=1,
            )
            db.add(skill)
            await db.flush()

            config = {}
            if stype == "prompt":
                config = {
                    "type": "prompt",
                    "template": "请{{input.action}}以下内容：\n\n{{input.content}}",
                    "model": "gpt-4o",
                    "temperature": 0.3,
                    "max_tokens": 2000,
                }
            elif stype == "api":
                config = {"type": "api", "url": "https://api.example.com/analyze", "method": "POST"}
            elif stype == "workflow":
                config = {"type": "workflow", "workflow_id": str(uuid.uuid4())}
            elif stype == "agent":
                config = {"type": "agent", "agent_id": str(uuid.uuid4())}

            version = SkillVersion(
                skill_id=skill.id, version=1, config=config,
                input_schema={"type": "object", "properties": {"content": {"type": "string"}}},
                output_schema={"type": "object", "properties": {"result": {"type": "string"}}},
                changelog="初始版本", created_by=admin.id,
            )
            db.add(version)
            print(f"  ✅ Skill: {name}")

        await db.flush()

        # ── Sample Agent ───────────────────────────────────
        agent = Agent(
            tenant_id=tenant.id, name="智能助手",
            description="通用智能助手，可以回答问题、搜索信息、执行代码",
            system_prompt="你是一个专业的 AI 助手。请用中文回答问题。当需要使用工具时，选择合适的工具来完成任务。",
            model_config={"provider": "openai", "model": "gpt-4o", "temperature": 0.7, "max_tokens": 4096},
            tools=[
                {"type": "function", "function": {"name": "http_request", "description": "Make HTTP requests", "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}}},
                {"type": "function", "function": {"name": "text_processing", "description": "Process text", "parameters": {"type": "object", "properties": {"operation": {"type": "string"}, "text": {"type": "string"}}, "required": ["operation", "text"]}}},
            ],
            memory_config={"short_term": {"max_messages": 20}, "long_term": {"enabled": False}},
            status="published", created_by=admin.id,
        )
        db.add(agent)
        await db.flush()
        print(f"  ✅ Agent: 智能助手")

        # ── Sample Workflow ────────────────────────────────
        workflow = Workflow(
            tenant_id=tenant.id, name="数据分析流程",
            description="获取数据 → LLM 分析 → 生成报告",
            status="published", trigger_type="api",
            current_version=1, created_by=admin.id,
        )
        db.add(workflow)
        await db.flush()

        wf_version = WorkflowVersion(
            workflow_id=workflow.id, version=1,
            dag_config={
                "nodes": [
                    {"id": "input", "type": "io", "position": {"x": 250, "y": 0}, "config": {"io_type": "input"}},
                    {"id": "analyze", "type": "llm", "position": {"x": 250, "y": 120}, "config": {"model": "gpt-4o", "prompt": "{{input.query}}", "temperature": 0.3}},
                    {"id": "output", "type": "io", "position": {"x": 250, "y": 240}, "config": {"io_type": "output"}},
                ],
                "edges": [
                    {"id": "e1", "source": "input", "target": "analyze"},
                    {"id": "e2", "source": "analyze", "target": "output"},
                ],
            },
            changelog="初始版本", created_by=admin.id,
        )
        db.add(wf_version)
        await db.flush()
        print(f"  ✅ Workflow: 数据分析流程")

        # ── Sample Executions ──────────────────────────────
        import random
        for i in range(20):
            targets = [("skill", skills_data[i % len(skills_data)][0]),
                       ("workflow", "数据分析流程"),
                       ("agent", "智能助手")]
            target_type, target_name = targets[i % 3]
            status = random.choices(["success", "success", "success", "failed", "running"], weights=[50, 20, 15, 10, 5])[0]
            tokens = random.randint(100, 5000) if status != "running" else 0

            exec_record = Execution(
                tenant_id=tenant.id,
                target_type=target_type,
                target_id=uuid.uuid4(),
                trigger_type=random.choice(["api", "manual", "schedule"]),
                status=status,
                input_data={"query": f"测试输入 {i+1}"},
                output_data={"result": f"测试输出 {i+1}"} if status == "success" else None,
                error="模拟错误" if status == "failed" else None,
                tokens_used=tokens,
                cost=tokens * 0.00002,
                created_by=admin.id,
            )
            db.add(exec_record)
        await db.flush()
        print(f"  ✅ Sample executions: 20 records")

        await db.commit()
        print("\n🎉 Seed complete!")


if __name__ == "__main__":
    asyncio.run(seed())
