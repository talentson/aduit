import hashlib
from app.core.logger import logger
import re
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional

import networkx as nx

from app.services.bank_flow.models import (
    AccountType,
    FlowPath,
    Transaction,
    TransactionPattern,
    TransactionType,
)

# logger migrated to app.core.logger
class AnalysisMixin:
    def _init_default_risk_rules(self) -> Dict[str, Any]:
        return {
            "large_personal_transfer": {
                "name": "大额转账至个人账户",
                "threshold": 50000,
                "description": "单笔转账至个人账户金额超过设定阈值",
            },
            "frequent_small_transfers": {
                "name": "频繁小额转出",
                "amount_threshold": 10000,
                "frequency_threshold": 5,
                "time_window": 30,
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
                "time_ranges": [(0, 6), (22, 24)],
                "description": "在异常时间发生的交易",
            },
        }

    def _init_pattern_recognizers(self) -> Dict[TransactionPattern, callable]:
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

    def build_flow_network(self) -> nx.DiGraph:
        logger.info("开始构建资金流向网络")
        self.flow_graph = nx.DiGraph()

        for account_id, account in self.accounts.items():
            self.flow_graph.add_node(
                account_id,
                account_number=account.account_number,
                account_name=account.account_name,
                account_type=account.account_type.value,
                balance=account.balance,
            )

        flow_edges: Dict[str, Any] = {}
        for transaction in self.transactions:
            if transaction.transaction_type == TransactionType.TRANSFER_OUT:
                edge_key = (transaction.account_id, transaction.counterparty_account)
                if edge_key not in flow_edges:
                    flow_edges[edge_key] = {"amount": 0, "count": 0, "transactions": []}
                flow_edges[edge_key]["amount"] += transaction.amount
                flow_edges[edge_key]["count"] += 1
                flow_edges[edge_key]["transactions"].append(transaction)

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
        logger.info("开始分析可疑资金流向")
        large_transfers = self._detect_large_personal_transfers()
        frequent_transfers = self._detect_frequent_small_transfers()
        round_amount_transfers = self._detect_round_amount_transfers()
        keyword_suspicious = self._detect_keyword_suspicious()
        unusual_time_transactions = self._detect_unusual_time_transactions()

        all_suspicious_transactions = []
        seen_ids = set()

        for trans in (
            large_transfers
            + frequent_transfers
            + round_amount_transfers
            + keyword_suspicious
            + unusual_time_transactions
        ):
            if trans.transaction_id not in seen_ids:
                seen_ids.add(trans.transaction_id)
                all_suspicious_transactions.append(trans)

        suspicious_paths = self._build_suspicious_paths(all_suspicious_transactions)
        logger.info(f"发现 {len(suspicious_paths)} 条可疑资金流向")
        return suspicious_paths

    def _detect_large_personal_transfers(self) -> List[Transaction]:
        threshold = self.risk_rules["large_personal_transfer"]["threshold"]
        suspicious_transactions = []
        for transaction in self.transactions:
            if (
                transaction.transaction_type == TransactionType.TRANSFER_OUT
                and transaction.amount >= threshold
            ):
                counterparty_type = self._classify_account_type(
                    transaction.counterparty_account, transaction.counterparty_name
                )
                if counterparty_type == AccountType.PERSONAL:
                    transaction.pattern = TransactionPattern.LARGE_AMOUNT
                    transaction.risk_score = min(1.0, transaction.amount / (threshold * 2))
                    suspicious_transactions.append(transaction)
        return suspicious_transactions

    def _detect_frequent_small_transfers(self) -> List[Transaction]:
        amount_threshold = self.risk_rules["frequent_small_transfers"]["amount_threshold"]
        frequency_threshold = self.risk_rules["frequent_small_transfers"]["frequency_threshold"]
        transfer_stats: Dict[str, List[Transaction]] = {}
        for transaction in self.transactions:
            if (
                transaction.transaction_type == TransactionType.TRANSFER_OUT
                and transaction.amount <= amount_threshold
            ):
                key = f"{transaction.account_id}_{transaction.counterparty_account}"
                if key not in transfer_stats:
                    transfer_stats[key] = []
                transfer_stats[key].append(transaction)
        suspicious_transactions = []
        for transfers in transfer_stats.values():
            if len(transfers) >= frequency_threshold:
                for trans in transfers:
                    trans.pattern = TransactionPattern.FREQUENT_SMALL
                    trans.risk_score = min(1.0, len(transfers) / (frequency_threshold * 2))
                    suspicious_transactions.append(trans)
        return suspicious_transactions

    def _detect_round_amount_transfers(self) -> List[Transaction]:
        patterns = self.risk_rules["round_amount_transfers"]["patterns"]
        suspicious_transactions = []
        for transaction in self.transactions:
            amount_str = str(int(abs(transaction.amount)))
            for pattern in patterns:
                if re.match(pattern, amount_str):
                    transaction.pattern = TransactionPattern.ROUND_AMOUNT
                    transaction.risk_score = 0.6
                    suspicious_transactions.append(transaction)
                    break
        return suspicious_transactions

    def _detect_keyword_suspicious(self) -> List[Transaction]:
        keywords = self.risk_rules["suspicious_keywords"]["keywords"]
        suspicious_transactions = []
        for transaction in self.transactions:
            summary_lower = transaction.transaction_summary.lower()
            if any(keyword in summary_lower for keyword in keywords):
                transaction.pattern = TransactionPattern.SUSPICIOUS_KEYWORD
                transaction.risk_score = 0.7
                suspicious_transactions.append(transaction)
        return suspicious_transactions

    def _detect_unusual_time_transactions(self) -> List[Transaction]:
        time_ranges = self.risk_rules["unusual_time_transactions"]["time_ranges"]
        suspicious_transactions = []
        for transaction in self.transactions:
            hour = transaction.transaction_date.hour
            for start, end in time_ranges:
                if start <= hour < end:
                    transaction.pattern = TransactionPattern.UNUSUAL_TIME
                    transaction.risk_score = 0.5
                    suspicious_transactions.append(transaction)
                    break
        return suspicious_transactions

    def _build_suspicious_paths(
        self, suspicious_transactions: List[Transaction]
    ) -> List[FlowPath]:
        paths = []
        account_transactions: Dict[str, List[Transaction]] = {}
        for trans in suspicious_transactions:
            if trans.account_id not in account_transactions:
                account_transactions[trans.account_id] = []
            account_transactions[trans.account_id].append(trans)
        for account_id, transactions in account_transactions.items():
            if transactions:
                sorted_transactions = sorted(transactions, key=lambda x: x.transaction_date)
                path = FlowPath(
                    path_id=hashlib.md5(
                        f"{account_id}_{len(transactions)}".encode()
                    ).hexdigest()[:12],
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
        factors = []
        total_amount = sum(t.amount for t in transactions)
        if total_amount > 1000000:
            factors.append("巨额资金流动")
        personal_involved = any(
            self._classify_account_type(t.counterparty_account, t.counterparty_name)
            == AccountType.PERSONAL
            for t in transactions
        )
        if personal_involved:
            factors.append("涉及个人账户")
        round_amount_count = sum(
            1
            for t in transactions
            if re.match(r"^\d+0000$|^\d+000$|^\d+00$", str(int(abs(t.amount))))
        )
        if round_amount_count > len(transactions) * 0.5:
            factors.append("多笔整数金额转账")
        unusual_time_count = sum(
            1 for t in transactions if t.pattern == TransactionPattern.UNUSUAL_TIME
        )
        if unusual_time_count > 0:
            factors.append("异常时间交易")
        keyword_count = sum(
            1 for t in transactions if t.pattern == TransactionPattern.SUSPICIOUS_KEYWORD
        )
        if keyword_count > 0:
            factors.append("可疑关键词交易")
        return factors

    def _identify_path_pattern(
        self, transactions: List[Transaction]
    ) -> Optional[TransactionPattern]:
        if not transactions:
            return None
        pattern_counts = Counter(t.pattern for t in transactions)
        if pattern_counts:
            return pattern_counts.most_common(1)[0][0]
        return None
