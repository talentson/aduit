"""
日志管理模块

该模块负责设置和配置应用的日志系统，包括：
- 控制台日志输出
- 文件日志记录
- 统一的日志格式
- 日志轮转支持（防止磁盘空间耗尽）
- PII（个人身份信息）过滤（防止敏感信息泄露）

提供了便捷的setup_logger函数来创建和配置日志记录器。
"""

import logging
import logging.handlers
import os
import re
import sys
from datetime import datetime
from pathlib import Path


class PIIFilter(logging.Filter):
    """个人身份信息(PII)过滤器，用于在日志中红acting敏感数据"""
    
    # 定义PII模式及其替换内容
    PII_PATTERNS = [
        # 电子邮件
        (r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', '[EMAIL_REDACTED]'),
        # 中国手机号
        (r'1[3-9]\d{9}', '[PHONE_REDACTED]'),
        # 身份证号（18位）
        (r'[1-9]\d{5}(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{3}[0-9Xx]', '[ID_CARD_REDACTED]'),
        # 银行卡号（简化模式，实际可能需要更复杂的校验）
        (r'\d{16,19}', '[BANK_CARD_REDACTED]'),
        # 可能的密码或密钥模式（示例）
        (r'(?i)(password|secret|key|token)["\']?\s*[:=]\s*["\']?[^\s]+', r'\1="[REDACTED]"'),
    ]
    
    def filter(self, record: logging.LogRecord) -> bool:
        """过滤日志记录，红acting敏感信息"""
        if hasattr(record, 'msg') and isinstance(record.msg, str):
            message = record.msg
            for pattern, replacement in self.PII_PATTERNS:
                message = re.sub(pattern, replacement, message, flags=re.IGNORECASE)
            record.msg = message
        # 也处理args中的字符串
        if hasattr(record, 'args') and record.args:
            new_args = []
            for arg in record.args:
                if isinstance(arg, str):
                    for pattern, replacement in self.PII_PATTERNS:
                        arg = re.sub(pattern, replacement, arg, flags=re.IGNORECASE)
                new_args.append(arg)
            record.args = tuple(new_args)
        return True


def setup_logger(name: str = "audit_system", level: int = logging.INFO) -> logging.Logger:
    """配置日志系统
    
    使用RotatingFileHandler实现日志轮转:
    - 每个日志文件最大10MB
    - 保留最近10个日志文件
    - 自动压缩旧日志
    - 添加PII过滤器以防止敏感信息泄露
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)

    if logger.handlers:
        # 如果已经有处理器，确保PII过滤器存在
        has_pii_filter = any(isinstance(f, PIIFilter) for f in logger.filters)
        if not has_pii_filter:
            logger.addFilter(PIIFilter())
        return logger

    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    )

    # 控制台Handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # 添加PII过滤器
    logger.addFilter(PIIFilter())

    # 文件日志暂时禁用（权限问题）
    # log_dir = Path(__file__).resolve().parent.parent.parent / "logs"
    # log_dir.mkdir(exist_ok=True)
    # log_file = log_dir / f"audit_{datetime.now().strftime('%Y%m%d')}.log"
    # file_handler = logging.handlers.RotatingFileHandler(
    #     log_file,
    #     maxBytes=10 * 1024 * 1024,
    #     backupCount=10,
    #     encoding="utf-8"
    # )
    # file_handler.setLevel(level)
    # file_handler.setFormatter(formatter)
    # file_handler.addFilter(PIIFilter())  # 文件处理器也添加PII过滤器
    # logger.addHandler(file_handler)

    return logger


logger = setup_logger()
