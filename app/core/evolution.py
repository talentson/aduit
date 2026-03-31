"""
自我进化机制
实现系统自我学习、规则优化和知识更新
"""

import asyncio
import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.core.logger import logger


class EvolutionType(Enum):
    """进化类型"""
    RULE_OPTIMIZATION = "rule_optimization"      # 规则优化
    KNOWLEDGE_UPDATE = "knowledge_update"        # 知识更新
    PARAMETER_TUNING = "parameter_tuning"        # 参数调优
    PATTERN_LEARNING = "pattern_learning"        # 模式学习
    FEEDBACK_INTEGRATION = "feedback_integration" # 反馈整合


class EvolutionStatus(Enum):
    """进化状态"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"


@dataclass
class EvolutionRecord:
    """进化记录"""
    evolution_id: str
    evolution_type: EvolutionType
    status: EvolutionStatus
    description: str
    before_state: Dict[str, Any]
    after_state: Dict[str, Any]
    metrics_before: Dict[str, float]
    metrics_after: Dict[str, float]
    timestamp: float = field(default_factory=time.time)
    duration: float = 0.0
    error: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "evolution_id": self.evolution_id,
            "type": self.evolution_type.value,
            "status": self.status.value,
            "description": self.description,
            "before_state": self.before_state,
            "after_state": self.after_state,
            "metrics_before": self.metrics_before,
            "metrics_after": self.metrics_after,
            "timestamp": self.timestamp,
            "duration": self.duration,
            "error": self.error
        }


class FeedbackCollector:
    """反馈收集器"""
    
    def __init__(self):
        self.feedbacks: List[Dict[str, Any]] = []
        self._max_feedbacks = 10000
    
    def add_feedback(
        self,
        feedback_type: str,
        content: str,
        rating: Optional[int] = None,
        context: Optional[Dict[str, Any]] = None,
        user_id: Optional[str] = None
    ):
        """添加反馈"""
        feedback = {
            "id": f"fb_{int(time.time() * 1000)}",
            "type": feedback_type,
            "content": content,
            "rating": rating,  # 1-5评分
            "context": context or {},
            "user_id": user_id,
            "timestamp": time.time()
        }
        
        self.feedbacks.append(feedback)
        
        # 限制数量
        if len(self.feedbacks) > self._max_feedbacks:
            self.feedbacks = self.feedbacks[-self._max_feedbacks:]
    
    def get_feedbacks(
        self,
        feedback_type: Optional[str] = None,
        min_rating: Optional[int] = None,
        since: Optional[float] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """获取反馈"""
        result = self.feedbacks
        
        if feedback_type:
            result = [f for f in result if f["type"] == feedback_type]
        
        if min_rating is not None:
            result = [f for f in result if f.get("rating", 0) >= min_rating]
        
        if since is not None:
            result = [f for f in result if f["timestamp"] >= since]
        
        return result[-limit:]
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取反馈统计"""
        if not self.feedbacks:
            return {"total": 0}
        
        ratings = [f.get("rating", 0) for f in self.feedbacks if f.get("rating")]
        
        stats = {
            "total": len(self.feedbacks),
            "by_type": {},
            "avg_rating": sum(ratings) / len(ratings) if ratings else 0
        }
        
        # 按类型统计
        for f in self.feedbacks:
            ftype = f["type"]
            stats["by_type"][ftype] = stats["by_type"].get(ftype, 0) + 1
        
        return stats


