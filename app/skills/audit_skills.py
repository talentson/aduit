"""
审计系统核心技能实现

提供文档分析、报告生成、知识查询、OCR识别、数据采集等核心技能。
"""

import re
from typing import Any, Dict, List, Optional

from app.skills.base import BaseSkill, SkillCategory, SkillContext, SkillPriority, SkillResult


class DocumentAnalysisSkill(BaseSkill):
    """
    文档分析技能

    分析审计文档，识别潜在问题。
    """

    name = "document_analysis"
    description = "分析审计文档，识别潜在问题"
    version = "1.0.0"
    priority = SkillPriority.HIGH
    category = SkillCategory.ANALYSIS
    keywords = ["分析", "审计", "问题", "文档", "检查", "识别"]
    patterns = [r"分析.*文档", r"检查.*问题", r"识别.*风险", r"审计.*分析"]

    def can_handle(self, context: SkillContext) -> bool:
        if context.documents:
            return True
        return super().can_handle(context)

    async def execute(self, context: SkillContext) -> SkillResult:
        from app.services.audit_analyzer_optimized import create_analyzer

        try:
            analyzer = create_analyzer()

            project_name = context.metadata.get("project_name", "未命名项目")
            audit_target = context.metadata.get("audit_target", "")
            audit_period = context.metadata.get("audit_period", "")

            result = analyzer.analyze(context.documents, project_name, audit_target, audit_period)

            issues = result.get("issues", [])
            issue_count = len(issues)

            severity_counts = {}
            for issue in issues:
                sev = issue.get("severity", "一般")
                severity_counts[sev] = severity_counts.get(sev, 0) + 1

            response = f"分析完成！共发现 {issue_count} 个审计问题：\n"
            for sev, count in severity_counts.items():
                response += f"- {sev}问题：{count}个\n"

            return SkillResult(
                success=True,
                response=response,
                data=result,
                actions=["view_report", "export_pdf", "export_excel"],
            )

        except Exception as e:
            return SkillResult(
                success=False, response=f"分析过程中发生错误: {str(e)}", error=str(e)
            )


class ReportGenerationSkill(BaseSkill):
    """
    报告生成技能

    生成各类审计报告。
    """

    name = "report_generation"
    description = "生成审计报告、取证单、工作底稿等文档"
    version = "1.0.0"
    priority = SkillPriority.HIGH
    category = SkillCategory.GENERATION
    keywords = ["报告", "生成", "取证单", "底稿", "文档"]
    patterns = [r"生成.*报告", r"创建.*文档", r"导出.*报告", r"制作.*取证单"]

    async def execute(self, context: SkillContext) -> SkillResult:
        from app.services.document_generator import document_manager
        from app.services.docx_report_generator import DocxReportGenerator as ReportGenerator

        try:
            doc_type = context.metadata.get("doc_type", "final_report")
            issues = context.metadata.get("issues", context.documents)

            if doc_type in ["evidence", "working_paper"]:
                result = await document_manager.generate_document(
                    doc_type=doc_type, data=issues[0] if issues else {}, output_format="docx"
                )
            else:
                generator = ReportGenerator()
                result = await generator.generate(
                    issues=issues, template=context.metadata.get("template", "standard")
                )

            return SkillResult(
                success=True,
                response=f"报告已生成: {result.get('file_path', '完成')}",
                data=result,
                actions=["download", "preview", "edit"],
            )

        except Exception as e:
            return SkillResult(
                success=False, response=f"生成报告时发生错误: {str(e)}", error=str(e)
            )


class KnowledgeQuerySkill(BaseSkill):
    """
    知识库查询技能

    查询审计法规知识库。
    """

    name = "knowledge_query"
    description = "查询审计法规知识库"
    version = "1.0.0"
    priority = SkillPriority.MEDIUM
    category = SkillCategory.QUERY
    keywords = ["法规", "规定", "条例", "查询", "搜索", "知识库"]
    patterns = [r"查询.*法规", r"搜索.*规定", r"查找.*条例", r"知识库.*搜索"]

    async def execute(self, context: SkillContext) -> SkillResult:
        from app.services.knowledge_base import AuditKnowledgeBase

        try:
            kb = AuditKnowledgeBase()
            query = context.query

            results = await kb.search(query, top_k=5)

            if not results:
                return SkillResult(
                    success=True,
                    response="未找到相关法规，请尝试其他关键词。",
                    suggestions=["财务违规", "预算管理", "资产管理"],
                )

            response = f"找到 {len(results)} 条相关法规：\n\n"
            for i, r in enumerate(results, 1):
                response += f"{i}. {r.get('title', '未知')}\n"
                response += f"   来源: {r.get('source', '未知')}\n\n"

            return SkillResult(
                success=True,
                response=response,
                data={"results": results},
                actions=["view_detail", "export"],
            )

        except Exception as e:
            return SkillResult(
                success=False, response=f"查询知识库时发生错误: {str(e)}", error=str(e)
            )


