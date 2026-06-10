"""Skill service — business logic for skill management."""

from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.skill import Skill, SkillTemplate, SkillVersion
from src.schemas.common import PaginatedResponse
from src.utils.exceptions import NotFoundError


class SkillService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_skills(
        self,
        tenant_id: UUID,
        page: int = 1,
        page_size: int = 20,
        type: str | None = None,
        status: str | None = None,
        category: str | None = None,
        search: str | None = None,
    ) -> PaginatedResponse:
        query = select(Skill).where(Skill.tenant_id == tenant_id)
        count_q = select(func.count()).select_from(Skill).where(Skill.tenant_id == tenant_id)

        if type:
            query = query.where(Skill.type == type)
            count_q = count_q.where(Skill.type == type)
        if status:
            query = query.where(Skill.status == status)
            count_q = count_q.where(Skill.status == status)
        if category:
            query = query.where(Skill.category == category)
            count_q = count_q.where(Skill.category == category)
        if search:
            query = query.where(Skill.name.ilike(f"%{search}%"))
            count_q = count_q.where(Skill.name.ilike(f"%{search}%"))

        total = (await self.db.execute(count_q)).scalar() or 0
        skills = (await self.db.execute(
            query.order_by(Skill.updated_at.desc()).offset((page - 1) * page_size).limit(page_size)
        )).scalars().all()

        return PaginatedResponse.create(
            items=[s.to_dict() if hasattr(s, "to_dict") else s.__dict__ for s in skills],
            total=total, page=page, page_size=page_size,
        )

    async def get_skill(self, skill_id: UUID, tenant_id: UUID) -> Skill:
        result = await self.db.execute(
            select(Skill).where(Skill.id == skill_id, Skill.tenant_id == tenant_id)
        )
        skill = result.scalar_one_or_none()
        if not skill:
            raise NotFoundError("Skill", str(skill_id))
        return skill

    async def create_skill(self, tenant_id: UUID, user_id: UUID | None, data: dict[str, Any]) -> Skill:
        skill = Skill(tenant_id=tenant_id, created_by=user_id, **data)
        self.db.add(skill)
        await self.db.flush()
        return skill

    async def update_skill(self, skill_id: UUID, tenant_id: UUID, data: dict[str, Any]) -> Skill:
        skill = await self.get_skill(skill_id, tenant_id)
        for k, v in data.items():
            if v is not None:
                setattr(skill, k, v)
        await self.db.flush()
        return skill

    async def delete_skill(self, skill_id: UUID, tenant_id: UUID) -> None:
        skill = await self.get_skill(skill_id, tenant_id)
        await self.db.delete(skill)

    async def publish_version(
        self, skill_id: UUID, tenant_id: UUID, user_id: UUID | None,
        config: dict, input_schema: dict | None = None,
        output_schema: dict | None = None, changelog: str | None = None,
    ) -> SkillVersion:
        skill = await self.get_skill(skill_id, tenant_id)
        new_version = skill.current_version + 1
        version = SkillVersion(
            skill_id=skill_id, version=new_version, config=config,
            input_schema=input_schema or {}, output_schema=output_schema or {},
            changelog=changelog, created_by=user_id,
        )
        self.db.add(version)
        skill.current_version = new_version
        if skill.status == "draft":
            skill.status = "published"
        await self.db.flush()
        return version

    async def list_templates(self) -> list[SkillTemplate]:
        result = await self.db.execute(
            select(SkillTemplate).where(SkillTemplate.is_public == True).order_by(SkillTemplate.use_count.desc())
        )
        return result.scalars().all()
