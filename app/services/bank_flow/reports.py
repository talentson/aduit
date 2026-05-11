from app.core.logger import logger
from collections import Counter, defaultdict
from typing import Any, Dict, List

from app.services.bank_flow.models import Transaction

# logger migrated to app.core.logger
class ReportsMixin:
    def generate_custom_report(self, report_config: Dict[str, Any]) -> Dict[str, Any]:
        logger.info(f"开始生成自定义报表: {report_config.get('report_type', 'default')}")
        filtered_transactions = self._filter_transactions(report_config)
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
        filtered = self.transactions.copy()
        if "start_date" in report_config and "end_date" in report_config:
            start_date = self._parse_date(report_config["start_date"])
            end_date = self._parse_date(report_config["end_date"])
            filtered = [t for t in filtered if start_date <= t.transaction_date <= end_date]
        if "account_ids" in report_config:
            account_ids = report_config["account_ids"]
            filtered = [t for t in filtered if t.account_id in account_ids]
        if "min_amount" in report_config:
            filtered = [t for t in filtered if t.amount >= report_config["min_amount"]]
        if "max_amount" in report_config:
            filtered = [t for t in filtered if t.amount <= report_config["max_amount"]]
        if "transaction_types" in report_config:
            transaction_types = report_config["transaction_types"]
            filtered = [t for t in filtered if t.transaction_type.value in transaction_types]
        return filtered

    def _generate_summary_report(
        self, transactions: List[Transaction], report_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        if not transactions:
            return {
                "report_type": "summary",
                "total_transactions": 0,
                "total_amount": 0,
                "account_count": 0,
                "transaction_by_type": {},
                "amount_by_type": {},
            }
        total_transactions = len(transactions)
        total_amount = sum(t.amount for t in transactions)
        account_ids = set(t.account_id for t in transactions)
        account_count = len(account_ids)
        transaction_by_type = Counter(t.transaction_type.value for t in transactions)
        amount_by_type: Dict[str, float] = {}
        for t in transactions:
            if t.transaction_type.value not in amount_by_type:
                amount_by_type[t.transaction_type.value] = 0.0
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
        pattern_groups: Dict[str, list] = {}
        for t in transactions:
            key = t.pattern.name if t.pattern else "UNKNOWN"
            if key not in pattern_groups:
                pattern_groups[key] = []
            pattern_groups[key].append(t)
        pattern_analysis = {}
        for pattern_name, pattern_transactions in pattern_groups.items():
            total_amount = sum(t.amount for t in pattern_transactions)
            avg_amount = total_amount / len(pattern_transactions) if pattern_transactions else 0
            pattern_analysis[pattern_name] = {
                "count": len(pattern_transactions),
                "total_amount": total_amount,
                "average_amount": avg_amount,
                "sample_transactions": [t.transaction_id for t in pattern_transactions[:5]],
            }
        return {"report_type": "pattern_analysis", "pattern_analysis": pattern_analysis}

    def _generate_risk_analysis_report(
        self, transactions: List[Transaction], report_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        risk_levels: Dict[str, list] = {"低风险": [], "中风险": [], "高风险": []}
        for t in transactions:
            if t.risk_score < 0.4:
                risk_levels["低风险"].append(t)
            elif t.risk_score < 0.7:
                risk_levels["中风险"].append(t)
            else:
                risk_levels["高风险"].append(t)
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
                "sample_transactions": [t.transaction_id for t in level_transactions[:5]],
            }
        return {"report_type": "risk_analysis", "risk_analysis": risk_analysis}
