"""
审计问题识别性能评估模块

提供准确率、召回率、F1分数等评估指标
"""

import csv
import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class EvaluationMetrics:
    """评估指标"""

    # 基础指标
    total_predicted: int = 0
    total_actual: int = 0
    true_positives: int = 0
    false_positives: int = 0
    false_negatives: int = 0

    # 性能指标
    precision: float = 0.0
    recall: float = 0.0
    f1_score: float = 0.0
    accuracy: float = 0.0

    # 置信度指标
    avg_confidence: float = 0.0
    high_confidence_ratio: float = 0.0

    # 效率指标
    processing_time: float = 0.0
    text_length: int = 0

    def calculate(self):
        """计算指标"""
        if self.total_predicted > 0:
            self.precision = self.true_positives / self.total_predicted

        if self.total_actual > 0:
            self.recall = self.true_positives / self.total_actual

        if self.precision + self.recall > 0:
            self.f1_score = 2 * (self.precision * self.recall) / (self.precision + self.recall)

        total = self.true_positives + self.false_positives + self.false_negatives
        if total > 0:
            self.accuracy = self.true_positives / total


@dataclass
class TestCase:
    """测试用例"""

    id: str
    name: str
    text: str
    expected_issues: List[Dict[str, Any]]
    category: str = "general"
    difficulty: str = "medium"


class AuditEvaluator:
    """审计分析器评估器"""

    def __init__(self, analyzer):
        self.analyzer = analyzer
        self.test_cases: List[TestCase] = []
        self.results: List[Dict] = []

    def load_test_cases(self, file_path: str):
        """加载测试用例"""
        path = Path(file_path)
        if not path.exists():
            logger.info(f"测试文件不存在: {file_path}")
            return

        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        for item in data.get("test_cases", []):
            test_case = TestCase(
                id=item["id"],
                name=item["name"],
                text=item["text"],
                expected_issues=item["expected_issues"],
                category=item.get("category", "general"),
                difficulty=item.get("difficulty", "medium"),
            )
            self.test_cases.append(test_case)

        logger.info(f"加载了 {len(self.test_cases)} 个测试用例")

    def evaluate(self, test_case: TestCase) -> EvaluationMetrics:
        """评估单个测试用例"""
        start_time = time.time()

        # 运行分析器
        parsed_data = {"documents": [{"text": test_case.text}], "tables": [], "texts": []}
        result = self.analyzer.analyze(
            parsed_data, project_name="测试项目", audit_target="测试单位", audit_period="2024年"
        )

        processing_time = time.time() - start_time

        predicted_issues = result.get("issues", [])
        expected_issues = test_case.expected_issues

        # 计算匹配
        true_positives = 0
        false_positives = 0
        false_negatives = 0

        matched_expected = set()

        for pred in predicted_issues:
            matched = False
            for i, exp in enumerate(expected_issues):
                if i in matched_expected:
                    continue

                if self._is_match(pred, exp):
                    true_positives += 1
                    matched_expected.add(i)
                    matched = True
                    break

            if not matched:
                false_positives += 1

        false_negatives = len(expected_issues) - len(matched_expected)

        # 计算置信度统计
        confidences = [p.get("confidence", 0) for p in predicted_issues]
        avg_confidence = sum(confidences) / len(confidences) if confidences else 0
        high_confidence = len([c for c in confidences if c >= 0.8])

        metrics = EvaluationMetrics(
            total_predicted=len(predicted_issues),
            total_actual=len(expected_issues),
            true_positives=true_positives,
            false_positives=false_positives,
            false_negatives=false_negatives,
            avg_confidence=avg_confidence,
            high_confidence_ratio=(
                high_confidence / len(predicted_issues) if predicted_issues else 0
            ),
            processing_time=processing_time,
            text_length=len(test_case.text),
        )
        metrics.calculate()

        return metrics

    def _is_match(self, predicted: Dict, expected: Dict) -> bool:
        """判断预测问题是否与期望问题匹配"""
        # 类别匹配
        if predicted.get("category") != expected.get("category"):
            return False

        # 关键词匹配（简单实现）
        pred_desc = predicted.get("description", "").lower()
        exp_keywords = expected.get("keywords", [])

        matched_keywords = sum(1 for kw in exp_keywords if kw.lower() in pred_desc)
        keyword_ratio = matched_keywords / len(exp_keywords) if exp_keywords else 0

        return keyword_ratio >= 0.5

    def run_full_evaluation(self) -> Dict[str, Any]:
        """运行完整评估"""
        if not self.test_cases:
            logger.info("没有测试用例，请先加载")
            return {}

        all_metrics = []
        detailed_results = []

        for test_case in self.test_cases:
            logger.info(f"评估: {test_case.name}")
            metrics = self.evaluate(test_case)
            all_metrics.append(metrics)

            detailed_results.append(
                {
                    "test_case_id": test_case.id,
                    "test_case_name": test_case.name,
                    "category": test_case.category,
                    "difficulty": test_case.difficulty,
                    "metrics": asdict(metrics),
                }
            )

        # 计算总体指标
        total_tp = sum(m.true_positives for m in all_metrics)
        total_fp = sum(m.false_positives for m in all_metrics)
        total_fn = sum(m.false_negatives for m in all_metrics)

        overall_precision = total_tp / (total_tp + total_fp) if (total_tp + total_fp) > 0 else 0
        overall_recall = total_tp / (total_tp + total_fn) if (total_tp + total_fn) > 0 else 0
        overall_f1 = (
            2 * (overall_precision * overall_recall) / (overall_precision + overall_recall)
            if (overall_precision + overall_recall) > 0
            else 0
        )

        avg_processing_time = sum(m.processing_time for m in all_metrics) / len(all_metrics)

        summary = {
            "overall": {
                "precision": round(overall_precision, 4),
                "recall": round(overall_recall, 4),
                "f1_score": round(overall_f1, 4),
                "avg_processing_time": round(avg_processing_time, 2),
                "total_test_cases": len(self.test_cases),
            },
            "detailed_results": detailed_results,
        }

        self.results = detailed_results
        return summary

    def export_report(self, output_path: str):
        """导出评估报告"""
        if not self.results:
            logger.info("没有评估结果，请先运行评估")
            return

        # JSON报告
        json_path = Path(output_path).with_suffix(".json")
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(self.results, f, ensure_ascii=False, indent=2)

        # CSV报告
        csv_path = Path(output_path).with_suffix(".csv")
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(
                [
                    "测试ID",
                    "测试名称",
                    "类别",
                    "难度",
                    "精确率",
                    "召回率",
                    "F1分数",
                    "准确率",
                    "平均置信度",
                    "处理时间(秒)",
                ]
            )

            for result in self.results:
                m = result["metrics"]
                writer.writerow(
                    [
                        result["test_case_id"],
                        result["test_case_name"],
                        result["category"],
                        result["difficulty"],
                        round(m["precision"], 4),
                        round(m["recall"], 4),
                        round(m["f1_score"], 4),
                        round(m["accuracy"], 4),
                        round(m["avg_confidence"], 4),
                        round(m["processing_time"], 2),
                    ]
                )

        logger.info(f"报告已导出: {json_path}, {csv_path}")


