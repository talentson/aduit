import json
import re
from datetime import datetime
from typing import Dict, List, Optional, Any

from app.core.logger import logger
from app.database.models import AuditForensics, EvidenceItem, LegalProvision, ForensicsStatus
from app.database.config import SessionLocal
from app.services.audit_evidence_extractor import audit_evidence_extractor
from app.services.unified_audit_analyzer import unified_analyzer
from app.services.llm_service import llm_manager


class AuditForensicsManager:
    """审计取证单管理服务"""

    def __init__(self):
        self.db = SessionLocal()

    def create_forensics(self, project_name: str, audit_target: str, audit_period: str, matters: str) -> AuditForensics:
        """创建审计取证单"""
        try:
            # 生成取证单编号
            forensics_number = self._generate_forensics_number()

            # 创建取证单
            forensics = AuditForensics(
                forensics_number=forensics_number,
                project_name=project_name,
                audit_target=audit_target,
                audit_period=audit_period,
                forensics_date=datetime.now(),
                matters=matters,
                status=ForensicsStatus.DRAFT
            )

            self.db.add(forensics)
            self.db.commit()
            self.db.refresh(forensics)

            logger.info(f"创建审计取证单成功: {forensics_number}")
            return forensics
        except Exception as e:
            logger.error(f"创建审计取证单失败: {str(e)}")
            self.db.rollback()
            raise

    def generate_forensics_from_documents(self, file_paths: List[str], project_name: str, audit_target: str, audit_period: str) -> AuditForensics:
        """从上传文档生成审计取证单"""
        try:
            # 提取审计证据
            evidence_data = audit_evidence_extractor.extract_evidence(
                file_paths=file_paths,
                project_name=project_name,
                audit_target=audit_target,
                audit_period=audit_period
            )

            # 分析审计问题
            analysis_result = unified_analyzer.analyze(
                parsed_data={"documents": [{
                    "text": json.dumps(evidence_data, ensure_ascii=False)
                }]},
                project_name=project_name,
                audit_target=audit_target,
                audit_period=audit_period
            )

            # 创建取证单
            matters = self._generate_matters(evidence_data, analysis_result)
            forensics = self.create_forensics(project_name, audit_target, audit_period, matters)

            # 添加取证项
            self._add_evidence_items(forensics, evidence_data)

            # 生成法规定性
            self._generate_legal_provisions(forensics, analysis_result)

            logger.info(f"从文档生成审计取证单成功: {forensics.forensics_number}")
            return forensics
        except Exception as e:
            logger.error(f"从文档生成审计取证单失败: {str(e)}")
            raise

    def get_forensics(self, forensics_id: str) -> Optional[AuditForensics]:
        """获取审计取证单"""
        try:
            return self.db.query(AuditForensics).filter(
                AuditForensics.forensics_id == forensics_id
            ).first()
        except Exception as e:
            logger.error(f"获取审计取证单失败: {str(e)}")
            return None

    def list_forensics(self, project_name: Optional[str] = None, audit_target: Optional[str] = None, 
                      status: Optional[str] = None, page: int = 1, page_size: int = 10) -> List[AuditForensics]:
        """列出审计取证单"""
        try:
            query = self.db.query(AuditForensics)

            if project_name:
                query = query.filter(AuditForensics.project_name == project_name)
            if audit_target:
                query = query.filter(AuditForensics.audit_target == audit_target)
            if status:
                query = query.filter(AuditForensics.status == status)

            offset = (page - 1) * page_size
            return query.order_by(AuditForensics.created_at.desc()).offset(offset).limit(page_size).all()
        except Exception as e:
            logger.error(f"列出审计取证单失败: {str(e)}")
            return []

    def update_forensics(self, forensics_id: str, **kwargs) -> Optional[AuditForensics]:
        """更新审计取证单"""
        try:
            forensics = self.get_forensics(forensics_id)
            if not forensics:
                return None

            # 更新基本信息
            if 'matters' in kwargs:
                forensics.matters = kwargs['matters']
            if 'auditor_signature' in kwargs:
                forensics.auditor_signature = kwargs['auditor_signature']
            if 'audit_date' in kwargs:
                forensics.audit_date = kwargs['audit_date']
            if 'auditee_signature' in kwargs:
                forensics.auditee_signature = kwargs['auditee_signature']
            if 'auditee_date' in kwargs:
                forensics.auditee_date = kwargs['auditee_date']
            if 'status' in kwargs:
                forensics.status = ForensicsStatus(kwargs['status'])

            # 更新取证项
            if 'evidence_items' in kwargs:
                # 删除旧的取证项
                for item in forensics.evidence_items:
                    self.db.delete(item)
                # 添加新的取证项
                for item_data in kwargs['evidence_items']:
                    item = EvidenceItem(
                        forensics_id=forensics.id,
                        description=item_data['description'],
                        evidence_type=item_data['evidence_type'],
                        source_file=item_data['source_file'],
                        content=item_data['content'],
                        page_number=item_data.get('page_number'),
                        extracted_at=item_data['extracted_at']
                    )
                    self.db.add(item)

            # 更新法规定性
            if 'legal_provisions' in kwargs:
                # 删除旧的法规定性
                for provision in forensics.legal_provisions:
                    self.db.delete(provision)
                # 添加新的法规定性
                for provision_data in kwargs['legal_provisions']:
                    provision = LegalProvision(
                        forensics_id=forensics.id,
                        regulation_name=provision_data['regulation_name'],
                        article_number=provision_data['article_number'],
                        specific_content=provision_data['specific_content'],
                        application_reason=provision_data['application_reason']
                    )
                    self.db.add(provision)

            self.db.commit()
            self.db.refresh(forensics)
            logger.info(f"更新审计取证单成功: {forensics.forensics_number}")
            return forensics
        except Exception as e:
            logger.error(f"更新审计取证单失败: {str(e)}")
            self.db.rollback()
            return None

    def delete_forensics(self, forensics_id: str) -> bool:
        """删除审计取证单"""
        try:
            forensics = self.get_forensics(forensics_id)
            if not forensics:
                return False

            self.db.delete(forensics)
            self.db.commit()
            logger.info(f"删除审计取证单成功: {forensics.forensics_number}")
            return True
        except Exception as e:
            logger.error(f"删除审计取证单失败: {str(e)}")
            self.db.rollback()
            return False

    def generate_legal_provisions(self, forensics_id: str) -> List[LegalProvision]:
        """生成法规定性"""
        try:
            forensics = self.get_forensics(forensics_id)
            if not forensics:
                return []

            # 分析取证单内容
            analysis_result = unified_analyzer.analyze(
                parsed_data={"documents": [{
                    "text": f"项目: {forensics.project_name}\n目标: {forensics.audit_target}\n事项: {forensics.matters}\n" + 
                           "\n".join([f"证据: {item.description} - {item.content[:100]}" for item in forensics.evidence_items])
                }]},
                project_name=forensics.project_name,
                audit_target=forensics.audit_target,
                audit_period=forensics.audit_period
            )

            # 生成法规定性
            provisions = self._generate_legal_provisions(forensics, analysis_result)
            return provisions
        except Exception as e:
            logger.error(f"生成法规定性失败: {str(e)}")
            return []

    def get_ai_assistance(self, forensics_id: str, query: str) -> str:
        """获取AI辅助对话"""
        try:
            forensics = self.get_forensics(forensics_id)
            if not forensics:
                return "取证单不存在"

            # 构建上下文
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

            # 构建提示
            prompt = f"你是专业的审计助手，根据以下审计取证单信息回答问题：\n\n{context}\n\n问题：{query}\n\n请提供专业、准确的回答。"

            # 调用LLM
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
        """生成取证单编号"""
        # 格式：QS-年月日-序号
        date_str = datetime.now().strftime("%Y%m%d")
        
        # 获取当天最大序号
        max_record = self.db.query(AuditForensics).filter(
            AuditForensics.forensics_number.like(f"QS-{date_str}-%")
        ).order_by(AuditForensics.forensics_number.desc()).first()

        if max_record:
            last_seq = int(max_record.forensics_number.split("-")[-1])
            new_seq = last_seq + 1
        else:
            new_seq = 1

        return f"QS-{date_str}-{new_seq:03d}"

    def _generate_matters(self, evidence_data: Dict, analysis_result: Dict) -> str:
        """生成取证事项"""
        matters = []

        # 基于提取的证据生成事项
        if evidence_data.get("financial_data"):
            matters.append("财务数据审查")
        if evidence_data.get("transactions"):
            matters.append("交易记录分析")
        if evidence_data.get("contracts"):
            matters.append("合同信息核查")
        if evidence_data.get("key_events"):
            matters.append("关键事件调查")

        # 基于分析结果添加事项
        issues = analysis_result.get("issues", [])
        if issues:
            categories = set(issue.category for issue in issues)
            matters.extend([f"{cat}问题核实" for cat in categories])

        return "; ".join(matters) if matters else "一般审计事项"

    def _add_evidence_items(self, forensics: AuditForensics, evidence_data: Dict):
        """添加取证项"""
        # 添加财务数据证据
        for i, data in enumerate(evidence_data.get("financial_data", [])[:10]):
            item = EvidenceItem(
                forensics_id=forensics.id,
                description=f"财务数据-{data.get('type')}",
                evidence_type="financial",
                source_file=data.get("source", "unknown"),
                content=str(data.get("value", "")),
                extracted_at=datetime.now()
            )
            self.db.add(item)

        # 添加交易记录证据
        for i, trans in enumerate(evidence_data.get("transactions", [])[:10]):
            item = EvidenceItem(
                forensics_id=forensics.id,
                description=f"交易记录-{i+1}",
                evidence_type="transaction",
                source_file=trans.get("source", "unknown"),
                content=f"日期: {trans.get('date', '')}, 金额: {trans.get('amount', '')}, 描述: {trans.get('description', '')}",
                extracted_at=datetime.now()
            )
            self.db.add(item)

        # 添加合同信息证据
        for i, contract in enumerate(evidence_data.get("contracts", [])[:5]):
            item = EvidenceItem(
                forensics_id=forensics.id,
                description=f"合同信息-{i+1}",
                evidence_type="contract",
                source_file=contract.get("source", "unknown"),
                content=str(contract),
                extracted_at=datetime.now()
            )
            self.db.add(item)

        # 添加关键事件证据
        for i, event in enumerate(evidence_data.get("key_events", [])[:10]):
            item = EvidenceItem(
                forensics_id=forensics.id,
                description=f"关键事件-{event.get('keyword')}",
                evidence_type="event",
                source_file=event.get("source", "unknown"),
                content=event.get("context", ""),
                extracted_at=datetime.now()
            )
            self.db.add(item)

        self.db.commit()

    def _generate_legal_provisions(self, forensics: AuditForensics, analysis_result: Dict) -> List[LegalProvision]:
        """生成法规定性"""
        provisions = []

        # 从分析结果中提取法规信息
        issues = analysis_result.get("issues", [])
        for issue in issues:
            for regulation in issue.regulations:
                # 解析法规信息
                match = re.search(r"《(.*?)》(?:的)?第(.*?)条", regulation)
                if match:
                    regulation_name = match.group(1)
                    article_number = match.group(2)
                else:
                    regulation_name = regulation
                    article_number = ""

                # 创建法规定性
                provision = LegalProvision(
                    forensics_id=forensics.id,
                    regulation_name=regulation_name,
                    article_number=article_number,
                    specific_content=regulation,
                    application_reason=f"上述做法，不符合《{regulation_name}》的第{article_number}条'{regulation}'"
                )
                self.db.add(provision)
                provisions.append(provision)

        self.db.commit()
        return provisions

    def get_forensics_statistics(self) -> Dict[str, Any]:
        """获取取证单统计信息"""
        try:
            total = self.db.query(AuditForensics).count()
            draft = self.db.query(AuditForensics).filter(
                AuditForensics.status == ForensicsStatus.DRAFT
            ).count()
            submitted = self.db.query(AuditForensics).filter(
                AuditForensics.status == ForensicsStatus.SUBMITTED
            ).count()
            approved = self.db.query(AuditForensics).filter(
                AuditForensics.status == ForensicsStatus.APPROVED
            ).count()
            rejected = self.db.query(AuditForensics).filter(
                AuditForensics.status == ForensicsStatus.REJECTED
            ).count()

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


# 全局实例
audit_forensics_manager = AuditForensicsManager()
