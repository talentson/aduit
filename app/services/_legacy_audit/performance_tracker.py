#!/usr/bin/env python3
"""
审计分析性能指标跟踪器
"""

import json
import os
import time
from datetime import datetime
from collections import defaultdict, Counter
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any

from app.core.logger import logger


@dataclass
class PerformanceMetrics:
    """性能指标数据类"""
    timestamp: float
    analysis_time: float
    text_length: int
    total_issues: int
    severity_stats: Dict[str, int]
    rules_matched: int
    true_positives: int = 0
    false_positives: int = 0
    false_negatives: int = 0
    precision: float = 0.0
    recall: float = 0.0
    f1_score: float = 0.0
    model_used: Optional[str] = None
    model_analysis_time: Optional[float] = None
    user_feedback: Optional[Dict] = None


class AuditPerformanceTracker:
    """审计性能跟踪器"""

    def __init__(self, metrics_file: str = "audit_performance.json"):
        self.metrics_file = metrics_file
        self.metrics_history = self._load_metrics()
        self._lock = None

    def _load_metrics(self) -> List[PerformanceMetrics]:
        """加载历史性能指标"""
        if os.path.exists(self.metrics_file):
            try:
                with open(self.metrics_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    metrics = []
                    for item in data:
                        metrics.append(PerformanceMetrics(**item))
                    return metrics
            except Exception as e:
                logger.error(f"加载性能指标失败: {e}")
                return []
        return []

    def _save_metrics(self):
        """保存性能指标"""
        try:
            data = []
            for metric in self.metrics_history:
                data.append(metric.__dict__)
            with open(self.metrics_file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"保存性能指标失败: {e}")

    def record_metrics(self, metrics: PerformanceMetrics):
        """记录性能指标"""
        self.metrics_history.append(metrics)
        # 只保留最近1000条记录
        if len(self.metrics_history) > 1000:
            self.metrics_history = self.metrics_history[-1000:]
        self._save_metrics()

    def get_recent_metrics(self, days: int = 7) -> List[PerformanceMetrics]:
        """获取最近几天的性能指标"""
        cutoff_time = time.time() - (days * 24 * 3600)
        return [m for m in self.metrics_history if m.timestamp >= cutoff_time]

    def get_average_metrics(self, days: int = 7) -> Dict[str, Any]:
        """获取平均性能指标"""
        recent_metrics = self.get_recent_metrics(days)
        if not recent_metrics:
            return {}

        total_analysis_time = sum(m.analysis_time for m in recent_metrics)
        total_text_length = sum(m.text_length for m in recent_metrics)
        total_issues = sum(m.total_issues for m in recent_metrics)
        total_rules_matched = sum(m.rules_matched for m in recent_metrics)
        
        severity_counts = defaultdict(int)
        for m in recent_metrics:
            for severity, count in m.severity_stats.items():
                severity_counts[severity] += count

        # 计算平均识别率
        total_true_positives = sum(m.true_positives for m in recent_metrics)
        total_false_positives = sum(m.false_positives for m in recent_metrics)
        total_false_negatives = sum(m.false_negatives for m in recent_metrics)

        precision = 0.0
        recall = 0.0
        f1_score = 0.0
        
        if total_true_positives + total_false_positives > 0:
            precision = total_true_positives / (total_true_positives + total_false_positives)
        if total_true_positives + total_false_negatives > 0:
            recall = total_true_positives / (total_true_positives + total_false_negatives)
        if precision + recall > 0:
            f1_score = 2 * (precision * recall) / (precision + recall)

        return {
            "average_analysis_time": total_analysis_time / len(recent_metrics),
            "average_text_length": total_text_length / len(recent_metrics),
            "average_issues_per_analysis": total_issues / len(recent_metrics),
            "average_rules_matched": total_rules_matched / len(recent_metrics),
            "total_analyses": len(recent_metrics),
            "total_issues_found": total_issues,
            "severity_distribution": dict(severity_counts),
            "precision": precision,
            "recall": recall,
            "f1_score": f1_score,
            "time_range": f"最近 {days} 天"
        }

    def get_trend_analysis(self, days: int = 30) -> Dict[str, Any]:
        """获取性能趋势分析"""
        recent_metrics = self.get_recent_metrics(days)
        if not recent_metrics:
            return {}

        # 按天分组
        daily_metrics = defaultdict(list)
        for metric in recent_metrics:
            date_key = datetime.fromtimestamp(metric.timestamp).strftime("%Y-%m-%d")
            daily_metrics[date_key].append(metric)

        # 计算每天的平均值
        daily_trends = {}
        for date, metrics in daily_metrics.items():
            avg_analysis_time = sum(m.analysis_time for m in metrics) / len(metrics)
            avg_issues = sum(m.total_issues for m in metrics) / len(metrics)
            avg_rules_matched = sum(m.rules_matched for m in metrics) / len(metrics)
            
            # 计算准确率趋势
            total_tp = sum(m.true_positives for m in metrics)
            total_fp = sum(m.false_positives for m in metrics)
            total_fn = sum(m.false_negatives for m in metrics)
            
            precision = 0.0
            recall = 0.0
            f1 = 0.0
            
            if total_tp + total_fp > 0:
                precision = total_tp / (total_tp + total_fp)
            if total_tp + total_fn > 0:
                recall = total_tp / (total_tp + total_fn)
            if precision + recall > 0:
                f1 = 2 * (precision * recall) / (precision + recall)

            daily_trends[date] = {
                "analysis_time": avg_analysis_time,
                "issues_found": avg_issues,
                "rules_matched": avg_rules_matched,
                "precision": precision,
                "recall": recall,
                "f1_score": f1,
                "analysis_count": len(metrics)
            }

        return daily_trends

    def get_issue_category_distribution(self, days: int = 30) -> Dict[str, int]:
        """获取问题类别分布"""
        # 这里需要从实际的分析结果中获取，暂时返回空字典
        # 实际实现时需要记录每个分析的问题类别
        return {}

    def update_with_feedback(self, analysis_id: str, feedback: Dict):
        """根据用户反馈更新性能指标"""
        # 实际实现时需要根据分析ID找到对应的指标记录并更新
        pass

    def generate_performance_report(self, days: int = 30) -> str:
        """生成性能报告"""
        average_metrics = self.get_average_metrics(days)
        trend_analysis = self.get_trend_analysis(days)

        report = f"""# 审计分析性能报告

## 报告时间
{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

## 时间范围
最近 {days} 天

## 总体指标
- 分析次数: {average_metrics.get('total_analyses', 0)}
- 平均分析时间: {average_metrics.get('average_analysis_time', 0):.2f} 秒
- 平均文本长度: {average_metrics.get('average_text_length', 0):.0f} 字符
- 平均发现问题数: {average_metrics.get('average_issues_per_analysis', 0):.2f}
- 平均匹配规则数: {average_metrics.get('average_rules_matched', 0):.2f}
- 总发现问题数: {average_metrics.get('total_issues_found', 0)}

## 问题严重程度分布
{json.dumps(average_metrics.get('severity_distribution', {}), ensure_ascii=False, indent=2)}

## 识别率指标
- 精确率 (Precision): {average_metrics.get('precision', 0):.2f}
- 召回率 (Recall): {average_metrics.get('recall', 0):.2f}
- F1 分数: {average_metrics.get('f1_score', 0):.2f}

## 性能趋势
{json.dumps(trend_analysis, ensure_ascii=False, indent=2)}

## 改进建议
1. 基于识别率指标，优化规则匹配逻辑
2. 针对高频问题类别，增强相关规则
3. 分析性能瓶颈，优化处理速度
"""

        return report


# 全局性能跟踪器实例
performance_tracker = AuditPerformanceTracker()