# 创建示例测试用例
def create_sample_test_cases() -> List[TestCase]:
    """创建示例测试用例"""
    return [
        TestCase(
            id="TC001",
            name="虚列支出识别测试",
            text="""
            经审计发现，某单位在2024年1月至6月期间，通过虚列办公用品支出的方式，
            套取财政资金共计50万元。具体表现为：虚构采购合同，虚开发票，
            实际并未采购相关办公用品。该行为违反了《财政违法行为处罚处分条例》相关规定。
            """,
            expected_issues=[
                {"category": "财务违规", "keywords": ["虚列支出", "套取资金"], "severity": "重大"}
            ],
            category="财务审计",
            difficulty="easy",
        ),
        TestCase(
            id="TC002",
            name="预算管理问题识别测试",
            text="""
            审计发现，某部门2024年度预算执行率仅为45%，大量项目资金闲置未用。
            同时，部分项目存在无预算支出的情况，涉及金额约120万元。
            预算编制不科学，执行监控不到位，影响了财政资金使用效益。
            """,
            expected_issues=[
                {
                    "category": "预算管理",
                    "keywords": ["预算执行率低", "无预算支出"],
                    "severity": "重要",
                }
            ],
            category="预算审计",
            difficulty="medium",
        ),
        TestCase(
            id="TC003",
            name="资产管理问题识别测试",
            text="""
            经实地盘点和账面核对，发现该单位存在账实不符的情况。
            有价值约200万元的固定资产未入账管理，同时部分设备长期闲置，
            资产使用效率低下。资产管理不规范，存在国有资产流失风险。
            """,
            expected_issues=[
                {
                    "category": "资产管理",
                    "keywords": ["账实不符", "资产未入账", "资产闲置"],
                    "severity": "重要",
                }
            ],
            category="资产审计",
            difficulty="medium",
        ),
    ]


# 保存示例测试用例
def save_sample_test_cases(output_path: str = "test_cases.json"):
    """保存示例测试用例"""
    test_cases = create_sample_test_cases()
    data = {
        "test_cases": [
            {
                "id": tc.id,
                "name": tc.name,
                "text": tc.text,
                "expected_issues": tc.expected_issues,
                "category": tc.category,
                "difficulty": tc.difficulty,
            }
            for tc in test_cases
        ]
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    logger.info(f"示例测试用例已保存: {output_path}")


if __name__ == "__main__":
    # 创建示例测试用例
    save_sample_test_cases("test_cases_sample.json")
