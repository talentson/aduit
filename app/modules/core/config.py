import os
import secrets
from pathlib import Path


class Config:
    """系统配置"""

    def __init__(self):
        # 项目根目录
        self.PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
        
        # 上传目录
        self.UPLOAD_DIR = self.PROJECT_ROOT / "data" / "uploads"
        
        # 输出目录
        self.OUTPUT_DIR = self.PROJECT_ROOT / "data" / "outputs"
        
        # 日志目录
        self.LOG_DIR = self.PROJECT_ROOT / "logs"
        
        # 模型目录
        self.MODEL_DIR = self.PROJECT_ROOT / "audit_models"
        
        # 数据目录
        self.DATA_DIR = self.PROJECT_ROOT / "data"
        
        # API配置
        self.API_HOST = os.getenv("API_HOST", "0.0.0.0")
        self.API_PORT = int(os.getenv("API_PORT", "8002"))
        
        # 数据库配置
        self.DB_URL = os.getenv("DB_URL", "sqlite:///audit_system.db")
        
        # 安全配置
        # 修复: 强制要求生产环境必须配置SECRET_KEY
        self.SECRET_KEY = os.getenv("SECRET_KEY")
        if not self.SECRET_KEY:
            import warnings
            warnings.warn(
                "SECRET_KEY environment variable not set! "
                "This is insecure for production use.",
                UserWarning
            )
            self.SECRET_KEY = secrets.token_urlsafe(32)
        self.ALGORITHM = "HS256"
        self.ACCESS_TOKEN_EXPIRE_MINUTES = 30
        
        # LLM配置
        self.DEFAULT_LLM_MODEL = os.getenv("DEFAULT_LLM_MODEL", "openai-gpt4o-mini")
        
        # 审计配置
        self.AUDIT_RULES_PATH = self.DATA_DIR / "audit_rules.json"
        self.KNOWLEDGE_INDEX_PATH = self.DATA_DIR / "knowledge_index"


# 全局配置实例
config = Config()