class RuleOptimizer:
    """规则优化器"""
    
    def __init__(self):
        self.rules: Dict[str, Dict[str, Any]] = {}
        self.rule_performance: Dict[str, List[float]] = {}
    
    def register_rule(self, rule_id: str, rule: Dict[str, Any]):
        """注册规则"""
        self.rules[rule_id] = rule
        self.rule_performance[rule_id] = []
    
    def record_performance(self, rule_id: str, precision: float, recall: float):
        """记录规则性能"""
        if rule_id not in self.rule_performance:
            self.rule_performance[rule_id] = []
        
        # 使用F1分数作为综合指标
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0
        self.rule_performance[rule_id].append(f1)
        
        # 只保留最近100次
        if len(self.rule_performance[rule_id]) > 100:
            self.rule_performance[rule_id] = self.rule_performance[rule_id][-100:]
    
    def suggest_optimizations(self) -> List[Dict[str, Any]]:
        """建议优化"""
        suggestions = []
        
        for rule_id, performances in self.rule_performance.items():
            if len(performances) < 10:
                continue
            
            recent_avg = sum(performances[-10:]) / 10
            overall_avg = sum(performances) / len(performances)
            
            # 如果近期性能下降
            if recent_avg < overall_avg * 0.8:
                suggestions.append({
                    "rule_id": rule_id,
                    "type": "performance_decline",
                    "current_f1": recent_avg,
                    "historical_f1": overall_avg,
                    "suggestion": f"规则 {rule_id} 近期性能下降，建议检查或调整"
                })
            
            # 如果性能持续很低
            if recent_avg < 0.5:
                suggestions.append({
                    "rule_id": rule_id,
                    "type": "low_performance",
                    "current_f1": recent_avg,
                    "suggestion": f"规则 {rule_id} 性能较低，建议优化或禁用"
                })
        
        return suggestions
    
    def optimize_threshold(self, rule_id: str, target_f1: float = 0.8) -> Optional[float]:
        """优化规则阈值"""
        if rule_id not in self.rules:
            return None
        
        rule = self.rules[rule_id]
        current_threshold = rule.get("threshold", 0.5)
        
        # 简单的阈值调整策略
        performances = self.rule_performance.get(rule_id, [])
        
        if not performances:
            return current_threshold
        
        recent_f1 = sum(performances[-10:]) / min(len(performances), 10)
        
        # 如果F1低于目标，调整阈值
        if recent_f1 < target_f1:
            # 根据规则类型调整
            adjustment = (target_f1 - recent_f1) * 0.1
            new_threshold = current_threshold + adjustment
            return max(0.1, min(0.9, new_threshold))
        
        return current_threshold


class PatternLearner:
    """模式学习器"""
    
    def __init__(self):
        self.patterns: Dict[str, Dict[str, Any]] = {}
        self.pattern_counts: Dict[str, int] = {}
    
    def learn_from_examples(
        self,
        positive_examples: List[str],
        negative_examples: List[str],
        pattern_name: str
    ) -> Dict[str, Any]:
        """从正负例学习模式"""
        # 提取正例的共同特征
        positive_features = self._extract_features(positive_examples)
        negative_features = self._extract_features(negative_examples)
        
        # 找出区分性特征
        discriminative = {}
        
        for feature, count in positive_features.items():
            pos_rate = count / len(positive_examples)
            neg_rate = negative_features.get(feature, 0) / len(negative_examples) if negative_examples else 0
            
            # 如果在正例中出现频率高，在负例中出现频率低
            if pos_rate > 0.5 and neg_rate < 0.3:
                discriminative[feature] = {
                    "positive_rate": pos_rate,
                    "negative_rate": neg_rate,
                    "discrimination": pos_rate - neg_rate
                }
        
        # 创建模式
        pattern = {
            "name": pattern_name,
            "features": discriminative,
            "positive_count": len(positive_examples),
            "negative_count": len(negative_examples),
            "created_at": time.time()
        }
        
        self.patterns[pattern_name] = pattern
        self.pattern_counts[pattern_name] = 0
        
        return pattern
    
    def _extract_features(self, examples: List[str]) -> Dict[str, int]:
        """提取特征"""
        features = {}
        
        for example in examples:
            # 提取关键词
            import re
            words = re.findall(r'[\w]+', example)
            
            for word in words:
                if len(word) >= 2:  # 忽略单字
                    features[word] = features.get(word, 0) + 1
            
            # 提取数字模式
            numbers = re.findall(r'\d+(?:\.\d+)?', example)
            for num in numbers:
                features[f"NUM_{num}"] = features.get(f"NUM_{num}", 0) + 1
        
        return features
    
    def match_pattern(self, text: str, pattern_name: str) -> float:
        """匹配模式"""
        if pattern_name not in self.patterns:
            return 0.0
        
        pattern = self.patterns[pattern_name]
        features = pattern["features"]
        
        # 提取文本特征
        text_features = self._extract_features([text])
        
        # 计算匹配分数
        matched = 0
        total_weight = 0
        
        for feature, info in features.items():
            weight = info["discrimination"]
            total_weight += weight
            
            if feature in text_features:
                matched += weight
        
        score = matched / total_weight if total_weight > 0 else 0.0
        
        # 更新计数
        if score > 0.5:
            self.pattern_counts[pattern_name] = self.pattern_counts.get(pattern_name, 0) + 1
        
        return score
    
    def get_pattern_stats(self) -> Dict[str, Any]:
        """获取模式统计"""
        return {
            "total_patterns": len(self.patterns),
            "patterns": {
                name: {
                    "match_count": self.pattern_counts.get(name, 0),
                    "features_count": len(p["features"])
                }
                for name, p in self.patterns.items()
            }
        }


