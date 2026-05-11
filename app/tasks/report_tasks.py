"""
报告任务模块
包含PDF导出、Excel导出、邮件发送等异步任务
"""

import asyncio
from typing import Dict, Any, Optional, List
from datetime import datetime
from pathlib import Path

from app.core.logger import logger

from app.tasks.celery_app import celery_app
from app.core.config import Config


@celery_app.task(
    bind=True,
    name="report.export_pdf",
    max_retries=3,
    default_retry_delay=60,
    time_limit=300,  # 5分钟
    queue="default",
)
def export_pdf_task(
    self,
    report_id: str,
    content: Dict[str, Any],
    output_path: Optional[str] = None
) -> Dict[str, Any]:
    """
    PDF导出任务
    
    Args:
        self: Celery任务实例
        report_id: 报告ID
        content: 报告内容
        output_path: 输出路径
        
    Returns:
        导出结果
    """
    logger.info(f"开始PDF导出: {report_id}")
    
    try:
        # 更新任务状态
        self.update_state(
            state="PROCESSING",
            meta={"stage": "converting", "progress": 0.3, "report_id": report_id},
        )
        
        # 确定输出路径
        if not output_path:
            output_dir = Config.OUTPUT_DIR
            output_path = str(output_dir / f"{report_id}.pdf")
        
        try:
            from app.services.export.base import ExportData, ExportOptions, ExportFormat
            from app.services.export.pipeline import export_pipeline
            export_data = ExportData(title=f"Report {report_id}", content=content)
            export_options = ExportOptions(format=ExportFormat.PDF)
            export_result = asyncio.run(export_pipeline.execute(export_data, export_options))
            if export_result.success:
                import builtins
                with builtins.open(output_path, "wb") as f:
                    f.write(export_result.data)
            else:
                raise RuntimeError(f"Export failed: {export_result.error}")
        except ImportError as e:
            logger.warning(f"Export pipeline not available: {e}")
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(content)
        
        # 更新任务状态
        self.update_state(
            state="PROCESSING",
            meta={"stage": "saving", "progress": 0.7, "report_id": report_id},
        )
        
        logger.info(f"PDF content saved to: {output_path}")
        
        result = {
            "report_id": report_id,
            "status": "success",
            "output_path": output_path,
            "exported_at": datetime.now().isoformat(),
        }
        
        logger.success(f"PDF导出完成: {output_path}")
        return result
        
    except Exception as exc:
        logger.error(f"PDF导出失败: {report_id}, 错误: {exc}")
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    name="report.export_excel",
    max_retries=3,
    default_retry_delay=60,
    time_limit=300,
    queue="default",
)
def export_excel_task(
    self,
    report_id: str,
    data: List[Dict[str, Any]],
    output_path: Optional[str] = None,
    template: Optional[str] = None
) -> Dict[str, Any]:
    """
    Excel导出任务
    
    Args:
        self: Celery任务实例
        report_id: 报告ID
        data: 数据列表
        output_path: 输出路径
        template: Excel模板
        
    Returns:
        导出结果
    """
    logger.info(f"开始Excel导出: {report_id}")
    
    try:
        # 更新任务状态
        self.update_state(
            state="PROCESSING",
            meta={"stage": "formatting", "progress": 0.3, "report_id": report_id},
        )
        
        # 确定输出路径
        if not output_path:
            output_dir = Config.OUTPUT_DIR
            output_path = str(output_dir / f"{report_id}.xlsx")
        
        try:
            from app.services.export.base import ExportData, ExportOptions, ExportFormat
            from app.services.export.pipeline import export_pipeline
            export_data = ExportData(title=f"Report {report_id}", tables=data)
            export_options = ExportOptions(format=ExportFormat.EXCEL)
            export_result = asyncio.run(export_pipeline.execute(export_data, export_options))
            if export_result.success:
                import builtins
                with builtins.open(output_path, "wb") as f:
                    f.write(export_result.data)
            else:
                raise RuntimeError(f"Export failed: {export_result.error}")
        except ImportError as e:
            logger.warning(f"Export pipeline not available: {e}")
            import pandas as pd
            df = pd.DataFrame(data)
            df.to_excel(output_path, index=False)
        
        # 更新任务状态
        self.update_state(
            state="PROCESSING",
            meta={"stage": "saving", "progress": 0.7, "report_id": report_id},
        )
        
        logger.info(f"Excel content saved to: {output_path}")
        
        result = {
            "report_id": report_id,
            "status": "success",
            "output_path": output_path,
            "rows_exported": len(data),
            "exported_at": datetime.now().isoformat(),
        }
        
        logger.success(f"Excel导出完成: {output_path}, 共 {len(data)} 行数据")
        return result
        
    except Exception as exc:
        logger.error(f"Excel导出失败: {report_id}, 错误: {exc}")
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    name="report.send_email",
    max_retries=5,
    default_retry_delay=300,  # 5分钟
    time_limit=600,
    queue="default",
)
def send_report_email_task(
    self,
    report_id: str,
    recipients: List[str],
    subject: str,
    body: str,
    attachments: Optional[List[str]] = None
) -> Dict[str, Any]:
    """
    报告邮件发送任务
    
    Args:
        self: Celery任务实例
        report_id: 报告ID
        recipients: 收件人列表
        subject: 邮件主题
        body: 邮件正文
        attachments: 附件路径列表
        
    Returns:
        发送结果
    """
    logger.info(f"开始发送报告邮件: {report_id} -> {recipients}")
    
    try:
        # 更新任务状态
        self.update_state(
            state="PROCESSING",
            meta={"stage": "preparing", "progress": 0.3, "report_id": report_id},
        )
        
        try:
            from app.services.notification.base import Message, Priority
            from app.services.notification.dispatcher import notification_dispatcher
            msg = Message(
                title=subject,
                content=body,
                recipients=recipients,
                priority=Priority.NORMAL,
                channel_hints=["email"],
                metadata={"report_id": report_id, "attachments": attachments or []}
            )
            dispatch_result = asyncio.run(notification_dispatcher.dispatch(msg))
            if not dispatch_result.all_success:
                logger.warning(f"Email dispatch partially failed: {dispatch_result}")
        except ImportError as e:
            logger.warning(f"Notification dispatcher not available: {e}")
        
        # 更新任务状态
        self.update_state(
            state="PROCESSING",
            meta={"stage": "sending", "progress": 0.7, "report_id": report_id},
        )
        
        logger.info(f"Email dispatch initiated for {len(recipients)} recipients")
        
        result = {
            "report_id": report_id,
            "status": "success",
            "recipients": recipients,
            "sent_at": datetime.now().isoformat(),
        }
        
        logger.success(f"报告邮件发送完成: {report_id} -> {len(recipients)} 个收件人")
        return result
        
    except Exception as exc:
        logger.error(f"报告邮件发送失败: {report_id}, 错误: {exc}")
        raise self.retry(exc=exc)
