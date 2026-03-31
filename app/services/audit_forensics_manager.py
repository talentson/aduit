import json
import re
from datetime import datetime
from typing import Dict, List, Optional, Any

from app.core.logger import logger
from app.database.models import AuditForensics, EvidenceItem, LegalProvision, ForensicsStatus
from app.database.config import SessionLocal
from app.repositories.forensics_repo import ForensicsRepository
from app.services.audit_evidence_extractor import audit_evidence_extractor
from app.services.unified_audit_analyzer import unified_analyzer
from app.services.llm_service import llm_manager


class AuditForensicsManager:
    """审计取证单管理服务"""

    def __init__(self):
        self.db = SessionLocal()
        self.repo = ForensicsRepository(self.db)

    def create_forensics(self, project_name: str, audit_target: str, audit_period: str, matters: str) -> AuditForensics:
        try:
            forensics_number = self._generate_forensics_number()
            forensics = AuditForensics(
                forensics_number=forensics_number,
                project_name=project_name,
                audit_target=audit_target,
                audit_period=audit_period,
                forensics_date=datetime.now(),
                matters=matters,
                status=ForensicsStatus.DRAFT
            )
            self.repo.create(forensics)
            logger.info(f"创建审计取证单成功: {forensics_number}")
            return forensics
        except Exception as e:
            logger.error(f"创建审计取证单失败: {str(e)}")
            self.repo.rollback()
            raise

    def generate_forensics_from_documents(self, file_paths: List[str], project_name: str, audit_target: str, audit_period: str) -> AuditForensics:
        try:
            evidence_data = audit_evidence_extractor.extract_evidence(
                file_paths=file_paths,
                project_name=project_name,
                audit_target=audit_target,
                audit_period=audit_period
            )
            analysis_result = unified_analyzer.analyze(
                parsed_data={"documents": [{
                    "text": json.dumps(evidence_data, ensure_ascii=False)
                }]},
                project_name=project_name,
                audit_target=audit_target,
                audit_period=audit_period
            )
            matters = self._generate_matters(evidence_data, analysis_result)
            forensics = self.create_forensics(project_name, audit_target, audit_period, matters)
            self._add_evidence_items(forensics, evidence_data)
            self._generate_legal_provisions(forensics, analysis_result)
            logger.info(f"从文档生成审计取证单成功: {forensics.forensics_number}")
            return forensics
        except Exception as e:
            logger.error(f"从文档生成审计取证单失败: {str(e)}")
            raise

    def get_forensics(self, forensics_id: str) -> Optional[AuditForensics]:
        try:
            return self.repo.get_with_items(forensics_id)
        except Exception as e:
            logger.error(f"获取审计取证单失败: {str(e)}")
            return None

    def list_forensics(self, project_name: Optional[str] = None, audit_target: Optional[str] = None,
                      status: Optional[str] = None, page: int = 1, page_size: int = 10) -> List[AuditForensics]:
        try:
            return self.repo.list_by_filters(
                project_name=project_name,
                audit_target=audit_target,
                status=status,
                page=page,
                page_size=page_size,
            )
        except Exception as e:
            logger.error(f"列出审计取证单失败: {str(e)}")
            return []

    def update_forensics(self, forensics_id: str, **kwargs) -> Optional[AuditForensics]:
        try:
            forensics = self.get_forensics(forensics_id)
            if not forensics:
                return None

            update_fields = {}
            for key in ('matters', 'auditor_signature', 'audit_date', 'auditee_signature', 'auditee_date'):
                if key in kwargs:
                    update_fields[key] = kwargs[key]
            if 'status' in kwargs:
                forensics.status = ForensicsStatus(kwargs['status'])

            if update_fields:
                self.repo.update(forensics, **update_fields)

            if 'evidence_items' in kwargs:
                self.repo.delete_evidence_items(forensics.id)
                for item_data in kwargs['evidence_items']:
                    self.repo.add_evidence_item(forensics.id, **{
                        k: v for k, v in item_data.items()
                        if k in ('description', 'evidence_type', 'source_file', 'content', 'page_number', 'extracted_at')
                    })

            if 'legal_provisions' in kwargs:
                self.repo.delete_legal_provisions(forensics.id)
                for provision_data in kwargs['legal_provisions']:
                    self.repo.add_legal_provision(forensics.id, **{
                        k: v for k, v in provision_data.items()
                        if k in ('regulation_name', 'article_number', 'specific_content', 'application_reason')
                    })

            self.repo.commit()
            self.repo.refresh(forensics)
            logger.info(f"更新审计取证单成功: {forensics.forensics_number}")
            return forensics
        except Exception as e:
            logger.error(f"更新审计取证单失败: {str(e)}")
            self.repo.rollback()
            return None

    def delete_forensics(self, forensics_id: str) -> bool:
        try:
            forensics = self.get_forensics(forensics_id)
            if not forensics:
                return False
            self.repo.delete(forensics)
            logger.info(f"删除审计取证单成功: {forensics.forensics_number}")
            return True
        except Exception as e:
            logger.error(f"删除审计取证单失败: {str(e)}")
            self.repo.rollback()
            return False

    def generate_legal_provisions(self, forensics_id: str) -> List[LegalProvision]:
        try:
            forensics = self.get_forensics(forensics_id)
            if not forensics:
                return []
            analysis_result = unified_analyzer.analyze(
                parsed_data={"documents": [{
                    "text": f"项目: {forensics.project_name}\n目标: {forensics.audit_target}\n事项: {forensics.matters}\n" +
                           "\n".join([f"证据: {item.description} - {item.content[:100]}" for item in forensics.evidence_items])
                }]},
                project_name=forensics.project_name,
                audit_target=forensics.audit_target,
                audit_period=forensics.audit_period
            )
            return self._generate_legal_provisions(forensics, analysis_result)
        except Exception as e:
            logger.error(f"生成法规定性失败: {str(e)}")
            return []

    def get_ai_assistance(self, forensics_id: str, query: str) -> str:
        try:
            forensics = self.get_forensics(forensics_id)
            if not forensics:
                return "取证单不存在"

            context = f"审计取证单信息:\n"
            context += f"编号: {forensics.forensics_number}\n"
            context += f"项目: {forensics.project_name}\n"
            context += f"目标: {forensics.audit_target}\n"
            context += f"期间: {forensics.audit_period}\n"
            context += f"事项: {forensics.matters}\n"
            context += "\n证据项:\n"
            for item in forensics.evidence_items:
                context += f"- {item.description}: {item.content[:100]}...\n"
            context += "\n法规定性:\n"
            for provision in forensics.legal_provisions:
                context += f"- {provision.regulation_name} 第{provision.article_number}条\n"

            prompt = f"你是专业的审计助手，根据以下审计取证单信息回答问题：\n\n{context}\n\n问题：{query}\n\n请提供专业、准确的回答。"
            result = llm_manager.generate(
                model="ollama",
                prompt=prompt,
                temperature=0.3,
                max_tokens=2000
            )
            return result
        except Exception as e:
            logger.error(f"获取AI辅助对话失败: {str(e)}")
            return "AI辅助服务暂时不可用"

    def _generate_forensics_number(self) -> str:
        date_str = datetime.now().strftime("%Y%m%d")
        prefix = f"QS-{date_str}-"
        existing = self.db.query(AuditForensics).filter(
            AuditForensics.forensics_number.like(f"{prefix}%")
        ).order_by(AuditForensics.forensics_number.desc()).first()

        if existing:
            last_seq = int(existing.forensics_number.split("-")[-1])
            new_seq = last_seq + 1
        else:
            new_seq = 1
        return f"{prefix}{new_seq:03d}"

    def _generate_matters(self, evidence_data: Dict, analysis_result: Dict) -> str:
        matters = []
        if evidence_data.get("financial_data"):
            matters.append("财务数据审查")
        if evidence_data.get("transactions"):
            matters.append("交易记录分析")
        if evidence_data.get("contracts"):
            matters.append("合同信息核查")
        if evidence_data.get("key_events"):
            matters.append("关键事件调查")
        issues = analysis_result.get("issues", [])
        if issues:
            categories = set(issue.category for issue in issues)
            matters.extend([f"{cat}问题核实" for cat in categories])
        return "; ".join(matters) if matters else "一般审计事项"

    def _add_evidence_items(self, forensics: AuditForensics, evidence_data: Dict):
        for data in evidence_data.get("financial_data", [])[:10]:
            self.repo.add_evidence_item(forensics.id,
                description=f"财务数据-{data.get('type')}",
                evidence_type="financial",
                source_file=data.get("source", "unknown"),
                content=str(data.get("value", "")),
                extracted_at=datetime.now()
            )
        for i, trans in enumerate(evidence_data.get("transactions", [])[:10]):
            self.repo.add_evidence_item(forensics.id,
                description=f"交易记录-{i+1}",
                evidence_type="transaction",
                source_file=trans.get("source", "unknown"),
                content=f"日期: {trans.get('date', '')}, 金额: {trans.get('amount', '')}, 描述: {trans.get('description', '')}",
                extracted_at=datetime.now()
            )
        for i, contract in enumerate(evidence_data.get("contracts", [])[:5]):
            self.repo.add_evidence_item(forensics.id,
                description=f"合同信息-{i+1}",
                evidence_type="contract",
                source_file=contract.get("source", "unknown"),
                content=str(contract),
                extracted_at=datetime.now()
            )
        for i, event in enumerate(evidence_data.get("key_events", [])[:10]):
            self.repo.add_evidence_item(forensics.id,
                description=f"关键事件-{event.get('keyword')}",
                evidence_type="event",
                source_file=event.get("source", "unknown"),
                content=event.get("context", ""),
                extracted_at=datetime.now()
            )
        self.repo.commit()

    def _generate_legal_provisions(self, forensics: AuditForensics, analysis_result: Dict) -> List[LegalProvision]:
        provisions = []
        issues = analysis_result.get("issues", [])
        for issue in issues:
            for regulation in issue.regulations:
                match = re.search(r"《(.*?)》(?:的)?第(.*?)条", regulation)
                if match:
                    regulation_name = match.group(1)
                    article_number = match.group(2)
                else:
                    regulation_name = regulation
                    article_number = ""
                self.repo.add_legal_provision(forensics.id,
                    regulation_name=regulation_name,
                    article_number=article_number,
                    specific_content=regulation,
                    application_reason=f"上述做法，不符合《{regulation_name}》的第{article_number}条'{regulation}'"
                )
        self.repo.commit()
        return provisions

    def get_forensics_statistics(self) -> Dict[str, Any]:
        try:
            total = self.repo.count()
            draft = self.repo.count_by_status(ForensicsStatus.DRAFT)
            submitted = self.repo.count_by_status(ForensicsStatus.SUBMITTED)
            approved = self.repo.count_by_status(ForensicsStatus.APPROVED)
            rejected = self.repo.count_by_status(ForensicsStatus.REJECTED)
            return {
                "total": total,
                "draft": draft,
                "submitted": submitted,
                "approved": approved,
                "rejected": rejected
            }
        except Exception as e:
            logger.error(f"获取取证单统计信息失败: {str(e)}")
            return {}


audit_forensics_manager = AuditForensicsManager()
