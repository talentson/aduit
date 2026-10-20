"""
Database seed script - idempotent initialization of test data.

Usage:
    python scripts/seed.py

Safe to run multiple times - will only create data that doesn't exist.
"""
from __future__ import annotations

import asyncio
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

# Task 5 / F821×28：原先这些 import 只在 seed() 函数体内做，
# 但 _seed_admin_user 等模块级辅助函数直接按名引用 User/CaseCategory/...
# 与 hash_password —— 真跑 python scripts/seed.py 会在第一个辅助函数处 NameError
# （与 Phase 2 的 WRITE_HOLD_SECONDS 同一形状）。上提到模块级（sys.path.insert 之后，
# E402 对 scripts/ 已 per-file-ignore）。
from app.core.config import Settings
from app.core.security import hash_password
from app.infrastructure.models import (
    AuditProject,
    AuditRule,
    CaseCategory,
    KnowledgeItem,
    RectificationTask,
    SystemSetting,
    User,
)


async def seed():
    settings = Settings()
    engine = create_async_engine(settings.database_url, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        await _seed_admin_user(session)
        await _seed_case_categories(session)
        await _seed_audit_rules(session)
        await _seed_system_settings(session)
        await _seed_sample_knowledge(session)
        await _seed_sample_projects(session)
        await _seed_rectification_tasks(session)

        await session.commit()
        print("Seed completed successfully")

    await engine.dispose()


async def _seed_admin_user(session: AsyncSession):
    existing = await session.execute(select(User).where(User.username == "admin"))
    if existing.scalar_one_or_none():
        print("  Admin user already exists")
        return

    admin = User(
        id=uuid.uuid4(),
        username="admin",
        email="admin@example.com",
        hashed_password=hash_password("Admin@123"),
        role="admin",
        is_active=True,
    )
    session.add(admin)

    auditor = User(
        id=uuid.uuid4(),
        username="auditor",
        email="auditor@example.com",
        hashed_password=hash_password("Auditor@123"),
        role="auditor",
        is_active=True,
    )
    session.add(auditor)
    print("  Created admin and auditor users")


async def _seed_case_categories(session: AsyncSession):
    existing = await session.execute(select(CaseCategory).where(CaseCategory.name == "财务审计"))
    if existing.scalar_one_or_none():
        print("  Categories already exist")
        return

    categories = [
        {"name": "财务审计", "risk_level": "high", "description": "财务报表及相关凭证审计"},
        {"name": "合规审计", "risk_level": "high", "description": "法规合规性审查"},
        {"name": "工程审计", "risk_level": "medium", "description": "工程项目审计"},
        {"name": "经济责任审计", "risk_level": "high", "description": "领导干部经济责任审计"},
        {"name": "内部审计", "risk_level": "low", "description": "组织内部审计"},
        {"name": "专项审计", "risk_level": "medium", "description": "特定事项专项审计"},
    ]

    for cat in categories:
        session.add(CaseCategory(
            id=uuid.uuid4(),
            name=cat["name"],
            risk_level=cat["risk_level"],
            description=cat["description"],
        ))
    print(f"  Created {len(categories)} case categories")


async def _seed_audit_rules(session: AsyncSession):
    existing = await session.execute(select(AuditRule).where(AuditRule.name == "大额交易检测"))
    if existing.scalar_one_or_none():
        print("  Rules already exist")
        return

    rules = [
        {"name": "大额交易检测", "rule_type": "threshold", "config": '{"threshold": 100000}', "enabled": True},
        {"name": "异常频率检测", "rule_type": "frequency", "config": '{"max_per_day": 10}', "enabled": True},
        {"name": "关联交易检测", "rule_type": "relation", "config": '{"check_related": true}', "enabled": True},
        {"name": "资金流向异常", "rule_type": "flow", "config": '{"direction_threshold": 3}', "enabled": True},
    ]

    for rule in rules:
        session.add(AuditRule(
            id=uuid.uuid4(),
            name=rule["name"],
            rule_type=rule["rule_type"],
            config=rule["config"],
            enabled=rule["enabled"],
        ))
    print(f"  Created {len(rules)} audit rules")


async def _seed_system_settings(session: AsyncSession):
    existing = await session.execute(select(SystemSetting).where(SystemSetting.key == "audit.max_project_size"))
    if existing.scalar_one_or_none():
        print("  Settings already exist")
        return

    settings = [
        {"key": "audit.max_project_size", "value": "500", "description": "单个项目最大文档数量"},
        {"key": "audit.default_workflow", "value": "standard", "description": "默认工作流模板"},
        {"key": "ai.enable_auto_analysis", "value": "true", "description": "是否启用AI自动分析"},
        {"key": "cache.default_ttl", "value": "3600", "description": "默认缓存过期时间(秒)"},
        {"key": "rate_limit.default_rpm", "value": "60", "description": "默认每分钟请求限制"},
    ]

    for s in settings:
        session.add(SystemSetting(
            id=uuid.uuid4(),
            key=s["key"],
            value=s["value"],
            description=s["description"],
        ))
    print(f"  Created {len(settings)} system settings")


async def _seed_sample_knowledge(session: AsyncSession):
    existing = await session.execute(select(KnowledgeItem).where(KnowledgeItem.title == "审计基础知识"))
    if existing.scalar_one_or_none():
        print("  Knowledge items already exist")
        return

    items = [
        {
            "title": "审计基础知识",
            "content": "审计是独立的经济监督活动，通过对被审计单位的财政、财务收支及有关经济活动的审查，确定其合法性、合规性和效益性。",
            "category": "审计问题",
        },
        {
            "title": "常见财务舞弊类型",
            "content": "虚增收入、隐瞒负债、资产虚增、费用资本化、关联交易非关联化等。",
            "category": "审计案例",
        },
        {
            "title": "审计证据收集方法",
            "content": "包括检查、观察、询问、函证、重新计算、重新执行和分析程序。",
            "category": "审计问题",
        },
        {
            "title": "内部控制评估框架",
            "content": "COSO框架包含五个要素：控制环境、风险评估、控制活动、信息与沟通、监督。",
            "category": "审计问题",
        },
    ]

    for item in items:
        session.add(KnowledgeItem(
            id=uuid.uuid4(),
            title=item["title"],
            content=item["content"],
            category=item["category"],
            version=1,
        ))
    print(f"  Created {len(items)} knowledge items")


async def _seed_sample_projects(session: AsyncSession):
    existing = await session.execute(select(AuditProject).where(AuditProject.name == "示例审计项目"))
    if existing.scalar_one_or_none():
        print("  Sample projects already exist")
        return

    admin = await session.execute(select(User).where(User.username == "admin"))
    admin_user = admin.scalar_one_or_none()
    if not admin_user:
        print("  Skipping projects - admin user not found")
        return

    projects = [
        {
            "name": "示例审计项目",
            "description": "这是一个示例审计项目，用于演示系统功能。",
            "status": "in_progress",
            "workflow_stage": "evidence_collection",
        },
        {
            "name": "年度财务审计",
            "description": "2026年度财务审计项目。",
            "status": "draft",
            "workflow_stage": "planning",
        },
    ]

    for proj in projects:
        session.add(AuditProject(
            id=uuid.uuid4(),
            name=proj["name"],
            description=proj["description"],
            status=proj["status"],
            workflow_stage=proj["workflow_stage"],
            created_by=admin_user.id,
        ))
    print(f"  Created {len(projects)} sample projects")


async def _seed_rectification_tasks(session: AsyncSession):
    existing = await session.execute(select(RectificationTask).where(RectificationTask.title == "示例整改任务"))
    if existing.scalar_one_or_none():
        print("  Rectification tasks already exist")
        return

    project = await session.execute(select(AuditProject).where(AuditProject.name == "示例审计项目"))
    proj = project.scalar_one_or_none()
    if not proj:
        print("  Skipping rectification tasks - project not found")
        return

    session.add(RectificationTask(
        id=uuid.uuid4(),
        project_id=proj.id,
        title="示例整改任务",
        description="这是示例整改任务，用于演示系统功能。",
        responsible_person="张三",
        deadline=datetime.now(UTC).replace(year=2026, month=12, day=31),
        status="pending",
    ))
    print("  Created 1 sample rectification task")


if __name__ == "__main__":
    asyncio.run(seed())
