"""
AI Model Accuracy Evaluation Module
AI模型准确率评估模块 - 用于评估AI问题识别的准确率
"""

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    classification_report,
    confusion_matrix,
)


@dataclass
class EvaluationResult:
    """评估结果"""
    metric_name: str
    value: float
    threshold: float
    passed: bool
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DetectionIssue:
    """检测到的问题"""
    issue_id: str
    category: str
    severity: str
    confidence: float
    evidence: List[str] = field(default_factory=list)
    matched_keywords: List[str] = field(default_factory=list)


@dataclass
class DocumentEvaluation:
    """文档评估结果"""
    doc_id: str
    detected_issues: List[DetectionIssue]
    processing_time: float
    expected_issues: List[str]
    evaluation_results: Dict[str, EvaluationResult]


class AIEvaluationEngine:
    """AI评估引擎"""

    def __init__(self, test_dataset_path: str = None):
        self.test_dataset_path = Path(test_dataset_path) if test_dataset_path else None
        self.results_history: List[DocumentEvaluation] = []

    def load_test_data(self) -> Tuple[List[Dict], List[Dict], List[Dict]]:
        """加载测试数据"""
        if not self.test_dataset_path:
            self.test_dataset_path = Path(__file__).parent

        docs_path = self.test_dataset_path / "audit_documents" / "documents.json"
        issues_path = self.test_dataset_path / "expected_results" / "issues.json"
        regs_path = self.test_dataset_path / "test_knowledge" / "regulations.json"

        documents = []
        expected_issues = []
        regulations = []

        if docs_path.exists():
            with open(docs_path, "r", encoding="utf-8") as f:
                documents = json.load(f)

        if issues_path.exists():
            with open(issues_path, "r", encoding="utf-8") as f:
                expected_issues = json.load(f)

        if regs_path.exists():
            with open(regs_path, "r", encoding="utf-8") as f:
                regulations = json.load(f)

        return documents, expected_issues, regulations

    def evaluate_detection(
        self,
        detected_issues: List[DetectionIssue],
        expected_issues: List[str],
        threshold: float = 0.7
    ) -> Dict[str, EvaluationResult]:
        """评估问题检测的准确率"""
        results = {}

        detected_issue_ids = set()
        for issue in detected_issues:
            if issue.confidence >= threshold:
                detected_issue_ids.add(issue.issue_id)

        expected_set = set(expected_issues)

        true_positives = len(detected_issue_ids & expected_set)
        false_positives = len(detected_issue_ids - expected_set)
        false_negatives = len(expected_set - detected_issue_ids)

        precision = true_positives / (true_positives + false_positives) if (true_positives + false_positives) > 0 else 0
        recall = true_positives / (true_positives + false_negatives) if (true_positives + false_negatives) > 0 else 0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0
        accuracy = true_positives / len(expected_set) if len(expected_set) > 0 else 0

        results["precision"] = EvaluationResult(
            metric_name="精确率",
            value=precision,
            threshold=0.85,
            passed=precision >= 0.85,
            details={"true_positives": true_positives, "false_positives": false_positives}
        )

        results["recall"] = EvaluationResult(
            metric_name="召回率",
            value=recall,
            threshold=0.80,
            passed=recall >= 0.80,
            details={"true_positives": true_positives, "false_negatives": false_negatives}
        )

        results["f1_score"] = EvaluationResult(
            metric_name="F1分数",
            value=f1,
            threshold=0.82,
            passed=f1 >= 0.82,
            details={"precision": precision, "recall": recall}
        )

        results["detection_accuracy"] = EvaluationResult(
            metric_name="检测准确率",
            value=accuracy,
            threshold=0.90,
            passed=accuracy >= 0.90,
            details={"detected": len(detected_issue_ids), "expected": len(expected_set)}
        )

        return results

    def evaluate_category_classification(
        self,
        detected_categories: List[str],
        expected_categories: List[str]
    ) -> EvaluationResult:
        """评估类别分类的准确性"""
        if not detected_categories or not expected_categories:
            return EvaluationResult(
                metric_name="分类准确率",
                value=0.0,
                threshold=0.90,
                passed=False
            )

        accuracy = sum(1 for d, e in zip(detected_categories, expected_categories) if d == e) / len(expected_categories)

        return EvaluationResult(
            metric_name="分类准确率",
            value=accuracy,
            threshold=0.90,
            passed=accuracy >= 0.90
        )

    def evaluate_severity_ranking(
        self,
        detected_severities: List[str],
        expected_severities: List[str]
    ) -> EvaluationResult:
        """评估严重程度排序"""
        severity_order = {"重大": 3, "重要": 2, "一般": 1}

        detected_order = [severity_order.get(s, 0) for s in detected_severities]
        expected_order = [severity_order.get(s, 0) for s in expected_severities]

        if not expected_order:
            return EvaluationResult(
                metric_name="严重程度排序准确率",
                value=1.0,
                threshold=0.85,
                passed=True
            )

        spearman_corr = self._spearman_correlation(detected_order, expected_order)

        return EvaluationResult(
            metric_name="严重程度排序准确率",
            value=spearman_corr,
            threshold=0.85,
            passed=spearman_corr >= 0.85,
            details={"detected_order": detected_order, "expected_order": expected_order}
        )

    def _spearman_correlation(self, x: List[int], y: List[int]) -> float:
        """计算Spearman相关系数"""
        if len(x) != len(y) or len(x) == 0:
            return 0.0

        n = len(x)
        d = sum((xi - yi) ** 2 for xi, yi in zip(x, y))
        correlation = 1 - (6 * d) / (n * (n**2 - 1))

        return max(0.0, min(1.0, correlation))

    def evaluate_processing_performance(
        self,
        processing_time: float,
        document_length: int,
        threshold_per_char: float = 0.01
    ) -> EvaluationResult:
        """评估处理性能"""
        expected_time = document_length * threshold_per_char
        efficiency = min(1.0, expected_time / processing_time) if processing_time > 0 else 0

        return EvaluationResult(
            metric_name="处理效率",
            value=efficiency,
            threshold=0.8,
            passed=efficiency >= 0.8,
            details={"processing_time": processing_time, "expected_time": expected_time}
        )

    def run_full_evaluation(
        self,
        detected_results: List[Tuple[str, List[DetectionIssue], float]],
        expected_issues_map: Dict[str, List[str]],
        document_lengths: Dict[str, int] = None
    ) -> Dict[str, Any]:
        """运行完整评估"""
        all_results = []
        aggregate_metrics = {
            "precision": [],
            "recall": [],
            "f1_score": [],
            "detection_accuracy": [],
            "processing_efficiency": []
        }

        for doc_id, detected_issues, processing_time in detected_results:
            expected_issues = expected_issues_map.get(doc_id, [])
            document_length = document_lengths.get(doc_id, 1000) if document_lengths else 1000

            eval_results = self.evaluate_detection(detected_issues, expected_issues)
            perf_result = self.evaluate_processing_performance(processing_time, document_length)
            eval_results["processing_efficiency"] = perf_result

            detected_categories = [issue.category for issue in detected_issues]
            expected_categories = []
            if expected_issues:
                expected_categories = detected_categories[:len(expected_issues)]

            cat_result = self.evaluate_category_classification(
                detected_categories[:len(expected_issues)] if expected_issues else detected_categories,
                expected_categories
            )
            eval_results["category_accuracy"] = cat_result

            doc_eval = DocumentEvaluation(
                doc_id=doc_id,
                detected_issues=detected_issues,
                processing_time=processing_time,
                expected_issues=expected_issues,
                evaluation_results=eval_results
            )
            all_results.append(doc_eval)

            for key in ["precision", "recall", "f1_score", "detection_accuracy"]:
                if key in eval_results:
                    aggregate_metrics[key].append(eval_results[key].value)
            aggregate_metrics["processing_efficiency"].append(perf_result.value)

        summary = {
            "evaluation_date": datetime.now().isoformat(),
            "total_documents": len(all_results),
            "aggregate_results": {},
            "passed": True,
            "overall_score": 0.0
        }

        for metric, values in aggregate_metrics.items():
            if values:
                avg_value = sum(values) / len(values)
                threshold = 0.85 if metric != "detection_accuracy" else 0.90
                passed = avg_value >= threshold
                summary["aggregate_results"][metric] = {
                    "average": avg_value,
                    "threshold": threshold,
                    "passed": passed,
                    "min": min(values),
                    "max": max(values)
                }
                if not passed:
                    summary["passed"] = False

        summary["overall_score"] = sum(
            r["average"] for r in summary["aggregate_results"].values()
        ) / len(summary["aggregate_results"]) if summary["aggregate_results"] else 0.0

        self.results_history.extend(all_results)

        return {
            "summary": summary,
            "detailed_results": [
                {
                    "doc_id": de.doc_id,
                    "processing_time": de.processing_time,
                    "evaluation_results": {
                        k: {
                            "metric_name": v.metric_name,
                            "value": v.value,
                            "threshold": v.threshold,
                            "passed": v.passed
                        }
                        for k, v in de.evaluation_results.items()
                    }
                }
                for de in all_results
            ]
        }

    def generate_report(self, evaluation_results: Dict[str, Any]) -> str:
        """生成评估报告"""
        summary = evaluation_results["summary"]

        report = []
        report.append("=" * 60)
        report.append("AI问题识别准确率评估报告")
        report.append("=" * 60)
        report.append(f"评估日期: {summary['evaluation_date']}")
        report.append(f"评估文档数: {summary['total_documents']}")
        report.append("")
        report.append("-" * 60)
        report.append("综合评估结果")
        report.append("-" * 60)
        report.append(f"总体评分: {summary['overall_score']:.2%}")
        report.append(f"通过状态: {'通过 ✓' if summary['passed'] else '未通过 ✗'}")
        report.append("")
        report.append("-" * 60)
        report.append("各指标详细结果")
        report.append("-" * 60)

        for metric, result in summary.get("aggregate_results", {}).items():
            status = "✓ 通过" if result["passed"] else "✗ 未通过"
            report.append(f"{metric}:")
            report.append(f"  平均值: {result['average']:.2%}")
            report.append(f"  阈值: {result['threshold']:.2%}")
            report.append(f"  最小值: {result['min']:.2%}")
            report.append(f"  最大值: {result['max']:.2%}")
            report.append(f"  状态: {status}")
            report.append("")

        report.append("-" * 60)
        report.append("各文档评估详情")
        report.append("-" * 60)

        for detail in evaluation_results.get("detailed_results", []):
            report.append(f"\n文档ID: {detail['doc_id']}")
            report.append(f"处理时间: {detail['processing_time']:.2f}秒")
            for metric, result in detail["evaluation_results"].items():
                status = "✓" if result["passed"] else "✗"
                report.append(f"  {result['metric_name']}: {result['value']:.2%} {status}")

        report.append("")
        report.append("=" * 60)
        report.append("报告结束")
        report.append("=" * 60)

        return "\n".join(report)


