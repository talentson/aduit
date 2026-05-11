from app.core.logger import logger
from collections import defaultdict
from typing import List

import numpy as np
from sklearn.cluster import DBSCAN
from sklearn.preprocessing import StandardScaler

from app.services.bank_flow.models import Transaction

# logger migrated to app.core.logger
class AnomaliesMixin:
    def detect_anomalies(self, method: str = "statistical") -> List[Transaction]:
        logger.info(f"开始使用 {method} 方法检测异常交易")
        if method == "statistical":
            return self._detect_anomalies_statistical()
        elif method == "cluster":
            return self._detect_anomalies_cluster()
        else:
            raise ValueError(f"不支持的检测方法: {method}")

    def _detect_anomalies_statistical(self) -> List[Transaction]:
        anomalies = []
        account_transactions: dict[str, list] = {}
        for transaction in self.transactions:
            if transaction.account_id not in account_transactions:
                account_transactions[transaction.account_id] = []
            account_transactions[transaction.account_id].append(transaction)

        for transactions in account_transactions.values():
            if len(transactions) >= 5:
                amounts = [t.amount for t in transactions]
                mean = np.mean(amounts)
                std = np.std(amounts)
                if std > 0:
                    for transaction in transactions:
                        z_score = abs((transaction.amount - mean) / std)
                        if z_score > 3:
                            transaction.risk_score = min(1.0, z_score / 5)
                            anomalies.append(transaction)

        logger.info(f"统计方法检测完成，发现 {len(anomalies)} 笔异常交易")
        return anomalies

    def _detect_anomalies_cluster(self) -> List[Transaction]:
        if len(self.transactions) < 10:
            return []

        features = []
        transaction_map = []
        for transaction in self.transactions:
            hour = transaction.transaction_date.hour
            is_weekday = 1 if transaction.transaction_date.weekday() < 5 else 0
            features.append([transaction.amount, hour, is_weekday])
            transaction_map.append(transaction)

        scaler = StandardScaler()
        scaled_features = scaler.fit_transform(features)
        dbscan = DBSCAN(eps=0.5, min_samples=5)
        clusters = dbscan.fit_predict(scaled_features)

        anomalies = []
        for i, cluster in enumerate(clusters):
            if cluster == -1:
                transaction = transaction_map[i]
                transaction.risk_score = 0.9
                anomalies.append(transaction)

        logger.info(f"聚类方法检测完成，发现 {len(anomalies)} 笔异常交易")
        return anomalies
