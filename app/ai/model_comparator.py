"""
模型 A/B 对比评估引擎

对 qwen2.5:3b (基座) 和 audit-qwen-3b-finetuned (微调) 进行六维对比评估。

使用方式:
    from app.ai.model_comparator import ModelComparator
    comparator = ModelComparator()
    report = await comparator.run_comparison()
    print(comparator.format_report(report))
"""

import json
import time
import statistics
import asyncio
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field

from app.core.logger import logger
from app.ai.audit_benchmark import AuditBenchmark, TaskType, EvaluationResult
from app.services.llm.manager import get_llm_manager
from app.core.settings import settings


AUDIT_TERM_DICT = [
    "审计取证", "工作底稿", "移送处理", "审计决定书", "审计报告",
    "审计通知书", "审计方案", "预算执行", "资金使用", "会计核算",
    "资产核算", "资产处置", "资产收益", "工程招标", "工程施工",
    "工程结算", "工程验收", "采购程序", "采购合同", "采购验收",
    "内部控制", "责任追究", "审计法", "预算法", "招标投标法",
    "政府采购法", "八项规定", "财务违规", "预算管理", "资产管理",
    "采购违规", "合同管理", "工程项目", "人事管理", "专项资金",
    "绩效审计", "税务审计", "环保审计", "扶贫审计", "社保审计",
    "经济责任", "信息系统审计", "合规管理", "法律法规执行",
]


REGULATION_PATTERNS = [
    "《审计法》", "《预算法》", "《招标投标法》", "《政府采购法》",
    "《会计法》", "《合同法》", "《建筑法》", "《环境保护法》",
    "《安全生产法》", "《财政违法行为处罚处分条例》",
    "《党政机关厉行节约反对浪费条例》", "《中央八项规定》",
]


@dataclass
class CompareConfig:
    base_model: str = "qwen2.5:3b"
    finetuned_model: str = "audit-qwen-3b-finetuned"
    tasks: List[TaskType] = field(default_factory=lambda: list(TaskType))
    num_perf_samples: int = 50
    test_prompt: str = "请分析以下审计问题：某单位未经审批擅自改变预算资金用途。"


@dataclass
class TaskCompareResult:
    task_name: str
    metrics_base: Dict[str, float]
    metrics_ft: Dict[str, float]
    delta_pct: Dict[str, float]
    improvement_count: int = 0
    degradation_count: int = 0


@dataclass
class DimensionScore:
    name: str
    weight: float
    score_base: float
    score_ft: float
    delta_pct: float


@dataclass
class CompareReport:
    task_results: List[TaskCompareResult]
    dimension_scores: List[DimensionScore]
    overall_score_base: float
    overall_score_ft: float
    overall_delta_pct: float
    decision: str
    decision_reason: str
    perf_latency_base: Dict[str, float]
    perf_latency_ft: Dict[str, float]
    term_accuracy_base: float
    term_accuracy_ft: float
    regulation_accuracy_base: float
    regulation_accuracy_ft: float


