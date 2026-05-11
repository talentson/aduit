"""
审计文书管理服务
实现文书版本管理、审批流程等功能
"""

import json
from datetime import datetime
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from app.core.logger import logger


class DocumentStatus(Enum):
    """文书状态"""
    DRAFT = "草稿"
    PENDING_REVIEW = "待审核"
    UNDER_REVIEW = "审核中"
    APPROVED = "已批准"
    REJECTED = "已驳回"
    PUBLISHED = "已发布"
    ARCHIVED = "已归档"


class ApprovalAction(Enum):
    """审批动作"""
    SUBMIT = "提交"
    APPROVE = "批准"
    REJECT = "驳回"
    RETURN = "退回修改"
    PUBLISH = "发布"
    ARCHIVE = "归档"


@dataclass
class DocumentVersion:
    """文书版本"""
    version_number: str
    content: str
    created_at: str
    created_by: str
    change_description: str
    is_current: bool = False


@dataclass
class ApprovalRecord:
    """审批记录"""
    action: str
    actor: str
    actor_role: str
    timestamp: str
    comment: str
    from_status: str
    to_status: str


@dataclass
class ManagedDocument:
    """受管理的文书"""
    doc_id: str
    doc_type: str
    doc_number: str
    title: str
    content: str
    status: str
    created_at: str
    created_by: str
    updated_at: str
    updated_by: str
    versions: List[DocumentVersion] = field(default_factory=list)
    approval_records: List[ApprovalRecord] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


