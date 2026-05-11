from app.core.logger import logger
from collections import defaultdict

import numpy as np

from app.services.bank_flow.models import (
    TransactionPattern,
    TransactionPatternResult,
    TransactionType,
)

# logger migrated to app.core.logger
class PatternsMixin:
    def recognize_transaction_patterns(self) -> list[TransactionPatternResult]:
        logger.info("开始识别交易模式")
        pattern_results = []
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
        account_counterparty_groups: dict[str, list] = {}
        for transaction in self.transactions:
            if transaction.transaction_type == TransactionType.TRANSFER_OUT:
                key = f"{transaction.account_id}_{transaction.counterparty_account}"
                if key not in account_counterparty_groups:
                    account_counterparty_groups[key] = []
                account_counterparty_groups[key].append(transaction)

        regular_transactions = []
        for transactions in account_counterparty_groups.values():
            if len(transactions) >= 3:
                sorted_transactions = sorted(transactions, key=lambda x: x.transaction_date)
                time_intervals = []
                for i in range(1, len(sorted_transactions)):
                    interval = (
                        sorted_transactions[i].transaction_date
                        - sorted_transactions[i - 1].transaction_date
                    ).days
                    time_intervals.append(interval)
                if time_intervals and np.std(time_intervals) < 7:
                    amounts = [t.amount for t in sorted_transactions]
                    if np.std(amounts) / np.mean(amounts) < 0.2:
                        regular_transactions.extend(sorted_transactions)

        return TransactionPatternResult(
            pattern=TransactionPattern.REGULAR,
            transactions=regular_transactions,
            confidence=0.8 if regular_transactions else 0.0,
            pattern_description="周期性发生的交易，时间间隔和金额相对稳定",
            recommendations=["确认是否为正常的周期性支付", "检查是否存在未记录的合同关系"],
        )

    def _recognize_batch_pattern(self) -> TransactionPatternResult:
        daily_transactions: dict[str, list] = {}
        for transaction in self.transactions:
            date_key = transaction.transaction_date.strftime("%Y-%m-%d")
            if date_key not in daily_transactions:
                daily_transactions[date_key] = []
            daily_transactions[date_key].append(transaction)

        batch_transactions = []
        for transactions in daily_transactions.values():
            if len(transactions) >= 5:
                account_transactions: dict[str, list] = {}
                for trans in transactions:
                    if trans.transaction_type == TransactionType.TRANSFER_OUT:
                        if trans.account_id not in account_transactions:
                            account_transactions[trans.account_id] = []
                        account_transactions[trans.account_id].append(trans)
                for acc_trans in account_transactions.values():
                    if len(acc_trans) >= 3:
                        amounts = [t.amount for t in acc_trans]
                        if amounts and np.std(amounts) / np.mean(amounts) < 0.3:
                            batch_transactions.extend(acc_trans)

        return TransactionPatternResult(
            pattern=TransactionPattern.BATCH,
            transactions=batch_transactions,
            confidence=0.75 if batch_transactions else 0.0,
            pattern_description="短期内集中发生的多笔交易，金额相近",
            recommendations=["确认是否为正常的批量支付", "检查是否存在拆分交易规避监管的情况"],
        )

    def _recognize_large_amount_pattern(self) -> TransactionPatternResult:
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
        related_transactions = []
        account_names = {acc.account_name for acc in self.accounts.values()}
        for transaction in self.transactions:
            account = self.accounts.get(transaction.account_id)
            if account:
                account_name = account.account_name
                counterparty_name = transaction.counterparty_name
                common_keywords = ["公司", "企业", "集团", "有限", "股份"]
                account_keywords = [kw for kw in common_keywords if kw in account_name]
                counterparty_keywords = [
                    kw for kw in common_keywords if kw in counterparty_name
                ]
                if set(account_keywords) & set(counterparty_keywords):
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
        common_chars = set(s1) & set(s2)
        total_chars = len(set(s1) | set(s2))
        return len(common_chars) / total_chars if total_chars > 0 else 0
