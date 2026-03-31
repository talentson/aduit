"""
Database Model Tests
Tests for SQLAlchemy models and database operations
"""

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import (
    AuditEvidence,
    AuditProject,
    AuditRecord,
    AuditRule,
    AuditStatus,
    Document,
    IssueSeverity,
    Regulation,
    User,
    UserRole,
)


class TestUserModel:
    """User model tests"""

    @pytest.mark.asyncio
    async def test_create_user(self, db_session: AsyncSession):
        """Test user creation"""
        from app.auth.jwt import get_password_hash

        user = User(
            username="testuser",
            email="test@example.com",
            hashed_password=get_password_hash("password123"),
            full_name="Test User",
            role=UserRole.VIEWER,
        )
        db_session.add(user)
        await db_session.commit()
        await db_session.refresh(user)

        assert user.id is not None
        assert user.username == "testuser"
        assert user.is_active is True

    @pytest.mark.asyncio
    async def test_user_unique_username(self, db_session: AsyncSession, test_user):
        """Test unique username constraint"""
        from app.auth.jwt import get_password_hash

        duplicate_user = User(
            username="testuser",  # Duplicate
            email="different@example.com",
            hashed_password=get_password_hash("password123"),
        )
        db_session.add(duplicate_user)

        with pytest.raises(Exception):
            await db_session.commit()

    @pytest.mark.asyncio
    async def test_user_roles(self, db_session: AsyncSession):
        """Test user roles"""
        from app.auth.jwt import get_password_hash

        admin = User(
            username="admin",
            email="admin@example.com",
            hashed_password=get_password_hash("password123"),
            role=UserRole.ADMIN,
            is_superuser=True,
        )
        auditor = User(
            username="auditor",
            email="auditor@example.com",
            hashed_password=get_password_hash("password123"),
            role=UserRole.AUDITOR,
        )
        viewer = User(
            username="viewer",
            email="viewer@example.com",
            hashed_password=get_password_hash("password123"),
            role=UserRole.VIEWER,
        )

        db_session.add_all([admin, auditor, viewer])
        await db_session.commit()

        result = await db_session.execute(select(User))
        users = result.scalars().all()

        assert len(users) == 3
        assert admin.role == UserRole.ADMIN
        assert auditor.role == UserRole.AUDITOR
        assert viewer.role == UserRole.VIEWER


class TestAuditProjectModel:
    """Audit project model tests"""

    @pytest.mark.asyncio
    async def test_create_audit_project(self, db_session: AsyncSession, test_user):
        """Test audit project creation"""
        project = AuditProject(
            name="测试审计项目",
            description="这是一个测试审计项目",
            authority="审计局",
            target="测试单位",
            status=AuditStatus.DRAFT,
            created_by=test_user.id,
        )
        db_session.add(project)
        await db_session.commit()
        await db_session.refresh(project)

        assert project.id is not None
        assert project.project_id is not None
        assert project.status == AuditStatus.DRAFT

    @pytest.mark.asyncio
    async def test_audit_project_relationship(self, db_session: AsyncSession, test_user):
        """Test project-user relationship"""
        from sqlalchemy.orm import selectinload
        
        project = AuditProject(
            name="测试项目",
            created_by=test_user.id,
        )
        db_session.add(project)
        await db_session.commit()

        result = await db_session.execute(
            select(User)
            .options(selectinload(User.audit_projects))
            .where(User.id == test_user.id)
        )
        user = result.scalar_one()

        assert len(user.audit_projects) == 1
        assert user.audit_projects[0].name == "测试项目"


class TestAuditRecordModel:
    """Audit record model tests"""

    @pytest.mark.asyncio
    async def test_create_audit_record(self, db_session: AsyncSession, test_user):
        """Test audit record creation"""
        project = AuditProject(
            name="测试项目",
            created_by=test_user.id,
        )
        db_session.add(project)
        await db_session.commit()
        await db_session.refresh(project)

        record = AuditRecord(
            project_id=project.id,
            auditor_id=test_user.id,
            issue_code="A001",
            category="财务问题",
            title="虚列支出",
            description="发现虚列支出100万元",
            severity=IssueSeverity.HIGH,
            violated_regulations=["《财政违法行为处罚条例》"],
            suggestions="追回违规资金",
        )
        db_session.add(record)
        await db_session.commit()
        await db_session.refresh(record)

        assert record.id is not None
        assert record.record_id is not None
        assert record.severity == IssueSeverity.HIGH

    @pytest.mark.asyncio
    async def test_audit_record_relationships(self, db_session: AsyncSession, test_user):
        """Test record relationships"""
        project = AuditProject(name="测试项目", created_by=test_user.id)
        db_session.add(project)
        await db_session.commit()
        await db_session.refresh(project)

        record = AuditRecord(
            project_id=project.id,
            title="测试问题",
            severity=IssueSeverity.MEDIUM,
        )
        db_session.add(record)
        await db_session.commit()

        # Add evidence
        evidence = AuditEvidence(
            record_id=record.id,
            evidence_type="document",
            title="测试证据",
            content="证据内容",
        )
        db_session.add(evidence)
        await db_session.commit()

        from sqlalchemy.orm import selectinload
        
        result = await db_session.execute(
            select(AuditRecord)
            .options(selectinload(AuditRecord.evidence))
            .where(AuditRecord.id == record.id)
        )
        saved_record = result.scalar_one()

        assert len(saved_record.evidence) == 1
        assert saved_record.evidence[0].title == "测试证据"


class TestDocumentModel:
    """Document model tests"""

    @pytest.mark.asyncio
    async def test_create_document(self, db_session: AsyncSession, test_user):
        """Test document creation"""
        project = AuditProject(name="测试项目", created_by=test_user.id)
        db_session.add(project)
        await db_session.commit()

        doc = Document(
            project_id=project.id,
            file_name="test.pdf",
            original_name="原始文件.pdf",
            file_type="pdf",
            file_size=1024000,
            file_path="/uploads/test.pdf",
            is_processed=False,
        )
        db_session.add(doc)
        await db_session.commit()
        await db_session.refresh(doc)

        assert doc.id is not None
        assert doc.document_id is not None
        assert doc.is_processed is False


class TestRegulationModel:
    """Regulation model tests"""

    @pytest.mark.asyncio
    async def test_create_regulation(self, db_session: AsyncSession):
        """Test regulation creation"""
        regulation = Regulation(
            title="财政违法行为处罚条例",
            code="国务院令第427号",
            category="财政法规",
            content="为严肃财经纪律...",
            source="国务院",
            keywords=["财政违法", "处罚", "处分"],
            is_active=True,
        )
        db_session.add(regulation)
        await db_session.commit()
        await db_session.refresh(regulation)

        assert regulation.id is not None
        assert regulation.regulation_id is not None
        assert len(regulation.keywords) == 3


class TestAuditRuleModel:
    """Audit rule model tests"""

    @pytest.mark.asyncio
    async def test_create_audit_rule(self, db_session: AsyncSession):
        """Test audit rule creation"""
        rule = AuditRule(
            name="虚列支出检测",
            code="R001",
            description="检测虚列支出问题",
            category="财务问题",
            severity=IssueSeverity.HIGH,
            detection_pattern=r"\d+万元虚列",
            keywords=["虚列", "支出", "伪造"],
            related_regulations=["国务院令第427号"],
            is_active=True,
            version="1.0.0",
        )
        db_session.add(rule)
        await db_session.commit()
        await db_session.refresh(rule)

        assert rule.id is not None
        assert rule.rule_id is not None
        assert rule.severity == IssueSeverity.HIGH
        assert rule.version == "1.0.0"
