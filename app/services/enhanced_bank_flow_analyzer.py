"""
增强版银行流水分析器
添加交易模式识别、异常交易检测、数据可视化分析及自定义报表生成功能
"""

import hashlib
import json
from app.core.logger import logger
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd
import seaborn as sns
from scipy import stats
from sklearn.cluster import DBSCAN
from sklearn.preprocessing import StandardScaler

# logger migrated to app.core.logger
class AccountType(Enum):
    """账户类型枚举"""

    CORPORATE = "对公账户"  # 对公账户
    PERSONAL = "个人账户"  # 个人账户
    UNKNOWN = "未知类型"  # 未知类型


class TransactionType(Enum):
    """交易类型枚举"""

    TRANSFER_IN = "转入"
    TRANSFER_OUT = "转出"
    WITHDRAWAL = "取现"
    DEPOSIT = "存款"
    OTHER = "其他"


class TransactionPattern(Enum):
    """交易模式枚举"""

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
    """银行账户信息"""

    account_number: str
    account_name: str
    account_type: AccountType
    bank_name: str = ""
    opening_date: Optional[datetime] = None
    balance: float = 0.0
    account_id: str = field(init=False)

    def __post_init__(self):
        # 生成账户唯一标识
        self.account_id = hashlib.md5(
            f"{self.account_number}{self.account_name}".encode()
        ).hexdigest()[:12]


@dataclass
class Transaction:
    """交易记录"""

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
    """资金流向路径"""

    path_id: str
    source_account: str
    target_account: str
    total_amount: float
    transaction_count: int
    path_nodes: List[str]  # 路径上的账户节点
    transactions: List[Transaction]
    risk_level: str = "正常"  # 正常/关注/可疑/高风险
    risk_factors: List[str] = field(default_factory=list)
    pattern: Optional[TransactionPattern] = None


@dataclass
class TransactionPatternResult:
    """交易模式识别结果"""

    pattern: TransactionPattern
    transactions: List[Transaction]
    confidence: float
    pattern_description: str
    recommendations: List[str]


