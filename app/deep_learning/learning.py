"""
深度学习审计问题识别系统 - 学习反馈机制
实现持续学习和模型优化
"""

import copy
import json
from app.core.logger import logger
import os
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import torch

logging.basicConfig(level=logging.INFO)
# logger migrated to app.core.logger
@dataclass
class FeedbackRecord:
    """反馈记录"""

    record_id: str
    text: str
    predicted_label: int
    predicted_category: str
    predicted_confidence: float
    actual_label: int
    actual_category: str
    is_correct: bool
    feedback_type: str  # user, auto, expert
    feedback_source: str
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "record_id": self.record_id,
            "text": self.text,
            "predicted_label": self.predicted_label,
            "predicted_category": self.predicted_category,
            "predicted_confidence": self.predicted_confidence,
            "actual_label": self.actual_label,
            "actual_category": self.actual_category,
            "is_correct": self.is_correct,
            "feedback_type": self.feedback_type,
            "feedback_source": self.feedback_source,
            "created_at": self.created_at,
            "metadata": self.metadata,
        }


@dataclass
class LearningConfig:
    """学习配置"""

    min_feedback_count: int = 100
    retrain_threshold: float = 0.1
    performance_threshold: float = 0.85
    max_retrain_interval: int = 7
    learning_rate_factor: float = 0.5
    sample_weight_correct: float = 1.0
    sample_weight_incorrect: float = 2.0
    enable_active_learning: bool = True
    uncertainty_threshold: float = 0.6


