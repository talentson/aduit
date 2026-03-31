"""
审计基准测试API模块
基于AuditWen论文的评估体系实现
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from datetime import datetime

from app.ai.audit_benchmark import AuditBenchmark, TaskType, InstructionDatasetBuilder

from app.api.deps import get_current_active_user

router = APIRouter(

    dependencies=[Depends(get_current_active_user)]

)

benchmark = AuditBenchmark()
instruction_builder = InstructionDatasetBuilder()


class BenchmarkRunRequest(BaseModel):
    task_type: str = Field(..., description="任务类型")
    test_data: Dict[str, Any] = Field(..., description="测试数据")


class BenchmarkTasksResponse(BaseModel):
    success: bool = True
    data: Optional[Dict[str, Any]] = None
    error: Optional[Dict[str, str]] = None
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())


@router.get("/tasks")
async def get_benchmark_tasks() -> Dict[str, Any]:
    """获取支持的基准测试任务列表

    支持的任务类型:
    - audit_ner: 审计命名实体识别
    - relation_classification: 关系分类
    - audit_entity_classification: 审计实体分类
    - phrase_classification: 短语分类
    - definition_of_audit_entity: 审计实体定义
    - audit_legal_question: 审计法律问答
    - audit_issue_summary: 审计问题摘要
    - legal_recommendation: 法律推荐
    - audit_other_question: 其他审计问答
    - audit_case_analysis: 审计案例分析
    - audit_doc_generation: 审计文档生成
    """
    return {
        "success": True,
        "data": {
            "tasks": [
                {
                    "type": task.value,
                    "name": TaskType.get_display_name(task),
                    "metrics": benchmark.TASK_METRICS.get(task, [])
                }
                for task in TaskType
            ]
        },
        "timestamp": datetime.now().isoformat()
    }


@router.post("/run", response_model=BenchmarkTasksResponse)
async def run_benchmark(request: BenchmarkRunRequest) -> BenchmarkTasksResponse:
    """执行基准测试

    对指定任务执行模型评估
    """
    try:
        try:
            task_type = TaskType(request.task_type)
        except ValueError:
            return BenchmarkTasksResponse(
                success=False,
                data=None,
                error={"code": "BENCH_001", "message": f"不支持的任务类型: {request.task_type}"}
            )

        test_data = request.test_data

        results = {}
        metrics = benchmark.TASK_METRICS.get(task_type, [])

        for metric in metrics:
            if metric in benchmark._eval_functions:
                pred_values = test_data.get("predictions", [])
                ref_values = test_data.get("references", [])

                if pred_values and ref_values:
                    metric_value = benchmark._eval_functions[metric](pred_values, ref_values)
                    results[metric] = {
                        "value": round(metric_value, 4),
                        "dataset_size": len(pred_values)
                    }

        return BenchmarkTasksResponse(
            success=True,
            data={
                "task_type": request.task_type,
                "task_name": TaskType.get_display_name(task_type),
                "metrics": results,
                "evaluation_timestamp": datetime.now().isoformat()
            }
        )

    except Exception as e:
        return BenchmarkTasksResponse(
            success=False,
            data=None,
            error={"code": "BENCH_002", "message": f"基准测试执行失败: {str(e)}"}
        )


@router.get("/metrics")
async def get_available_metrics() -> Dict[str, Any]:
    """获取支持的评估指标列表"""
    return {
        "success": True,
        "data": {
            "metrics": [
                "accuracy", "f1", "entity_f1", "precision", "recall", "missing",
                "rouge_1", "rouge_2", "rouge_l", "bert_score", "bart_score"
            ],
            "metric_descriptions": {
                "accuracy": "准确率 - 预测正确的比例",
                "f1": "F1分数 - 精确率和召回率的调和平均",
                "entity_f1": "实体F1 - 实体识别任务的F1分数",
                "precision": "精确率 - 预测正确的正例比例",
                "recall": "召回率 - 实际正例被正确预测的比例",
                "missing": "缺失率 - 未能识别的比例",
                "rouge_1": "ROUGE-1 - 基于unigram的召回",
                "rouge_2": "ROUGE-2 - 基于bigram的召回",
                "rouge_l": "ROUGE-L - 基于最长公共子序列的召回",
                "bert_score": "BERTScore - 基于BERT语义相似度",
                "bart_score": "BARTScore - 基于BART模型的评分"
            }
        },
        "timestamp": datetime.now().isoformat()
    }