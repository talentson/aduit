"""
配置管理模块

该模块定义了应用的核心配置类，包括：
- 目录路径配置（上传、输出、日志）
- 文件上传限制和允许的文件扩展名
- 服务器设置
- 支持的文档类型
- 问题严重程度等级
- 问题分类
- 法规类型
- AI角色定义

提供了便捷的类方法来获取配置值和进行相关检查。
"""

import os
from pathlib import Path
from typing import Dict, List


class Config:
    BASE_DIR = Path(__file__).resolve().parent.parent

    DATA_DIR = BASE_DIR / "data"
    UPLOAD_DIR = BASE_DIR / "uploads"
    OUTPUT_DIR = BASE_DIR / "outputs"
    LOG_DIR = BASE_DIR / "logs"

    DATA_DIR.mkdir(exist_ok=True)
    UPLOAD_DIR.mkdir(exist_ok=True)
    OUTPUT_DIR.mkdir(exist_ok=True)
    LOG_DIR.mkdir(exist_ok=True)

    MAX_FILE_SIZE = 10 * 1024 * 1024
    ALLOWED_EXTENSIONS = [
        ".xlsx",
        ".xls",
        ".docx",
        ".doc",
        ".pdf",
        ".txt",
        ".jpg",
        ".jpeg",
        ".png",
        ".bmp",
        ".tiff",
        ".tif",
        ".gif",
        ".webp",
    ]

    SERVER_HOST = "0.0.0.0"
    SERVER_PORT = 4080

    SUPPORTED_DOC_TYPES = [
        "evidence",
        "working_paper",
        "decision",
        "transfer",
        "draft_report",
        "final_report",
        "notification",
        "implementation_plan",
        "work_plan",
        "economic_responsibility_notification",
        "natural_resources_notification",
        "special_survey_notification",
        "account_query_notice",
        "deposit_query_notice",
        "seal_notice",
        "economic_responsibility_report",
        "economic_responsibility_result_report",
        "natural_resources_opinion",
        "special_survey_report",
        "report_opinion_request",
        "economic_opinion_request",
        "punishment_decision",
        "hearing_notice",
        "hearing_letter",
        "task_list",
        "external_investigation_log",
        "issue_list",
        "commitment_letter",
        "hearing_record",
        "interview_record",
        "delivery_receipt",
        "issue_list_excel",
        "issue_list_economic_excel",
        "audit_issue_list",
        "economic_issue_list",
    ]

    SEVERITY_LEVELS = ["重大", "重要", "一般"]

    ISSUE_CATEGORIES = [
        "财务违规",
        "预算管理",
        "资产管理",
        "采购违规",
        "违反八项规定",
        "财务管理",
        "收入管理",
        "合同管理",
        "工程项目",
        "人事管理",
        "信息系统审计",
        "内部控制",
        "专项资金",
        "绩效审计",
        "税务审计",
        "环保审计",
        "扶贫审计",
        "社保审计",
    ]

    REGULATION_TYPES = ["法律", "行政法规", "部门规章", "党内法规"]

    AI_ROLES = ["team_leader", "main_auditor", "auditor", "financial_expert", "it_auditor"]

    @classmethod
    def get_upload_path(cls) -> Path:
        return cls.UPLOAD_DIR

    @classmethod
    def get_output_path(cls) -> Path:
        return cls.OUTPUT_DIR

    @classmethod
    def get_log_path(cls) -> Path:
        return cls.LOG_DIR

    @classmethod
    def is_allowed_extension(cls, ext: str) -> bool:
        return ext.lower() in cls.ALLOWED_EXTENSIONS

    @classmethod
    def get_doc_type_name(cls, doc_type: str) -> str:
        names = {
            "evidence": "审计取证单",
            "working_paper": "审计工作底稿",
            "decision": "审计决定书",
            "transfer": "审计移送处理书",
            "draft_report": "审计报告征求意见稿",
            "final_report": "审计报告",
            "notification": "审计通知书",
            "implementation_plan": "审计实施方案",
            "work_plan": "审计工作方案",
            "economic_responsibility_notification": "经济责任审计通知书",
            "natural_resources_notification": "自然资源资产离任审计通知书",
            "special_survey_notification": "专项审计调查通知书",
            "account_query_notice": "协助查询单位账户通知书",
            "deposit_query_notice": "协助查询单位个人存款通知书",
            "seal_notice": "封存通知书",
            "economic_responsibility_report": "经济责任审计报告",
            "economic_responsibility_result_report": "经济责任审计结果报告",
            "natural_resources_opinion": "自然资源资产离任审计意见",
            "special_survey_report": "专项审计调查报告",
            "report_opinion_request": "审计报告征求意见书",
            "economic_opinion_request": "经济责任审计意见征求意见书",
            "punishment_decision": "审计处罚决定书",
            "hearing_notice": "审计听证告知书",
            "hearing_letter": "审计听证会通知书",
            "task_list": "审计任务清单",
            "external_investigation_log": "外部调查台账",
            "issue_list": "未在审计报告中反映的问题清单",
            "commitment_letter": "被审计单位承诺书",
            "hearing_record": "审计听证笔录",
            "interview_record": "调查谈话笔录",
            "delivery_receipt": "审计文书送达回证",
            "issue_list_excel": "审计发现问题情况表",
            "issue_list_economic_excel": "审计发现问题情况表(经责)",
            "audit_issue_list": "审计发现问题清单",
            "economic_issue_list": "经济责任审计问题清单",
        }
        return names.get(doc_type, doc_type)

    # Celery配置
    CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
    CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/0")
    CELERY_WORKER_CONCURRENCY = int(os.getenv("CELERY_WORKER_CONCURRENCY", "4"))

    # 缓存配置
    CACHE_REDIS_URL = os.getenv("CACHE_REDIS_URL", "redis://localhost:6379/1")
    CACHE_L1_MAX_SIZE = int(os.getenv("CACHE_L1_MAX_SIZE", "1000"))
    CACHE_L1_TTL = int(os.getenv("CACHE_L1_TTL", "300"))
    CACHE_L2_TTL = int(os.getenv("CACHE_L2_TTL", "3600"))
    CACHE_KEY_PREFIX = os.getenv("CACHE_KEY_PREFIX", "audit_cache")
    CACHE_ENABLED = os.getenv("CACHE_ENABLED", "true").lower() == "true"

    # JWT配置
    SECRET_KEY = os.getenv("SECRET_KEY", "dev_secret_key_change_in_production")
    ALGORITHM = os.getenv("ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))


config = Config()

settings = config