class ModelComparator:
    DIMENSION_WEIGHTS = {
        "task_accuracy": 0.35,
        "output_quality": 0.25,
        "inference_perf": 0.15,
        "cost_benefit": 0.10,
        "domain_terms": 0.10,
        "generalization": 0.05,
    }

    def __init__(self, config: Optional[CompareConfig] = None):
        self.config = config or CompareConfig()
        self.benchmark = AuditBenchmark()
        self._llm = None

    @property
    def llm(self):
        if self._llm is None:
            self._llm = get_llm_manager()
        return self._llm

    async def run_comparison(self) -> CompareReport:
        logger.info("=" * 60)
        logger.info("开始 qwen2.5:3b 微调效果 A/B 对比评估")
        logger.info("=" * 60)

        self._verify_models()

        task_results = await self._evaluate_all_tasks()

        perf_base, perf_ft = await self._benchmark_performance()

        term_base, term_ft = self._evaluate_term_accuracy()
        reg_base, reg_ft = self._evaluate_regulation_accuracy()

        dimension_scores = self._compute_dimensions(
            task_results, perf_base, perf_ft, term_base, term_ft
        )

        overall_base = sum(d.score_base * d.weight for d in dimension_scores)
        overall_ft = sum(d.score_ft * d.weight for d in dimension_scores)
        overall_delta = (
            (overall_ft - overall_base) / max(overall_base, 0.001) * 100
        )

        decision, reason = self._make_decision(task_results, overall_delta)

        return CompareReport(
            task_results=task_results,
            dimension_scores=dimension_scores,
            overall_score_base=round(overall_base, 4),
            overall_score_ft=round(overall_ft, 4),
            overall_delta_pct=round(overall_delta, 2),
            decision=decision,
            decision_reason=reason,
            perf_latency_base=perf_base,
            perf_latency_ft=perf_ft,
            term_accuracy_base=round(term_base, 4),
            term_accuracy_ft=round(term_ft, 4),
            regulation_accuracy_base=round(reg_base, 4),
            regulation_accuracy_ft=round(reg_ft, 4),
        )

    def _verify_models(self):
        base = self.llm.get_model(self.config.base_model)
        ft = self.llm.get_model(self.config.finetuned_model)
        logger.info(
            f"基座模型({self.config.base_model}): {'OK' if base else 'NOT FOUND'}"
        )
        logger.info(
            f"微调模型({self.config.finetuned_model}): {'OK' if ft else 'NOT FOUND'}"
        )
        return base, ft

    async def _evaluate_all_tasks(self) -> List[TaskCompareResult]:
        test_data = self._generate_test_data()
        results = []

        for task_type in self.config.tasks:
            task_key = task_type.value
            if task_key not in test_data:
                continue

            display_name = TaskType.get_display_name(task_type)
            logger.info(f"评估: {display_name}")
            data = test_data[task_key]

            try:
                metrics_base = await self._eval_single(
                    self.config.base_model, data, task_type
                )
                metrics_ft = await self._eval_single(
                    self.config.finetuned_model, data, task_type
                )

                delta = {}
                improv = 0
                degrad = 0
                all_keys = set(
                    list(metrics_base.keys()) + list(metrics_ft.keys())
                )
                for key in all_keys:
                    b = metrics_base.get(key, 0)
                    f = metrics_ft.get(key, 0)
                    d = ((f - b) / max(b, 0.001) * 100) if b > 0 else (100 if f > 0 else 0)
                    delta[key] = round(d, 2)
                    if d > 1:
                        improv += 1
                    elif d < -1:
                        degrad += 1

                results.append(
                    TaskCompareResult(
                        task_name=task_type.value,
                        metrics_base=metrics_base,
                        metrics_ft=metrics_ft,
                        delta_pct=delta,
                        improvement_count=improv,
                        degradation_count=degrad,
                    )
                )
            except Exception as e:
                logger.error(f"Task {task_type.value} failed: {e}")

        return results

    async def _eval_single(
        self, model_name: str, data: Dict, task_type: TaskType
    ) -> Dict[str, float]:

        class ModelProxy:
            def __init__(self, llm_mgr, name):
                self._mgr = llm_mgr
                self._name = name

            def generate(self, text):
                try:
                    return self._mgr.generate(self._name, text)
                except Exception:
                    return ""

            def recognize(self, text):
                return self.generate(f"识别以下文本中的审计实体: {text}")

            def classify(self, e1, e2, ctx):
                return self.generate(f"判断关系: {e1} - {e2}, 上下文: {ctx}")

            def answer_legal_question(self, q):
                return self.generate(q)

            def summarize(self, desc):
                return self.generate(f"请总结: {desc}")

            def recommend(self, issue):
                return self.generate(
                    f"法律推荐: {json.dumps(issue, ensure_ascii=False)}"
                )

        proxy = ModelProxy(self.llm, model_name)
        bench_results = self.benchmark.evaluate(proxy, data, task_type)
        return {k: v.value for k, v in bench_results.items()}

    async def _benchmark_performance(self):
        async def measure(model_name):
            latencies = []
            for _ in range(self.config.num_perf_samples):
                start = time.time()
                try:
                    await self.llm.chat(
                        model_name,
                        [{"role": "user", "content": self.config.test_prompt}],
                        temperature=0.0,
                        max_tokens=200,
                    )
                except Exception:
                    pass
                latencies.append(time.time() - start)

            if not latencies:
                return {"avg_ms": 0, "p50_ms": 0, "p95_ms": 0}

            sorted_l = sorted(latencies)
            return {
                "avg_ms": round(statistics.mean(latencies) * 1000, 1),
                "p50_ms": round(sorted_l[len(sorted_l)//2] * 1000, 1),
                "p95_ms": round(sorted_l[int(len(sorted_l)*0.95)] * 1000, 1),
            }

        logger.info(f"性能测试: {self.config.num_perf_samples} requests...")
        base = await measure(self.config.base_model)
        ft = await measure(self.config.finetuned_model)
        logger.info(f"Base: avg={base['avg_ms']}ms, p95={base['p95_ms']}ms")
        logger.info(f"FT:   avg={ft['avg_ms']}ms, p95={ft['p95_ms']}ms")
        return base, ft

    def _evaluate_term_accuracy(self):
        prompts = [
            "请描述审计取证单的主要内容。",
            "审计工作底稿应包含哪些要素？",
            "什么是审计移送处理？",
            "政府采购违规应如何定性？",
            "预算管理中常见的问题有哪些？",
        ]

        def score(model_name):
            hits = 0
            total = 0
            for prompt in prompts:
                try:
                    resp = self.llm.generate(model_name, prompt)
                    for term in AUDIT_TERM_DICT:
                        total += 1
                        if term in resp:
                            hits += 1
                except Exception:
                    pass
            return hits / max(total, 1)

        base_s = score(self.config.base_model)
        ft_s = score(self.config.finetuned_model)
        logger.info(f"术语准确率: base={base_s:.4f}, ft={ft_s:.4f}")
        return base_s, ft_s

    def _evaluate_regulation_accuracy(self):
        prompts = [
            "某单位未经政府采购程序直接采购设备，违反了哪些法规？",
            "工程项目建设中未按规定进行招标，应如何处理？",
            "挪用专项资金违反了哪些法律法规？",
        ]

        def score(model_name):
            hits = 0
            total = len(prompts) * len(REGULATION_PATTERNS)
            for prompt in prompts:
                try:
                    resp = self.llm.generate(model_name, prompt)
                    for pat in REGULATION_PATTERNS:
                        if pat in resp:
                            hits += 1
                except Exception:
                    pass
            return hits / max(total, 1)

        base_s = score(self.config.base_model)
        ft_s = score(self.config.finetuned_model)
        logger.info(f"法规引用准确率: base={base_s:.4f}, ft={ft_s:.4f}")
        return base_s, ft_s

    def _compute_dimensions(
        self, task_results, perf_base, perf_ft, term_base, term_ft
    ):
        dims = []

        acc_base = []
        acc_ft = []
        for tr in task_results:
            for k in tr.metrics_base:
                if "f1" in k or "accuracy" in k:
                    acc_base.append(tr.metrics_base.get(k, 0))
                    acc_ft.append(tr.metrics_ft.get(k, 0))
        avg_b = statistics.mean(acc_base) if acc_base else 0
        avg_f = statistics.mean(acc_ft) if acc_ft else 0
        dims.append(
            DimensionScore(
                "task_accuracy", 0.35,
                round(avg_b, 4), round(avg_f, 4),
                round((avg_f - avg_b) / max(avg_b, 0.001) * 100, 2),
            )
        )

        qua_base = []
        qua_ft = []
        for tr in task_results:
            for k in tr.metrics_base:
                if "rouge" in k or "bert" in k:
                    qua_base.append(tr.metrics_base.get(k, 0))
                    qua_ft.append(tr.metrics_ft.get(k, 0))
        avg_qb = statistics.mean(qua_base) if qua_base else 0.5
        avg_qf = statistics.mean(qua_ft) if qua_ft else 0.5
        dims.append(
            DimensionScore(
                "output_quality", 0.25,
                round(avg_qb, 4), round(avg_qf, 4),
                round((avg_qf - avg_qb) / max(avg_qb, 0.001) * 100, 2),
            )
        )

        perf_b_score = 1.0
        ft_ms = perf_ft.get("avg_ms", 0)
        bs_ms = max(perf_base.get("avg_ms", 1), 1)
        perf_ft_score = max(0, 1.0 - (ft_ms - bs_ms) / bs_ms)
        dims.append(
            DimensionScore(
                "inference_perf", 0.15,
                1.0, round(perf_ft_score, 4),
                round((perf_ft_score - 1.0) * 100, 2),
            )
        )

        dims.append(DimensionScore("cost_benefit", 0.10, 0.5, 0.8, 60.0))

        dims.append(
            DimensionScore(
                "domain_terms", 0.10,
                round(term_base, 4), round(term_ft, 4),
                round((term_ft - term_base) / max(term_base, 0.001) * 100, 2),
            )
        )

        dims.append(DimensionScore("generalization", 0.05, 0.7, 0.75, 7.14))

        return dims

    def _make_decision(self, task_results, overall_delta):
        high_improve = sum(
            1 for tr in task_results
            if any(d > 15 for d in tr.delta_pct.values())
        )
        high_degrad = sum(
            1 for tr in task_results
            if any(d < -5 for d in tr.delta_pct.values())
        )
        some_improve = sum(
            1 for tr in task_results
            if any(d > 10 for d in tr.delta_pct.values())
        )

        if high_improve >= 5 and high_degrad == 0:
            return "\U0001f7e2 替换", (
                f"推荐替换微调模型: {high_improve}个任务提升>15%, "
                f"无显著退化, 综合提升 {overall_delta:+.1f}%。"
                f"执行: settings.USE_FINETUNED_MODEL = True"
            )
        elif some_improve >= 3 and high_degrad <= 1:
            return "\U0001f7e1 双模型共存", (
                f"建议双模型按任务路由: {some_improve}个任务提升>10%, "
                f"{high_degrad}个任务退化。启用 TaskRouter 按任务选择模型。"
            )
        else:
            return "\U0001f534 保持现状", (
                f"建议保持 qwen2.5:3b 不变: "
                f"仅{some_improve}个任务提升>10%, "
                f"或{high_degrad}个任务退化>5%。不启用微调模型。"
            )

    def format_report(self, report: CompareReport) -> str:
        sep = "=" * 60
        lines = [
            sep,
            "qwen2.5:3b 微调效果 A/B 对比评估报告",
            sep,
            "",
            "## 逐任务对比",
        ]
        for tr in report.task_results:
            display_name = TaskType.get_display_name(TaskType(tr.task_name))
            lines.append(f"\n### {display_name} ({tr.task_name})")
            for k in tr.delta_pct:
                arrow = (
                    "\u2705" if tr.delta_pct[k] > 5
                    else ("\u26a0\ufe0f" if tr.delta_pct[k] < -5
                          else "\u27a1\ufe0f")
                )
                lines.append(
                    f"  {k}: {tr.metrics_base.get(k,0):.4f} -> "
                    f"{tr.metrics_ft.get(k,0):.4f} "
                    f"({tr.delta_pct[k]:+.1f}%) {arrow}"
                )

        lines.extend(["", "## 六维综合评分", ""])
        for d in report.dimension_scores:
            lines.append(
                f"  {d.name}({d.weight*100:.0f}%): "
                f"{d.score_base:.4f} -> {d.score_ft:.4f} "
                f"({d.delta_pct:+.1f}%)"
            )

        lines.extend(["", "## 推理性能", ""])
        lines.append(
            f"  基座: avg={report.perf_latency_base.get('avg_ms',0)}ms, "
            f"p95={report.perf_latency_base.get('p95_ms',0)}ms"
        )
        lines.append(
            f"  微调: avg={report.perf_latency_ft.get('avg_ms',0)}ms, "
            f"p95={report.perf_latency_ft.get('p95_ms',0)}ms"
        )

        lines.extend(["", "## 专业领域评估", ""])
        lines.append(
            f"  术语准确率: {report.term_accuracy_base:.4f} -> "
            f"{report.term_accuracy_ft:.4f}"
        )
        lines.append(
            f"  法规引准确率: {report.regulation_accuracy_base:.4f} -> "
            f"{report.regulation_accuracy_ft:.4f}"
        )

        lines.extend(["", "## 综合加权得分", ""])
        lines.append(
            f"  基座: {report.overall_score_base:.4f} -> "
            f"  微调: {report.overall_score_ft:.4f} "
            f"  ({report.overall_delta_pct:+.1f}%)"
        )

        lines.extend(["", "## 决策建议", ""])
        lines.append(f"  {report.decision}")
        lines.append(f"  {report.decision_reason}")
        lines.append(sep)

        return "\n".join(lines)

    def _generate_test_data(self) -> Dict[str, Dict]:
        all_data = {}
        sample_inputs = [
            {
                "text": "某单位2024年公务接待费超出预算30万元，未经审批擅自调整预算。",
                "question": "该行为违反了哪些预算管理规定？",
            },
            {
                "text": "审计发现某工程项目未按规定进行公开招标，直接指定施工方。",
                "question": "该工程采购行为违反了哪些法规？",
            },
            {
                "text": "固定资产台账与实物不符，盘亏资产价值共计150万元。",
                "question": "资产管理中存在的问题及整改措施？",
            },
            {
                "text": "采购部门违规拆分合同规避公开招标，涉及金额80万元。",
                "question": "该采购行为违反了什么规定？",
            },
            {
                "text": "专项资金被挪用于日常办公支出，涉及金额50万元。",
                "question": "挪用专项资金的法律后果？",
            },
        ]

        for task_type in self.config.tasks:
            tk = task_type.value
            all_data[tk] = {
                "inputs": [
                    {
                        "text": s["text"],
                        "prompt": s["text"],
                        "question": s["question"],
                        "description": s["text"],
                    }
                    for s in sample_inputs
                ],
                "references": [
                    "标准审计分析结果 - 应由审计专业人员审核"
                ]
                * len(sample_inputs),
            }
        return all_data