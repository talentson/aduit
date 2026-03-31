"""
审计通知书生成器
基于模板生成审计通知书文档
"""

import os
from typing import Dict, Any, Optional
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.shared import Pt, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH

from app.domain.project import Project, NotificationGenerationError, TemplateNotFoundError
from app.core.logger import logger


class NotificationGenerator:
    """审计通知书生成器"""
    
    def __init__(self, template_dir: str = "templates"):
        """
        初始化通知书生成器
        
        Args:
            template_dir: 模板目录路径
        """
        self.template_dir = Path(template_dir)
        self.template_file = self.template_dir / "notification_template.docx"
    
    async def generate(
        self,
        project: Project,
        output_dir: str = "output/notifications"
    ) -> Dict[str, Any]:
        """
        生成审计通知书
        
        Args:
            project: 项目实体
            output_dir: 输出目录
            
        Returns:
            生成结果
            
        Raises:
            NotificationGenerationError: 生成失败
        """
        try:
            # 确保输出目录存在
            output_path = Path(output_dir)
            output_path.mkdir(parents=True, exist_ok=True)
            
            # 加载模板
            template = await self._load_template()
            
            # 填充数据
            self._fill_template(template, project)
            
            # 生成文件名
            filename = self._generate_filename(project)
            output_file = output_path / filename
            
            # 保存文档
            template.save(str(output_file))
            
            logger.info(f"生成审计通知书成功: {output_file}")
            
            return {
                "success": True,
                "file_path": str(output_file),
                "filename": filename,
                "generated_at": datetime.utcnow().isoformat()
            }
        
        except Exception as e:
            logger.error(f"生成审计通知书失败: {e}")
            raise NotificationGenerationError(
                f"生成审计通知书失败: {e}",
                project.project_id
            )
    
    async def _load_template(self) -> Document:
        """
        加载模板
        
        Returns:
            Word文档对象
            
        Raises:
            TemplateNotFoundError: 模板不存在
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
        title = doc.add_heading("审计通知书", level=0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        
        # 添加正文段落
        doc.add_paragraph()
        doc.add_paragraph("根据审计工作安排,现决定对你单位进行审计。")
        doc.add_paragraph()
        
        # 添加项目信息占位符
        doc.add_paragraph("项目名称:{{project_name}}")
        doc.add_paragraph("财政年度:{{fiscal_year}}")
        doc.add_paragraph("审计期间:{{audit_period}}")
        doc.add_paragraph("主审人员:{{lead_auditor}}")
        doc.add_paragraph("审计组成员:{{team_members}}")
        doc.add_paragraph()
        
        # 添加审计内容
        doc.add_paragraph("审计内容:")
        doc.add_paragraph("{{audit_content}}")
        doc.add_paragraph()
        
        # 添加时间安排
        doc.add_paragraph("时间安排:")
        doc.add_paragraph("{{time_schedule}}")
        doc.add_paragraph()
        
        # 添加落款
        doc.add_paragraph()
        doc.add_paragraph("特此通知。")
        doc.add_paragraph()
        doc.add_paragraph("审计机关(盖章)")
        doc.add_paragraph("{{issue_date}}")
        
        return doc
    
    def _fill_template(self, doc: Document, project: Project) -> None:
        """
        填充模板数据
        
        Args:
            doc: Word文档对象
            project: 项目实体
        """
        # 准备替换数据
        replacements = {
            "{{project_name}}": project.name,
            "{{fiscal_year}}": project.fiscal_year,
            "{{audit_period}}": f"{project.fiscal_year}年度",
            "{{lead_auditor}}": f"主审人员ID: {project.lead_auditor_id}",
            "{{team_members}}": f"团队成员ID: {', '.join(map(str, project.team_members))}",
            "{{audit_content}}": project.description or "按照审计实施方案执行",
            "{{time_schedule}}": "按照审计实施方案时间安排执行",
            "{{issue_date}}": datetime.utcnow().strftime("%Y年%m月%d日")
        }
        
        # 替换段落中的占位符
        for paragraph in doc.paragraphs:
            for key, value in replacements.items():
                if key in paragraph.text:
                    paragraph.text = paragraph.text.replace(key, value)
        
        # 替换表格中的占位符
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for paragraph in cell.paragraphs:
                        for key, value in replacements.items():
                            if key in paragraph.text:
                                paragraph.text = paragraph.text.replace(key, value)
    
    def _generate_filename(self, project: Project) -> str:
        """
        生成文件名
        
        Args:
            project: 项目实体
            
        Returns:
            文件名
        """
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        safe_name = "".join(
            c for c in project.name if c.isalnum() or c in (' ', '-', '_')
        ).strip()
        
        return f"审计通知书_{safe_name}_{timestamp}.docx"
    
    async def regenerate(
        self,
        project: Project,
        output_dir: str = "output/notifications"
    ) -> Dict[str, Any]:
        """
        重新生成审计通知书
        
        Args:
            project: 项目实体
            output_dir: 输出目录
            
        Returns:
            生成结果
        """
        logger.info(f"重新生成审计通知书: {project.project_id}")
        return await self.generate(project, output_dir)
    
    def validate_template(self) -> bool:
        """
        验证模板是否存在且有效
        
        Returns:
            是否有效
        """
        if not self.template_file.exists():
            return False
        
        try:
            Document(str(self.template_file))
            return True
        except Exception:
            return False
    
    def get_template_info(self) -> Dict[str, Any]:
        """
        获取模板信息
        
        Returns:
            模板信息
        """
        return {
            "template_path": str(self.template_file),
            "exists": self.template_file.exists(),
            "valid": self.validate_template(),
            "template_dir": str(self.template_dir)
        }