class SelfEvolutionEngine:
    """自我进化引擎"""
    
    def __init__(self):
        self.feedback_collector = FeedbackCollector()
        self.rule_optimizer = RuleOptimizer()
        self.pattern_learner = PatternLearner()
        self.evolution_history: List[EvolutionRecord] = []
        self._running = False
        self._task = None
    
    async def start(self, interval: float = 3600.0):
        """启动进化引擎"""
        if self._running:
            return
        
        self._running = True
        self._task = asyncio.create_task(self._evolution_loop(interval))
        logger.info("自我进化引擎已启动")
    
    async def stop(self):
        """停止进化引擎"""
        self._running = False
        
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        
        logger.info("自我进化引擎已停止")
    
    async def _evolution_loop(self, interval: float):
        """进化循环"""
        while self._running:
            try:
                # 执行进化检查
                await self._run_evolution_cycle()
                
            except Exception as e:
                logger.error(f"进化循环错误: {e}")
            
            await asyncio.sleep(interval)
    
    async def _run_evolution_cycle(self):
        """执行进化周期"""
        logger.info("开始进化周期...")
        
        # 1. 分析反馈
        feedback_stats = self.feedback_collector.get_statistics()
        logger.debug(f"反馈统计: {feedback_stats}")
        
        # 2. 检查规则优化建议
        optimizations = self.rule_optimizer.suggest_optimizations()
        
        for opt in optimizations:
            logger.info(f"规则优化建议: {opt['suggestion']}")
            
            # 记录进化
            record = EvolutionRecord(
                evolution_id=f"evo_{int(time.time() * 1000)}",
                evolution_type=EvolutionType.RULE_OPTIMIZATION,
                status=EvolutionStatus.COMPLETED,
                description=opt["suggestion"],
                before_state={"rule_id": opt["rule_id"]},
                after_state={},
                metrics_before={"f1": opt.get("current_f1", 0)},
                metrics_after={}
            )
            
            self.evolution_history.append(record)
        
        # 3. 学习新模式
        # 从高评分反馈中学习
        positive_feedbacks = self.feedback_collector.get_feedbacks(min_rating=4, limit=50)
        negative_feedbacks = self.feedback_collector.get_feedbacks(max_rating=2, limit=50)
        
        if len(positive_feedbacks) >= 10:
            positive_examples = [f["content"] for f in positive_feedbacks]
            negative_examples = [f["content"] for f in negative_feedbacks]
            
            pattern = self.pattern_learner.learn_from_examples(
                positive_examples,
                negative_examples,
                f"learned_pattern_{int(time.time())}"
            )
            
            logger.info(f"学习到新模式: {pattern['name']}")
        
        logger.info("进化周期完成")
    
    def add_feedback(
        self,
        feedback_type: str,
        content: str,
        rating: Optional[int] = None,
        context: Optional[Dict[str, Any]] = None,
        user_id: Optional[str] = None
    ):
        """添加反馈"""
        self.feedback_collector.add_feedback(feedback_type, content, rating, context, user_id)
    
    def get_evolution_history(self, limit: int = 100) -> List[Dict[str, Any]]:
        """获取进化历史"""
        return [r.to_dict() for r in self.evolution_history[-limit:]]
    
    def get_status(self) -> Dict[str, Any]:
        """获取状态"""
        return {
            "running": self._running,
            "feedback_stats": self.feedback_collector.get_statistics(),
            "pattern_stats": self.pattern_learner.get_pattern_stats(),
            "evolution_count": len(self.evolution_history)
        }


# 全局自我进化引擎实例
self_evolution_engine = SelfEvolutionEngine()
