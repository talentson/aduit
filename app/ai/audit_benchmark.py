"""
审计LLM评估基准模块 (Audit Evaluation Benchmark)
基于AuditWen论文的评估体系实现

评估任务 (参照论文Table 5, 6):
- AuditNER: 审计命名实体识别
- RelationClassification: 关系分类
- AuditEntityClassification: 审计实体分类
- DefinitionOfAuditEntity: 审计实体定义
- AuditLegalRelevantQuestion: 审计法律相关问答
- AuditIssueSummary: 审计问题摘要
- LegalRecommendation: 法律推荐
- AuditProceduresAndMaterial: 审计程序与资料
- AuditCaseAnalysis: 审计案例分析
- AuditDocGeneration: 审计文档生成

参考: 2410.10873v1 - AuditWen论文 Section 5
"""

import json
import time
from typing import List, Dict, Any, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum
from collections import defaultdict
from app.core.logger import logger
# logger migrated to app.core.logger
class TaskType(Enum):
    AUDIT_NER = "audit_ner"
    RELATION_CLASSIFICATION = "relation_classification"
    AUDIT_ENTITY_CLASSIFICATION = "audit_entity_classification"
    PHRASE_CLASSIFICATION = "phrase_classification"
    DEFINITION_OF_AUDIT_ENTITY = "definition_of_audit_entity"
    AUDIT_LEGAL_QUESTION = "audit_legal_question"
    AUDIT_ISSUE_SUMMARY = "audit_issue_summary"
    LEGAL_RECOMMENDATION = "legal_recommendation"
    AUDIT_OTHER_QUESTION = "audit_other_question"
    AUDIT_CASE_ANALYSIS = "audit_case_analysis"
    AUDIT_DOC_GENERATION = "audit_doc_generation"

    @classmethod
    def get_display_name(cls, task_type: 'TaskType') -> str:
        display_names = {
            cls.AUDIT_NER: "审计命名实体识别",
            cls.RELATION_CLASSIFICATION: "关系分类",
            cls.AUDIT_ENTITY_CLASSIFICATION: "审计实体分类",
            cls.PHRASE_CLASSIFICATION: "短语分类",
            cls.DEFINITION_OF_AUDIT_ENTITY: "审计实体定义",
            cls.AUDIT_LEGAL_QUESTION: "审计法律问答",
            cls.AUDIT_ISSUE_SUMMARY: "审计问题摘要",
            cls.LEGAL_RECOMMENDATION: "法律推荐",
            cls.AUDIT_OTHER_QUESTION: "其他审计问答",
            cls.AUDIT_CASE_ANALYSIS: "审计案例分析",
            cls.AUDIT_DOC_GENERATION: "审计文档生成"
        }
        return display_names.get(task_type, task_type.value)


@dataclass
class EvaluationResult:
    task_name: str
    metric_name: str
    value: float
    dataset_size: int
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_name": self.task_name,
            "metric_name": self.metric_name,
            "value": round(self.value, 4),
            "dataset_size": self.dataset_size,
            "timestamp": self.timestamp
        }


@dataclass
class BenchmarkConfig:
    evaluation_tasks: List[TaskType]
    metrics: List[str]
    batch_size: int = 16
    num_samples: Optional[int] = None
    output_dir: str = "app/data/benchmark_results"


