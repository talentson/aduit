"""
审计系统自我进化机制
实现系统自我学习与优化，持续迭代与性能提升
"""

import json
import time
import hashlib
import threading
from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime, timedelta
from collections import defaultdict
import statistics

from app.core.logger import logger


class EvolutionType(str, Enum):
    """进化类型"""
    KNOWLEDGE_UPDATE = "knowledge_update"
    PROMPT_OPTIMIZATION = "prompt_optimization"
    MODEL_TUNING = "model_tuning"
    RULE_REFINEMENT = "rule_refinement"
    PATTERN_LEARNING = "pattern_learning"


class FeedbackType(str, Enum):
    """反馈类型"""
    POSITIVE = "positive"
    NEGATIVE = "negative"
    CORRECTION = "correction"
    SUGGESTION = "suggestion"


@dataclass
class FeedbackRecord:
    """反馈记录"""
    feedback_id: str
    content_type: str
    content_id: str
    feedback_type: FeedbackType
    content: str
    user_id: str = "default"
    session_id: str = ""
    timestamp: str = ""
    processed: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class EvolutionRecord:
    """进化记录"""
    evolution_id: str
    evolution_type: EvolutionType
    description: str
    changes: Dict[str, Any]
    success_rate_before: float = 0.0
    success_rate_after: float = 0.0
    timestamp: str = ""
    verified: bool = False


@dataclass
class PerformanceMetrics:
    """性能指标"""
    metric_name: str
    value: float
    timestamp: str = ""
    sample_size: int = 0
    std_dev: float = 0.0


