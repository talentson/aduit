"""
审计模型评估模块
基于AuditWen论文(arXiv:2410.10873v1)实现评估指标计算
"""

import json
import os
import sys
from app.core.logger import logger
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime
import re

import numpy as np

# logger migrated to app.core.logger
@dataclass
class EvaluationMetrics:
    accuracy: float = 0.0
    precision: float = 0.0
    recall: float = 0.0
    f1: float = 0.0
    bert_score: float = 0.0
    bart_score: float = 0.0
    rouge_l: float = 0.0
    meteor: float = 0.0
    bleu: float = 0.0

    improvement_over_baseline: float = 0.0

    def to_dict(self) -> Dict[str, float]:
        return {
            "accuracy": self.accuracy,
            "precision": self.precision,
            "recall": self.recall,
            "f1": self.f1,
            "bert_score": self.bert_score,
            "bart_score": self.bart_score,
            "rouge_l": self.rouge_l,
            "meteor": self.meteor,
            "bleu": self.bleu,
            "improvement_over_baseline": self.improvement_over_baseline,
        }


@dataclass
class BaselineMetrics:
    accuracy: float = 0.65
    bert_score: float = 0.75
    bart_score: float = -3.0
    rouge_l: float = 0.30

    def to_dict(self) -> Dict[str, float]:
        return {
            "accuracy": self.accuracy,
            "bert_score": self.bert_score,
            "bart_score": self.bart_score,
            "rouge_l": self.rouge_l,
        }


class BERTScoreEvaluator:
    """BERTScore评估器"""

    def __init__(self, model_name: str = "bert-base-chinese"):
        self.model_name = model_name
        self.evaluator = None

    def _load_evaluator(self):
        if self.evaluator is None:
            try:
                from bert_score import BERTScorer
                self.evaluator = BERTScorer(lang="zh", rescale_with_baseline=True)
            except ImportError:
                logger.warning("bert_score未安装，使用简化评估")
                self.evaluator = "fallback"

    def score(self, predictions: List[str], references: List[str]) -> float:
        """计算BERTScore"""
        self._load_evaluator()

        if self.evaluator == "fallback":
            return self._fallback_score(predictions, references)

        try:
            _, _, f1 = self.evaluator.score(predictions, references)
            return float(f1.mean())
        except Exception as e:
            logger.error(f"BERTScore计算失败: {e}")
            return self._fallback_score(predictions, references)

    def _fallback_score(self, predictions: List[str], references: List[str]) -> float:
        """回退评估方法"""
        scores = []
        for pred, ref in zip(predictions, references):
            common_words = set(pred) & set(ref)
            if len(set(ref)) > 0:
                score = len(common_words) / len(set(ref))
                scores.append(score)
            else:
                scores.append(0.0)
        return np.mean(scores) if scores else 0.0


class BARTScoreEvaluator:
    """BARTScore评估器"""

    def __init__(self, device: str = "cuda"):
        self.device = device
        self.scorer = None

    def _load_scorer(self):
        if self.scorer is None:
            try:
                from bart_score import BARTScorer
                self.scorer = BARTScorer(device=self.device)
            except ImportError:
                logger.warning("bart_score未安装，使用简化评估")
                self.scorer = "fallback"

    def score(self, predictions: List[str], references: List[str]) -> float:
        """计算BARTScore"""
        self._load_scorer()

        if self.scorer == "fallback":
            return self._fallback_score(predictions, references)

        try:
            scores = self.scorer.score(predictions, references)
            return float(np.mean(scores))
        except Exception as e:
            logger.error(f"BARTScore计算失败: {e}")
            return self._fallback_score(predictions, references)

    def _fallback_score(self, predictions: List[str], references: List[str]) -> float:
        """回退评估方法"""
        scores = []
        for pred, ref in zip(predictions, references):
            pred_len = len(pred)
            ref_len = len(ref)
            len_ratio = min(pred_len, ref_len) / max(pred_len, ref_len) if max(pred_len, ref_len) > 0 else 0
            similarity = len(set(pred) & set(ref)) / max(len(set(pred)), len(set(ref))) if max(len(set(pred)), len(set(ref))) > 0 else 0
            score = (len_ratio * 0.3 + similarity * 0.7) * 5 - 5
            scores.append(score)
        return np.mean(scores) if scores else -3.0


