"""
银行流水资金流向分析器
用于分析对公账户和个人账户之间的资金流动，识别异常资金转移路径
"""

import hashlib
import json
from app.core.logger import logger
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

import networkx as nx
import numpy as np
import pandas as pd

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


class BankFlowAnalyzer:
    """银行流水资金流向分析器主类"""

    def __init__(self):
        self.accounts: Dict[str, BankAccount] = {}
        self.transactions: List[Transaction] = []
        self.flow_graph = nx.DiGraph()
        self.risk_rules = self._init_default_risk_rules()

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
            date_formats = ["%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y年%m月%d日"]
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

        # 合并所有可疑交易
        all_suspicious_transactions = set()
        all_suspicious_transactions.update(large_transfers)
        all_suspicious_transactions.update(frequent_transfers)
        all_suspicious_transactions.update(round_amount_transfers)
        all_suspicious_transactions.update(keyword_suspicious)

        # 构建可疑路径
        suspicious_paths = self._build_suspicious_paths(list(all_suspicious_transactions))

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
                suspicious_transactions.extend(transfers)

        return suspicious_transactions

    def _detect_round_amount_transfers(self) -> List[Transaction]:
        """检测整数金额转账"""
        patterns = self.risk_rules["round_amount_transfers"]["patterns"]
        suspicious_transactions = []

        for transaction in self.transactions:
            amount_str = str(int(abs(transaction.amount)))
            for pattern in patterns:
                if re.match(pattern, amount_str):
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
                suspicious_transactions.append(transaction)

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
                )

                paths.append(path)

        return paths

    def _assess_risk_level(self, transactions: List[Transaction]) -> str:
        """评估风险等级"""
        if len(transactions) >= 10:
            return "高风险"
        elif len(transactions) >= 5:
            return "可疑"
        elif len(transactions) >= 2:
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

        return factors

    def add_transactions(self, transactions: List[Dict]):
        """
        添加交易数据

        Args:
            transactions: 交易数据列表
        """
        for trans_data in transactions:
            # 解析交易数据
            transaction = Transaction(
                transaction_id=hashlib.md5(
                    f"{trans_data.get('from_account')}{trans_data.get('date')}{trans_data.get('amount')}".encode()
                ).hexdigest()[:16],
                account_id=trans_data.get("from_account"),
                transaction_date=datetime.strptime(trans_data.get("date"), "%Y-%m-%d"),
                amount=trans_data.get("amount"),
                transaction_type=TransactionType.TRANSFER_OUT,
                counterparty_account=trans_data.get("to_account"),
                counterparty_name="",  # 从测试数据看，没有提供对方户名
                transaction_summary=trans_data.get("description", ""),
            )
            self.transactions.append(transaction)

    def build_transaction_graph(self):
        """
        构建交易图谱（兼容测试方法）

        Returns:
            NetworkX有向图
        """
        return self.build_flow_network()


# 兼容性接口
class BankStatementAnalyzer(BankFlowAnalyzer):
    """向后兼容的银行流水分析器"""

    pass


# 全局实例
bank_flow_analyzer = BankFlowAnalyzer()
