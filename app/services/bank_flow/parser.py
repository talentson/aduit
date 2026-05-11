"""
增强版银行流水分析器 - 解析模块
"""
import hashlib
from app.core.logger import logger
from datetime import datetime
from typing import Any, Dict, List, Optional

import pandas as pd

from app.services.bank_flow.models import (
    AccountType,
    BankAccount,
    Transaction,
    TransactionType,
)

# logger migrated to app.core.logger
class ParserMixin:
    """银行流水解析混合类"""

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
        account_stats: Dict[str, int] = {}

        for file_path in file_paths:
            try:
                transactions = self._parse_bank_statement(file_path)
                self.transactions.extend(transactions)

                for trans in transactions:
                    account_stats[trans.account_id] = account_stats.get(trans.account_id, 0) + 1

                imported_count += 1
                logger.info(f"成功导入文件: {file_path}")

            except Exception as e:
                logger.error(f"导入文件失败 {file_path}: {e}")
                error_count += 1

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
        if file_path.endswith(".csv"):
            df = pd.read_csv(file_path, encoding="utf-8")
        elif file_path.endswith((".xlsx", ".xls")):
            df = pd.read_excel(file_path)
        else:
            raise ValueError(f"不支持的文件格式: {file_path}")

        transactions: List[Transaction] = []
        field_mapping = self._identify_field_mapping(df.columns.tolist())

        for _, row in df.iterrows():
            try:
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
            account_number = str(row[field_mapping.get("account_number", "")])
            account_name = str(row[field_mapping.get("account_name", "")])
            transaction_date = self._parse_date(row[field_mapping.get("transaction_date", "")])
            amount = float(row[field_mapping.get("amount", "")])

            account_type = self._classify_account_type(account_number, account_name)

            account = BankAccount(
                account_number=account_number,
                account_name=account_name,
                account_type=account_type,
            )

            if account.account_id not in self.accounts:
                self.accounts[account.account_id] = account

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
        personal_indicators = ["个人", "私人", "本人", "个人账户"]
        corporate_indicators = ["公司", "企业", "有限", "股份", "集团", "事务所", "中心"]

        account_name_lower = account_name.lower()

        if any(indicator in account_name_lower for indicator in personal_indicators):
            return AccountType.PERSONAL

        if any(indicator in account_name_lower for indicator in corporate_indicators):
            return AccountType.CORPORATE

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
                except ValueError as exc:
                    logger.warning(f"[services.bank_flow.parser] Silent ValueError: {exc}", exc_info=True)
                    continue

        return datetime.now()

    def _update_account_info(self):
        """更新账户信息"""
        for transaction in self.transactions:
            account = self.accounts.get(transaction.account_id)
            if account and transaction.balance_after is not None:
                account.balance = transaction.balance_after
