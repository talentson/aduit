"""
报告生成任务
"""

from celery import shared_task
from app.services.document_generator import AuditDocumentGenerator
from app.services.audit_report_generator import audit_report_generator
from app.core.logger import logger


@shared_task(name="generate_audit_report")
def generate_audit_report(report_data: dict, output_path: str, report_type: str):
    """
    生成审计报告
    
    Args:
        report_data: 报告数据
        output_path: 输出路径
        report_type: 报告类型
    
    Returns:
        生成结果
    """
    try:
        logger.info(f"开始生成审计报告: {report_type}")
        generator = AuditDocumentGenerator()
        result = generator.generate_audit_report(report_data, output_path)
        logger.info(f"审计报告生成完成: {output_path}")
        return result
    except Exception as e:
        logger.error(f"审计报告生成失败: {str(e)}")
        raise


@shared_task(name="generate_report_by_template")
def generate_report_by_template(project_name: str, audit_target: str, audit_period: str, report_template: str, output_path: str, evidence_data: dict = None, issues: list = None):
    """
    根据模板生成报告
    
    Args:
        project_name: 项目名称
        audit_target: 审计对象
        audit_period: 审计期间
        report_template: 报告模板
        output_path: 输出路径
        evidence_data: 证据数据
        issues: 问题列表
    
    Returns:
        生成结果
    """
    try:
        logger.info(f"开始根据模板生成报告: {report_template}")
        report_content = audit_report_generator.generate_report_by_template(
            project_name, audit_target, audit_period, report_template, evidence_data, issues
        )
        
        # 保存报告内容到文件
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(report_content)
        
        logger.info(f"模板报告生成完成: {output_path}")
        return output_path
    except Exception as e:
        logger.error(f"模板报告生成失败: {str(e)}")
        raise