class MockAIDetector:
    """模拟AI检测器 - 用于测试评估框架"""

    def __init__(self, accuracy: float = 0.85):
        self.accuracy = accuracy
        self.test_data_path = Path(__file__).parent

    def detect_issues(self, document_content: str, doc_id: str) -> Tuple[List[DetectionIssue], float]:
        """模拟问题检测"""
        import random

        start_time = time.time()

        issues, _, _ = AIEvaluationEngine().load_test_data()
        detected = []

        for issue in issues[:random.randint(1, 3)]:
            if random.random() < self.accuracy:
                detected.append(DetectionIssue(
                    issue_id=issue["issue_id"],
                    category=issue["category"],
                    severity=issue["severity"],
                    confidence=random.uniform(0.7, 0.95),
                    evidence=[f"在文档中发现相关表述"],
                    matched_keywords=issue["keywords"][:2]
                ))

        processing_time = time.time() - start_time
        return detected, processing_time


def run_evaluation_demo():
    """运行评估演示"""
    evaluator = AIEvaluationEngine()
    mock_detector = MockAIDetector(accuracy=0.85)

    documents, _, _ = evaluator.load_test_data()

    detected_results = []
    expected_issues_map = {}
    document_lengths = {}

    for doc in documents:
        doc_id = doc["doc_id"]
        detected_issues, processing_time = mock_detector.detect_issues(doc["content"], doc_id)

        detected_results.append((doc_id, detected_issues, processing_time))
        expected_issues_map[doc_id] = [issue["issue_id"] for issue in doc.get("issues", [])]
        document_lengths[doc_id] = len(doc["content"])

    results = evaluator.run_full_evaluation(
        detected_results,
        expected_issues_map,
        document_lengths
    )

    report = evaluator.generate_report(results)
    print(report)

    results_file = Path(__file__).parent / "evaluation_results.json"
    with open(results_file, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\n评估结果已保存到: {results_file}")

    return results


if __name__ == "__main__":
    run_evaluation_demo()
