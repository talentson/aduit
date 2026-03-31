"""
AI分析任务
"""

from celery import shared_task
from app.services.audit_ai_assistant import audit_ai_assistant
from app.core.logger import logger


@shared_task(name="analyze_audit_issues")
def analyze_audit_issues(document_content: str, project_name: str, audit_target: str):
    """
    分析审计问题
    
    Args:
        document_content: 文档内容
        project_name: 项目名称
        audit_target: 审计对象
    
    Returns:
        分析结果
    """
    try:
        logger.info(f"开始分析审计问题: {project_name}")
        result = audit_ai_assistant.analyze(document_content, project_name, audit_target)
        logger.info(f"审计问题分析完成: {project_name}")
        return result
    except Exception as e:
        logger.error(f"审计问题分析失败: {str(e)}")
        raise


@shared_task(name="classify_audit_issues")
def classify_audit_issues(issues: list):
    """
    分类审计问题
    
    Args:
        issues: 问题列表
    
    Returns:
        分类结果
    """
    try:
        logger.info(f"开始分类审计问题: {len(issues)}个问题")
        result = audit_ai_assistant.classify_issues(issues)
        logger.info(f"审计问题分类完成")
        return result
    except Exception as e:
        logger.error(f"审计问题分类失败: {str(e)}")
        raise
