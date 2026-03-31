import logging
import os
from pathlib import Path

from app.modules.core.config import config


# 确保日志目录存在
config.LOG_DIR.mkdir(exist_ok=True)

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(config.LOG_DIR / "audit_system.log"),
        logging.StreamHandler()
    ]
)

# 创建全局logger实例
logger = logging.getLogger("audit_system")

# 为不同模块创建子logger
def get_logger(name: str) -> logging.Logger:
    """获取指定名称的logger"""
    return logging.getLogger(f"audit_system.{name}")
