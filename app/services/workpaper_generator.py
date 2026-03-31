"""
工作底稿生成器
从证据表单一键生成工作底稿
"""

import os
from typing import Dict, Any, Optional
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.shared import Pt, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH

from app.core.logger import logger


class WorkpaperGenerationError(Exception):
    """工作底稿生成异常"""
    pass


class WorkpaperGenerator:
    """工作底稿生成器"""
    
    def __init__(self, template_dir: str = "templates"):
        """
        初始化工作底稿生成器
        
        Args:
            template_dir: 模板目录路径
        """
        self.template_dir = Path(template_dir)
        self.template_file = self.template_dir / "workpaper_template.docx"
    
    async def generate_from_evidence(
        self,
        evidence_data: Dict[str, Any],
        output_dir: str = "output/workpapers"
    ) -> Dict[str, Any]:
        """
        从证据表单生成工作底稿
        
        Args:
            evidence_data: 证据表单数据
            output_dir: 输出目录
            
        Returns:
            生成结果
        """
        logger.info(f"生成工作底稿: 证据ID {evidence_data.get('evidence_id')}")
        
        try:
            # 验证证据数据完整性
            self._validate_evidence(evidence_data)
            
            # 确保输出目录存在
            output_path = Path(output_dir)
            output_path.mkdir(parents=True, exist_ok=True)
            
            # 加载模板
            template = await self._load_template()
            
            # 填充数据
            self._fill_template(template, evidence_data)
            
            # 生成文件名
            filename = self._generate_filename(evidence_data)
            output_file = output_path / filename
            
            # 保存文档
            template.save(str(output_file))
            
            logger.info(f"工作底稿生成成功: {output_file}")
            
            return {
                "success": True,
                "file_path": str(output_file),
                "filename": filename,
                "generated_at": datetime.utcnow().isoformat(),
                "evidence_id": evidence_data.get("evidence_id")
            }
        
        except Exception as e:
            logger.error(f"生成工作底稿失败: {e}")
            raise WorkpaperGenerationError(f"生成工作底稿失败: {e}")
    
    def _validate_evidence(self, evidence_data: Dict[str, Any]) -> None:
        """
        验证证据数据完整性
        
        Args:
            evidence_data: 证据数据
        """
        required_fields = ["evidence_id", "evidence_title", "evidence_content"]
        
        for field in required_fields:
            if not evidence_data.get(field):
                raise WorkpaperGenerationError(f"证据数据缺少必填字段: {field}")
    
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
        title = doc.add_heading("审计工作底稿", level=0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        
        # 添加基本信息部分
        doc.add_heading("一、基本信息", level=1)
        doc.add_paragraph("项目名称:{{project_name}}")
        doc.add_paragraph("证据编号:{{evidence_id}}")
        doc.add_paragraph("证据标题:{{evidence_title}}")
        doc.add_paragraph("编制人员:{{created_by}}")
        doc.add_paragraph("编制日期:{{created_at}}")
        doc.add_paragraph()
        
        # 添加证据描述部分
        doc.add_heading("二、证据描述", level=1)
        doc.add_paragraph("{{evidence_content}}")
        doc.add_paragraph()
        
        # 添加审计方法部分
        doc.add_heading("三、审计方法", level=1)
        doc.add_paragraph("{{audit_method}}")
        doc.add_paragraph()
        
        # 添加审计过程部分
        doc.add_heading("四、审计过程", level=1)
        doc.add_paragraph("{{audit_process}}")
        doc.add_paragraph()
        
        # 添加审计结论部分
        doc.add_heading("五、审计结论", level=1)
        doc.add_paragraph("{{audit_conclusion}}")
        doc.add_paragraph()
        
        # 添加附件清单部分
        doc.add_heading("六、附件清单", level=1)
        doc.add_paragraph("{{attachments}}")
        doc.add_paragraph()
        
        # 添加备注部分
        doc.add_heading("七、备注", level=1)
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
            "{{project_name}}": evidence_data.get("project_name", "未指定项目"),
            "{{evidence_id}}": evidence_data.get("evidence_id", ""),
            "{{evidence_title}}": evidence_data.get("evidence_title", ""),
            "{{evidence_content}}": evidence_data.get("evidence_content", ""),
            "{{created_by}}": f"用户ID: {evidence_data.get('created_by', '')}",
            "{{created_at}}": datetime.utcnow().strftime("%Y年%m月%d日"),
            "{{audit_method}}": evidence_data.get("audit_method", "按照审计实施方案执行"),
            "{{audit_process}}": evidence_data.get("audit_process", "按照审计程序执行"),
            "{{audit_conclusion}}": evidence_data.get("audit_conclusion", "详见审计结论"),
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
        ).strip()[:50]  # 限制长度
        
        return f"工作底稿_{safe_title}_{timestamp}.docx"
    
    async def batch_generate(
        self,
        evidences: list,
        output_dir: str = "output/workpapers"
    ) -> list:
        """
        批量生成工作底稿
        
        Args:
            evidences: 证据列表
            output_dir: 输出目录
            
        Returns:
            生成结果列表
        """
        results = []
        
        for evidence in evidences:
            try:
                result = await self.generate_from_evidence(evidence, output_dir)
                results.append(result)
            except Exception as e:
                logger.error(f"批量生成工作底稿失败: {e}")
                results.append({
                    "success": False,
                    "error": str(e),
                    "evidence_id": evidence.get("evidence_id")
                })
        
        return results
