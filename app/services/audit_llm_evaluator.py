"""审计LLM评估基准工具"""

import json
import time
from typing import List, Dict, Any, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from app.core.logger import logger


EVAL_RESULTS_DIR = Path("app/data/evaluation_results")


@dataclass
class EvalTask:
    """评估任务"""
    task_id: str
    task_type: str
    input_text: str
    expected_output: str
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class EvalResult:
    """评估结果"""
    task_id: str
    task_type: str
    predicted: str
    expected: str
    metrics: Dict[str, float] = field(default_factory=dict)
    latency: float = 0.0
    success: bool = True
    error: str = ""


@dataclass
class BenchmarkReport:
    """基准测试报告"""
    model_name: str
    timestamp: str
    total_tasks: int
    results: List[EvalResult] = field(default_factory=list)
    summary: Dict[str, Dict[str, float]] = field(default_factory=dict)


class AuditLLMEvaluator:
    """审计LLM评估器"""

    def __init__(self, llm_service=None):
        self.llm = llm_service
        EVAL_RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    def calculate_exact_match(self, predicted: str, expected: str) -> float:
        """计算精确匹配分数"""
        return 1.0 if predicted.strip() == expected.strip() else 0.0

    def calculate_keyword_match(self, predicted: str, expected: str) -> float:
        """计算关键词匹配分数"""
        expected_keywords = set(expected.split())
        predicted_keywords = set(predicted.split())

        if not expected_keywords:
            return 0.0

        matches = expected_keywords.intersection(predicted_keywords)
        return len(matches) / len(expected_keywords)

    def calculate_rouge_l(self, predicted: str, expected: str) -> float:
        """计算ROUGE-L分数（简化版）"""
        pred_tokens = list(predicted)
        exp_tokens = list(expected)

        if not pred_tokens or not exp_tokens:
            return 0.0

        lcs_length = self._lcs_length(pred_tokens, exp_tokens)

        if lcs_length == 0:
            return 0.0

        precision = lcs_length / len(pred_tokens)
        recall = lcs_length / len(exp_tokens)

        if precision + recall == 0:
            return 0.0

        return 2 * precision * recall / (precision + recall)

    def _lcs_length(self, x: List, y: List) -> int:
        """计算最长公共子序列长度"""
        m, n = len(x), len(y)
        dp = [[0] * (n + 1) for _ in range(m + 1)]

        for i in range(1, m + 1):
            for j in range(1, n + 1):
                if x[i-1] == y[j-1]:
                    dp[i][j] = dp[i-1][j-1] + 1
                else:
                    dp[i][j] = max(dp[i-1][j], dp[i][j-1])

        return dp[m][n]

    async def evaluate_task(self, task: EvalTask) -> EvalResult:
        """评估单个任务"""
        start_time = time.time()

        try:
            if self.llm:
                response = await self.llm.chat([{"role": "user", "content": task.input_text}])
            else:
                response = ""

            latency = time.time() - start_time

            metrics = {
                "exact_match": self.calculate_exact_match(response, task.expected_output),
                "keyword_match": self.calculate_keyword_match(response, task.expected_output),
                "rouge_l": self.calculate_rouge_l(response, task.expected_output)
            }

            return EvalResult(
                task_id=task.task_id,
                task_type=task.task_type,
                predicted=response,
                expected=task.expected_output,
                metrics=metrics,
                latency=latency,
                success=True
            )

        except Exception as e:
            logger.error(f"任务评估失败 {task.task_id}: {e}")
            return EvalResult(
                task_id=task.task_id,
                task_type=task.task_type,
                predicted="",
                expected=task.expected_output,
                latency=time.time() - start_time,
                success=False,
                error=str(e)
            )

    async def run_benchmark(
        self,
        tasks: List[EvalTask],
        model_name: str = "unknown"
    ) -> BenchmarkReport:
        """运行基准测试"""
        results = []

        for task in tasks:
            result = await self.evaluate_task(task)
            results.append(result)

        summary = self._calculate_summary(results)

        report = BenchmarkReport(
            model_name=model_name,
            timestamp=datetime.now().isoformat(),
            total_tasks=len(tasks),
            results=results,
            summary=summary
        )

        self._save_report(report)

        return report

    def _calculate_summary(self, results: List[EvalResult]) -> Dict[str, Dict[str, float]]:
        """计算汇总统计"""
        task_types = {}
        overall_metrics = {
            "exact_match": [],
            "keyword_match": [],
            "rouge_l": [],
            "latency": []
        }

        for result in results:
            if result.task_type not in task_types:
                task_types[result.task_type] = {
                    "exact_match": [],
                    "keyword_match": [],
                    "rouge_l": [],
                    "latency": []
                }

            for metric_name, value in result.metrics.items():
                task_types[result.task_type][metric_name].append(value)
                overall_metrics[metric_name].append(value)

            task_types[result.task_type]["latency"].append(result.latency)
            overall_metrics["latency"].append(result.latency)

        summary = {}
        for task_type, metrics in task_types.items():
            summary[task_type] = {
                k: sum(v) / len(v) if v else 0.0
                for k, v in metrics.items()
            }

        summary["overall"] = {
            k: sum(v) / len(v) if v else 0.0
            for k, v in overall_metrics.items()
        }

        return summary

    def _save_report(self, report: BenchmarkReport):
        """保存评估报告"""
        output_path = EVAL_RESULTS_DIR / f"benchmark_{report.model_name}_{report.timestamp.replace(':', '-')}.json"

        report_dict = {
            "model_name": report.model_name,
            "timestamp": report.timestamp,
            "total_tasks": report.total_tasks,
            "summary": report.summary,
            "results": [
                {
                    "task_id": r.task_id,
                    "task_type": r.task_type,
                    "predicted": r.predicted[:500],
                    "expected": r.expected[:500],
                    "metrics": r.metrics,
                    "latency": r.latency,
                    "success": r.success,
                    "error": r.error
                }
                for r in report.results
            ]
        }

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(report_dict, f, ensure_ascii=False, indent=2)

        logger.info(f"评估报告已保存到 {output_path}")


def create_sample_eval_tasks() -> List[EvalTask]:
    """创建示例评估任务"""
    return [
        EvalTask(
            task_id="ner_001",
            task_type="sentence_ner",
            input_text="通过对证券公司审计，发现存在违规行为",
            expected_output="证券公司, ORG\n违规行为, audit_issue"
        ),
        EvalTask(
            task_id="qa_001",
            task_type="paragraph_qa",
            input_text="什么是内部审计？",
            expected_output="内部审计是指组织内部设立的独立评价职能"
        ),
        EvalTask(
            task_id="legal_001",
            task_type="paragraph_legal",
            input_text="专项资金挪用适用哪些法规？",
            expected_output="预算法\n财政违法行为处罚处分条例"
        )
    ]


def create_audit_llm_evaluator(llm_service=None) -> AuditLLMEvaluator:
    """创建审计LLM评估器实例"""
    return AuditLLMEvaluator(llm_service)