class AuditBenchmark:
    """
    审计LLM评估基准
    提供标准化的模型评估流程和指标计算
    """

    TASK_METRICS = {
        TaskType.AUDIT_NER: ["entity_f1", "accuracy", "missing"],
        TaskType.RELATION_CLASSIFICATION: ["accuracy", "f1", "missing"],
        TaskType.AUDIT_ENTITY_CLASSIFICATION: ["accuracy", "f1", "missing"],
        TaskType.PHRASE_CLASSIFICATION: ["accuracy", "f1", "missing"],
        TaskType.DEFINITION_OF_AUDIT_ENTITY: ["rouge_1", "rouge_2", "rouge_l", "bert_score", "bart_score"],
        TaskType.AUDIT_LEGAL_QUESTION: ["bert_score", "bart_score"],
        TaskType.AUDIT_ISSUE_SUMMARY: ["rouge_1", "rouge_2", "rouge_l", "bert_score"],
        TaskType.LEGAL_RECOMMENDATION: ["rouge_1", "rouge_2", "rouge_l", "bert_score"],
        TaskType.AUDIT_OTHER_QUESTION: ["bert_score", "bart_score"],
        TaskType.AUDIT_CASE_ANALYSIS: ["bert_score", "bart_score"],
        TaskType.AUDIT_DOC_GENERATION: ["bert_score", "bart_score"]
    }

    def __init__(self, config: Optional[BenchmarkConfig] = None):
        self.config = config or self._default_config()
        self._init_evaluation_functions()

    def _default_config(self) -> BenchmarkConfig:
        return BenchmarkConfig(
            evaluation_tasks=list(TaskType),
            metrics=["accuracy", "f1", "rouge_1", "rouge_2", "bert_score"],
            batch_size=16
        )

    def _init_evaluation_functions(self):
        self._eval_functions = {
            "accuracy": self._compute_accuracy,
            "f1": self._compute_f1,
            "entity_f1": self._compute_entity_f1,
            "precision": self._compute_precision,
            "recall": self._compute_recall,
            "missing": self._compute_missing_rate,
            "rouge_1": self._compute_rouge_1,
            "rouge_2": self._compute_rouge_2,
            "rouge_l": self._compute_rouge_l,
            "bert_score": self._compute_bert_score,
            "bart_score": self._compute_bart_score
        }

    def evaluate(
        self,
        model: Any,
        test_data: Dict[str, Any],
        task_type: TaskType
    ) -> Dict[str, EvaluationResult]:
        """
        评估模型在特定任务上的表现

        Args:
            model: 待评估的模型
            test_data: 测试数据集
            task_type: 任务类型

        Returns:
            评估结果字典
        """
        predictions = self._generate_predictions(model, test_data, task_type)
        references = test_data.get("references", [])

        results = {}
        metrics = self.TASK_METRICS.get(task_type, [])

        for metric in metrics:
            if metric in self._eval_functions:
                value = self._eval_functions[metric](predictions, references)
                results[metric] = EvaluationResult(
                    task_name=task_type.value,
                    metric_name=metric,
                    value=value,
                    dataset_size=len(predictions)
                )

        return results

    def _generate_predictions(
        self,
        model: Any,
        test_data: Dict[str, Any],
        task_type: TaskType
    ) -> List[Any]:
        inputs = test_data.get("inputs", [])
        predictions = []

        for item in inputs:
            try:
                if task_type == TaskType.AUDIT_NER:
                    pred = model.recognize(item.get("text", ""))
                elif task_type == TaskType.RELATION_CLASSIFICATION:
                    pred = model.classify(item.get("entity1"), item.get("entity2"), item.get("context", ""))
                elif task_type == TaskType.DEFINITION_OF_AUDIT_ENTITY:
                    pred = model.generate(item.get("question", ""))
                elif task_type == TaskType.AUDIT_LEGAL_QUESTION:
                    pred = model.answer_legal_question(item.get("question", ""))
                elif task_type == TaskType.AUDIT_ISSUE_SUMMARY:
                    pred = model.summarize(item.get("description", ""))
                elif task_type == TaskType.LEGAL_RECOMMENDATION:
                    pred = model.recommend(item.get("audit_issue", {}))
                else:
                    pred = model.generate(item.get("prompt", ""))
                predictions.append(pred)
            except Exception as e:
                logger.error(f"Prediction failed for {task_type}: {e}")
                predictions.append(None)

        return predictions

    def _compute_accuracy(self, predictions: List[Any], references: List[Any]) -> float:
        if not predictions or not references:
            return 0.0

        correct = sum(1 for p, r in zip(predictions, references) if p == r)
        return correct / len(references)

    def _compute_f1(self, predictions: List[Any], references: List[Any]) -> float:
        if not predictions or not references:
            return 0.0

        tp = sum(1 for p, r in zip(predictions, references) if p == r and p is not None)
        fp = sum(1 for p, r in zip(predictions, references) if p != r and p is not None)
        fn = sum(1 for p, r in zip(predictions, references) if p != r and r is not None)

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0

        if precision + recall == 0:
            return 0.0

        return 2 * precision * recall / (precision + recall)

    def _compute_entity_f1(self, predictions: List[Any], references: List[Any]) -> float:
        if not predictions or not references:
            return 0.0

        tp = 0
        fp = 0
        fn = 0

        for pred, ref in zip(predictions, references):
            if pred is None and ref is None:
                continue

            pred_entities = set(pred) if pred else set()
            ref_entities = set(ref) if ref else set()

            tp += len(pred_entities & ref_entities)
            fp += len(pred_entities - ref_entities)
            fn += len(ref_entities - pred_entities)

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0

        if precision + recall == 0:
            return 0.0

        return 2 * precision * recall / (precision + recall)

    def _compute_precision(self, predictions: List[Any], references: List[Any]) -> float:
        if not predictions:
            return 0.0

        tp = sum(1 for p, r in zip(predictions, references) if p == r and p is not None)
        fp = sum(1 for p, r in zip(predictions, references) if p != r and p is not None)

        return tp / (tp + fp) if (tp + fp) > 0 else 0

    def _compute_recall(self, predictions: List[Any], references: List[Any]) -> float:
        if not references:
            return 0.0

        tp = sum(1 for p, r in zip(predictions, references) if p == r and p is not None)
        fn = sum(1 for p, r in zip(predictions, references) if p != r and r is not None)

        return tp / (tp + fn) if (tp + fn) > 0 else 0

    def _compute_missing_rate(self, predictions: List[Any], references: List[Any]) -> float:
        if not predictions:
            return 1.0

        missing = sum(1 for p in predictions if p is None)
        return missing / len(predictions)

    def _compute_rouge_1(self, predictions: List[str], references: List[str]) -> float:
        import jieba
        from collections import Counter

        scores = []
        for pred, ref in zip(predictions, references):
            if not pred or not ref:
                continue

            pred_tokens = set(jieba.cut(pred))
            ref_tokens = set(jieba.cut(ref))

            if not pred_tokens:
                continue

            overlap = len(pred_tokens & ref_tokens)
            score = overlap / len(pred_tokens) if pred_tokens else 0
            scores.append(score)

        return sum(scores) / len(scores) if scores else 0.0

    def _compute_rouge_2(self, predictions: List[str], references: List[str]) -> float:
        import jieba
        from collections import Counter

        scores = []
        for pred, ref in zip(predictions, references):
            if not pred or not ref:
                continue

            pred_tokens = list(jieba.cut(pred))
            ref_tokens = list(jieba.cut(ref))

            pred_bigrams = set(zip(pred_tokens[:-1], pred_tokens[1:])) if len(pred_tokens) > 1 else set()
            ref_bigrams = set(zip(ref_tokens[:-1], ref_tokens[1:])) if len(ref_tokens) > 1 else set()

            if not pred_bigrams:
                continue

            overlap = len(pred_bigrams & ref_bigrams)
            score = overlap / len(pred_bigrams) if pred_bigrams else 0
            scores.append(score)

        return sum(scores) / len(scores) if scores else 0.0

    def _compute_rouge_l(self, predictions: List[str], references: List[str]) -> float:
        scores = []
        for pred, ref in zip(predictions, references):
            if not pred or not ref:
                continue

            lcs_length = self._lcs_length(pred, ref)
            score = lcs_length / len(pred) if pred else 0
            scores.append(score)

        return sum(scores) / len(scores) if scores else 0.0

    def _lcs_length(self, s1: str, s2: str) -> int:
        m, n = len(s1), len(s2)
        if m == 0 or n == 0:
            return 0

        dp = [[0] * (n + 1) for _ in range(2)]

        for i in range(1, m + 1):
            for j in range(1, n + 1):
                if s1[i-1] == s2[j-1]:
                    dp[i % 2][j] = dp[(i-1) % 2][j-1] + 1
                else:
                    dp[i % 2][j] = max(dp[(i-1) % 2][j], dp[i % 2][j-1])

        return dp[m % 2][n]

    def _compute_bert_score(self, predictions: List[str], references: List[str]) -> float:
        try:
            from sentence_transformers import SentenceTransformer
            model = SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')

            valid_pairs = [(p, r) for p, r in zip(predictions, references) if p and r]

            if not valid_pairs:
                return 0.0

            pred_texts = [p for p, r in valid_pairs]
            ref_texts = [r for p, r in valid_pairs]

            pred_embeddings = model.encode(pred_texts)
            ref_embeddings = model.encode(ref_texts)

            similarities = (pred_embeddings * ref_embeddings).sum(axis=1) / (
                (pred_embeddings ** 2).sum(axis=1) ** 0.5 *
                (ref_embeddings ** 2).sum(axis=1) ** 0.5 + 1e-8
            )

            return float(similarities.mean())

        except Exception as e:
            logger.warning(f"BERTScore computation failed: {e}")
            return 0.5

    def _compute_bart_score(self, predictions: List[str], references: List[str]) -> float:
        try:
            import torch
            from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

            model_name = "facebook/bart-large-cnn"
            tokenizer = AutoTokenizer.from_pretrained(model_name)
            model = AutoModelForSeq2SeqLM.from_pretrained(model_name)

            valid_pairs = [(p, r) for p, r in zip(predictions, references) if p and r]

            if not valid_pairs:
                return 0.0

            scores = []
            for pred, ref in valid_pairs:
                inputs = tokenizer(ref, return_tensors="pt", max_length=1024, truncation=True)
                outputs = model.generate(inputs["input_ids"])

                pred_ids = outputs[0]
                ref_ids = inputs["input_ids"][0]

                score = -torch.nn.functional.cross_entropy(
                    pred_ids.unsqueeze(0)[:, :-1],
                    ref_ids.unsqueeze(0)[1:],
                    reduction='mean'
                )

                scores.append(float(score))

            return sum(scores) / len(scores) if scores else 0.0

        except Exception as e:
            logger.warning(f"BARTScore computation failed: {e}")
            return -4.0

    def run_full_benchmark(
        self,
        model: Any,
        benchmark_data: Dict[str, Dict[str, Any]]
    ) -> Dict[str, Dict[str, EvaluationResult]]:
        """
        运行完整基准测试

        Args:
            model: 待评估模型
            benchmark_data: 基准测试数据 {task_type: test_data}

        Returns:
            所有任务的评估结果
        """
        all_results = {}

        for task_type_str, test_data in benchmark_data.items():
            try:
                task_type = TaskType(task_type_str)
                logger.info(f"Evaluating {task_type.value}...")

                results = self.evaluate(model, test_data, task_type)
                all_results[task_type.value] = results

            except Exception as e:
                logger.error(f"Benchmark failed for {task_type_str}: {e}")

        return all_results

    def generate_report(
        self,
        results: Dict[str, Dict[str, EvaluationResult]]
    ) -> str:
        """
        生成评估报告

        Args:
            results: 评估结果

        Returns:
            格式化报告文本
        """
        lines = [
            "# 审计LLM评估报告",
            "",
            f"生成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}",
            ""
        ]

        for task_name, metrics in results.items():
            task_display = TaskType.get_display_name(TaskType(task_name))
            lines.append(f"## {task_display} ({task_name})")
            lines.append("")

            for metric_name, result in metrics.items():
                lines.append(f"- **{metric_name}**: {result.value:.4f} (样本数: {result.dataset_size})")

            lines.append("")

        overall_metrics = self._compute_overall_metrics(results)
        lines.append("## 总体评估")
        lines.append("")

        for metric, value in overall_metrics.items():
            lines.append(f"- **{metric}**: {value:.4f}")

        return "\n".join(lines)

    def _compute_overall_metrics(self, results: Dict[str, Dict[str, EvaluationResult]]) -> Dict[str, float]:
        metric_values = defaultdict(list)

        for task_results in results.values():
            for metric_name, result in task_results.items():
                metric_values[metric_name].append(result.value)

        overall = {}
        for metric, values in metric_values.items():
            if values:
                overall[f"avg_{metric}"] = sum(values) / len(values)

        return overall