class DocumentVersionManager:
    """文书版本管理器"""
    
    def __init__(self, storage_dir: str = "document_versions"):
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(exist_ok=True)
    
    def create_document(
        self,
        doc_type: str,
        doc_number: str,
        title: str,
        content: str,
        created_by: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ManagedDocument:
        """
        创建新文书
        
        Args:
            doc_type: 文书类型
            doc_number: 文书编号
            title: 标题
            content: 内容
            created_by: 创建人
            metadata: 元数据
        
        Returns:
            创建的文书
        """
        doc_id = f"{doc_type}_{datetime.now().strftime('%Y%m%d%H%M%S')}"
        
        # 创建初始版本
        initial_version = DocumentVersion(
            version_number="v1.0",
            content=content,
            created_at=datetime.now().isoformat(),
            created_by=created_by,
            change_description="初始版本",
            is_current=True
        )
        
        # 创建文书对象
        document = ManagedDocument(
            doc_id=doc_id,
            doc_type=doc_type,
            doc_number=doc_number,
            title=title,
            content=content,
            status=DocumentStatus.DRAFT.value,
            created_at=datetime.now().isoformat(),
            created_by=created_by,
            updated_at=datetime.now().isoformat(),
            updated_by=created_by,
            versions=[initial_version],
            approval_records=[],
            metadata=metadata or {}
        )
        
        # 保存文书
        self._save_document(document)
        
        logger.info(f"创建文书: {doc_id} - {title}")
        
        return document
    
    def update_document(
        self,
        doc_id: str,
        new_content: str,
        updated_by: str,
        change_description: str = ""
    ) -> ManagedDocument:
        """
        更新文书内容（创建新版本）
        
        Args:
            doc_id: 文书ID
            new_content: 新内容
            updated_by: 更新人
            change_description: 变更说明
        
        Returns:
            更新后的文书
        """
        # 加载文书
        document = self._load_document(doc_id)
        
        if not document:
            raise ValueError(f"文书不存在: {doc_id}")
        
        # 创建新版本
        new_version_number = self._get_next_version(document)
        new_version = DocumentVersion(
            version_number=new_version_number,
            content=new_content,
            created_at=datetime.now().isoformat(),
            created_by=updated_by,
            change_description=change_description,
            is_current=True
        )
        
        # 标记旧版本为非当前版本
        for version in document.versions:
            version.is_current = False
        
        # 添加新版本
        document.versions.append(new_version)
        
        # 更新文书信息
        document.content = new_content
        document.updated_at = datetime.now().isoformat()
        document.updated_by = updated_by
        
        # 保存文书
        self._save_document(document)
        
        logger.info(f"更新文书: {doc_id} -> {new_version_number}")
        
        return document
    
    def get_version(
        self,
        doc_id: str,
        version_number: Optional[str] = None
    ) -> Optional[DocumentVersion]:
        """
        获取文书版本
        
        Args:
            doc_id: 文书ID
            version_number: 版本号（None表示当前版本）
        
        Returns:
            文书版本
        """
        document = self._load_document(doc_id)
        
        if not document:
            return None
        
        if version_number is None:
            # 返回当前版本
            for version in document.versions:
                if version.is_current:
                    return version
        else:
            # 返回指定版本
            for version in document.versions:
                if version.version_number == version_number:
                    return version
        
        return None
    
    def get_version_history(
        self,
        doc_id: str
    ) -> List[Dict[str, Any]]:
        """
        获取版本历史
        
        Args:
            doc_id: 文书ID
        
        Returns:
            版本历史列表
        """
        document = self._load_document(doc_id)
        
        if not document:
            return []
        
        return [
            {
                "version_number": v.version_number,
                "created_at": v.created_at,
                "created_by": v.created_by,
                "change_description": v.change_description,
                "is_current": v.is_current
            }
            for v in document.versions
        ]
    
    def rollback_to_version(
        self,
        doc_id: str,
        version_number: str,
        rolled_back_by: str
    ) -> ManagedDocument:
        """
        回滚到指定版本
        
        Args:
            doc_id: 文书ID
            version_number: 目标版本号
            rolled_back_by: 回滚操作人
        
        Returns:
            回滚后的文书
        """
        # 获取目标版本
        target_version = self.get_version(doc_id, version_number)
        
        if not target_version:
            raise ValueError(f"版本不存在: {version_number}")
        
        # 更新文书内容为目标版本内容
        return self.update_document(
            doc_id,
            target_version.content,
            rolled_back_by,
            f"回滚到版本 {version_number}"
        )
    
    def _get_next_version(self, document: ManagedDocument) -> str:
        """获取下一个版本号"""
        if not document.versions:
            return "v1.0"
        
        # 获取最新版本号
        latest_version = document.versions[-1].version_number
        
        # 解析版本号
        parts = latest_version.split(".")
        major = int(parts[0][1:])  # 去掉'v'
        minor = int(parts[1])
        
        # 递增次版本号
        return f"v{major}.{minor + 1}"
    
    def _save_document(self, document: ManagedDocument):
        """保存文书"""
        file_path = self.storage_dir / f"{document.doc_id}.json"
        
        # 转换为字典
        doc_dict = {
            "doc_id": document.doc_id,
            "doc_type": document.doc_type,
            "doc_number": document.doc_number,
            "title": document.title,
            "content": document.content,
            "status": document.status,
            "created_at": document.created_at,
            "created_by": document.created_by,
            "updated_at": document.updated_at,
            "updated_by": document.updated_by,
            "versions": [
                {
                    "version_number": v.version_number,
                    "content": v.content,
                    "created_at": v.created_at,
                    "created_by": v.created_by,
                    "change_description": v.change_description,
                    "is_current": v.is_current
                }
                for v in document.versions
            ],
            "approval_records": [
                {
                    "action": r.action,
                    "actor": r.actor,
                    "actor_role": r.actor_role,
                    "timestamp": r.timestamp,
                    "comment": r.comment,
                    "from_status": r.from_status,
                    "to_status": r.to_status
                }
                for r in document.approval_records
            ],
            "metadata": document.metadata
        }
        
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(doc_dict, f, ensure_ascii=False, indent=2)
    
    def _load_document(self, doc_id: str) -> Optional[ManagedDocument]:
        """加载文书"""
        file_path = self.storage_dir / f"{doc_id}.json"
        
        if not file_path.exists():
            return None
        
        with open(file_path, 'r', encoding='utf-8') as f:
            doc_dict = json.load(f)
        
        # 转换为对象
        return ManagedDocument(
            doc_id=doc_dict["doc_id"],
            doc_type=doc_dict["doc_type"],
            doc_number=doc_dict["doc_number"],
            title=doc_dict["title"],
            content=doc_dict["content"],
            status=doc_dict["status"],
            created_at=doc_dict["created_at"],
            created_by=doc_dict["created_by"],
            updated_at=doc_dict["updated_at"],
            updated_by=doc_dict["updated_by"],
            versions=[
                DocumentVersion(
                    version_number=v["version_number"],
                    content=v["content"],
                    created_at=v["created_at"],
                    created_by=v["created_by"],
                    change_description=v["change_description"],
                    is_current=v["is_current"]
                )
                for v in doc_dict["versions"]
            ],
            approval_records=[
                ApprovalRecord(
                    action=r["action"],
                    actor=r["actor"],
                    actor_role=r["actor_role"],
                    timestamp=r["timestamp"],
                    comment=r["comment"],
                    from_status=r["from_status"],
                    to_status=r["to_status"]
                )
                for r in doc_dict["approval_records"]
            ],
            metadata=doc_dict["metadata"]
        )


class DocumentApprovalWorkflow:
    """文书审批流程"""
    
    # 审批流程配置
    APPROVAL_FLOWS = {
        "audit_report": {
            "steps": [
                {"role": "审计组长", "action": "审核"},
                {"role": "审计处长", "action": "审批"},
                {"role": "审计局长", "action": "签发"}
            ],
            "auto_approve": False
        },
        "audit_decision": {
            "steps": [
                {"role": "审计组长", "action": "审核"},
                {"role": "法规处长", "action": "法规审核"},
                {"role": "审计局长", "action": "签发"}
            ],
            "auto_approve": False
        },
        "audit_notice": {
            "steps": [
                {"role": "审计组长", "action": "审核"},
                {"role": "审计处长", "action": "审批"}
            ],
            "auto_approve": False
        },
        "forensics": {
            "steps": [
                {"role": "审计组长", "action": "审核"}
            ],
            "auto_approve": False
        },
        "working_paper": {
            "steps": [
                {"role": "审计组长", "action": "复核"}
            ],
            "auto_approve": False
        }
    }
    
    def __init__(self, version_manager: DocumentVersionManager):
        self.version_manager = version_manager
    
    def submit_for_approval(
        self,
        doc_id: str,
        submitted_by: str,
        comment: str = ""
    ) -> ManagedDocument:
        """
        提交审批
        
        Args:
            doc_id: 文书ID
            submitted_by: 提交人
            comment: 提交说明
        
        Returns:
            更新后的文书
        """
        document = self.version_manager._load_document(doc_id)
        
        if not document:
            raise ValueError(f"文书不存在: {doc_id}")
        
        # 检查状态
        if document.status != DocumentStatus.DRAFT.value:
            raise ValueError(f"文书状态不允许提交: {document.status}")
        
        # 创建审批记录
        approval_record = ApprovalRecord(
            action=ApprovalAction.SUBMIT.value,
            actor=submitted_by,
            actor_role="提交人",
            timestamp=datetime.now().isoformat(),
            comment=comment,
            from_status=document.status,
            to_status=DocumentStatus.PENDING_REVIEW.value
        )
        
        # 更新文书
        document.status = DocumentStatus.PENDING_REVIEW.value
        document.approval_records.append(approval_record)
        document.updated_at = datetime.now().isoformat()
        document.updated_by = submitted_by
        
        # 保存
        self.version_manager._save_document(document)
        
        logger.info(f"提交审批: {doc_id} by {submitted_by}")
        
        return document
    
    def approve(
        self,
        doc_id: str,
        approved_by: str,
        approver_role: str,
        comment: str = ""
    ) -> ManagedDocument:
        """
        批准
        
        Args:
            doc_id: 文书ID
            approved_by: 批准人
            approver_role: 批准人角色
            comment: 批准意见
        
        Returns:
            更新后的文书
        """
        document = self.version_manager._load_document(doc_id)
        
        if not document:
            raise ValueError(f"文书不存在: {doc_id}")
        
        # 检查状态
        if document.status not in [DocumentStatus.PENDING_REVIEW.value, DocumentStatus.UNDER_REVIEW.value]:
            raise ValueError(f"文书状态不允许批准: {document.status}")
        
        # 获取审批流程
        flow = self.APPROVAL_FLOWS.get(document.doc_type)
        
        if not flow:
            raise ValueError(f"未配置审批流程: {document.doc_type}")
        
        # 检查是否为最后一步审批
        is_final_step = self._is_final_approval_step(
            document, approver_role, flow
        )
        
        # 确定新状态
        if is_final_step:
            new_status = DocumentStatus.APPROVED.value
        else:
            new_status = DocumentStatus.UNDER_REVIEW.value
        
        # 创建审批记录
        approval_record = ApprovalRecord(
            action=ApprovalAction.APPROVE.value,
            actor=approved_by,
            actor_role=approver_role,
            timestamp=datetime.now().isoformat(),
            comment=comment,
            from_status=document.status,
            to_status=new_status
        )
        
        # 更新文书
        document.status = new_status
        document.approval_records.append(approval_record)
        document.updated_at = datetime.now().isoformat()
        document.updated_by = approved_by
        
        # 保存
        self.version_manager._save_document(document)
        
        logger.info(f"批准文书: {doc_id} by {approved_by} ({approver_role})")
        
        return document
    
    def reject(
        self,
        doc_id: str,
        rejected_by: str,
        rejecter_role: str,
        comment: str
    ) -> ManagedDocument:
        """
        驳回
        
        Args:
            doc_id: 文书ID
            rejected_by: 驳回人
            rejecter_role: 驳回人角色
            comment: 驳回理由
        
        Returns:
            更新后的文书
        """
        document = self.version_manager._load_document(doc_id)
        
        if not document:
            raise ValueError(f"文书不存在: {doc_id}")
        
        # 创建审批记录
        approval_record = ApprovalRecord(
            action=ApprovalAction.REJECT.value,
            actor=rejected_by,
            actor_role=rejecter_role,
            timestamp=datetime.now().isoformat(),
            comment=comment,
            from_status=document.status,
            to_status=DocumentStatus.REJECTED.value
        )
        
        # 更新文书
        document.status = DocumentStatus.REJECTED.value
        document.approval_records.append(approval_record)
        document.updated_at = datetime.now().isoformat()
        document.updated_by = rejected_by
        
        # 保存
        self.version_manager._save_document(document)
        
        logger.info(f"驳回文书: {doc_id} by {rejected_by} - {comment}")
        
        return document
    
    def publish(
        self,
        doc_id: str,
        published_by: str
    ) -> ManagedDocument:
        """
        发布
        
        Args:
            doc_id: 文书ID
            published_by: 发布人
        
        Returns:
            更新后的文书
        """
        document = self.version_manager._load_document(doc_id)
        
        if not document:
            raise ValueError(f"文书不存在: {doc_id}")
        
        if document.status != DocumentStatus.APPROVED.value:
            raise ValueError(f"文书状态不允许发布: {document.status}")
        
        # 创建审批记录
        approval_record = ApprovalRecord(
            action=ApprovalAction.PUBLISH.value,
            actor=published_by,
            actor_role="发布人",
            timestamp=datetime.now().isoformat(),
            comment="发布文书",
            from_status=document.status,
            to_status=DocumentStatus.PUBLISHED.value
        )
        
        # 更新文书
        document.status = DocumentStatus.PUBLISHED.value
        document.approval_records.append(approval_record)
        document.updated_at = datetime.now().isoformat()
        document.updated_by = published_by
        
        # 保存
        self.version_manager._save_document(document)
        
        logger.info(f"发布文书: {doc_id}")
        
        return document
    
    def get_approval_history(
        self,
        doc_id: str
    ) -> List[Dict[str, Any]]:
        """
        获取审批历史
        
        Args:
            doc_id: 文书ID
        
        Returns:
            审批历史列表
        """
        document = self.version_manager._load_document(doc_id)
        
        if not document:
            return []
        
        return [
            {
                "action": r.action,
                "actor": r.actor,
                "actor_role": r.actor_role,
                "timestamp": r.timestamp,
                "comment": r.comment,
                "from_status": r.from_status,
                "to_status": r.to_status
            }
            for r in document.approval_records
        ]
    
    def _is_final_approval_step(
        self,
        document: ManagedDocument,
        approver_role: str,
        flow: Dict[str, Any]
    ) -> bool:
        """判断是否为最后一步审批"""
        steps = flow["steps"]
        
        # 检查当前审批人是否为流程中的最后一步
        if steps:
            last_step = steps[-1]
            return approver_role == last_step["role"]
        
        return False


class DocumentManagementService:
    """文书管理服务"""
    
    def __init__(self):
        self.version_manager = DocumentVersionManager()
        self.approval_workflow = DocumentApprovalWorkflow(self.version_manager)
    
    def create_document(
        self,
        doc_type: str,
        doc_number: str,
        title: str,
        content: str,
        created_by: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> ManagedDocument:
        """创建文书"""
        return self.version_manager.create_document(
            doc_type, doc_number, title, content, created_by, metadata
        )
    
    def update_document(
        self,
        doc_id: str,
        new_content: str,
        updated_by: str,
        change_description: str = ""
    ) -> ManagedDocument:
        """更新文书"""
        return self.version_manager.update_document(
            doc_id, new_content, updated_by, change_description
        )
    
    def get_document(self, doc_id: str) -> Optional[ManagedDocument]:
        """获取文书"""
        return self.version_manager._load_document(doc_id)
    
    def submit_for_approval(
        self,
        doc_id: str,
        submitted_by: str,
        comment: str = ""
    ) -> ManagedDocument:
        """提交审批"""
        return self.approval_workflow.submit_for_approval(
            doc_id, submitted_by, comment
        )
    
    def approve(
        self,
        doc_id: str,
        approved_by: str,
        approver_role: str,
        comment: str = ""
    ) -> ManagedDocument:
        """批准"""
        return self.approval_workflow.approve(
            doc_id, approved_by, approver_role, comment
        )
    
    def reject(
        self,
        doc_id: str,
        rejected_by: str,
        rejecter_role: str,
        comment: str
    ) -> ManagedDocument:
        """驳回"""
        return self.approval_workflow.reject(
            doc_id, rejected_by, rejecter_role, comment
        )
    
    def publish(
        self,
        doc_id: str,
        published_by: str
    ) -> ManagedDocument:
        """发布"""
        return self.approval_workflow.publish(doc_id, published_by)


# 全局实例
document_management_service = DocumentManagementService()
