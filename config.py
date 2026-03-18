"""
项目配置文件
"""

import os
from pathlib import Path

# 项目根目录
BASE_DIR = Path(__file__).resolve().parent

# 上传和输出目录
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"

# 确保目录存在
UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

# 服务器配置
SERVER_HOST = os.getenv("SERVER_HOST", "127.0.0.1")
SERVER_PORT = int(os.getenv("SERVER_PORT", "8000"))

# 应用配置
APP_TITLE = "审计问题智能分析系统"
APP_DESCRIPTION = "自动查找审计问题，生成审计文书"

# 支持的文件格式
SUPPORTED_FILES = [
    ".xlsx", ".xls", ".docx", ".doc", ".pdf", ".txt"
]

# 审计规则配置
AUDIT_RULES = [
    {
        "id": "R001",
        "category": "财务违规",
        "keywords": ["虚列支出", "套取资金", "虚报冒领", "骗取财政"],
        "severity": "重大",
        "regulations": ["《财政违法行为处罚处分条例》第六条"],
        "suggestion": "追回违规资金，依法依规处理"
    },
    {
        "id": "R002",
        "category": "预算管理",
        "keywords": ["超预算", "无预算", "预算调整未经批准"],
        "severity": "重要",
        "regulations": ["《预算法》第五十七条", "《部门预算管理暂行办法》"],
        "suggestion": "规范预算编制和调整程序"
    },
    {
        "id": "R003",
        "category": "资产管理",
        "keywords": ["资产闲置", "资产流失", "未入账", "账实不符"],
        "severity": "重要",
        "regulations": ["《行政事业单位国有资产管理条例》"],
        "suggestion": "加强资产管理，确保账实相符"
    },
    {
        "id": "R004",
        "category": "采购违规",
        "keywords": ["未招标", "围标", "串标", "拆分项目规避招标"],
        "severity": "重大",
        "regulations": ["《政府采购法》第七条", "《招标投标法》第三条"],
        "suggestion": "严格执行招标投标程序"
    },
    {
        "id": "R005",
        "category": "违反八项规定",
        "keywords": ["违规发放津补贴", "违规吃喝", "公款旅游", "超标接待"],
        "severity": "重大",
        "regulations": ["《中央八项规定精神及实施细则》"],
        "suggestion": "清退违规费用，追究相关责任"
    }
]

# 日志配置
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOG_FILE = BASE_DIR / "audit_system.log"

# API配置
API_PREFIX = "/api"

# 知识库配置
KNOWLEDGE_BASE_PATH = BASE_DIR / "knowledge_base"
KNOWLEDGE_BASE_PATH.mkdir(exist_ok=True)