class ROUGE_Evaluator:
    """ROUGE评估器"""

    def __init__(self):
        self.evaluator = None

    def _load_evaluator(self):
        if self.evaluator is None:
            try:
                from rouge import Rouge
                self.evaluator = Rouge()
            except ImportError:
                logger.warning("rouge未安装，使用简化评估")
                self.evaluator = "fallback"

    def score(self, predictions: List[str], references: List[str]) -> Dict[str, float]:
        """计算ROUGE分数"""
        self._load_evaluator()

        if self.evaluator == "fallback":
            return self._fallback_score(predictions, references)

        try:
            scores = self.evaluator.get_scores(predictions, references, avg=True)
            return {
                "rouge_1": scores["rouge-1"]["f"],
                "rouge_2": scores["rouge-2"]["f"],
                "rouge_l": scores["rouge-l"]["f"],
            }
        except Exception as e:
            logger.error(f"ROUGE计算失败: {e}")
            return self._fallback_score(predictions, references)

    def _fallback_score(self, predictions: List[str], references: List[str]) -> Dict[str, float]:
        """回退评估方法"""
        scores = []
        for pred, ref in zip(predictions, references):
            pred_words = pred.split()
            ref_words = ref.split()

            pred_set = set(pred_words)
            ref_set = set(ref_words)

            if len(pred_set) == 0 or len(ref_set) == 0:
                scores.append({"rouge_1": 0.0, "rouge_2": 0.0, "rouge_l": 0.0})
                continue

            common = pred_set & ref_set
            rouge_1 = len(common) / len(ref_set) if len(ref_set) > 0 else 0

            pred_bigrams = set(zip(pred_words[:-1], pred_words[1:])) if len(pred_words) > 1 else set()
            ref_bigrams = set(zip(ref_words[:-1], ref_words[1:])) if len(ref_words) > 1 else set()
            common_bigrams = pred_bigrams & ref_bigrams
            rouge_2 = len(common_bigrams) / len(ref_bigrams) if len(ref_bigrams) > 0 else 0

            common_chars = set(pred) & set(ref)
            rouge_l = len(common_chars) / len(set(ref)) if len(set(ref)) > 0 else 0

            scores.append({"rouge_1": rouge_1, "rouge_2": rouge_2, "rouge_l": rouge_l})

        avg_scores = {"rouge_1": 0.0, "rouge_2": 0.0, "rouge_l": 0.0}
        if scores:
            for key in avg_scores:
                avg_scores[key] = np.mean([s[key] for s in scores])

        return avg_scores


class TaskSpecificEvaluator:
    """任务特定评估器"""

    NER_LABELS = ["O", "B-AUDIT_ISSUE", "I-AUDIT_ISSUE", "B-AUDIT_BASIS", "I-AUDIT_BASIS",
                  "B-AUDIT_ORG", "I-AUDIT_ORG"]

    RELATION_TYPES = [
        "fraud_of_audit", "item_of_audit", "law_of_audit", "method_of_audit",
        "org_of_audit", "achievement_of_audit", "included_domain"
    ]

    ISSUE_CATEGORIES = ["财务违规", "预算管理", "资产管理", "采购违规", "合同管理", "其他"]

    def evaluate_ner(self, predictions: List[List[str]], references: List[List[str]]) -> Dict[str, float]:
        """评估NER任务"""
        from sklearn.metrics import precision_recall_fscore_support, classification_report

        flat_preds = [p for seq in predictions for p in seq]
        flat_refs = [r for seq in references for r in seq]

        relevant_labels = [l for l in self.NER_LABELS if l != "O"]

        precision, recall, f1, _ = precision_recall_fscore_support(
            flat_refs, flat_preds,
            labels=relevant_labels,
            average="weighted",
            zero_division=0
        )

        accuracy = sum(1 for p, r in zip(flat_preds, flat_refs) if p == r) / len(flat_preds) if len(flat_preds) > 0 else 0

        return {
            "accuracy": accuracy,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }

    def evaluate_relation(self, predictions: List[str], references: List[str]) -> Dict[str, float]:
        """评估关系分类任务"""
        from sklearn.metrics import precision_recall_fscore_support, accuracy_score

        valid_preds = [p for p in predictions if p in self.RELATION_TYPES]
        valid_refs = [r for r in references if r in self.RELATION_TYPES]

        if not valid_preds or not valid_refs:
            return {"accuracy": 0.0, "precision": 0.0, "recall": 0.0, "f1": 0.0}

        precision, recall, f1, _ = precision_recall_fscore_support(
            valid_refs, valid_preds,
            labels=self.RELATION_TYPES,
            average="weighted",
            zero_division=0
        )

        accuracy = accuracy_score(valid_refs, valid_preds)

        return {
            "accuracy": accuracy,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }

    def evaluate_issue_classification(
        self,
        predictions: List[str],
        references: List[str]
    ) -> Dict[str, float]:
        """评估问题分类任务"""
        from sklearn.metrics import precision_recall_fscore_support, accuracy_score

        valid_preds = [p for p in predictions if p in self.ISSUE_CATEGORIES]
        valid_refs = [r for r in references if r in self.ISSUE_CATEGORIES]

        if not valid_preds or not valid_refs:
            return {"accuracy": 0.0, "precision": 0.0, "recall": 0.0, "f1": 0.0}

        precision, recall, f1, _ = precision_recall_fscore_support(
            valid_refs, valid_preds,
            labels=self.ISSUE_CATEGORIES,
            average="weighted",
            zero_division=0
        )

        accuracy = accuracy_score(valid_refs, valid_preds)

        return {
            "accuracy": accuracy,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }

    def evaluate_report_generation(
        self,
        predictions: List[str],
        references: List[str]
    ) -> Dict[str, float]:
        """评估报告生成任务"""
        bert_scorer = BERTScoreEvaluator()
        bart_scorer = BARTScoreEvaluator()
        rouge_scorer = ROUGE_Evaluator()

        bert_score = bert_scorer.score(predictions, references)
        bart_score = bart_scorer.score(predictions, references)
        rouge_scores = rouge_scorer.score(predictions, references)

        return {
            "bert_score": bert_score,
            "bart_score": bart_score,
            "rouge_1": rouge_scores["rouge_1"],
            "rouge_2": rouge_scores["rouge_2"],
            "rouge_l": rouge_scores["rouge_l"],
        }


