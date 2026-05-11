"""
深度学习审计问题识别系统
完整工程化系统入口
"""

import json
from app.core.logger import logger
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
# logger migrated to app.core.logger
@dataclass
class SystemConfig:
    """系统配置"""

    base_path: str = "."
    model_name: str = "hfl/chinese-roberta-wwm-ext"
    output_dir: str = "./dl_output"
    confidence_threshold: float = 0.5
    max_length: int = 512
    batch_size: int = 16
    num_epochs: int = 10
    learning_rate: float = 2e-5
    min_feedback_count: int = 100
    enable_auto_learning: bool = True

    @classmethod
    def from_file(cls, config_path: str) -> "SystemConfig":
        """从文件加载配置"""
        with open(config_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return cls(**data)

    def to_file(self, config_path: str):
        """保存配置到文件"""
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(self.__dict__, f, ensure_ascii=False, indent=2)


class DeepLearningAuditSystem:
    """深度学习审计问题识别系统"""

    def __init__(self, config: SystemConfig = None):
        self.config = config or SystemConfig()
        self.base_path = Path(self.config.base_path)
        self.output_dir = Path(self.config.output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.data_collector = None
        self.data_labeler = None
        self.model_trainer = None
        self.detector = None
        self.learner = None
        self.version_manager = None

        self._initialized = False

    def initialize(self):
        """初始化系统"""
        logger.info("初始化深度学习审计问题识别系统...")

        from .data_collector import AuditDataCollector
        from .data_labeler import DataLabeler
        from .detector import AuditIssueDetector
        from .learning import (
            ContinuousLearner,
            FeedbackCollector,
            LearningConfig,
            ModelVersionManager,
            SelfEvolutionSystem,
        )
        from .model import AuditModelTrainer, ModelConfig

        self.data_collector = AuditDataCollector(
            base_path=str(self.base_path), output_path=str(self.output_dir / "collected_data")
        )

        self.data_labeler = DataLabeler(output_path=str(self.output_dir / "labeled_data"))

        model_config = ModelConfig(
            model_name=self.config.model_name,
            max_length=self.config.max_length,
            batch_size=self.config.batch_size,
            num_epochs=self.config.num_epochs,
            learning_rate=self.config.learning_rate,
        )

        self.model_trainer = AuditModelTrainer(
            model_config=model_config, output_dir=str(self.output_dir / "models")
        )

        self.detector = AuditIssueDetector(confidence_threshold=self.config.confidence_threshold)

        feedback_collector = FeedbackCollector(storage_path=str(self.output_dir / "feedback"))

        learning_config = LearningConfig(min_feedback_count=self.config.min_feedback_count)

        self.learner = ContinuousLearner(
            model_trainer=self.model_trainer,
            feedback_collector=feedback_collector,
            config=learning_config,
            output_dir=str(self.output_dir / "learning"),
        )

        self.version_manager = ModelVersionManager(
            model_dir=str(self.output_dir / "model_versions")
        )

        self._initialized = True
        logger.info("系统初始化完成")

    def collect_data(self) -> Tuple[List, List]:
        """收集数据"""
        if not self._initialized:
            self.initialize()

        logger.info("开始收集审计数据...")
        documents = self.data_collector.collect_all_documents()
        issues = self.data_collector.extract_issues_from_documents()
        self.data_collector.save_dataset()

        logger.info(f"收集完成: {len(documents)} 个文档, {len(issues)} 个问题")
        return documents, issues

    def prepare_training_data(
        self,
        documents: List[Dict],
        issues: List[Dict],
        augment: bool = True,
        target_count: int = 2000,
    ) -> Tuple[List, List, List]:
        """准备训练数据"""
        if not self._initialized:
            self.initialize()

        logger.info("准备训练数据...")

        self.data_labeler.label_from_issues(issues, documents)
        self.data_labeler.create_negative_samples(documents)

        if augment:
            self.data_labeler.augment_samples(target_count)

        self.data_labeler.balance_dataset()
        train_set, val_set, test_set = self.data_labeler.split_dataset()
        self.data_labeler.save_labeled_data(train_set, val_set, test_set)

        logger.info(f"数据准备完成: 训练{len(train_set)}, 验证{len(val_set)}, 测试{len(test_set)}")
        return train_set, val_set, test_set

    def train_model(
        self, train_data: List[Dict], val_data: List[Dict], test_data: List[Dict] = None
    ) -> Dict[str, Any]:
        """训练模型"""
        if not self._initialized:
            self.initialize()

        logger.info("开始训练模型...")

        self.model_trainer.initialize_model()
        train_dataset, val_dataset, test_dataset = self.model_trainer.prepare_datasets(
            train_data, val_data, test_data
        )

        metrics = self.model_trainer.train(train_dataset, val_dataset)

        if test_dataset:
            test_results = self.model_trainer.evaluate(test_dataset)
            metrics["test_results"] = test_results

        self.model_trainer.save_model()

        version_id = self.version_manager.register_version(
            model_path=str(self.output_dir / "models" / "best_model"),
            metrics=metrics,
            description="初始训练",
        )
        self.version_manager.activate_version(version_id)

        logger.info(f"模型训练完成: {metrics}")
        return metrics

    def load_model(self, model_path: str = None):
        """加载模型"""
        if not self._initialized:
            self.initialize()

        if model_path is None:
            active_version = self.version_manager.get_active_version()
            if active_version:
                model_path = active_version["model_path"]
            else:
                model_path = str(self.output_dir / "models" / "best_model")

        self.detector.load_model(model_path)
        logger.info(f"模型已加载: {model_path}")

    def detect_issues(self, text: str) -> List[Dict]:
        """检测问题"""
        if not self._initialized:
            self.initialize()

        results = self.detector.detect_from_text(text)
        return [r.to_dict() for r in results]

    def detect_from_document(self, document: Dict) -> List[Dict]:
        """从文档检测问题"""
        if not self._initialized:
            self.initialize()

        results = self.detector.detect_from_document(document)
        return [r.to_dict() for r in results]

    def add_feedback(
        self, text: str, prediction: Dict, actual: Dict, feedback_type: str = "user"
    ) -> Dict:
        """添加反馈"""
        if not self._initialized:
            self.initialize()

        record = self.learner.feedback_collector.add_feedback(
            text=text, prediction=prediction, actual=actual, feedback_type=feedback_type
        )
        return record.to_dict()

    def check_and_retrain(self) -> Dict:
        """检查并重新训练"""
        if not self._initialized:
            self.initialize()

        need_retrain, reason = self.learner.check_retrain_needed()

        result = {"need_retrain": need_retrain, "reason": reason}

        if need_retrain and self.config.enable_auto_learning:
            retrain_result = self.learner.retrain()
            result["retrain_result"] = retrain_result

            if retrain_result.get("success"):
                self.load_model(retrain_result["model_path"])

        return result

    def get_system_status(self) -> Dict[str, Any]:
        """获取系统状态"""
        status = {
            "initialized": self._initialized,
            "config": self.config.__dict__,
            "timestamp": datetime.now().isoformat(),
        }

        if self._initialized:
            feedback_stats = self.learner.feedback_collector.get_feedback_stats()
            learning_report = self.learner.get_learning_report()
            active_version = self.version_manager.get_active_version()

            status.update(
                {
                    "feedback_stats": feedback_stats,
                    "learning_report": learning_report,
                    "active_model_version": active_version,
                }
            )

        return status

    def run_full_pipeline(self) -> Dict[str, Any]:
        """运行完整流程"""
        logger.info("运行完整训练流程...")

        documents, issues = self.collect_data()

        train_set, val_set, test_set = self.prepare_training_data(documents, issues, augment=True)

        metrics = self.train_model(train_set, val_set, test_set)

        self.load_model()

        return {
            "documents_collected": len(documents),
            "issues_extracted": len(issues),
            "training_samples": len(train_set),
            "validation_samples": len(val_set),
            "test_samples": len(test_set),
            "training_metrics": metrics,
            "status": "completed",
        }


def create_system(
    base_path: str = None, config_path: str = None, **kwargs
) -> DeepLearningAuditSystem:
    """创建系统实例"""
    if config_path and os.path.exists(config_path):
        config = SystemConfig.from_file(config_path)
    else:
        config = SystemConfig(base_path=base_path or os.getcwd(), **kwargs)

    system = DeepLearningAuditSystem(config)
    system.initialize()

    return system


def quick_train(base_path: str, output_dir: str = "./dl_output") -> Dict:
    """快速训练"""
    system = create_system(base_path=base_path, output_dir=output_dir)
    return system.run_full_pipeline()


if __name__ == "__main__":
    import sys

    base_path = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()

    system = create_system(base_path=base_path)

    logger.info("\n系统状态:")
    status = system.get_system_status()
    print(json.dumps(status, ensure_ascii=False, indent=2, default=str))