class FeedbackCollector:
    """反馈收集器"""

    def __init__(self, storage_path: str = None):
        self.storage_path = Path(storage_path) if storage_path else Path("./feedback_data")
        self.storage_path.mkdir(parents=True, exist_ok=True)

        self.feedback_records: List[FeedbackRecord] = []
        self.pending_feedback: List[Dict] = []

        self._load_feedback()

    def add_feedback(
        self,
        text: str,
        prediction: Dict[str, Any],
        actual: Dict[str, Any],
        feedback_type: str = "user",
        source: str = "web",
    ) -> FeedbackRecord:
        """添加反馈"""
        import hashlib

        record_id = hashlib.md5(f"{text}{datetime.now()}".encode()).hexdigest()[:16]

        is_correct = prediction.get("label") == actual.get("label") and prediction.get(
            "category"
        ) == actual.get("category")

        record = FeedbackRecord(
            record_id=record_id,
            text=text,
            predicted_label=prediction.get("label", 0),
            predicted_category=prediction.get("category", ""),
            predicted_confidence=prediction.get("confidence", 0),
            actual_label=actual.get("label", 0),
            actual_category=actual.get("category", ""),
            is_correct=is_correct,
            feedback_type=feedback_type,
            feedback_source=source,
        )

        self.feedback_records.append(record)
        self._save_feedback()

        logger.info(f"添加反馈: {record_id}, 正确: {is_correct}")
        return record

    def add_batch_feedback(self, feedbacks: List[Dict]) -> int:
        """批量添加反馈"""
        count = 0
        for fb in feedbacks:
            self.add_feedback(
                text=fb["text"],
                prediction=fb["prediction"],
                actual=fb["actual"],
                feedback_type=fb.get("type", "batch"),
                source=fb.get("source", "import"),
            )
            count += 1
        return count

    def get_feedback_stats(self) -> Dict[str, Any]:
        """获取反馈统计"""
        if not self.feedback_records:
            return {"total": 0}

        total = len(self.feedback_records)
        correct = sum(1 for r in self.feedback_records if r.is_correct)

        by_type = Counter(r.feedback_type for r in self.feedback_records)
        by_category = Counter(r.predicted_category for r in self.feedback_records)

        return {
            "total": total,
            "correct": correct,
            "accuracy": correct / total if total > 0 else 0,
            "by_type": dict(by_type),
            "by_category": dict(by_category),
            "recent_count": len([r for r in self.feedback_records[-100:]]),
        }

    def get_training_samples(self) -> Tuple[List[str], List[int], List[str]]:
        """获取训练样本"""
        texts = []
        labels = []
        categories = []

        for record in self.feedback_records:
            texts.append(record.text)
            labels.append(record.actual_label)
            categories.append(record.actual_category)

        return texts, labels, categories

    def _save_feedback(self):
        """保存反馈"""
        feedback_file = self.storage_path / "feedback_records.json"
        data = [r.to_dict() for r in self.feedback_records]

        with open(feedback_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _load_feedback(self):
        """加载反馈"""
        feedback_file = self.storage_path / "feedback_records.json"

        if feedback_file.exists():
            try:
                with open(feedback_file, "r", encoding="utf-8") as f:
                    data = json.load(f)

                self.feedback_records = [FeedbackRecord(**item) for item in data]
                logger.info(f"加载了 {len(self.feedback_records)} 条反馈记录")
            except Exception as e:
                logger.error(f"加载反馈失败: {e}")


class ContinuousLearner:
    """持续学习器"""

    def __init__(
        self,
        model_trainer,
        feedback_collector: FeedbackCollector,
        config: LearningConfig = None,
        output_dir: str = None,
    ):
        self.model_trainer = model_trainer
        self.feedback_collector = feedback_collector
        self.config = config or LearningConfig()
        self.output_dir = Path(output_dir) if output_dir else Path("./learning_output")
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.learning_history = []
        self.current_performance = {}
        self.last_retrain_time = None

    def check_retrain_needed(self) -> Tuple[bool, str]:
        """检查是否需要重新训练"""
        stats = self.feedback_collector.get_feedback_stats()

        if stats["total"] < self.config.min_feedback_count:
            return False, f"反馈数量不足 ({stats['total']}/{self.config.min_feedback_count})"

        if self.last_retrain_time:
            days_since_retrain = (datetime.now() - self.last_retrain_time).days
            if days_since_retrain >= self.config.max_retrain_interval:
                return True, "达到最大重训练间隔"

        if stats["accuracy"] < self.config.performance_threshold:
            return True, f"准确率低于阈值 ({stats['accuracy']:.2%})"

        recent_accuracy = self._calculate_recent_accuracy()
        if recent_accuracy < self.config.performance_threshold - self.config.retrain_threshold:
            return True, f"近期准确率下降 ({recent_accuracy:.2%})"

        return False, "性能良好，无需重训练"

    def retrain(self, base_model_path: str = None) -> Dict[str, Any]:
        """重新训练模型"""
        logger.info("开始持续学习重训练...")

        texts, labels, categories = self.feedback_collector.get_training_samples()

        if len(texts) < self.config.min_feedback_count:
            return {"success": False, "reason": "样本数量不足"}

        train_data = [
            {"text": t, "label": l, "category": c} for t, l, c in zip(texts, labels, categories)
        ]

        split_idx = int(len(train_data) * 0.8)
        train_set = train_data[:split_idx]
        val_set = train_data[split_idx:]

        if base_model_path:
            self.model_trainer.load_model(base_model_path)
        else:
            self.model_trainer.initialize_model()

        train_dataset, val_dataset, _ = self.model_trainer.prepare_datasets(train_set, val_set)

        original_lr = self.model_trainer.config.learning_rate
        self.model_trainer.config.learning_rate = original_lr * self.config.learning_rate_factor

        metrics = self.model_trainer.train(train_dataset, val_dataset)

        self.model_trainer.config.learning_rate = original_lr

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        model_save_path = self.output_dir / f"model_{timestamp}"
        self.model_trainer.save_model(str(model_save_path))

        self.last_retrain_time = datetime.now()
        self.current_performance = metrics

        learning_record = {
            "timestamp": datetime.now().isoformat(),
            "samples_used": len(texts),
            "metrics": metrics,
            "model_path": str(model_save_path),
        }
        self.learning_history.append(learning_record)
        self._save_learning_history()

        logger.info(f"重训练完成，模型保存到: {model_save_path}")
        return {"success": True, "metrics": metrics, "model_path": str(model_save_path)}

    def incremental_learn(self, new_samples: List[Dict]) -> Dict[str, Any]:
        """增量学习"""
        logger.info(f"开始增量学习，样本数: {len(new_samples)}")

        if len(new_samples) < 10:
            return {"success": False, "reason": "样本数量太少"}

        for sample in new_samples:
            self.feedback_collector.add_feedback(
                text=sample["text"],
                prediction=sample.get("prediction", {}),
                actual=sample.get("actual", {}),
                feedback_type="incremental",
            )

        need_retrain, reason = self.check_retrain_needed()

        return {
            "success": True,
            "samples_added": len(new_samples),
            "need_retrain": need_retrain,
            "reason": reason,
        }

    def active_learning_query(self, unlabeled_texts: List[str]) -> List[Dict]:
        """主动学习查询"""
        if not self.config.enable_active_learning:
            return []

        uncertain_samples = []

        for text in unlabeled_texts:
            predictions = self.model_trainer.predict([text])
            if predictions:
                pred = predictions[0]
                if pred["confidence"] < self.config.uncertainty_threshold:
                    uncertain_samples.append(
                        {"text": text, "prediction": pred, "uncertainty": 1 - pred["confidence"]}
                    )

        uncertain_samples.sort(key=lambda x: x["uncertainty"], reverse=True)

        return uncertain_samples[:100]

    def _calculate_recent_accuracy(self, window: int = 100) -> float:
        """计算近期准确率"""
        recent_records = self.feedback_collector.feedback_records[-window:]

        if not recent_records:
            return 0.0

        correct = sum(1 for r in recent_records if r.is_correct)
        return correct / len(recent_records)

    def _save_learning_history(self):
        """保存学习历史"""
        history_file = self.output_dir / "learning_history.json"

        with open(history_file, "w", encoding="utf-8") as f:
            json.dump(self.learning_history, f, ensure_ascii=False, indent=2)

    def get_learning_report(self) -> Dict[str, Any]:
        """获取学习报告"""
        stats = self.feedback_collector.get_feedback_stats()

        return {
            "feedback_stats": stats,
            "current_performance": self.current_performance,
            "last_retrain": self.last_retrain_time.isoformat() if self.last_retrain_time else None,
            "learning_events": len(self.learning_history),
            "config": {
                "min_feedback_count": self.config.min_feedback_count,
                "performance_threshold": self.config.performance_threshold,
                "retrain_threshold": self.config.retrain_threshold,
            },
        }


class ModelVersionManager:
    """模型版本管理器"""

    def __init__(self, model_dir: str):
        self.model_dir = Path(model_dir)
        self.model_dir.mkdir(parents=True, exist_ok=True)

        self.versions_file = self.model_dir / "versions.json"
        self.versions = self._load_versions()

    def register_version(
        self, model_path: str, metrics: Dict[str, Any], description: str = ""
    ) -> str:
        """注册新版本"""
        import hashlib

        version_id = hashlib.md5(str(datetime.now()).encode()).hexdigest()[:8]

        version_info = {
            "version_id": version_id,
            "model_path": model_path,
            "metrics": metrics,
            "description": description,
            "created_at": datetime.now().isoformat(),
            "is_active": False,
        }

        self.versions.append(version_info)
        self._save_versions()

        logger.info(f"注册模型版本: {version_id}")
        return version_id

    def activate_version(self, version_id: str) -> bool:
        """激活版本"""
        for version in self.versions:
            version["is_active"] = version["version_id"] == version_id

        self._save_versions()
        return True

    def get_active_version(self) -> Optional[Dict]:
        """获取当前激活版本"""
        for version in self.versions:
            if version["is_active"]:
                return version
        return None

    def get_best_version(self, metric: str = "f1") -> Optional[Dict]:
        """获取最佳版本"""
        if not self.versions:
            return None

        return max(self.versions, key=lambda v: v["metrics"].get(metric, 0))

    def rollback(self, version_id: str) -> bool:
        """回滚到指定版本"""
        for version in self.versions:
            if version["version_id"] == version_id:
                return self.activate_version(version_id)
        return False

    def _load_versions(self) -> List[Dict]:
        """加载版本信息"""
        if self.versions_file.exists():
            with open(self.versions_file, "r", encoding="utf-8") as f:
                return json.load(f)
        return []

    def _save_versions(self):
        """保存版本信息"""
        with open(self.versions_file, "w", encoding="utf-8") as f:
            json.dump(self.versions, f, ensure_ascii=False, indent=2)


class SelfEvolutionSystem:
    """自我进化系统"""

    def __init__(self, detector, learner: ContinuousLearner, version_manager: ModelVersionManager):
        self.detector = detector
        self.learner = learner
        self.version_manager = version_manager

        self.evolution_log = []

    def run_evolution_cycle(self) -> Dict[str, Any]:
        """运行进化周期"""
        logger.info("开始进化周期...")

        cycle_result = {"timestamp": datetime.now().isoformat(), "steps": []}

        need_retrain, reason = self.learner.check_retrain_needed()
        cycle_result["steps"].append(
            {"step": "check_retrain", "need_retrain": need_retrain, "reason": reason}
        )

        if need_retrain:
            retrain_result = self.learner.retrain()
            cycle_result["steps"].append({"step": "retrain", "result": retrain_result})

            if retrain_result.get("success"):
                version_id = self.version_manager.register_version(
                    model_path=retrain_result["model_path"],
                    metrics=retrain_result["metrics"],
                    description="自动进化训练",
                )
                self.version_manager.activate_version(version_id)

                self.detector.load_model(retrain_result["model_path"])

                cycle_result["steps"].append({"step": "version_update", "version_id": version_id})

        report = self.learner.get_learning_report()
        cycle_result["report"] = report

        self.evolution_log.append(cycle_result)

        logger.info(f"进化周期完成: {need_retrain}")
        return cycle_result

    def auto_improve(self, new_documents: List[Dict]) -> Dict[str, Any]:
        """自动改进"""
        results = {
            "documents_processed": len(new_documents),
            "issues_detected": 0,
            "feedback_added": 0,
        }

        for doc in new_documents:
            detected = self.detector.detect_from_document(doc)
            results["issues_detected"] += len(detected)

        return results


if __name__ == "__main__":
    logger.info("学习反馈机制模块已加载")