class EnhancedBankFlowAnalyzer:
    """增强版银行流水分析器"""

    def __init__(self):
        self.accounts: Dict[str, BankAccount] = {}
        self.transactions: List[Transaction] = []
        self.flow_graph = nx.DiGraph()
        self.risk_rules = self._init_default_risk_rules()
        self.pattern_recognizers = self._init_pattern_recognizers()

    def _init_default_risk_rules(self) -> Dict[str, Any]:
        """初始化默认风险规则"""
        return {
            "large_personal_transfer": {
                "name": "大额转账至个人账户",
                "threshold": 50000,  # 5万元阈值
                "description": "单笔转账至个人账户金额超过设定阈值",
            },
            "frequent_small_transfers": {
                "name": "频繁小额转出",
                "amount_threshold": 10000,  # 1万元以下
                "frequency_threshold": 5,  # 5次以上
                "time_window": 30,  # 30天内
                "description": "短期内频繁向同一账户转出小额资金",
            },
            "round_amount_transfers": {
                "name": "整数金额转账",
                "patterns": [r"^\d+0000$", r"^\d+000$", r"^\d+00$"],
                "description": "转账金额为整数万、整数千等，可能存在异常",
            },
            "suspicious_keywords": {
                "name": "可疑摘要关键词",
                "keywords": ["备用金", "奖金", "好处费", "咨询费", "劳务费", "借款", "还款"],
                "description": "交易摘要中包含可疑关键词",
            },
            "related_party_transactions": {
                "name": "关联方交易",
                "description": "与关联企业或个人之间的资金往来",
            },
            "unusual_time_transactions": {
                "name": "异常时间交易",
                "time_ranges": [(0, 6), (22, 24)],  # 凌晨和深夜
                "description": "在异常时间发生的交易",
            },
        }

    def _init_pattern_recognizers(self) -> Dict[TransactionPattern, callable]:
        """初始化模式识别器"""
        return {
            TransactionPattern.REGULAR: self._recognize_regular_pattern,
            TransactionPattern.BATCH: self._recognize_batch_pattern,
            TransactionPattern.LARGE_AMOUNT: self._recognize_large_amount_pattern,
            TransactionPattern.ROUND_AMOUNT: self._recognize_round_amount_pattern,
            TransactionPattern.SUSPICIOUS_KEYWORD: self._recognize_suspicious_keyword_pattern,
            TransactionPattern.RELATED_PARTY: self._recognize_related_party_pattern,
            TransactionPattern.FREQUENT_SMALL: self._recognize_frequent_small_pattern,
            TransactionPattern.UNUSUAL_TIME: self._recognize_unusual_time_pattern,
        }

    def import_bank_statements(self, file_paths: List[str]) -> Dict[str, Any]:
        """
        导入银行流水文件

        Args:
            file_paths: 银行流水文件路径列表

        Returns:
            导入结果统计信息
        """
        logger.info(f"开始导入 {len(file_paths)} 个银行流水文件")

        imported_count = 0
        error_count = 0
        account_stats = defaultdict(int)

        for file_path in file_paths:
            try:
                transactions = self._parse_bank_statement(file_path)
                self.transactions.extend(transactions)

                # 统计账户信息
                for trans in transactions:
                    account_stats[trans.account_id] += 1

                imported_count += 1
                logger.info(f"成功导入文件: {file_path}")

            except Exception as e:
                logger.error(f"导入文件失败 {file_path}: {e}")
                error_count += 1

        # 更新账户信息
        self._update_account_info()

        result = {
            "imported_files": imported_count,
            "failed_files": error_count,
            "total_transactions": len(self.transactions),
            "account_count": len(self.accounts),
            "account_transaction_stats": dict(account_stats),
        }

        logger.info(f"导入完成: {result}")
        return result

    def _parse_bank_statement(self, file_path: str) -> List[Transaction]:
        """
        解析单个银行流水文件

        Args:
            file_path: 文件路径

        Returns:
            交易记录列表
        """
        # 根据文件扩展名选择解析方法
        if file_path.endswith(".csv"):
            df = pd.read_csv(file_path, encoding="utf-8")
        elif file_path.endswith((".xlsx", ".xls")):
            df = pd.read_excel(file_path)
        else:
            raise ValueError(f"不支持的文件格式: {file_path}")

        transactions = []

        # 识别关键字段（支持多种银行格式）
        field_mapping = self._identify_field_mapping(df.columns.tolist())

        for _, row in df.iterrows():
            try:
                # 提取交易信息
                transaction = self._extract_transaction_info(row, field_mapping)
                if transaction:
                    transactions.append(transaction)
            except Exception as e:
                logger.warning(f"解析交易记录失败: {e}")
                continue

        return transactions

    def _identify_field_mapping(self, columns: List[str]) -> Dict[str, str]:
        """
        识别字段映射关系

        Args:
            columns: 文件列名列表

        Returns:
            字段映射字典
        """
        # 常见字段名映射
        field_patterns = {
            "account_number": ["账号", "账户", "account", "acct"],
            "account_name": ["户名", "账户名称", "name"],
            "transaction_date": ["交易日期", "日期", "date", "time"],
            "amount": ["金额", "发生额", "amount", "money"],
            "counterparty_account": ["对方账号", "对手账号", "对方账户"],
            "counterparty_name": ["对方户名", "对手户名", "对方姓名"],
            "transaction_summary": ["摘要", "用途", "summary", "remark"],
            "balance_after": ["余额", "账户余额", "balance"],
            "transaction_channel": ["渠道", "交易渠道", "channel"],
            "voucher_number": ["凭证号", "单号", "voucher", "number"],
        }

        mapping = {}
        column_lower = [col.lower() for col in columns]

        for standard_field, patterns in field_patterns.items():
            for pattern in patterns:
                for i, col in enumerate(column_lower):
                    if pattern in col:
                        mapping[standard_field] = columns[i]
                        break
                if standard_field in mapping:
                    break

        return mapping

    def _extract_transaction_info(
        self, row: pd.Series, field_mapping: Dict[str, str]
    ) -> Optional[Transaction]:
        """
        从数据行中提取交易信息

        Args:
            row: 数据行
            field_mapping: 字段映射

        Returns:
            交易对象或None
        """
        try:
            # 提取必要字段
            account_number = str(row[field_mapping.get("account_number", "")])
            account_name = str(row[field_mapping.get("account_name", "")])
            transaction_date = self._parse_date(row[field_mapping.get("transaction_date", "")])
            amount = float(row[field_mapping.get("amount", "")])

            # 判断账户类型
            account_type = self._classify_account_type(account_number, account_name)

            # 创建账户（如果不存在）
            account = BankAccount(
                account_number=account_number, account_name=account_name, account_type=account_type
            )

            if account.account_id not in self.accounts:
                self.accounts[account.account_id] = account

            # 创建交易记录
            transaction = Transaction(
                transaction_id=hashlib.md5(
                    f"{account_number}{transaction_date}{amount}".encode()
                ).hexdigest()[:16],
                account_id=account.account_id,
                transaction_date=transaction_date,
                amount=abs(amount),
                transaction_type=self._classify_transaction_type(amount),
                counterparty_account=str(
                    row.get(field_mapping.get("counterparty_account", ""), "")
                ),
                counterparty_name=str(row.get(field_mapping.get("counterparty_name", ""), "")),
                transaction_summary=str(row.get(field_mapping.get("transaction_summary", ""), "")),
                balance_after=row.get(field_mapping.get("balance_after", None)),
                transaction_channel=str(row.get(field_mapping.get("transaction_channel", ""), "")),
                voucher_number=str(row.get(field_mapping.get("voucher_number", ""), "")),
            )

            return transaction

        except Exception as e:
            logger.error(f"提取交易信息失败: {e}")
            return None

    def _classify_account_type(self, account_number: str, account_name: str) -> AccountType:
        """
        分类账户类型

        Args:
            account_number: 账号
            account_name: 户名

        Returns:
            账户类型
        """
        # 对公账户特征：通常是公司名称，不含"个人"字样
        personal_indicators = ["个人", "私人", "本人", "个人账户"]
        corporate_indicators = ["公司", "企业", "有限", "股份", "集团", "事务所", "中心"]

        account_name_lower = account_name.lower()

        # 检查个人标识
        if any(indicator in account_name_lower for indicator in personal_indicators):
            return AccountType.PERSONAL

        # 检查对公标识
        if any(indicator in account_name_lower for indicator in corporate_indicators):
            return AccountType.CORPORATE

        # 根据账号长度判断（个人账户通常较短）
        if len(account_number) < 15:
            return AccountType.PERSONAL

        return AccountType.UNKNOWN

    def _classify_transaction_type(self, amount: float) -> TransactionType:
        """
        分类交易类型

        Args:
            amount: 交易金额

        Returns:
            交易类型
        """
        if amount > 0:
            return TransactionType.TRANSFER_IN
        elif amount < 0:
            return TransactionType.TRANSFER_OUT
        else:
            return TransactionType.OTHER

    def _parse_date(self, date_value) -> datetime:
        """
        解析日期

        Args:
            date_value: 日期值

        Returns:
            datetime对象
        """
        if isinstance(date_value, datetime):
            return date_value

        if isinstance(date_value, str):
            # 尝试多种日期格式
            date_formats = [
                "%Y-%m-%d",
                "%Y/%m/%d",
                "%Y.%m.%d",
                "%Y年%m月%d日",
                "%Y-%m-%d %H:%M:%S",
                "%Y/%m/%d %H:%M:%S",
            ]
            for fmt in date_formats:
                try:
                    return datetime.strptime(date_value, fmt)
                except ValueError:
                    continue

        # 如果都失败，返回当前时间
        return datetime.now()

    def _update_account_info(self):
        """更新账户信息"""
        # 根据交易记录更新账户余额等信息
        for transaction in self.transactions:
            account = self.accounts.get(transaction.account_id)
            if account and transaction.balance_after is not None:
                account.balance = transaction.balance_after

    def build_flow_network(self) -> nx.DiGraph:
        """
        构建资金流向网络图

        Returns:
            NetworkX有向图
        """
        logger.info("开始构建资金流向网络")

        # 清空现有图
        self.flow_graph = nx.DiGraph()

        # 添加节点（账户）
        for account_id, account in self.accounts.items():
            self.flow_graph.add_node(
                account_id,
                account_number=account.account_number,
                account_name=account.account_name,
                account_type=account.account_type.value,
                balance=account.balance,
            )

        # 添加边（资金流向）
        flow_edges = defaultdict(lambda: {"amount": 0, "count": 0, "transactions": []})

        for transaction in self.transactions:
            if transaction.transaction_type == TransactionType.TRANSFER_OUT:
                # 从当前账户流向对方账户
                edge_key = (transaction.account_id, transaction.counterparty_account)
                flow_edges[edge_key]["amount"] += transaction.amount
                flow_edges[edge_key]["count"] += 1
                flow_edges[edge_key]["transactions"].append(transaction)

        # 添加边到图中
        for (source, target), edge_data in flow_edges.items():
            self.flow_graph.add_edge(
                source,
                target,
                total_amount=edge_data["amount"],
                transaction_count=edge_data["count"],
                transactions=edge_data["transactions"],
            )

        logger.info(
            f"网络构建完成，包含 {self.flow_graph.number_of_nodes()} 个节点，{self.flow_graph.number_of_edges()} 条边"
        )
        return self.flow_graph

    def analyze_suspicious_flows(self) -> List[FlowPath]:
        """
        分析可疑资金流向

        Returns:
            可疑资金流向路径列表
        """
        logger.info("开始分析可疑资金流向")

        suspicious_paths = []

        # 应用各种风险规则
        large_transfers = self._detect_large_personal_transfers()
        frequent_transfers = self._detect_frequent_small_transfers()
        round_amount_transfers = self._detect_round_amount_transfers()
        keyword_suspicious = self._detect_keyword_suspicious()
        unusual_time_transactions = self._detect_unusual_time_transactions()

        # 合并所有可疑交易（使用列表去重）
        all_suspicious_transactions = []
        seen_ids = set()
        
        for trans in large_transfers + frequent_transfers + round_amount_transfers + keyword_suspicious + unusual_time_transactions:
            if trans.transaction_id not in seen_ids:
                seen_ids.add(trans.transaction_id)
                all_suspicious_transactions.append(trans)

        # 构建可疑路径
        suspicious_paths = self._build_suspicious_paths(all_suspicious_transactions)

        logger.info(f"发现 {len(suspicious_paths)} 条可疑资金流向")
        return suspicious_paths

    def _detect_large_personal_transfers(self) -> List[Transaction]:
        """检测大额转账至个人账户"""
        threshold = self.risk_rules["large_personal_transfer"]["threshold"]
        suspicious_transactions = []

        for transaction in self.transactions:
            if (
                transaction.transaction_type == TransactionType.TRANSFER_OUT
                and transaction.amount >= threshold
            ):

                # 检查对方账户是否为个人账户
                counterparty_type = self._classify_account_type(
                    transaction.counterparty_account, transaction.counterparty_name
                )

                if counterparty_type == AccountType.PERSONAL:
                    transaction.pattern = TransactionPattern.LARGE_AMOUNT
                    transaction.risk_score = min(1.0, transaction.amount / (threshold * 2))
                    suspicious_transactions.append(transaction)

        return suspicious_transactions

    def _detect_frequent_small_transfers(self) -> List[Transaction]:
        """检测频繁小额转出"""
        amount_threshold = self.risk_rules["frequent_small_transfers"]["amount_threshold"]
        frequency_threshold = self.risk_rules["frequent_small_transfers"]["frequency_threshold"]

        # 按收款账户分组统计
        transfer_stats = defaultdict(list)

        for transaction in self.transactions:
            if (
                transaction.transaction_type == TransactionType.TRANSFER_OUT
                and transaction.amount <= amount_threshold
            ):
                key = f"{transaction.account_id}_{transaction.counterparty_account}"
                transfer_stats[key].append(transaction)

        # 筛选频繁转账
        suspicious_transactions = []
        for transfers in transfer_stats.values():
            if len(transfers) >= frequency_threshold:
                for trans in transfers:
                    trans.pattern = TransactionPattern.FREQUENT_SMALL
                    trans.risk_score = min(1.0, len(transfers) / (frequency_threshold * 2))
                    suspicious_transactions.append(trans)

        return suspicious_transactions

    def _detect_round_amount_transfers(self) -> List[Transaction]:
        """检测整数金额转账"""
        patterns = self.risk_rules["round_amount_transfers"]["patterns"]
        suspicious_transactions = []

        for transaction in self.transactions:
            amount_str = str(int(abs(transaction.amount)))
            for pattern in patterns:
                if re.match(pattern, amount_str):
                    transaction.pattern = TransactionPattern.ROUND_AMOUNT
                    transaction.risk_score = 0.6  # 中等风险
                    suspicious_transactions.append(transaction)
                    break

        return suspicious_transactions

    def _detect_keyword_suspicious(self) -> List[Transaction]:
        """检测摘要中的可疑关键词"""
        keywords = self.risk_rules["suspicious_keywords"]["keywords"]
        suspicious_transactions = []

        for transaction in self.transactions:
            summary_lower = transaction.transaction_summary.lower()
            if any(keyword in summary_lower for keyword in keywords):
                transaction.pattern = TransactionPattern.SUSPICIOUS_KEYWORD
                transaction.risk_score = 0.7  # 较高风险
                suspicious_transactions.append(transaction)

        return suspicious_transactions

    def _detect_unusual_time_transactions(self) -> List[Transaction]:
        """检测异常时间交易"""
        time_ranges = self.risk_rules["unusual_time_transactions"]["time_ranges"]
        suspicious_transactions = []

        for transaction in self.transactions:
            hour = transaction.transaction_date.hour
            for start, end in time_ranges:
                if start <= hour < end:
                    transaction.pattern = TransactionPattern.UNUSUAL_TIME
                    transaction.risk_score = 0.5  # 中等风险
                    suspicious_transactions.append(transaction)
                    break

        return suspicious_transactions

    def _build_suspicious_paths(self, suspicious_transactions: List[Transaction]) -> List[FlowPath]:
        """构建可疑资金流向路径"""
        paths = []

        # 按账户分组可疑交易
        account_transactions = defaultdict(list)
        for trans in suspicious_transactions:
            account_transactions[trans.account_id].append(trans)

        # 为每个账户构建流向路径
        for account_id, transactions in account_transactions.items():
            if transactions:
                # 按时间排序
                sorted_transactions = sorted(transactions, key=lambda x: x.transaction_date)

                # 构建路径
                path = FlowPath(
                    path_id=hashlib.md5(f"{account_id}_{len(transactions)}".encode()).hexdigest()[
                        :12
                    ],
                    source_account=account_id,
                    target_account=sorted_transactions[-1].counterparty_account,
                    total_amount=sum(t.amount for t in sorted_transactions),
                    transaction_count=len(sorted_transactions),
                    path_nodes=[account_id, sorted_transactions[-1].counterparty_account],
                    transactions=sorted_transactions,
                    risk_level=self._assess_risk_level(sorted_transactions),
                    risk_factors=self._identify_risk_factors(sorted_transactions),
                    pattern=self._identify_path_pattern(sorted_transactions),
                )

                paths.append(path)

        return paths

    def _assess_risk_level(self, transactions: List[Transaction]) -> str:
        """评估风险等级"""
        avg_risk_score = sum(t.risk_score for t in transactions) / len(transactions)

        if avg_risk_score >= 0.8:
            return "高风险"
        elif avg_risk_score >= 0.6:
            return "可疑"
        elif avg_risk_score >= 0.4:
            return "关注"
        else:
            return "正常"

    def _identify_risk_factors(self, transactions: List[Transaction]) -> List[str]:
        """识别风险因素"""
        factors = []

        total_amount = sum(t.amount for t in transactions)
        if total_amount > 1000000:  # 100万以上
            factors.append("巨额资金流动")

        # 检查是否涉及个人账户
        personal_involved = any(
            self._classify_account_type(t.counterparty_account, t.counterparty_name)
            == AccountType.PERSONAL
            for t in transactions
        )
        if personal_involved:
            factors.append("涉及个人账户")

        # 检查整数金额
        round_amount_count = sum(
            1
            for t in transactions
            if re.match(r"^\d+0000$|^\d+000$|^\d+00$", str(int(abs(t.amount))))
        )
        if round_amount_count > len(transactions) * 0.5:
            factors.append("多笔整数金额转账")

        # 检查异常时间交易
        unusual_time_count = sum(
            1 for t in transactions if t.pattern == TransactionPattern.UNUSUAL_TIME
        )
        if unusual_time_count > 0:
            factors.append("异常时间交易")

        # 检查可疑关键词
        keyword_count = sum(
            1 for t in transactions if t.pattern == TransactionPattern.SUSPICIOUS_KEYWORD
        )
        if keyword_count > 0:
            factors.append("可疑关键词交易")

        return factors

    def _identify_path_pattern(
        self, transactions: List[Transaction]
    ) -> Optional[TransactionPattern]:
        """识别路径模式"""
        if not transactions:
            return None

        # 统计各种模式的出现次数
        pattern_counts = Counter(t.pattern for t in transactions)
        if pattern_counts:
            return pattern_counts.most_common(1)[0][0]
        return None

    def recognize_transaction_patterns(self) -> List[TransactionPatternResult]:
        """
        识别交易模式

        Returns:
            交易模式识别结果列表
        """
        logger.info("开始识别交易模式")

        pattern_results = []

        # 应用所有模式识别器
        for pattern, recognizer in self.pattern_recognizers.items():
            try:
                result = recognizer()
                if result.transactions:
                    pattern_results.append(result)
            except Exception as e:
                logger.error(f"模式识别失败 {pattern.name}: {e}")

        logger.info(f"交易模式识别完成，发现 {len(pattern_results)} 种模式")
        return pattern_results

    def _recognize_regular_pattern(self) -> TransactionPatternResult:
        """识别周期性交易模式"""
        # 按账户和对方账户分组
        account_counterparty_groups = defaultdict(list)
        for transaction in self.transactions:
            if transaction.transaction_type == TransactionType.TRANSFER_OUT:
                key = f"{transaction.account_id}_{transaction.counterparty_account}"
                account_counterparty_groups[key].append(transaction)

        regular_transactions = []
        for key, transactions in account_counterparty_groups.items():
            if len(transactions) >= 3:  # 至少3次交易
                # 按时间排序
                sorted_transactions = sorted(transactions, key=lambda x: x.transaction_date)

                # 计算时间间隔
                time_intervals = []
                for i in range(1, len(sorted_transactions)):
                    interval = (
                        sorted_transactions[i].transaction_date
                        - sorted_transactions[i - 1].transaction_date
                    ).days
                    time_intervals.append(interval)

                # 检查时间间隔是否规律（标准差小）
                if time_intervals and np.std(time_intervals) < 7:  # 标准差小于7天
                    # 检查金额是否相似
                    amounts = [t.amount for t in sorted_transactions]
                    if np.std(amounts) / np.mean(amounts) < 0.2:  # 变异系数小于20%
                        regular_transactions.extend(sorted_transactions)

        return TransactionPatternResult(
            pattern=TransactionPattern.REGULAR,
            transactions=regular_transactions,
            confidence=0.8 if regular_transactions else 0.0,
            pattern_description="周期性发生的交易，时间间隔和金额相对稳定",
            recommendations=["确认是否为正常的周期性支付", "检查是否存在未记录的合同关系"],
        )

    def _recognize_batch_pattern(self) -> TransactionPatternResult:
        """识别批量交易模式"""
        # 按日期分组
        daily_transactions = defaultdict(list)
        for transaction in self.transactions:
            date_key = transaction.transaction_date.strftime("%Y-%m-%d")
            daily_transactions[date_key].append(transaction)

        batch_transactions = []
        for date, transactions in daily_transactions.items():
            if len(transactions) >= 5:  # 一天内至少5笔交易
                # 检查是否为同一账户的多笔转出
                account_transactions = defaultdict(list)
                for trans in transactions:
                    if trans.transaction_type == TransactionType.TRANSFER_OUT:
                        account_transactions[trans.account_id].append(trans)

                for account_id, acc_trans in account_transactions.items():
                    if len(acc_trans) >= 3:  # 同一账户一天内至少3笔转出
                        # 检查金额是否相似
                        amounts = [t.amount for t in acc_trans]
                        if amounts and np.std(amounts) / np.mean(amounts) < 0.3:  # 变异系数小于30%
                            batch_transactions.extend(acc_trans)

        return TransactionPatternResult(
            pattern=TransactionPattern.BATCH,
            transactions=batch_transactions,
            confidence=0.75 if batch_transactions else 0.0,
            pattern_description="短期内集中发生的多笔交易，金额相近",
            recommendations=["确认是否为正常的批量支付", "检查是否存在拆分交易规避监管的情况"],
        )

    def _recognize_large_amount_pattern(self) -> TransactionPatternResult:
        """识别大额交易模式"""
        # 已在detect_large_personal_transfers中实现
        large_transactions = [
            t for t in self.transactions if t.pattern == TransactionPattern.LARGE_AMOUNT
        ]

        return TransactionPatternResult(
            pattern=TransactionPattern.LARGE_AMOUNT,
            transactions=large_transactions,
            confidence=0.9 if large_transactions else 0.0,
            pattern_description="金额较大的交易，可能存在风险",
            recommendations=["核实交易的真实性和合法性", "检查是否履行了大额交易报告义务"],
        )

    def _recognize_round_amount_pattern(self) -> TransactionPatternResult:
        """识别整数金额交易模式"""
        # 已在detect_round_amount_transfers中实现
        round_transactions = [
            t for t in self.transactions if t.pattern == TransactionPattern.ROUND_AMOUNT
        ]

        return TransactionPatternResult(
            pattern=TransactionPattern.ROUND_AMOUNT,
            transactions=round_transactions,
            confidence=0.85 if round_transactions else 0.0,
            pattern_description="金额为整数的交易，可能存在异常",
            recommendations=["检查交易的真实性", "核实是否为正常的整数金额交易"],
        )

    def _recognize_suspicious_keyword_pattern(self) -> TransactionPatternResult:
        """识别可疑关键词交易模式"""
        # 已在detect_keyword_suspicious中实现
        keyword_transactions = [
            t for t in self.transactions if t.pattern == TransactionPattern.SUSPICIOUS_KEYWORD
        ]

        return TransactionPatternResult(
            pattern=TransactionPattern.SUSPICIOUS_KEYWORD,
            transactions=keyword_transactions,
            confidence=0.7 if keyword_transactions else 0.0,
            pattern_description="交易摘要中包含可疑关键词",
            recommendations=["核实交易的真实性和合法性", "检查是否存在违规行为"],
        )

    def _recognize_related_party_pattern(self) -> TransactionPatternResult:
        """识别关联方交易模式"""
        # 简单实现：基于账户名称的相似性
        related_transactions = []

        # 提取所有账户名称
        account_names = {acc.account_name for acc in self.accounts.values()}

        for transaction in self.transactions:
            # 检查交易双方是否可能为关联方
            account = self.accounts.get(transaction.account_id)
            if account:
                account_name = account.account_name
                counterparty_name = transaction.counterparty_name

                # 简单的关联方识别：名称中包含相同的关键词
                common_keywords = ["公司", "企业", "集团", "有限", "股份"]
                account_keywords = [kw for kw in common_keywords if kw in account_name]
                counterparty_keywords = [kw for kw in common_keywords if kw in counterparty_name]

                # 检查是否有共同的关键词
                if set(account_keywords) & set(counterparty_keywords):
                    # 检查名称是否相似
                    if self._string_similarity(account_name, counterparty_name) > 0.5:
                        transaction.pattern = TransactionPattern.RELATED_PARTY
                        related_transactions.append(transaction)

        return TransactionPatternResult(
            pattern=TransactionPattern.RELATED_PARTY,
            transactions=related_transactions,
            confidence=0.6 if related_transactions else 0.0,
            pattern_description="与关联方之间的资金往来",
            recommendations=["核实关联交易的真实性和公允性", "检查是否履行了关联交易披露义务"],
        )

    def _recognize_frequent_small_pattern(self) -> TransactionPatternResult:
        """识别频繁小额交易模式"""
        # 已在detect_frequent_small_transfers中实现
        frequent_transactions = [
            t for t in self.transactions if t.pattern == TransactionPattern.FREQUENT_SMALL
        ]

        return TransactionPatternResult(
            pattern=TransactionPattern.FREQUENT_SMALL,
            transactions=frequent_transactions,
            confidence=0.8 if frequent_transactions else 0.0,
            pattern_description="短期内频繁发生的小额交易",
            recommendations=["检查是否存在拆分交易规避监管的情况", "核实交易的真实性"],
        )

    def _recognize_unusual_time_pattern(self) -> TransactionPatternResult:
        """识别异常时间交易模式"""
        # 已在detect_unusual_time_transactions中实现
        unusual_transactions = [
            t for t in self.transactions if t.pattern == TransactionPattern.UNUSUAL_TIME
        ]

        return TransactionPatternResult(
            pattern=TransactionPattern.UNUSUAL_TIME,
            transactions=unusual_transactions,
            confidence=0.7 if unusual_transactions else 0.0,
            pattern_description="在异常时间发生的交易",
            recommendations=["核实交易的真实性", "检查是否存在非常规操作"],
        )

    def _string_similarity(self, s1: str, s2: str) -> float:
        """计算字符串相似度"""
        # 简单的相似度计算：共同字符数 / 总字符数
        common_chars = set(s1) & set(s2)
        total_chars = len(set(s1) | set(s2))
        return len(common_chars) / total_chars if total_chars > 0 else 0

    def detect_anomalies(self, method: str = "statistical") -> List[Transaction]:
        """
        检测异常交易

        Args:
            method: 检测方法，支持 "statistical" (统计方法) 或 "cluster" (聚类方法)

        Returns:
            异常交易列表
        """
        logger.info(f"开始使用 {method} 方法检测异常交易")

        if method == "statistical":
            return self._detect_anomalies_statistical()
        elif method == "cluster":
            return self._detect_anomalies_cluster()
        else:
            raise ValueError(f"不支持的检测方法: {method}")

    def _detect_anomalies_statistical(self) -> List[Transaction]:
        """使用统计方法检测异常交易"""
        anomalies = []

        # 按账户分组
        account_transactions = defaultdict(list)
        for transaction in self.transactions:
            account_transactions[transaction.account_id].append(transaction)

        for account_id, transactions in account_transactions.items():
            if len(transactions) >= 5:  # 至少5笔交易才能进行统计分析
                # 提取金额
                amounts = [t.amount for t in transactions]

                # 使用Z-score方法检测异常
                mean = np.mean(amounts)
                std = np.std(amounts)

                if std > 0:  # 避免除以零
                    for transaction in transactions:
                        z_score = abs((transaction.amount - mean) / std)
                        if z_score > 3:  # Z-score > 3 视为异常
                            transaction.risk_score = min(1.0, z_score / 5)
                            anomalies.append(transaction)

        logger.info(f"统计方法检测完成，发现 {len(anomalies)} 笔异常交易")
        return anomalies

    def _detect_anomalies_cluster(self) -> List[Transaction]:
        """使用聚类方法检测异常交易"""
        if len(self.transactions) < 10:  # 数据量不足，返回空列表
            return []

        # 准备特征
        features = []
        transaction_map = []

        for transaction in self.transactions:
            # 提取特征：金额、小时、是否为工作日
            hour = transaction.transaction_date.hour
            is_weekday = 1 if transaction.transaction_date.weekday() < 5 else 0
            features.append([transaction.amount, hour, is_weekday])
            transaction_map.append(transaction)

        # 标准化特征
        scaler = StandardScaler()
        scaled_features = scaler.fit_transform(features)

        # 使用DBSCAN聚类
        dbscan = DBSCAN(eps=0.5, min_samples=5)
        clusters = dbscan.fit_predict(scaled_features)

        # 异常点是聚类标签为-1的点
        anomalies = []
        for i, cluster in enumerate(clusters):
            if cluster == -1:
                transaction = transaction_map[i]
                transaction.risk_score = 0.9  # 高风险
                anomalies.append(transaction)

        logger.info(f"聚类方法检测完成，发现 {len(anomalies)} 笔异常交易")
        return anomalies

    def generate_visualization_data(self) -> Dict[str, Any]:
        """
        生成数据可视化所需的数据

        Returns:
            可视化数据字典
        """
        logger.info("开始生成可视化数据")

        visualization_data = {
            "transaction_trend": self._generate_transaction_trend(),
            "amount_distribution": self._generate_amount_distribution(),
            "account_connections": self._generate_account_connections(),
            "pattern_distribution": self._generate_pattern_distribution(),
            "risk_distribution": self._generate_risk_distribution(),
        }

        logger.info("可视化数据生成完成")
        return visualization_data

    def _generate_transaction_trend(self) -> Dict[str, Any]:
        """生成交易趋势数据"""
        # 按日期分组统计交易数量和金额
        daily_stats = defaultdict(lambda: {"count": 0, "amount": 0})

        for transaction in self.transactions:
            date_key = transaction.transaction_date.strftime("%Y-%m-%d")
            daily_stats[date_key]["count"] += 1
            daily_stats[date_key]["amount"] += transaction.amount

        # 按日期排序
        sorted_dates = sorted(daily_stats.keys())
        dates = sorted_dates
        counts = [daily_stats[date]["count"] for date in sorted_dates]
        amounts = [daily_stats[date]["amount"] for date in sorted_dates]

        return {"dates": dates, "counts": counts, "amounts": amounts}

    def _generate_amount_distribution(self) -> Dict[str, Any]:
        """生成金额分布数据"""
        # 提取所有交易金额
        amounts = [t.amount for t in self.transactions]

        # 计算统计信息
        if amounts:
            stats = {
                "mean": float(np.mean(amounts)),
                "median": float(np.median(amounts)),
                "std": float(np.std(amounts)),
                "min": float(np.min(amounts)),
                "max": float(np.max(amounts)),
            }

            # 生成金额区间分布
            bins = [0, 1000, 5000, 10000, 50000, 100000, float("inf")]
            labels = ["0-1k", "1k-5k", "5k-10k", "10k-50k", "50k-100k", "100k+"]

            distribution = {label: 0 for label in labels}
            for amount in amounts:
                for i, bin_max in enumerate(bins[1:]):
                    if amount <= bin_max:
                        distribution[labels[i]] += 1
                        break
        else:
            stats = {}
            distribution = {}

        return {"stats": stats, "distribution": distribution}

    def _generate_account_connections(self) -> Dict[str, Any]:
        """生成账户连接数据"""
        # 构建简化的连接数据
        connections = []
        node_map = {}
        node_id = 0

        # 添加节点
        for account_id, account in self.accounts.items():
            node_map[account_id] = node_id
            connections.append(
                {
                    "id": node_id,
                    "name": account.account_name,
                    "type": account.account_type.value,
                    "balance": account.balance,
                }
            )
            node_id += 1

        # 添加边
        edges = []
        for source, target, data in self.flow_graph.edges(data=True):
            if source in node_map and target in self.accounts:
                edges.append(
                    {
                        "source": node_map[source],
                        "target": node_map.get(
                            target, node_id
                        ),  # 如果目标账户不在节点映射中，分配新ID
                        "value": data["total_amount"],
                        "count": data["transaction_count"],
                    }
                )

        return {"nodes": connections, "edges": edges}

    def _generate_pattern_distribution(self) -> Dict[str, int]:
        """生成模式分布数据"""
        pattern_counts = Counter(
            t.pattern for t in self.transactions if t.pattern != TransactionPattern.UNKNOWN
        )
        return {pattern.name: count for pattern, count in pattern_counts.items()}

    def _generate_risk_distribution(self) -> Dict[str, int]:
        """生成风险分布数据"""
        # 基于风险分数计算风险等级
        risk_levels = {"低风险": 0, "中风险": 0, "高风险": 0}

        for transaction in self.transactions:
            if transaction.risk_score < 0.4:
                risk_levels["低风险"] += 1
            elif transaction.risk_score < 0.7:
                risk_levels["中风险"] += 1
            else:
                risk_levels["高风险"] += 1

        return risk_levels

    def generate_custom_report(self, report_config: Dict[str, Any]) -> Dict[str, Any]:
        """
        生成自定义报表

        Args:
            report_config: 报表配置，包含报表类型、时间范围、账户范围等

        Returns:
            报表数据
        """
        logger.info(f"开始生成自定义报表: {report_config.get('report_type', 'default')}")

        # 过滤交易
        filtered_transactions = self._filter_transactions(report_config)

        # 根据报表类型生成不同的报表
        report_type = report_config.get("report_type", "summary")

        if report_type == "summary":
            return self._generate_summary_report(filtered_transactions, report_config)
        elif report_type == "detailed":
            return self._generate_detailed_report(filtered_transactions, report_config)
        elif report_type == "pattern_analysis":
            return self._generate_pattern_analysis_report(filtered_transactions, report_config)
        elif report_type == "risk_analysis":
            return self._generate_risk_analysis_report(filtered_transactions, report_config)
        else:
            raise ValueError(f"不支持的报表类型: {report_type}")

    def _filter_transactions(self, report_config: Dict[str, Any]) -> List[Transaction]:
        """根据配置过滤交易"""
        filtered = self.transactions.copy()

        # 时间范围过滤
        if "start_date" in report_config and "end_date" in report_config:
            start_date = self._parse_date(report_config["start_date"])
            end_date = self._parse_date(report_config["end_date"])
            filtered = [t for t in filtered if start_date <= t.transaction_date <= end_date]

        # 账户范围过滤
        if "account_ids" in report_config:
            account_ids = report_config["account_ids"]
            filtered = [t for t in filtered if t.account_id in account_ids]

        # 金额范围过滤
        if "min_amount" in report_config:
            min_amount = report_config["min_amount"]
            filtered = [t for t in filtered if t.amount >= min_amount]
        if "max_amount" in report_config:
            max_amount = report_config["max_amount"]
            filtered = [t for t in filtered if t.amount <= max_amount]

        # 交易类型过滤
        if "transaction_types" in report_config:
            transaction_types = report_config["transaction_types"]
            filtered = [t for t in filtered if t.transaction_type.value in transaction_types]

        return filtered

    def _generate_summary_report(
        self, transactions: List[Transaction], report_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """生成摘要报表"""
        if not transactions:
            return {
                "report_type": "summary",
                "total_transactions": 0,
                "total_amount": 0,
                "account_count": 0,
                "transaction_by_type": {},
                "amount_by_type": {},
            }

        # 统计信息
        total_transactions = len(transactions)
        total_amount = sum(t.amount for t in transactions)
        account_ids = set(t.account_id for t in transactions)
        account_count = len(account_ids)

        # 按交易类型统计
        transaction_by_type = Counter(t.transaction_type.value for t in transactions)
        amount_by_type = defaultdict(float)
        for t in transactions:
            amount_by_type[t.transaction_type.value] += t.amount

        return {
            "report_type": "summary",
            "total_transactions": total_transactions,
            "total_amount": total_amount,
            "account_count": account_count,
            "transaction_by_type": dict(transaction_by_type),
            "amount_by_type": dict(amount_by_type),
        }

    def _generate_detailed_report(
        self, transactions: List[Transaction], report_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """生成详细报表"""
        # 转换交易为字典
        transaction_dicts = []
        for t in transactions:
            account = self.accounts.get(t.account_id)
            transaction_dict = {
                "transaction_id": t.transaction_id,
                "account_id": t.account_id,
                "account_name": account.account_name if account else "",
                "account_type": account.account_type.value if account else "",
                "transaction_date": t.transaction_date.strftime("%Y-%m-%d %H:%M:%S"),
                "amount": t.amount,
                "transaction_type": t.transaction_type.value,
                "counterparty_account": t.counterparty_account,
                "counterparty_name": t.counterparty_name,
                "transaction_summary": t.transaction_summary,
                "balance_after": t.balance_after,
                "transaction_channel": t.transaction_channel,
                "voucher_number": t.voucher_number,
                "pattern": t.pattern.name if t.pattern else "",
                "risk_score": t.risk_score,
            }
            transaction_dicts.append(transaction_dict)

        return {
            "report_type": "detailed",
            "total_transactions": len(transaction_dicts),
            "transactions": transaction_dicts,
        }

    def _generate_pattern_analysis_report(
        self, transactions: List[Transaction], report_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """生成模式分析报表"""
        # 按模式分组
        pattern_groups = defaultdict(list)
        for t in transactions:
            pattern_groups[t.pattern.name if t.pattern else "UNKNOWN"].append(t)

        # 统计每个模式的信息
        pattern_analysis = {}
        for pattern_name, pattern_transactions in pattern_groups.items():
            total_amount = sum(t.amount for t in pattern_transactions)
            avg_amount = total_amount / len(pattern_transactions) if pattern_transactions else 0

            pattern_analysis[pattern_name] = {
                "count": len(pattern_transactions),
                "total_amount": total_amount,
                "average_amount": avg_amount,
                "sample_transactions": [
                    t.transaction_id for t in pattern_transactions[:5]
                ],  # 前5个交易ID
            }

        return {"report_type": "pattern_analysis", "pattern_analysis": pattern_analysis}

    def _generate_risk_analysis_report(
        self, transactions: List[Transaction], report_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """生成风险分析报表"""
        # 按风险等级分组
        risk_levels = {"低风险": [], "中风险": [], "高风险": []}

        for t in transactions:
            if t.risk_score < 0.4:
                risk_levels["低风险"].append(t)
            elif t.risk_score < 0.7:
                risk_levels["中风险"].append(t)
            else:
                risk_levels["高风险"].append(t)

        # 统计每个风险等级的信息
        risk_analysis = {}
        for level, level_transactions in risk_levels.items():
            total_amount = sum(t.amount for t in level_transactions)
            avg_risk_score = (
                sum(t.risk_score for t in level_transactions) / len(level_transactions)
                if level_transactions
                else 0
            )

            risk_analysis[level] = {
                "count": len(level_transactions),
                "total_amount": total_amount,
                "average_risk_score": avg_risk_score,
                "sample_transactions": [
                    t.transaction_id for t in level_transactions[:5]
                ],  # 前5个交易ID
            }

        return {"report_type": "risk_analysis", "risk_analysis": risk_analysis}


# 兼容性接口
class EnhancedBankStatementAnalyzer(EnhancedBankFlowAnalyzer):
    """向后兼容的增强版银行流水分析器"""

    pass