class InstructionDatasetBuilder:
    """
    指令数据集构建器
    用于构建AuditWen风格的审计指令数据集

    参考论文: Section 4.2
    """

    TEMPLATE_1 = "[Task prompt] with {{Context: [input text]}}, [question] with {{category}}, Answer: [output]"
    TEMPLATE_2 = "[Task prompt] with Context: [input text] and [question], Answer: [output]"

    def __init__(self):
        self.task_prompts = self._init_task_prompts()

    def _init_task_prompts(self) -> Dict[TaskType, Dict[str, str]]:
        return {
            TaskType.AUDIT_NER: {
                "prompt": "请从下面的文本中识别出以下三类实体：'audit-issue'（审计疑点）、'audit-basis'（审计法律法规）、'audit-organization'（审计对象）。"
            },
            TaskType.RELATION_CLASSIFICATION: {
                "prompt": "请判断下列两个实体之间的关系类型。"
            },
            TaskType.DEFINITION_OF_AUDIT_ENTITY: {
                "prompt": "请解释以下审计术语的含义。"
            },
            TaskType.AUDIT_LEGAL_QUESTION: {
                "prompt": "请回答以下与审计法律法规相关的问题。"
            },
            TaskType.AUDIT_ISSUE_SUMMARY: {
                "prompt": "请根据以下案例描述，生成审计问题摘要。"
            }
        }

    def build_instruction_sample(
        self,
        task_type: TaskType,
        context: str,
        question: str,
        answer: str,
        category: Optional[str] = None,
        template_type: int = 1
    ) -> Dict[str, Any]:
        template = self.TEMPLATE_1 if template_type == 1 else self.TEMPLATE_2

        sample = {
            "task_type": task_type.value,
            "query": self._format_query(task_type, context, question, category, template),
            "answer": answer,
            "context": context,
            "category": category,
            "template_type": template_type
        }

        return sample

    def _format_query(
        self,
        task_type: TaskType,
        context: str,
        question: str,
        category: Optional[str],
        template: str
    ) -> str:
        prompt = self.task_prompts.get(task_type, {}).get("prompt", "")

        if "{Context:" in template:
            query = template.replace("[Task prompt]", prompt)
            query = query.replace("[input text]", context)
            query = query.replace("[question]", question)
            if category:
                query = query.replace("{category}", category)
                query = query.replace("[category]", category)
            else:
                query = query.replace(", [question] with {category}", "")
                query = query.replace(", [question]", "")
        else:
            query = f"{prompt} Context: {context} Question: {question}"

        query = query.replace("Answer:", "").strip()

        return query

    def build_dataset_from_raw(
        self,
        raw_data: List[Dict[str, Any]],
        task_type: TaskType
    ) -> List[Dict[str, Any]]:
        dataset = []

        for item in raw_data:
            context = item.get("context", item.get("text", ""))
            question = item.get("question", "")
            answer = item.get("answer", item.get("label", ""))
            category = item.get("category")

            sample = self.build_instruction_sample(
                task_type=task_type,
                context=context,
                question=question,
                answer=answer,
                category=category
            )

            dataset.append(sample)

        return dataset

    def export_dataset(
        self,
        dataset: List[Dict[str, Any]],
        output_path: str,
        format: str = "json"
    ) -> bool:
        try:
            if format == "json":
                with open(output_path, 'w', encoding='utf-8') as f:
                    json.dump(dataset, f, ensure_ascii=False, indent=2)
            elif format == "jsonl":
                with open(output_path, 'w', encoding='utf-8') as f:
                    for item in dataset:
                        f.write(json.dumps(item, ensure_ascii=False) + '\n')
            else:
                raise ValueError(f"Unsupported format: {format}")

            logger.info(f"Dataset exported to {output_path}")
            return True

        except Exception as e:
            logger.error(f"Dataset export failed: {e}")
            return False


audit_benchmark = AuditBenchmark()
instruction_builder = InstructionDatasetBuilder()
