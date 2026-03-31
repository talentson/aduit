"""Knowledge models — KnowledgeItem, KnowledgeVersion, KnowledgeRelation, AuditKnowledgeLog."""

import uuid

from sqlalchemy import JSON, Boolean, Column, DateTime, Integer, String, Text
from sqlalchemy import Enum as SQLEnum
from sqlalchemy import ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.config import Base
from app.database.models_pkg.enums import KnowledgeCategory, RegulationStatus


def generate_uuid() -> str:
    return str(uuid.uuid4())


class KnowledgeItem(Base):
    """知识条目模型 — PostgreSQL 版本"""

    __tablename__ = "knowledge_items"

    id = Column(Integer, primary_key=True, index=True)
    knowledge_id = Column(String(36), unique=True, default=generate_uuid, index=True)
    title = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    category = Column(SQLEnum(KnowledgeCategory), nullable=False, index=True)

    # 法规特有字段
    regulation_number = Column(String(50))
    issuing_authority = Column(String(100))
    issue_date = Column(DateTime(timezone=True))
    effective_date = Column(DateTime(timezone=True))
    status = Column(SQLEnum(RegulationStatus), default=RegulationStatus.ACTIVE, index=True)
    level = Column(String(20), default="中央")

    # 通用字段
    tags = Column(JSON)
    keywords = Column(JSON)

    # 向量嵌入 (用于 pgvector)
    embedding = Column(Text)

    version = Column(Integer, default=1)
    is_sensitive = Column(Boolean, default=False)
    access_level = Column(String(20), default="内部")

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    created_by = Column(Integer, ForeignKey("users.id"), index=True)

    # Relationships
    creator = relationship("User", foreign_keys=[created_by])
    versions = relationship("KnowledgeVersion", back_populates="knowledge_item", cascade="all, delete-orphan")
    outgoing_relations = relationship(
        "KnowledgeRelation",
        foreign_keys="KnowledgeRelation.source_knowledge_id",
        back_populates="source",
    )
    incoming_relations = relationship(
        "KnowledgeRelation",
        foreign_keys="KnowledgeRelation.target_knowledge_id",
        back_populates="target",
    )


class KnowledgeVersion(Base):
    """知识版本历史"""

    __tablename__ = "knowledge_versions"

    id = Column(Integer, primary_key=True, index=True)
    version_id = Column(String(36), unique=True, default=generate_uuid)
    knowledge_id = Column(Integer, ForeignKey("knowledge_items.id"), nullable=False)
    version = Column(Integer, nullable=False)
    title = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    change_summary = Column(Text)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    created_by = Column(Integer, ForeignKey("users.id"))

    # Relationships
    knowledge_item = relationship("KnowledgeItem", back_populates="versions")


class KnowledgeRelation(Base):
    """知识关联关系"""

    __tablename__ = "knowledge_relations"

    id = Column(Integer, primary_key=True, index=True)
    relation_id = Column(String(36), unique=True, default=generate_uuid)
    source_knowledge_id = Column(Integer, ForeignKey("knowledge_items.id"), nullable=False)
    target_knowledge_id = Column(Integer, ForeignKey("knowledge_items.id"), nullable=False)
    relation_type = Column(String(20), nullable=False)
    strength = Column(Integer, default=100)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    source = relationship("KnowledgeItem", foreign_keys=[source_knowledge_id], back_populates="outgoing_relations")
    target = relationship("KnowledgeItem", foreign_keys=[target_knowledge_id], back_populates="incoming_relations")


class AuditKnowledgeLog(Base):
    """知识库操作审计日志"""

    __tablename__ = "knowledge_audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    knowledge_id = Column(String(36), index=True)
    action = Column(String(20), nullable=False)
    changed_fields = Column(JSON)
    old_values = Column(JSON)
    new_values = Column(JSON)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    created_by = Column(Integer, ForeignKey("users.id"), index=True)

    # Relationships
    operator = relationship("User")
