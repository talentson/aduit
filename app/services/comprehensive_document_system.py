import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional

from app.services.document_generator import AuditDocumentGenerator
from app.services.document_parser_optimized import OptimizedDocumentParser


class ComprehensiveDocumentSystem:
    """综合文档处理系统"""

    def __init__(self):
        self.parser = OptimizedDocumentParser(enable_ocr=True)
        self.generator = AuditDocumentGenerator()
        self._temp_dir = self._create_temp_dir()

    def _create_temp_dir(self) -> str:
        """创建临时目录"""
        temp_dir = os.path.join(os.getcwd(), "temp", f"doc_system_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
        os.makedirs(temp_dir, exist_ok=True)
        return temp_dir

    def process_documents(self, file_paths: List[str]) -> Dict[str, Any]:
        """处理上传的文档"""
        # 解析文档
        parsed_data = self.parser.parse_files(file_paths)
        
        # 生成审计证据表单
        evidence_forms = self._generate_evidence_forms(parsed_data, file_paths)
        
        # 生成审计工作底稿
        working_papers = self._generate_working_papers(evidence_forms)
        
        # 汇总工作底稿内容
        aggregated_content = self._aggregate_working_papers(working_papers)
        
        # 生成审计报告草稿
        draft_reports = self._generate_draft_reports(aggregated_content, evidence_forms)
        
        return {
            "parsed_data": parsed_data,
            "evidence_forms": evidence_forms,
            "working_papers": working_papers,
            "aggregated_content": aggregated_content,
            "draft_reports": draft_reports,
            "temp_dir": self._temp_dir
        }

    def _generate_evidence_forms(self, parsed_data: Dict[str, Any], original_files: List[str]) -> List[Dict[str, Any]]:
        """生成审计证据表单"""
        evidence_forms = []
        
        # 处理文档内容
        for doc in parsed_data.get("documents", []):
            form_data = self._extract_audit_content(doc)
            form_data["attachments"] = [os.path.basename(doc["file_path"])]
            form_data["original_file"] = doc["file_path"]
            
            # 生成证据表单文件
            output_path = os.path.join(self._temp_dir, f"evidence_form_{len(evidence_forms) + 1}.docx")
            self.generator.generate_audit_evidence(form_data, output_path)
            
            form_data["form_path"] = output_path
            evidence_forms.append(form_data)
        
        # 处理文本内容
        for text in parsed_data.get("texts", []):
            if text.get("source") == "ocr":
                form_data = self._extract_audit_content(text)
                form_data["attachments"] = [os.path.basename(text["file_path"])]
                form_data["original_file"] = text["file_path"]
                
                # 生成证据表单文件
                output_path = os.path.join(self._temp_dir, f"evidence_form_ocr_{len(evidence_forms) + 1}.docx")
                self.generator.generate_audit_evidence(form_data, output_path)
                
                form_data["form_path"] = output_path
                evidence_forms.append(form_data)
        
        # 处理表格数据
        for table in parsed_data.get("tables", []):
            form_data = self._extract_table_content(table)
            form_data["attachments"] = ["表格数据"]
            
            # 生成证据表单文件
            output_path = os.path.join(self._temp_dir, f"evidence_form_table_{len(evidence_forms) + 1}.docx")
            self.generator.generate_audit_evidence(form_data, output_path)
            
            form_data["form_path"] = output_path
            evidence_forms.append(form_data)
        
        # 复制原始文件到临时目录
        for file_path in original_files:
            dest_path = os.path.join(self._temp_dir, os.path.basename(file_path))
            shutil.copy2(file_path, dest_path)
        
        return evidence_forms

    def _extract_audit_content(self, content: Dict[str, Any]) -> Dict[str, Any]:
        """从内容中提取审计相关信息"""
        text = content.get("text", "")
        
        # 简单的关键词提取
        keywords = ["问题", "违规", "错误", "缺陷", "不足", "建议", "整改"]
        issues = []
        
        for keyword in keywords:
            if keyword in text:
                issues.append(f"发现{keyword}相关内容")
        
        return {
            "project_name": "审计项目",
            "audit_object": "被审计单位",
            "evidence_item": "审计证据",
            "evidence_time": datetime.now().strftime("%Y年%m月%d日"),
            "evidence_location": "审计现场",
            "evidence_method": "文档审查",
            "content": text[:500] + ("..." if len(text) > 500 else ""),
            "issues": issues
        }

    def _extract_table_content(self, table: Dict[str, Any]) -> Dict[str, Any]:
        """从表格中提取审计相关信息"""
        data = table.get("data", [])
        
        # 生成表格内容摘要
        content_lines = []
        for i, row in enumerate(data[:5]):  # 只取前5行
            content_lines.append(f"第{i+1}行: {row}")
        
        if len(data) > 5:
            content_lines.append(f"... 共{len(data)}行数据")
        
        return {
            "project_name": "审计项目",
            "audit_object": "被审计单位",
            "evidence_item": "表格数据证据",
            "evidence_time": datetime.now().strftime("%Y年%m月%d日"),
            "evidence_location": "审计现场",
            "evidence_method": "数据审查",
            "content": "\n".join(content_lines)
        }

    def _generate_working_papers(self, evidence_forms: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """生成审计工作底稿"""
        working_papers = []
        
        for i, form in enumerate(evidence_forms):
            paper_data = {
                "project_name": form.get("project_name", "审计项目"),
                "audit_object": form.get("audit_object", "被审计单位"),
                "audit_item": f"审计事项{i+1}",
                "auditor": "审计人员",
                "audit_time": datetime.now().strftime("%Y年%m月%d日"),
                "reviewer": "复核人员",
                "audit_process": "1. 收集证据\n2. 分析数据\n3. 形成结论",
                "findings": form.get("issues", []),
                "conclusion": "根据审计证据，发现相关问题",
                "attachments": form.get("attachments", [])
            }
            
            # 生成工作底稿文件
            output_path = os.path.join(self._temp_dir, f"working_paper_{i+1}.docx")
            self.generator.generate_audit_working_paper(paper_data, output_path)
            
            paper_data["paper_path"] = output_path
            working_papers.append(paper_data)
        
        return working_papers

    def _aggregate_working_papers(self, working_papers: List[Dict[str, Any]]) -> Dict[str, Any]:
        """汇总多个工作底稿内容"""
        all_findings = []
        all_attachments = []
        
        for paper in working_papers:
            all_findings.extend(paper.get("findings", []))
            all_attachments.extend(paper.get("attachments", []))
        
        # 去重
        all_findings = list(set(all_findings))
        all_attachments = list(set(all_attachments))
        
        return {
            "total_papers": len(working_papers),
            "total_findings": len(all_findings),
            "findings": all_findings,
            "attachments": all_attachments,
            "summary": f"共生成{len(working_papers)}份工作底稿，发现{len(all_findings)}个问题"
        }

    def _generate_draft_reports(self, aggregated_content: Dict[str, Any], evidence_forms: List[Dict[str, Any]]) -> Dict[str, Any]:
        """生成审计报告草稿"""
        # 生成审计报告草稿
        report_data = {
            "title": "审计报告",
            "subtitle": "草稿",
            "audit_time": datetime.now().strftime("%Y年%m月%d日"),
            "audit_object": "被审计单位",
            "audit_scope": "财务报表、内部控制等",
            "issues": [
                {
                    "title": finding,
                    "description": finding,
                    "severity": "一般",
                    "suggestion": "建议整改",
                    "evidence": ["相关证据表单"]
                }
                for finding in aggregated_content.get("findings", [])[:10]  # 只取前10个问题
            ],
            "conclusion": "根据审计工作，发现了一些需要整改的问题",
            "suggestions": ["加强内部控制", "完善管理制度", "提高财务核算水平"]
        }
        
        report_path = os.path.join(self._temp_dir, "audit_report_draft.docx")
        self.generator.generate_audit_report(report_data, report_path)
        
        # 生成审计报告征求意见稿
        opinion_data = {
            "unit_name": "被审计单位",
            "deadline": (datetime.now() + pd.Timedelta(days=10)).strftime("%Y年%m月%d日")
        }
        
        opinion_path = os.path.join(self._temp_dir, "audit_report_opinion_request.docx")
        self.generator.generate_report_opinion_request(opinion_data, opinion_path)
        
        return {
            "report_draft": report_path,
            "opinion_request": opinion_path,
            "report_data": report_data
        }

    def clean_up(self):
        """清理临时文件"""
        if os.path.exists(self._temp_dir):
            shutil.rmtree(self._temp_dir)


# 为了支持pd.Timedelta
try:
    import pandas as pd
except ImportError:
    # 如果没有pandas，使用datetime替代
    from datetime import timedelta
    
    def _generate_draft_reports(self, aggregated_content: Dict[str, Any], evidence_forms: List[Dict[str, Any]]) -> Dict[str, Any]:
        """生成审计报告草稿（无pandas版本）"""
        # 生成审计报告草稿
        report_data = {
            "title": "审计报告",
            "subtitle": "草稿",
            "audit_time": datetime.now().strftime("%Y年%m月%d日"),
            "audit_object": "被审计单位",
            "audit_scope": "财务报表、内部控制等",
            "issues": [
                {
                    "title": finding,
                    "description": finding,
                    "severity": "一般",
                    "suggestion": "建议整改",
                    "evidence": ["相关证据表单"]
                }
                for finding in aggregated_content.get("findings", [])[:10]  # 只取前10个问题
            ],
            "conclusion": "根据审计工作，发现了一些需要整改的问题",
            "suggestions": ["加强内部控制", "完善管理制度", "提高财务核算水平"]
        }
        
        report_path = os.path.join(self._temp_dir, "audit_report_draft.docx")
        self.generator.generate_audit_report(report_data, report_path)
        
        # 生成审计报告征求意见稿
        opinion_data = {
            "unit_name": "被审计单位",
            "deadline": (datetime.now() + timedelta(days=10)).strftime("%Y年%m月%d日")
        }
        
        opinion_path = os.path.join(self._temp_dir, "audit_report_opinion_request.docx")
        self.generator.generate_report_opinion_request(opinion_data, opinion_path)
        
        return {
            "report_draft": report_path,
            "opinion_request": opinion_path,
            "report_data": report_data
        }
    
    # 替换方法
    ComprehensiveDocumentSystem._generate_draft_reports = _generate_draft_reports
