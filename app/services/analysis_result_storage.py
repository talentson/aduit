"""
分析结果存储服务
提供分析结果的数据库持久化存储
"""

import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logger import logger
from app.database.config import AsyncSessionLocal
from app.database.models_pkg import AuditEvidence, AuditProject, AuditRecord, Document


class AnalysisResultStorage:
    """
    分析结果存储服务

    功能：
    - 保存分析结果到数据库
    - 关联项目和文档
    - 存储识别的问题和证据
    - 支持查询和检索
    """

    async def save_analysis_result(
        self,
        session_id: str,
        project_id: Optional[str] = None,
        project_name: Optional[str] = None,
        analysis_result: Optional[Dict[str, Any]] = None,
        documents: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        保存分析结果

        Args:
            session_id: 会话ID
            project_id: 项目ID
            project_name: 项目名称
            analysis_result: 分析结果
            documents: 文档列表

        Returns:
            Dict: 保存结果
        """
        async with AsyncSessionLocal() as session:
            try:
                # 1. 获取或创建项目
                project = await self._get_or_create_project(
                    session, project_id, project_name, analysis_result
                )

                # 2. 保存文档信息
                if documents:
                    await self._save_documents(session, project.id, documents)

                # 3. 保存识别的问题
                issues = analysis_result.get("issues", []) if analysis_result else []
                saved_issues = await self._save_issues(session, project.id, issues)

                # 4. 保存证据
                evidence_list = analysis_result.get("evidence", []) if analysis_result else []
                await self._save_evidence(session, project.id, evidence_list)

                await session.commit()

                return {
                    "success": True,
                    "project_id": project.project_id,
                    "session_id": session_id,
                    "issues_count": len(saved_issues),
                    "documents_count": len(documents) if documents else 0,
                }

            except Exception as e:
                await session.rollback()
                logger.error(f"保存分析结果失败: {str(e)}")
                return {"success": False, "error": str(e)}

    async def _get_or_create_project(
        self,
        session: AsyncSession,
        project_id: Optional[str],
        project_name: Optional[str],
        analysis_result: Optional[Dict[str, Any]],
    ) -> AuditProject:
        """获取或创建项目"""
        if project_id:
            # 查找现有项目
            result = await session.execute(
                select(AuditProject).where(AuditProject.project_id == project_id)
            )
            project = result.scalar_one_or_none()
            if project:
                return project

        # 创建新项目
        project_info = analysis_result.get("project_info", {}) if analysis_result else {}

        project = AuditProject(
            name=project_name or project_info.get("project_name", "未命名项目"),
            description=project_info.get("audit_target", ""),
            target=project_info.get("audit_target", ""),
            extra_data={
                "session_id": analysis_result.get("session_id") if analysis_result else None,
                "audit_type": project_info.get("audit_type", "general"),
                "audit_period": project_info.get("audit_period", ""),
            },
        )

        session.add(project)
        await session.flush()

        return project

    async def _save_documents(
        self, session: AsyncSession, project_id: int, documents: List[Dict[str, Any]]
    ) -> List[Document]:
        """保存文档信息"""
        saved_docs = []

        for doc_info in documents:
            doc = Document(
                project_id=project_id,
                filename=doc_info.get("filename", ""),
                file_path=doc_info.get("file_path", ""),
                file_type=doc_info.get("file_type", ""),
                file_size=doc_info.get("file_size", 0),
                is_processed=True,
                processed_at=datetime.now(),
            )
            session.add(doc)
            saved_docs.append(doc)

        await session.flush()
        return saved_docs

    async def _save_issues(
        self, session: AsyncSession, project_id: int, issues: List[Dict[str, Any]]
    ) -> List[AuditRecord]:
        """保存识别的问题"""
        saved_issues = []

        for issue in issues:
            record = AuditRecord(
                project_id=project_id,
                issue_code=issue.get("code", ""),
                category=issue.get("category", "general"),
                title=issue.get("title", ""),
                description=issue.get("description", ""),
                severity=issue.get("severity", "medium"),
                violated_regulations=issue.get("regulations", []),
                suggestions=issue.get("suggestion", ""),
                evidence_content=json.dumps(issue.get("evidence", []), ensure_ascii=False),
            )
            session.add(record)
            saved_issues.append(record)

        await session.flush()
        return saved_issues

    async def _save_evidence(
        self, session: AsyncSession, project_id: int, evidence_list: List[Dict[str, Any]]
    ) -> List[AuditEvidence]:
        """保存证据"""
        saved_evidence = []

        for evidence in evidence_list:
            ev = AuditEvidence(
                project_id=project_id,
                title=evidence.get("title", ""),
                description=evidence.get("description", ""),
                content=evidence.get("content", ""),
                source=evidence.get("source", ""),
                evidence_type=evidence.get("type", "document"),
            )
            session.add(ev)
            saved_evidence.append(ev)

        await session.flush()
        return saved_evidence

    async def get_project_analysis(self, project_id: str) -> Optional[Dict[str, Any]]:
        """
        获取项目分析结果

        Args:
            project_id: 项目ID

        Returns:
            Dict: 分析结果
        """
        async with AsyncSessionLocal() as session:
            # 获取项目
            result = await session.execute(
                select(AuditProject).where(AuditProject.project_id == project_id)
            )
            project = result.scalar_one_or_none()

            if not project:
                return None

            # 获取问题记录
            result = await session.execute(
                select(AuditRecord).where(AuditRecord.project_id == project.id)
            )
            records = result.scalars().all()

            # 获取证据
            result = await session.execute(
                select(AuditEvidence).where(AuditEvidence.project_id == project.id)
            )
            evidence = result.scalars().all()

            return {
                "project": {
                    "id": project.project_id,
                    "name": project.name,
                    "description": project.description,
                    "target": project.target,
                    "status": project.status.value if project.status else None,
                    "created_at": project.created_at.isoformat() if project.created_at else None,
                },
                "issues": [
                    {
                        "id": r.record_id,
                        "code": r.issue_code,
                        "category": r.category,
                        "title": r.title,
                        "description": r.description,
                        "severity": r.severity.value if r.severity else None,
                        "is_resolved": r.is_resolved,
                        "created_at": r.created_at.isoformat() if r.created_at else None,
                    }
                    for r in records
                ],
                "evidence": [
                    {
                        "id": e.evidence_id,
                        "title": e.title,
                        "description": e.description,
                        "type": e.evidence_type,
                        "created_at": e.created_at.isoformat() if e.created_at else None,
                    }
                    for e in evidence
                ],
                "statistics": {
                    "total_issues": len(records),
                    "resolved_issues": sum(1 for r in records if r.is_resolved),
                    "total_evidence": len(evidence),
                },
            }

    async def update_issue_status(
        self, record_id: str, is_resolved: bool, notes: Optional[str] = None
    ) -> bool:
        """
        更新问题状态

        Args:
            record_id: 记录ID
            is_resolved: 是否已解决
            notes: 备注

        Returns:
            bool: 更新成功返回True
        """
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(AuditRecord).where(AuditRecord.record_id == record_id)
            )
            record = result.scalar_one_or_none()

            if not record:
                return False

            record.is_resolved = is_resolved
            if is_resolved:
                record.resolved_at = datetime.now()
            if notes:
                record.notes = notes

            await session.commit()
            return True


# 全局实例
analysis_storage = AnalysisResultStorage()