class OCRSkill(BaseSkill):
    """
    OCR识别技能

    识别图片和PDF中的文字。
    """

    name = "ocr_recognition"
    description = "识别图片和PDF中的文字"
    version = "1.0.0"
    priority = SkillPriority.MEDIUM
    category = SkillCategory.OCR
    keywords = ["识别", "OCR", "图片", "文字", "扫描"]
    patterns = [r"识别.*图片", r"OCR.*识别", r"提取.*文字", r"扫描.*文档"]

    def can_handle(self, context: SkillContext) -> bool:
        if context.metadata.get("file_type") in ["image", "pdf"]:
            return True
        return super().can_handle(context)

    async def execute(self, context: SkillContext) -> SkillResult:
        from app.services.legacy_audit import OCRProcessor

        try:
            ocr = OCRProcessor()

            if not ocr.is_available():
                return SkillResult(
                    success=False,
                    response="OCR功能不可用，请确保已安装Tesseract OCR。",
                    error="OCR不可用",
                )

            file_paths = context.metadata.get("file_paths", [])
            if not file_paths and context.documents:
                file_paths = [d.get("path") for d in context.documents if d.get("path")]

            results = []
            for file_path in file_paths:
                result = ocr.process_image(file_path)
                results.append(result)

            total_text = "\n".join(r.get("text", "") for r in results if r.get("success"))

            return SkillResult(
                success=True,
                response=f"OCR识别完成，共处理 {len(results)} 个文件。",
                data={"ocr_results": results, "text": total_text},
                actions=["view_text", "export_text"],
            )

        except Exception as e:
            return SkillResult(success=False, response=f"OCR识别时发生错误: {str(e)}", error=str(e))


class DataCollectionSkill(BaseSkill):
    """
    数据采集技能

    从各种数据源采集数据。
    """

    name = "data_collection"
    description = "从ERP、网络、文档等数据源采集数据"
    version = "1.0.0"
    priority = SkillPriority.MEDIUM
    category = SkillCategory.DATA_COLLECTION
    keywords = ["采集", "数据", "ERP", "导入", "同步"]
    patterns = [r"采集.*数据", r"导入.*ERP", r"同步.*数据", r"获取.*数据"]

    async def execute(self, context: SkillContext) -> SkillResult:
        from app.data_collection.manager import collection_manager, source_manager

        try:
            source_type = context.metadata.get("source_type", "document")
            config = context.metadata.get("config", {})

            import uuid

            from app.data_collection.manager import DataCollectionTask

            task = DataCollectionTask(
                task_id=str(uuid.uuid4()), source_type=source_type, config=config
            )

            collection_manager.add_task(task)

            return SkillResult(
                success=True,
                response=f"数据采集任务已创建: {task.task_id}",
                data={"task_id": task.task_id, "status": "pending"},
                actions=["check_status", "cancel"],
            )

        except Exception as e:
            return SkillResult(
                success=False, response=f"创建数据采集任务时发生错误: {str(e)}", error=str(e)
            )


class AuditNotificationSkill(BaseSkill):
    """
    审计通知技能

    发送审计通知和提醒。
    """

    name = "audit_notification"
    description = "发送审计通知和提醒"
    version = "1.0.0"
    priority = SkillPriority.LOW
    category = SkillCategory.NOTIFICATION
    keywords = ["通知", "提醒", "发送", "消息"]
    patterns = [r"发送.*通知", r"提醒.*审计", r"通知.*团队"]

    async def execute(self, context: SkillContext) -> SkillResult:
        try:
            channel = context.metadata.get("channel", "web")
            message = context.metadata.get("message", context.query)
            recipients = context.metadata.get("recipients", [])

            # 这里可以集成多通道发送逻辑
            # 目前返回模拟结果

            return SkillResult(
                success=True,
                response=f"通知已发送给 {len(recipients) if recipients else '所有'} 用户",
                data={"channel": channel, "recipients": recipients},
                actions=[],
            )

        except Exception as e:
            return SkillResult(
                success=False, response=f"发送通知时发生错误: {str(e)}", error=str(e)
            )
