from app.core.logger import logger
from collections import Counter, defaultdict
from typing import Any, Dict

import networkx as nx
import numpy as np

from app.services.bank_flow.models import TransactionPattern

# logger migrated to app.core.logger
class VisualizationMixin:
    def generate_visualization_data(self) -> Dict[str, Any]:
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
        daily_stats: dict[str, dict] = {}
        for transaction in self.transactions:
            date_key = transaction.transaction_date.strftime("%Y-%m-%d")
            if date_key not in daily_stats:
                daily_stats[date_key] = {"count": 0, "amount": 0}
            daily_stats[date_key]["count"] += 1
            daily_stats[date_key]["amount"] += transaction.amount
        sorted_dates = sorted(daily_stats.keys())
        dates = sorted_dates
        counts = [daily_stats[date]["count"] for date in sorted_dates]
        amounts = [daily_stats[date]["amount"] for date in sorted_dates]
        return {"dates": dates, "counts": counts, "amounts": amounts}

    def _generate_amount_distribution(self) -> Dict[str, Any]:
        amounts = [t.amount for t in self.transactions]
        if amounts:
            stats = {
                "mean": float(np.mean(amounts)),
                "median": float(np.median(amounts)),
                "std": float(np.std(amounts)),
                "min": float(np.min(amounts)),
                "max": float(np.max(amounts)),
            }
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
        connections = []
        node_map = {}
        node_id = 0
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
        edges = []
        for source, target, data in self.flow_graph.edges(data=True):
            if source in node_map:
                edges.append(
                    {
                        "source": node_map[source],
                        "target": node_map.get(target, node_id),
                        "value": data["total_amount"],
                        "count": data["transaction_count"],
                    }
                )
        return {"nodes": connections, "edges": edges}

    def _generate_pattern_distribution(self) -> Dict[str, int]:
        pattern_counts = Counter(
            t.pattern for t in self.transactions if t.pattern != TransactionPattern.UNKNOWN
        )
        return {pattern.name: count for pattern, count in pattern_counts.items()}

    def _generate_risk_distribution(self) -> Dict[str, int]:
        risk_levels = {"低风险": 0, "中风险": 0, "高风险": 0}
        for transaction in self.transactions:
            if transaction.risk_score < 0.4:
                risk_levels["低风险"] += 1
            elif transaction.risk_score < 0.7:
                risk_levels["中风险"] += 1
            else:
                risk_levels["高风险"] += 1
        return risk_levels
