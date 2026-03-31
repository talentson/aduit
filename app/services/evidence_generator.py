"""
证据表单生成器
根据智能分析结果自动生成审计证据表单
"""

import os
from typing import Dict, Any, List, Optional
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.shared import Pt, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH

from app.core.logger import logger


class EvidenceGenerationError(Exception):
    """证据表单生成异常"""
    pass


class EvidenceGenerator:
    """证据表单生成器"""
    
    def __init__(self, template_dir: str = "templates"):
        """
        初始化证据表单生成器
        
        Args:
            template_dir: 模板目录路径
        """
        self.template_dir = Path(template_dir)
        self.template_file = self.template_dir / "evidence_form_template.docx"
    
    async def generate_from_analysis(
        self,
        analysis_result: Dict[str, Any],
        project_id: str,
        output_dir: str = "output/evidences"
    ) -> List[Dict[str, Any]]:
        """
        根据分析结果生成证据表单
        
        Args:
            analysis_result: 分析结果
            project_id: 项目ID
            output_dir: 输出目录
            
        Returns:
            生成的证据表单列表
        """
        logger.info(f"开始生成证据表单, 项目: {project_id}")
        
        # 确保输出目录存在
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        evidences = []
        issues = analysis_result.get("issues", [])
        
        # 为每个问题生成一个证据表单
        for issue in issues:
            try:
                evidence = await self._generate_evidence_for_issue(
                    issue=issue,
                    document_id=analysis_result.get("document_id", ""),
                    project_id=project_id,
                    output_dir=output_dir
                )
                evidences.append(evidence)
            except Exception as e:
                logger.error(f"生成证据表单失败: {e}")
        
        logger.info(f"证据表单生成完成, 数量: {len(evidences)}")
        
        return evidences
    
    async def _generate_evidence_for_issue(
        self,
        issue: Dict[str, Any],
        document_id: str,
        project_id: str,
        output_dir: str
    ) -> Dict[str, Any]:
        """
        为单个问题生成证据表单
        
        Args:
            issue: 问题数据
            document_id: 文档ID
            project_id: 项目ID
            output_dir: 输出目录
            
        Returns:
            证据表单数据
        """
        # 加载模板
        template = await self._load_template()
        
        # 准备证据数据
        evidence_data = {
            "evidence_title": issue.get("title", "未命名证据"),
            "evidence_content": issue.get("description", ""),
            "issue_type": issue.get("category", "general"),
            "severity": issue.get("severity", "medium"),
            "project_id": project_id,
            "document_id": document_id,
            "created_at": datetime.utcnow().isoformat()
        }
        
        # 填充模板
        self._fill_template(template, evidence_data)
        
        # 生成文件名
        filename = self._generate_filename(evidence_data)
        output_file = Path(output_dir) / filename
        
        # 保存文档
        template.save(str(output_file))
        
        return {
            "success": True,
            "file_path": str(output_file),
            "filename": filename,
            "evidence_title": evidence_data["evidence_title"],
            "issue_type": evidence_data["issue_type"],
            "severity": evidence_data["severity"],
            "generated_at": datetime.utcnow().isoformat()
        }
    
    async def _load_template(self) -> Document:
        """
        加载模板
        
        Returns:
            Word文档对象
        """
        if not self.template_file.exists():
            logger.warning(f"模板文件不存在: {self.template_file}, 使用默认模板")
            return self._create_default_template()
        
        try:
            return Document(str(self.template_file))
        except Exception as e:
            logger.error(f"加载模板失败: {e}")
            return self._create_default_template()
    
    def _create_default_template(self) -> Document:
        """
        创建默认模板
        
        Returns:
            Word文档对象
        """
        doc = Document()
        
        # 设置标题
        title = doc.add_heading("审计证据表单", level=0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        
        # 添加基本信息
        doc.add_heading("一、基本信息", level=1)
        doc.add_paragraph("证据编号:{{evidence_id}}")
        doc.add_paragraph("证据标题:{{evidence_title}}")
        doc.add_paragraph("问题类型:{{issue_type}}")
        doc.add_paragraph("严重程度:{{severity}}")
        doc.add_paragraph("编制日期:{{created_at}}")
        doc.add_paragraph()
        
        # 添加证据内容
        doc.add_heading("二、证据内容", level=1)
        doc.add_paragraph("{{evidence_content}}")
        doc.add_paragraph()
        
        # 添加证据来源
        doc.add_heading("三、证据来源", level=1)
        doc.add_paragraph("来源文档:{{source_document}}")
        doc.add_paragraph("来源位置:{{source_location}}")
        doc.add_paragraph()
        
        # 添加审计方法
        doc.add_heading("四、审计方法", level=1)
        doc.add_paragraph("{{audit_method}}")
        doc.add_paragraph()
        
        # 添加附件清单
        doc.add_heading("五、附件清单", level=1)
        doc.add_paragraph("{{attachments}}")
        doc.add_paragraph()
        
        # 添加备注
        doc.add_heading("六、备注", level=1)
        doc.add_paragraph("{{notes}}")
        
        return doc
    
    def _fill_template(
        self,
        doc: Document,
        evidence_data: Dict[str, Any]
    ) -> None:
        """
        填充模板数据
        
        Args:
            doc: Word文档对象
            evidence_data: 证据数据
        """
        # 准备替换数据
        replacements = {
            "{{evidence_id}}": evidence_data.get("evidence_id", ""),
            "{{evidence_title}}": evidence_data.get("evidence_title", ""),
            "{{evidence_content}}": evidence_data.get("evidence_content", ""),
            "{{issue_type}}": evidence_data.get("issue_type", ""),
            "{{severity}}": evidence_data.get("severity", ""),
            "{{created_at}}": datetime.utcnow().strftime("%Y年%m月%d日"),
            "{{source_document}}": evidence_data.get("document_id", ""),
            "{{source_location}}": "详见附件",
            "{{audit_method}}": "按照审计实施方案执行",
            "{{attachments}}": self._format_attachments(evidence_data.get("attachments", [])),
            "{{notes}}": evidence_data.get("notes", "")
        }
        
        # 替换段落中的占位符
        for paragraph in doc.paragraphs:
            for key, value in replacements.items():
                if key in paragraph.text:
                    paragraph.text = paragraph.text.replace(key, value)
    
    def _format_attachments(self, attachments: list) -> str:
        """
        格式化附件列表
        
        Args:
            attachments: 附件列表
            
        Returns:
            格式化文本
        """
        if not attachments:
            return "无附件"
        
        lines = []
        for i, attachment in enumerate(attachments, 1):
            if isinstance(attachment, dict):
                filename = attachment.get("filename", "未命名")
                lines.append(f"{i}. {filename}")
            else:
                lines.append(f"{i}. {attachment}")
        
        return "\n".join(lines)
    
    def _generate_filename(self, evidence_data: Dict[str, Any]) -> str:
        """
        生成文件名
        
        Args:
            evidence_data: 证据数据
            
        Returns:
            文件名
        """
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        safe_title = "".join(
            c for c in evidence_data.get("evidence_title", "")
            if c.isalnum() or c in (' ', '-', '_')
        ).strip()[:50]
        
        return f"证据表单_{safe_title}_{timestamp}.docx"
    
    async def batch_generate(
        self,
        analysis_results: List[Dict[str, Any]],
        project_id: str,
        output_dir: str = "output/evidences"
    ) -> List[Dict[str, Any]]:
        """
        批量生成证据表单
        
        Args:
            analysis_results: 分析结果列表
            project_id: 项目ID
            output_dir: 输出目录
            
        Returns:
            生成的证据表单列表
        """
        all_evidences = []
        
        for result in analysis_results:
            evidences = await self.generate_from_analysis(
                analysis_result=result,
                project_id=project_id,
                output_dir=output_dir
            )
            all_evidences.extend(evidences)
        
        return all_evidences
