"""
版本管理服务
支持文档版本历史管理、比较和回溯
"""

from typing import List, Optional, Dict, Any
from datetime import datetime
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
import json

from app.database.models_workflow import DocumentVersionHistory
from app.domain.project import DocumentType
from app.core.logger import logger


class VersionDiff:
    """版本差异"""
    
    def __init__(
        self,
        version1: int,
        version2: int,
        additions: List[str],
        deletions: List[str],
        modifications: List[Dict[str, Any]]
    ):
        self.version1 = version1
        self.version2 = version2
        self.additions = additions
        self.deletions = deletions
        self.modifications = modifications
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "version1": self.version1,
            "version2": self.version2,
            "additions": self.additions,
            "deletions": self.deletions,
            "modifications": self.modifications,
            "summary": {
                "additions_count": len(self.additions),
                "deletions_count": len(self.deletions),
                "modifications_count": len(self.modifications)
            }
        }


class VersionManager:
    """版本管理器"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def save_history(
        self,
        document_type: DocumentType,
        document_id: str,
        version: int,
        content: Dict[str, Any],
        created_by: int
    ) -> DocumentVersionHistory:
        """
        保存版本历史
        
        Args:
            document_type: 文档类型
            document_id: 文档ID
            version: 版本号
            content: 版本内容
            created_by: 创建者ID
            
        Returns:
            版本历史记录
        """
        version_history = DocumentVersionHistory(
            document_type=document_type,
            document_id=document_id,
            version_number=version,
            content=content,
            created_by=created_by,
            created_at=datetime.utcnow()
        )
        
        self.session.add(version_history)
        await self.session.commit()
        await self.session.refresh(version_history)
        
        logger.info(
            f"保存版本历史: {document_type.value} {document_id} v{version}"
        )
        
        return version_history
    
    async def get_version(
        self,
        document_type: DocumentType,
        document_id: str,
        version: int
    ) -> Optional[Dict[str, Any]]:
        """
        获取特定版本内容
        
        Args:
            document_type: 文档类型
            document_id: 文档ID
            version: 版本号
            
        Returns:
            版本内容
        """
        result = await self.session.execute(
            select(DocumentVersionHistory).where(
                and_(
                    DocumentVersionHistory.document_type == document_type,
                    DocumentVersionHistory.document_id == document_id,
                    DocumentVersionHistory.version_number == version
                )
            )
        )
        
        version_history = result.scalar_one_or_none()
        
        if version_history:
            return version_history.content
        
        return None
    
    async def list_versions(
        self,
        document_type: DocumentType,
        document_id: str,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        获取版本列表
        
        Args:
            document_type: 文档类型
            document_id: 文档ID
            limit: 限制数量
            
        Returns:
            版本列表
        """
        result = await self.session.execute(
            select(DocumentVersionHistory)
            .where(
                and_(
                    DocumentVersionHistory.document_type == document_type,
                    DocumentVersionHistory.document_id == document_id
                )
            )
            .order_by(DocumentVersionHistory.version_number.desc())
            .limit(limit)
        )
        
        versions = result.scalars().all()
        
        return [
            {
                "version_id": v.version_id,
                "version_number": v.version_number,
                "created_by": v.created_by,
                "created_at": v.created_at.isoformat(),
                "content_summary": self._get_content_summary(v.content)
            }
            for v in versions
        ]
    
    async def get_latest_version(
        self,
        document_type: DocumentType,
        document_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        获取最新版本
        
        Args:
            document_type: 文档类型
            document_id: 文档ID
            
        Returns:
            最新版本内容
        """
        result = await self.session.execute(
            select(DocumentVersionHistory)
            .where(
                and_(
                    DocumentVersionHistory.document_type == document_type,
                    DocumentVersionHistory.document_id == document_id
                )
            )
            .order_by(DocumentVersionHistory.version_number.desc())
            .limit(1)
        )
        
        version_history = result.scalar_one_or_none()
        
        if version_history:
            return version_history.content
        
        return None
    
    async def compare_versions(
        self,
        document_type: DocumentType,
        document_id: str,
        version1: int,
        version2: int
    ) -> VersionDiff:
        """
        比较两个版本
        
        Args:
            document_type: 文档类型
            document_id: 文档ID
            version1: 版本号1
            version2: 版本号2
            
        Returns:
            版本差异
        """
        v1_content = await self.get_version(document_type, document_id, version1)
        v2_content = await self.get_version(document_type, document_id, version2)
        
        if not v1_content or not v2_content:
            raise ValueError(f"版本不存在: v{version1} 或 v{version2}")
        
        # 计算差异
        diff = self._calculate_diff(v1_content, v2_content)
        
        return VersionDiff(
            version1=version1,
            version2=version2,
            additions=diff["additions"],
            deletions=diff["deletions"],
            modifications=diff["modifications"]
        )
    
    async def restore_version(
        self,
        document_type: DocumentType,
        document_id: str,
        target_version: int,
        created_by: int
    ) -> Dict[str, Any]:
        """
        恢复到历史版本
        
        Args:
            document_type: 文档类型
            document_id: 文档ID
            target_version: 目标版本号
            created_by: 创建者ID
            
        Returns:
            恢复的版本内容
        """
        # 获取目标版本内容
        target_content = await self.get_version(
            document_type, document_id, target_version
        )
        
        if not target_content:
            raise ValueError(f"目标版本不存在: v{target_version}")
        
        # 获取最新版本号
        latest_version = await self.get_latest_version_number(
            document_type, document_id
        )
        
        # 创建新版本(恢复)
        new_version = latest_version + 1
        
        # 添加恢复标记
        restored_content = {
            **target_content,
            "_restored_from": target_version,
            "_restored_at": datetime.utcnow().isoformat()
        }
        
        await self.save_history(
            document_type=document_type,
            document_id=document_id,
            version=new_version,
            content=restored_content,
            created_by=created_by
        )
        
        logger.info(
            f"恢复版本: {document_type.value} {document_id} "
            f"从 v{target_version} 恢复到 v{new_version}"
        )
        
        return restored_content
    
    async def get_latest_version_number(
        self,
        document_type: DocumentType,
        document_id: str
    ) -> int:
        """
        获取最新版本号
        
        Args:
            document_type: 文档类型
            document_id: 文档ID
            
        Returns:
            最新版本号
        """
        result = await self.session.execute(
            select(DocumentVersionHistory.version_number)
            .where(
                and_(
                    DocumentVersionHistory.document_type == document_type,
                    DocumentVersionHistory.document_id == document_id
                )
            )
            .order_by(DocumentVersionHistory.version_number.desc())
            .limit(1)
        )
        
        version_number = result.scalar_one_or_none()
        
        return version_number or 0
    
    async def count_versions(
        self,
        document_type: DocumentType,
        document_id: str
    ) -> int:
        """
        统计版本数量
        
        Args:
            document_type: 文档类型
            document_id: 文档ID
            
        Returns:
            版本数量
        """
        from sqlalchemy import func
        
        result = await self.session.execute(
            select(func.count(DocumentVersionHistory.id)).where(
                and_(
                    DocumentVersionHistory.document_type == document_type,
                    DocumentVersionHistory.document_id == document_id
                )
            )
        )
        
        return result.scalar() or 0
    
    def _calculate_diff(
        self,
        content1: Dict[str, Any],
        content2: Dict[str, Any]
    ) -> Dict[str, List]:
        """
        计算内容差异
        
        Args:
            content1: 内容1
            content2: 内容2
            
        Returns:
            差异结果
        """
        additions = []
        deletions = []
        modifications = []
        
        # 简单的字典比较
        all_keys = set(content1.keys()) | set(content2.keys())
        
        for key in all_keys:
            if key.startswith("_"):  # 跳过元数据字段
                continue
            
            v1 = content1.get(key)
            v2 = content2.get(key)
            
            if key not in content1:
                additions.append(f"{key}: {v2}")
            elif key not in content2:
                deletions.append(f"{key}: {v1}")
            elif v1 != v2:
                modifications.append({
                    "key": key,
                    "old_value": v1,
                    "new_value": v2
                })
        
        return {
            "additions": additions,
            "deletions": deletions,
            "modifications": modifications
        }
    
    def _get_content_summary(self, content: Dict[str, Any]) -> str:
        """
        获取内容摘要
        
        Args:
            content: 内容
            
        Returns:
            摘要
        """
        if not content:
            return "空内容"
        
        # 提取关键信息
        summary_parts = []
        
        if "title" in content:
            summary_parts.append(f"标题: {content['title']}")
        
        if "content" in content:
            text = str(content["content"])
            summary_parts.append(f"内容长度: {len(text)} 字符")
        
        if "issues" in content:
            summary_parts.append(f"问题数: {len(content['issues'])}")
        
        return " | ".join(summary_parts) if summary_parts else "无摘要"
