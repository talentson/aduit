import hashlib
from app.core.logger import logger
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

# logger migrated to app.core.logger
class AccountType(Enum):
    CORPORATE = "对公账户"
    PERSONAL = "个人账户"
    UNKNOWN = "未知类型"


class TransactionType(Enum):
    TRANSFER_IN = "转入"
    TRANSFER_OUT = "转出"
    WITHDRAWAL = "取现"
    DEPOSIT = "存款"
    OTHER = "其他"


class TransactionPattern(Enum):
    REGULAR = "周期性交易"
    BATCH = "批量交易"
    LARGE_AMOUNT = "大额交易"
    ROUND_AMOUNT = "整数金额交易"
    SUSPICIOUS_KEYWORD = "可疑关键词交易"
    RELATED_PARTY = "关联方交易"
    FREQUENT_SMALL = "频繁小额交易"
    UNUSUAL_TIME = "异常时间交易"
    UNKNOWN = "未知模式"


@dataclass
class BankAccount:
    account_number: str
    account_name: str
    account_type: AccountType
    bank_name: str = ""
    opening_date: Optional[datetime] = None
    balance: float = 0.0
    account_id: str = field(init=False)

    def __post_init__(self):
        self.account_id = hashlib.md5(
            f"{self.account_number}{self.account_name}".encode()
        ).hexdigest()[:12]


@dataclass
class Transaction:
    transaction_id: str
    account_id: str
    transaction_date: datetime
    amount: float
    transaction_type: TransactionType
    counterparty_account: str
    counterparty_name: str
    transaction_summary: str
    balance_after: Optional[float] = None
    transaction_channel: str = ""
    voucher_number: str = ""
    pattern: TransactionPattern = TransactionPattern.UNKNOWN
    risk_score: float = 0.0


@dataclass
class FlowPath:
    path_id: str
    source_account: str
    target_account: str
    total_amount: float
    transaction_count: int
    path_nodes: List[str]
    transactions: List[Transaction]
    risk_level: str = "正常"
    risk_factors: List[str] = field(default_factory=list)
    pattern: Optional[TransactionPattern] = None


@dataclass
class TransactionPatternResult:
    pattern: TransactionPattern
    transactions: List[Transaction]
    confidence: float
    pattern_description: str
    recommendations: List[str]
