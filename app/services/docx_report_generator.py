"""
DOCX文档报告生成器
整合证据表单和工作底稿生成审计报告（Word格式）
"""

import os
from typing import Dict, Any, List, Optional
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.shared import Pt, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH

from app.adapters.llm_adapter import LLMAdapter
from app.core.logger import logger


class ReportGenerationError(Exception):
    """审计报告生成异常"""
    pass


class DocxReportGenerator:
    """DOCX文档报告生成器"""
    
    def __init__(
        self,
        llm_adapter: LLMAdapter,
        template_dir: str = "templates"
    ):
        """
        初始化审计报告生成器
        
        Args:
            llm_adapter: LLM适配器
            template_dir: 模板目录路径
        """
        self.llm_adapter = llm_adapter
        self.template_dir = Path(template_dir)
        self.template_file = self.template_dir / "report_template.docx"
    
    async def generate_report(
        self,
        project_id: str,
        evidences: List[Dict[str, Any]],
        workpapers: List[Dict[str, Any]],
        output_dir: str = "output/reports"
    ) -> Dict[str, Any]:
        """
        生成审计报告
        
        Args:
            project_id: 项目ID
            evidences: 证据表单列表
            workpapers: 工作底稿列表
            output_dir: 输出目录
            
        Returns:
            生成结果
        """
        logger.info(f"开始生成审计报告, 项目: {project_id}")
        
        try:
            # 确保输出目录存在
            output_path = Path(output_dir)
            output_path.mkdir(parents=True, exist_ok=True)
            
            # 1. 整合数据
            integrated_data = self._integrate_data(evidences, workpapers)
            
            # 2. 调用LLM生成报告内容
            report_content = await self._generate_content_with_llm(integrated_data)
            
            # 3. 生成问题清单
            issue_list = self._generate_issue_list(evidences)
            
            # 4. 加载模板并填充
            template = await self._load_template()
            self._fill_template(template, report_content, issue_list)
            
            # 5. 生成文件名
            filename = self._generate_filename(project_id)
            output_file = output_path / filename
            
            # 6. 保存文档
            template.save(str(output_file))
            
            logger.info(f"审计报告生成成功: {output_file}")
            
            return {
                "success": True,
                "file_path": str(output_file),
                "filename": filename,
                "report_content": report_content,
                "issue_list": issue_list,
                "generated_at": datetime.utcnow().isoformat()
            }
        
        except Exception as e:
            logger.error(f"生成审计报告失败: {e}")
            raise ReportGenerationError(f"生成审计报告失败: {e}")
    
    def _integrate_data(
        self,
        evidences: List[Dict[str, Any]],
        workpapers: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        整合证据和工作底稿数据
        
        Args:
            evidences: 证据列表
            workpapers: 工作底稿列表
            
        Returns:
            整合后的数据
        """
        # 提取所有问题
        all_issues = []
        for evidence in evidences:
            all_issues.append({
                "title": evidence.get("evidence_title", ""),
                "content": evidence.get("evidence_content", ""),
                "type": evidence.get("issue_type", ""),
                "severity": evidence.get("severity", "")
            })
        
        # 提取所有结论
        all_conclusions = []
        for workpaper in workpapers:
            all_conclusions.append({
                "title": workpaper.get("title", ""),
                "conclusion": workpaper.get("conclusion", "")
            })
        
        return {
            "issues": all_issues,
            "conclusions": all_conclusions,
            "evidence_count": len(evidences),
            "workpaper_count": len(workpapers)
        }
    
    async def _generate_content_with_llm(
        self,
        integrated_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        使用LLM生成报告内容
        
        Args:
            integrated_data: 整合的数据
            
        Returns:
            报告内容
        """
        # 构建提示词
        prompt = f"""
请根据以下审计证据和工作底稿生成审计报告:

审计证据数量: {integrated_data['evidence_count']}
工作底稿数量: {integrated_data['workpaper_count']}

发现的问题:
{self._format_issues(integrated_data['issues'])}

审计结论:
{self._format_conclusions(integrated_data['conclusions'])}

请生成包含以下内容的审计报告:
1. 审计概述
2. 审计发现
3. 问题分析
4. 审计结论
5. 整改建议

请以JSON格式返回结果。
"""
        
        try:
            response = await self.llm_adapter.client.generate(
                prompt=prompt,
                temperature=0.7,
                max_tokens=4000
            )
            
            # 解析响应
            import json
            if "{" in response and "}" in response:
                try:
                    return json.loads(response)
                except:
                    pass
            
            return {"content": response}
        
        except Exception as e:
            logger.error(f"LLM生成报告内容失败: {e}")
            return {
                "content": "报告内容生成失败,请手动编辑",
                "overview": "",
                "findings": [],
                "conclusions": [],
                "recommendations": []
            }
    
    def _format_issues(self, issues: List[Dict[str, Any]]) -> str:
        """格式化问题列表"""
        lines = []
        for i, issue in enumerate(issues, 1):
            lines.append(f"{i}. {issue.get('title', '')} ({issue.get('severity', '')})")
            if issue.get('content'):
                lines.append(f"   {issue['content']}")
        return "\n".join(lines)
    
    def _format_conclusions(self, conclusions: List[Dict[str, Any]]) -> str:
        """格式化结论列表"""
        lines = []
        for i, conclusion in enumerate(conclusions, 1):
            lines.append(f"{i}. {conclusion.get('title', '')}")
            if conclusion.get('conclusion'):
                lines.append(f"   {conclusion['conclusion']}")
        return "\n".join(lines)
    
    def _generate_issue_list(
        self,
        evidences: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        生成问题清单
        
        Args:
            evidences: 证据列表
            
        Returns:
            问题清单
        """
        issue_list = []
        
        for evidence in evidences:
            issue_list.append({
                "issue_code": f"ISSUE-{len(issue_list) + 1:03d}",
                "title": evidence.get("evidence_title", ""),
                "description": evidence.get("evidence_content", ""),
                "severity": evidence.get("severity", "medium"),
                "category": evidence.get("issue_type", "general"),
                "evidence_id": evidence.get("evidence_id", ""),
                "status": "待整改"
            })
        
        return issue_list
    
    async def _load_template(self) -> Document:
        """加载模板"""
        if not self.template_file.exists():
            logger.warning(f"模板文件不存在: {self.template_file}, 使用默认模板")
            return self._create_default_template()
        
        try:
            return Document(str(self.template_file))
        except Exception as e:
            logger.error(f"加载模板失败: {e}")
            return self._create_default_template()
    
    def _create_default_template(self) -> Document:
        """创建默认模板"""
        doc = Document()
        
        # 标题
        title = doc.add_heading("审计报告", level=0)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER
        
        # 基本信息
        doc.add_heading("一、审计概述", level=1)
        doc.add_paragraph("{{overview}}")
        doc.add_paragraph()
        
        # 审计发现
        doc.add_heading("二、审计发现", level=1)
        doc.add_paragraph("{{findings}}")
        doc.add_paragraph()
        
        # 问题分析
        doc.add_heading("三、问题分析", level=1)
        doc.add_paragraph("{{analysis}}")
        doc.add_paragraph()
        
        # 审计结论
        doc.add_heading("四、审计结论", level=1)
        doc.add_paragraph("{{conclusions}}")
        doc.add_paragraph()
        
        # 整改建议
        doc.add_heading("五、整改建议", level=1)
        doc.add_paragraph("{{recommendations}}")
        doc.add_paragraph()
        
        # 问题清单
        doc.add_heading("六、问题清单", level=1)
        doc.add_paragraph("{{issue_list}}")
        
        return doc
    
    def _fill_template(
        self,
        doc: Document,
        report_content: Dict[str, Any],
        issue_list: List[Dict[str, Any]]
    ) -> None:
        """填充模板"""
        replacements = {
            "{{overview}}": report_content.get("overview", report_content.get("content", "")),
            "{{findings}}": self._format_findings(report_content.get("findings", [])),
            "{{analysis}}": report_content.get("analysis", ""),
            "{{conclusions}}": self._format_conclusions_text(report_content.get("conclusions", [])),
            "{{recommendations}}": self._format_recommendations(report_content.get("recommendations", [])),
            "{{issue_list}}": self._format_issue_list(issue_list)
        }
        
        for paragraph in doc.paragraphs:
            for key, value in replacements.items():
                if key in paragraph.text:
                    paragraph.text = paragraph.text.replace(key, value)
    
    def _format_findings(self, findings: List[Any]) -> str:
        """格式化发现"""
        if not findings:
            return "无"
        
        if isinstance(findings, list):
            lines = []
            for i, finding in enumerate(findings, 1):
                if isinstance(finding, dict):
                    lines.append(f"{i}. {finding.get('title', finding)}")
                else:
                    lines.append(f"{i}. {finding}")
            return "\n".join(lines)
        
        return str(findings)
    
    def _format_conclusions_text(self, conclusions: List[Any]) -> str:
        """格式化结论文本"""
        if not conclusions:
            return "详见审计结论"
        
        if isinstance(conclusions, list):
            lines = []
            for i, conclusion in enumerate(conclusions, 1):
                if isinstance(conclusion, dict):
                    lines.append(f"{i}. {conclusion.get('title', conclusion)}")
                else:
                    lines.append(f"{i}. {conclusion}")
            return "\n".join(lines)
        
        return str(conclusions)
    
    def _format_recommendations(self, recommendations: List[Any]) -> str:
        """格式化建议"""
        if not recommendations:
            return "无"
        
        if isinstance(recommendations, list):
            lines = []
            for i, rec in enumerate(recommendations, 1):
                lines.append(f"{i}. {rec}")
            return "\n".join(lines)
        
        return str(recommendations)
    
    def _format_issue_list(self, issue_list: List[Dict[str, Any]]) -> str:
        """格式化问题清单"""
        if not issue_list:
            return "无问题"
        
        lines = []
        for issue in issue_list:
            lines.append(f"{issue.get('issue_code', '')}: {issue.get('title', '')} ({issue.get('severity', '')})")
        
        return "\n".join(lines)
    
    def _generate_filename(self, project_id: str) -> str:
        """生成文件名"""
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        return f"审计报告_{project_id}_{timestamp}.docx"