class AuditModelEvaluator:
    """审计模型综合评估器"""

    TASKS = {
        "ner": "命名实体识别",
        "relation": "关系分类",
        "issue_classification": "问题分类",
        "report_generation": "报告生成",
    }

    def __init__(
        self,
        baseline_metrics: BaselineMetrics = None,
        device: str = "cuda"
    ):
        self.baseline = baseline_metrics or BaselineMetrics()
        self.device = device

        self.bert_evaluator = BERTScoreEvaluator()
        self.bart_evaluator = BARTScoreEvaluator(device=device)
        self.rouge_evaluator = ROUGE_Evaluator()
        self.task_evaluator = TaskSpecificEvaluator()

    def evaluate(
        self,
        test_data: List[Dict],
        predictions: List[Any],
        task_type: str = "ner"
    ) -> EvaluationMetrics:
        """执行评估"""
        if task_type == "ner":
            return self._evaluate_ner_task(test_data, predictions)
        elif task_type == "relation":
            return self._evaluate_relation_task(test_data, predictions)
        elif task_type == "issue_classification":
            return self._evaluate_issue_task(test_data, predictions)
        elif task_type == "report_generation":
            return self._evaluate_report_task(test_data, predictions)
        else:
            return self._evaluate_general(test_data, predictions)

    def _evaluate_ner_task(
        self,
        test_data: List[Dict],
        predictions: List[List[str]]
    ) -> EvaluationMetrics:
        """评估NER任务"""
        references = [d.get("labels", []) for d in test_data]

        task_metrics = self.task_evaluator.evaluate_ner(predictions, references)

        metrics = EvaluationMetrics(
            accuracy=task_metrics["accuracy"],
            precision=task_metrics["precision"],
            recall=task_metrics["recall"],
            f1=task_metrics["f1"],
        )

        metrics.improvement_over_baseline = self._calculate_improvement(
            metrics.accuracy, self.baseline.accuracy
        )

        return metrics

    def _evaluate_relation_task(
        self,
        test_data: List[Dict],
        predictions: List[str]
    ) -> EvaluationMetrics:
        """评估关系分类任务"""
        references = [d.get("label", "") for d in test_data]

        task_metrics = self.task_evaluator.evaluate_relation(predictions, references)

        metrics = EvaluationMetrics(
            accuracy=task_metrics["accuracy"],
            precision=task_metrics["precision"],
            recall=task_metrics["recall"],
            f1=task_metrics["f1"],
        )

        metrics.improvement_over_baseline = self._calculate_improvement(
            metrics.accuracy, self.baseline.accuracy
        )

        return metrics

    def _evaluate_issue_task(
        self,
        test_data: List[Dict],
        predictions: List[str]
    ) -> EvaluationMetrics:
        """评估问题分类任务"""
        references = [d.get("category", "") for d in test_data]

        task_metrics = self.task_evaluator.evaluate_issue_classification(predictions, references)

        metrics = EvaluationMetrics(
            accuracy=task_metrics["accuracy"],
            precision=task_metrics["precision"],
            recall=task_metrics["recall"],
            f1=task_metrics["f1"],
        )

        metrics.improvement_over_baseline = self._calculate_improvement(
            metrics.accuracy, self.baseline.accuracy
        )

        return metrics

    def _evaluate_report_task(
        self,
        test_data: List[Dict],
        predictions: List[str]
    ) -> EvaluationMetrics:
        """评估报告生成任务"""
        references = [d.get("output", "") for d in test_data]

        task_metrics = self.task_evaluator.evaluate_report_generation(predictions, references)

        metrics = EvaluationMetrics(
            bert_score=task_metrics["bert_score"],
            bart_score=task_metrics["bart_score"],
            rouge_l=task_metrics["rouge_l"],
        )

        metrics.improvement_over_baseline = self._calculate_improvement(
            metrics.bert_score, self.baseline.bert_score
        )

        return metrics

    def _evaluate_general(
        self,
        test_data: List[Dict],
        predictions: List[str]
    ) -> EvaluationMetrics:
        """通用评估"""
        references = [d.get("output", d.get("label", "")) for d in test_data]

        text_metrics = self.task_evaluator.evaluate_report_generation(predictions, references)

        metrics = EvaluationMetrics(
            bert_score=text_metrics["bert_score"],
            bart_score=text_metrics["bart_score"],
            rouge_l=text_metrics["rouge_l"],
        )

        metrics.improvement_over_baseline = self._calculate_improvement(
            metrics.bert_score, self.baseline.bert_score
        )

        return metrics

    def _calculate_improvement(
        self,
        new_value: float,
        baseline_value: float
    ) -> float:
        """计算提升百分比"""
        if baseline_value == 0:
            return 0.0
        return ((new_value - baseline_value) / baseline_value) * 100

    def generate_report(
        self,
        metrics: EvaluationMetrics,
        task_type: str,
        output_path: str = None
    ) -> Dict[str, Any]:
        """生成评估报告"""
        report = {
            "task_type": task_type,
            "task_name": self.TASKS.get(task_type, task_type),
            "timestamp": datetime.now().isoformat(),
            "metrics": metrics.to_dict(),
            "baseline": self.baseline.to_dict(),
            "target_improvement": "15%",
            "achieved_improvement": f"{metrics.improvement_over_baseline:.2f}%",
            "meets_target": metrics.improvement_over_baseline >= 15.0,
        }

        if output_path:
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(report, f, ensure_ascii=False, indent=2)

        return report