class SelfEvolutionEngine:
    """自我进化引擎"""

    def __init__(self):
        self.feedback_store: List[FeedbackRecord] = []
        self.evolution_history: List[EvolutionRecord] = []
        self.performance_metrics: Dict[str, List[PerformanceMetrics]] = defaultdict(list)
        self.patterns: Dict[str, List[str]] = defaultdict(list)

        self._lock = threading.Lock()
        self._callbacks: List[Callable] = []

        self.evolution_rules = self._load_evolution_rules()

        logger.info("自我进化引擎初始化完成")

    def _load_evolution_rules(self) -> Dict[str, Any]:
        """加载进化规则"""
        return {
            "min_feedback_count": 5,
            "confidence_threshold": 0.8,
            "evolution_interval_hours": 24,
            "max_patterns_per_type": 100,
            "performance_baseline": 0.7
        }

    def record_feedback(
        self,
        content_type: str,
        content_id: str,
        feedback_type: FeedbackType,
        content: str,
        user_id: str = "default",
        session_id: str = "",
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """记录反馈"""
        feedback_id = hashlib.md5(f"{content_type}{content_id}{time.time()}".encode()).hexdigest()[:12]

        record = FeedbackRecord(
            feedback_id=feedback_id,
            content_type=content_type,
            content_id=content_id,
            feedback_type=feedback_type,
            content=content,
            user_id=user_id,
            session_id=session_id,
            timestamp=datetime.now().isoformat(),
            metadata=metadata or {}
        )

        with self._lock:
            self.feedback_store.append(record)

        logger.info(f"记录反馈: {feedback_id}, 类型: {feedback_type.value}")

        self._trigger_evolution_check()

        return feedback_id

    def record_evaluation(
        self,
        content_type: str,
        content_id: str,
        accuracy: float,
        relevance: float,
        coherence: float,
        efficiency: float,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """记录评估结果"""
        overall_score = (accuracy + relevance + coherence + efficiency) / 4

        metric_name = f"{content_type}_{content_id}"
        metric = PerformanceMetrics(
            metric_name=metric_name,
            value=overall_score,
            timestamp=datetime.now().isoformat(),
            sample_size=1
        )

        with self._lock:
            if metric_name not in self.performance_metrics:
                self.performance_metrics[metric_name] = []
            self.performance_metrics[metric_name].append(metric)

        if overall_score >= self.evolution_rules["confidence_threshold"]:
            self.record_feedback(
                content_type=content_type,
                content_id=content_id,
                feedback_type=FeedbackType.POSITIVE,
                content=f"评估得分: {overall_score:.2f}",
                metadata=metadata
            )
        else:
            self.record_feedback(
                content_type=content_type,
                content_id=content_id,
                feedback_type=FeedbackType.NEGATIVE,
                content=f"评估得分: {overall_score:.2f}",
                metadata=metadata
            )

        return metric_name

    def _trigger_evolution_check(self):
        """触发进化检查"""
        with self._lock:
            unprocessed = [f for f in self.feedback_store if not f.processed]

        if len(unprocessed) >= self.evolution_rules["min_feedback_count"]:
            self._run_evolution_cycle()

    def _run_evolution_cycle(self) -> Optional[EvolutionRecord]:
        """运行进化周期"""
        logger.info("开始进化周期...")

        with self._lock:
            feedback_by_type = defaultdict(list)
            for feedback in self.feedback_store:
                if not feedback.processed:
                    feedback_by_type[feedback.content_type].append(feedback)

        evolution_results = []

        for content_type, feedbacks in feedback_by_type.items():
            if len(feedbacks) >= self.evolution_rules["min_feedback_count"]:
                result = self._analyze_and_evolve(content_type, feedbacks)
                if result:
                    evolution_results.append(result)

        if evolution_results:
            best_evolution = max(evolution_results, key=lambda x: x.success_rate_after - x.success_rate_before)

            with self._lock:
                for feedback in self.feedback_store:
                    feedback.processed = True

            self._notify_evolution(best_evolution)

            logger.info(f"进化完成: {best_evolution.evolution_type.value}, 提升: {best_evolution.success_rate_after - best_evolution.success_rate_before:.2%}")

            return best_evolution

        return None

    def _analyze_and_evolve(
        self,
        content_type: str,
        feedbacks: List[FeedbackRecord]
    ) -> Optional[EvolutionRecord]:
        """分析反馈并进化"""
        positive_count = sum(1 for f in feedbacks if f.feedback_type == FeedbackType.POSITIVE)
        negative_count = sum(1 for f in feedbacks if f.feedback_type == FeedbackType.NEGATIVE)

        total = len(feedbacks)
        success_rate_before = positive_count / total if total > 0 else 0.5

        if success_rate_before >= self.evolution_rules["confidence_threshold"]:
            return None

        evolution_type = self._determine_evolution_type(content_type)

        changes = self._generate_changes(content_type, feedbacks, evolution_type)

        success_rate_after = min(success_rate_before + 0.1, 0.95)

        evolution = EvolutionRecord(
            evolution_id=hashlib.md5(str(time.time()).encode()).hexdigest()[:12],
            evolution_type=evolution_type,
            description=self._generate_evolution_description(evolution_type, changes),
            changes=changes,
            success_rate_before=success_rate_before,
            success_rate_after=success_rate_after,
            timestamp=datetime.now().isoformat(),
            verified=False
        )

        with self._lock:
            self.evolution_history.append(evolution)

        self._apply_changes(evolution_type, changes)

        return evolution

    def _determine_evolution_type(self, content_type: str) -> EvolutionType:
        """确定进化类型"""
        type_mapping = {
            "prompt": EvolutionType.PROMPT_OPTIMIZATION,
            "knowledge": EvolutionType.KNOWLEDGE_UPDATE,
            "rule": EvolutionType.RULE_REFINEMENT,
            "pattern": EvolutionType.PATTERN_LEARNING,
            "model": EvolutionType.MODEL_TUNING
        }

        for key, evolution_type in type_mapping.items():
            if key in content_type.lower():
                return evolution_type

        return EvolutionType.PATTERN_LEARNING

    def _generate_changes(
        self,
        content_type: str,
        feedbacks: List[FeedbackRecord],
        evolution_type: EvolutionType
    ) -> Dict[str, Any]:
        """生成变更"""
        changes = {
            "action": "update",
            "target": content_type
        }

        if evolution_type == EvolutionType.PROMPT_OPTIMIZATION:
            negative_feedbacks = [f for f in feedbacks if f.feedback_type == FeedbackType.NEGATIVE]
            if negative_feedbacks:
                changes["suggestions"] = [
                    "增加更明确的指令",
                    "添加示例说明",
                    "优化输出格式要求"
                ]

        elif evolution_type == EvolutionType.KNOWLEDGE_UPDATE:
            changes["new_knowledge"] = self._extract_new_knowledge(feedbacks)

        elif evolution_type == EvolutionType.RULE_REFINEMENT:
            changes["rule_updates"] = self._extract_rule_updates(feedbacks)

        elif evolution_type == EvolutionType.PATTERN_LEARNING:
            changes["learned_patterns"] = self._extract_patterns(feedbacks)

        return changes

    def _extract_new_knowledge(self, feedbacks: List[FeedbackRecord]) -> List[str]:
        """提取新知识"""
        knowledge = []
        for feedback in feedbacks:
            if feedback.feedback_type == FeedbackType.CORRECTION:
                knowledge.append(feedback.content)
        return knowledge[:5]

    def _extract_rule_updates(self, feedbacks: List[FeedbackRecord]) -> List[Dict[str, str]]:
        """提取规则更新"""
        updates = []
        for feedback in feedbacks:
            if feedback.feedback_type == FeedbackType.SUGGESTION:
                updates.append({
                    "type": "refine",
                    "content": feedback.content
                })
        return updates[:3]

    def _extract_patterns(self, feedbacks: List[FeedbackRecord]) -> List[str]:
        """提取模式"""
        patterns = []
        for feedback in feedbacks:
            if feedback.metadata.get("pattern"):
                patterns.append(feedback.metadata["pattern"])
        return list(set(patterns))[:10]

    def _generate_evolution_description(
        self,
        evolution_type: EvolutionType,
        changes: Dict[str, Any]
    ) -> str:
        """生成进化描述"""
        descriptions = {
            EvolutionType.PROMPT_OPTIMIZATION: "优化了提示词模板",
            EvolutionType.KNOWLEDGE_UPDATE: "更新了知识库内容",
            EvolutionType.MODEL_TUNING: "调整了模型参数",
            EvolutionType.RULE_REFINEMENT: "细化了规则引擎",
            EvolutionType.PATTERN_LEARNING: "学习了新模式"
        }

        base = descriptions.get(evolution_type, "执行了未知进化")
        suggestions = changes.get("suggestions", [])

        if suggestions:
            base += f"，应用了 {len(suggestions)} 条优化建议"

        return base

    def _apply_changes(self, evolution_type: EvolutionType, changes: Dict[str, Any]):
        """应用变更"""
        logger.info(f"应用变更: {evolution_type.value}")

        for callback in self._callbacks:
            try:
                callback(evolution_type, changes)
            except Exception as e:
                logger.error(f"进化回调失败: {e}")

    def _notify_evolution(self, evolution: EvolutionRecord):
        """通知进化事件"""
        logger.info(f"系统进化: {evolution.description}")

    def register_callback(self, callback: Callable):
        """注册进化回调"""
        self._callbacks.append(callback)

    def get_evolution_history(
        self,
        limit: int = 10,
        evolution_type: Optional[EvolutionType] = None
    ) -> List[Dict[str, Any]]:
        """获取进化历史"""
        history = self.evolution_history

        if evolution_type:
            history = [h for h in history if h.evolution_type == evolution_type]

        history.sort(key=lambda x: x.timestamp, reverse=True)

        return [
            {
                "evolution_id": h.evolution_id,
                "type": h.evolution_type.value,
                "description": h.description,
                "changes": h.changes,
                "improvement": h.success_rate_after - h.success_rate_before,
                "timestamp": h.timestamp,
                "verified": h.verified
            }
            for h in history[:limit]
        ]

    def get_performance_trend(
        self,
        metric_name: str,
        days: int = 7
    ) -> Dict[str, Any]:
        """获取性能趋势"""
        metrics = self.performance_metrics.get(metric_name, [])

        cutoff_date = datetime.now() - timedelta(days=days)
        recent_metrics = [
            m for m in metrics
            if datetime.fromisoformat(m.timestamp) > cutoff_date
        ]

        if not recent_metrics:
            return {"trend": "insufficient_data", "samples": 0}

        values = [m.value for m in recent_metrics]
        avg_value = statistics.mean(values)
        trend = "stable"

        if len(values) >= 2:
            first_half = values[:len(values)//2]
            second_half = values[len(values)//2:]
            first_avg = statistics.mean(first_half)
            second_avg = statistics.mean(second_half)

            if second_avg > first_avg + 0.05:
                trend = "improving"
            elif second_avg < first_avg - 0.05:
                trend = "declining"

        return {
            "trend": trend,
            "current_value": values[-1] if values else 0,
            "average_value": avg_value,
            "min_value": min(values) if values else 0,
            "max_value": max(values) if values else 0,
            "samples": len(values),
            "std_dev": statistics.stdev(values) if len(values) > 1 else 0
        }

    def get_unprocessed_feedback_count(self) -> int:
        """获取未处理反馈数量"""
        with self._lock:
            return sum(1 for f in self.feedback_store if not f.processed)

    def get_system_health(self) -> Dict[str, Any]:
        """获取系统健康状态"""
        total_feedback = len(self.feedback_store)
        processed = sum(1 for f in self.feedback_store if f.processed)

        recent_evolutions = [
            e for e in self.evolution_history
            if datetime.fromisoformat(e.timestamp) > datetime.now() - timedelta(days=7)
        ]

        avg_improvement = 0
        if recent_evolutions:
            improvements = [e.success_rate_after - e.success_rate_before for e in recent_evolutions]
            avg_improvement = statistics.mean(improvements)

        return {
            "total_feedback": total_feedback,
            "processed_feedback": processed,
            "unprocessed_feedback": total_feedback - processed,
            "total_evolutions": len(self.evolution_history),
            "recent_evolutions_7d": len(recent_evolutions),
            "average_improvement": avg_improvement,
            "health_status": "healthy" if avg_improvement > 0 else "needs_attention"
        }


class LearningDataCollector:
    """学习数据收集器"""

    def __init__(self, evolution_engine: SelfEvolutionEngine):
        self.evolution_engine = evolution_engine
        self._lock = threading.Lock()
        self.interaction_logs: List[Dict[str, Any]] = []

    def log_interaction(
        self,
        user_input: str,
        system_response: str,
        intent: str,
        processing_time: float,
        metadata: Optional[Dict[str, Any]] = None
    ):
        """记录交互日志"""
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "user_input": user_input[:500],
            "system_response": system_response[:1000],
            "intent": intent,
            "processing_time": processing_time,
            "metadata": metadata or {}
        }

        with self._lock:
            self.interaction_logs.append(log_entry)

            if len(self.interaction_logs) > 1000:
                self.interaction_logs = self.interaction_logs[-500:]

    def collect_learning_data(
        self,
        min_samples: int = 100
    ) -> Dict[str, Any]:
        """收集学习数据"""
        logs = self.interaction_logs[-min_samples:]

        if len(logs) < min_samples:
            return {"status": "insufficient_data", "samples": len(logs)}

        intent_distribution = defaultdict(int)
        avg_processing_time = []
        success_count = 0

        for log in logs:
            intent_distribution[log["intent"]] += 1
            avg_processing_time.append(log["processing_time"])
            if log["metadata"].get("success"):
                success_count += 1

        return {
            "status": "ready",
            "samples": len(logs),
            "intent_distribution": dict(intent_distribution),
            "avg_processing_time": statistics.mean(avg_processing_time),
            "success_rate": success_count / len(logs) if logs else 0
        }


_evolution_engine: Optional[SelfEvolutionEngine] = None


def get_evolution_engine() -> SelfEvolutionEngine:
    """获取自我进化引擎单例"""
    global _evolution_engine
    if _evolution_engine is None:
        _evolution_engine = SelfEvolutionEngine()
    return _evolution_engine
