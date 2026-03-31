from datetime import datetime
from typing import Dict, List, Optional, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.database.models import (
    KnowledgeItem,
    KnowledgeVersion,
    KnowledgeRelation,
    AuditKnowledgeLog,
    KnowledgeCategory,
    RegulationStatus
)


class KnowledgeRepository:
    """知识库仓储层 - PostgreSQL版本"""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def create(
        self,
        title: str,
        content: str,
        category: KnowledgeCategory,
        user_id: int,
        tags: List[str] = None,
        keywords: List[str] = None,
        regulation_number: str = None,
        issuing_authority: str = None,
        issue_date: datetime = None,
        effective_date: datetime = None,
        status: RegulationStatus = RegulationStatus.ACTIVE,
        level: str = "中央"
    ) -> KnowledgeItem:
        item = KnowledgeItem(
            title=title,
            content=content,
            category=category,
            created_by=user_id,
            tags=tags or [],
            keywords=keywords or [],
            regulation_number=regulation_number,
            issuing_authority=issuing_authority,
            issue_date=issue_date,
            effective_date=effective_date,
            status=status,
            level=level
        )
        self.db.add(item)
        await self.db.commit()
        await self.db.refresh(item)
        
        await self._log_action(item.knowledge_id, "create", user_id)
        
        return item
    
    async def get_by_id(self, knowledge_id: str) -> Optional[KnowledgeItem]:
        result = await self.db.execute(
            select(KnowledgeItem)
            .options(selectinload(KnowledgeItem.versions))
            .where(KnowledgeItem.knowledge_id == knowledge_id)
        )
        return result.scalar_one_or_none()
    
    async def get_all(
        self,
        category: KnowledgeCategory = None,
        status: RegulationStatus = None,
        level: str = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[KnowledgeItem]:
        query = select(KnowledgeItem)
        
        if category:
            query = query.where(KnowledgeItem.category == category)
        if status:
            query = query.where(KnowledgeItem.status == status)
        if level:
            query = query.where(KnowledgeItem.level == level)
        
        query = query.limit(limit).offset(offset).order_by(KnowledgeItem.created_at.desc())
        
        result = await self.db.execute(query)
        return list(result.scalars().all())
    
    async def search_by_keyword(self, keyword: str, limit: int = 20) -> List[KnowledgeItem]:
        result = await self.db.execute(
            select(KnowledgeItem)
            .where(KnowledgeItem.keywords.any(keyword))
            .limit(limit)
        )
        return list(result.scalars().all())
    
    async def update(
        self,
        knowledge_id: str,
        user_id: int,
        **kwargs
    ) -> Optional[KnowledgeItem]:
        item = await self.get_by_id(knowledge_id)
        if not item:
            return None
        
        old_version = item.version
        new_version = old_version + 1
        
        version_record = KnowledgeVersion(
            knowledge_id=item.id,
            version=old_version,
            title=item.title,
            content=item.content,
            change_summary=kwargs.get("change_summary", ""),
            created_by=user_id
        )
        self.db.add(version_record)
        
        for key, value in kwargs.items():
            if key not in ["change_summary"] and hasattr(item, key):
                setattr(item, key, value)
        
        item.version = new_version
        await self.db.commit()
        await self.db.refresh(item)
        
        await self._log_action(knowledge_id, "update", user_id, list(kwargs.keys()))
        
        return item
    
    async def update_status(
        self,
        knowledge_id: str,
        user_id: int,
        new_status: RegulationStatus
    ) -> Optional[KnowledgeItem]:
        return await self.update(
            knowledge_id,
            user_id,
            status=new_status,
            change_summary=f"状态变更为: {new_status.value}"
        )
    
    async def delete(self, knowledge_id: str, user_id: int) -> bool:
        item = await self.get_by_id(knowledge_id)
        if not item:
            return False
        
        await self._log_action(knowledge_id, "delete", user_id)
        
        await self.db.delete(item)
        await self.db.commit()
        
        return True
    
    async def get_versions(self, knowledge_id: str) -> List[KnowledgeVersion]:
        item = await self.get_by_id(knowledge_id)
        if not item:
            return []
        
        result = await self.db.execute(
            select(KnowledgeVersion)
            .where(KnowledgeVersion.knowledge_id == item.id)
            .order_by(KnowledgeVersion.version.desc())
        )
        return list(result.scalars().all())
    
    async def create_relation(
        self,
        source_id: str,
        target_id: str,
        relation_type: str,
        strength: int = 100
    ) -> Optional[KnowledgeRelation]:
        source = await self.get_by_id(source_id)
        target = await self.get_by_id(target_id)
        
        if not source or not target:
            return None
        
        relation = KnowledgeRelation(
            source_knowledge_id=source.id,
            target_knowledge_id=target.id,
            relation_type=relation_type,
            strength=strength
        )
        self.db.add(relation)
        await self.db.commit()
        
        return relation
    
    async def get_related(self, knowledge_id: str, max_depth: int = 2) -> List[Dict]:
        item = await self.get_by_id(knowledge_id)
        if not item:
            return []
        
        related = []
        visited = {item.knowledge_id}
        
        def _search(current_id: int, depth: int):
            if depth > max_depth:
                return
            
            from sqlalchemy import select as sel
            result = self.db.execute(
                sel(KnowledgeRelation)
                .where(KnowledgeRelation.source_knowledge_id == current_id)
            )
            for rel in result.scalars().all():
                target = self.db.get(KnowledgeItem, rel.target_knowledge_id)
                if target and target.knowledge_id not in visited:
                    visited.add(target.knowledge_id)
                    related.append({
                        "id": target.knowledge_id,
                        "title": target.title,
                        "relation_type": rel.relation_type,
                        "strength": rel.strength,
                        "depth": depth
                    })
                    _search(target.id, depth + 1)
        
        _search(item.id, 1)
        return related
    
    async def get_statistics(self) -> Dict[str, Any]:
        result = await self.db.execute(select(KnowledgeItem))
        all_items = list(result.scalars().all())
        
        by_category = {}
        by_status = {}
        by_level = {}
        
        for item in all_items:
            cat = item.category.value
            by_category[cat] = by_category.get(cat, 0) + 1
            
            if item.category == KnowledgeCategory.REGULATION:
                status = item.status.value if item.status else "N/A"
                by_status[status] = by_status.get(status, 0) + 1
                
                level = item.level or "N/A"
                by_level[level] = by_level.get(level, 0) + 1
        
        return {
            "total": len(all_items),
            "by_category": by_category,
            "by_status": by_status,
            "by_level": by_level
        }
    
    async def _log_action(
        self,
        knowledge_id: str,
        action: str,
        user_id: int,
        changed_fields: list = None
    ):
        log = AuditKnowledgeLog(
            knowledge_id=knowledge_id,
            action=action,
            changed_fields=changed_fields,
            created_by=user_id
        )
        self.db.add(log)
        await self.db.commit()


_repositories = {}


async def get_knowledge_repository(db_session: AsyncSession) -> KnowledgeRepository:
    repo_id = id(db_session)
    if repo_id not in _repositories:
        _repositories[repo_id] = KnowledgeRepository(db_session)
    return _repositories[repo_id]