class ComparativeEvaluator:
    """对比评估器"""

    def __init__(self):
        self.baseline = BaselineMetrics()

    def compare_models(
        self,
        baseline_predictions: List[str],
        finetuned_predictions: List[str],
        references: List[str]
    ) -> Dict[str, Any]:
        """对比基线模型和微调模型"""
        bert_evaluator = BERTScoreEvaluator()
        bart_evaluator = BARTScoreEvaluator()
        rouge_evaluator = ROUGE_Evaluator()

        baseline_bert = bert_evaluator.score(baseline_predictions, references)
        finetuned_bert = bert_evaluator.score(finetuned_predictions, references)

        baseline_bart = bart_evaluator.score(baseline_predictions, references)
        finetuned_bart = bart_evaluator.score(finetuned_predictions, references)

        baseline_rouge = rouge_evaluator.score(baseline_predictions, references)
        finetuned_rouge = rouge_evaluator.score(finetuned_predictions, references)

        return {
            "baseline": {
                "bert_score": baseline_bert,
                "bart_score": baseline_bart,
                "rouge_l": baseline_rouge["rouge_l"],
            },
            "finetuned": {
                "bert_score": finetuned_bert,
                "bart_score": finetuned_bart,
                "rouge_l": finetuned_rouge["rouge_l"],
            },
            "improvement": {
                "bert_score_improvement": ((finetuned_bert - baseline_bert) / baseline_bert * 100) if baseline_bert != 0 else 0,
                "bart_score_improvement": finetuned_bart - baseline_bart,
                "rouge_l_improvement": ((finetuned_rouge["rouge_l"] - baseline_rouge["rouge_l"]) / baseline_rouge["rouge_l"] * 100) if baseline_rouge["rouge_l"] != 0 else 0,
            }
        }


def run_benchmark_evaluation(
    test_data_path: str,
    model_path: str = None,
    task_type: str = "all"
) -> Dict[str, Any]:
    """运行基准测试评估"""
    if not os.path.exists(test_data_path):
        logger.error(f"测试数据不存在: {test_data_path}")
        return {"error": "测试数据不存在"}

    with open(test_data_path, 'r', encoding='utf-8') as f:
        test_data = json.load(f)

    evaluator = AuditModelEvaluator()

    if task_type == "all":
        results = {}
        for task in ["ner", "relation", "issue_classification", "report_generation"]:
            if task in test_data:
                task_data = test_data[task]
                predictions = [item.get("prediction", "") for item in task_data]
                metrics = evaluator.evaluate(task_data, predictions, task_type=task)
                results[task] = metrics.to_dict()
        return results
    else:
        if task_type not in test_data:
            return {"error": f"任务类型{task_type}数据不存在"}

        task_data = test_data[task_type]
        predictions = [item.get("prediction", "") for item in task_data]
        metrics = evaluator.evaluate(task_data, predictions, task_type=task_type)

        return metrics.to_dict()


if __name__ == "__main__":
    logger.info("审计模型评估模块已加载")
