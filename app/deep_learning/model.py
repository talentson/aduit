"""
深度学习审计问题识别系统 - 模型架构
基于BERT的审计问题识别与分类模型
"""

import json
from app.core.logger import logger
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset
from transformers import (
    AutoConfig,
    AutoModel,
    AutoTokenizer,
    BertConfig,
    BertModel,
    BertTokenizer,
    EarlyStoppingCallback,
    PreTrainedModel,
    Trainer,
    TrainingArguments,
)

logging.basicConfig(level=logging.INFO)
# logger migrated to app.core.logger
@dataclass
class ModelConfig:
    """模型配置"""

    model_name: str = "hfl/chinese-roberta-wwm-ext-large"
    max_length: int = 512
    hidden_size: int = 1024
    num_labels: int = 2
    num_categories: int = 6
    dropout_rate: float = 0.1
    learning_rate: float = 2e-5
    batch_size: int = 16
    num_epochs: int = 10
    warmup_ratio: float = 0.1
    weight_decay: float = 0.01
    gradient_accumulation_steps: int = 1
    max_grad_norm: float = 1.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "model_name": self.model_name,
            "max_length": self.max_length,
            "hidden_size": self.hidden_size,
            "num_labels": self.num_labels,
            "num_categories": self.num_categories,
            "dropout_rate": self.dropout_rate,
            "learning_rate": self.learning_rate,
            "batch_size": self.batch_size,
            "num_epochs": self.num_epochs,
            "warmup_ratio": self.warmup_ratio,
            "weight_decay": self.weight_decay,
        }


class AuditIssueDataset(Dataset):
    """审计问题数据集"""

    def __init__(
        self,
        texts: List[str],
        labels: List[int],
        categories: List[str] = None,
        tokenizer: AutoTokenizer = None,
        max_length: int = 512,
        category_to_id: Dict[str, int] = None,
    ):
        self.texts = texts
        self.labels = labels
        self.categories = categories or []
        self.tokenizer = tokenizer
        self.max_length = max_length
        self.category_to_id = category_to_id or {}

    def __len__(self) -> int:
        return len(self.texts)

    def __getitem__(self, idx: int) -> Dict[str, torch.Tensor]:
        text = self.texts[idx]
        label = self.labels[idx]

        encoding = self.tokenizer(
            text,
            max_length=self.max_length,
            padding="max_length",
            truncation=True,
            return_tensors="pt",
        )

        item = {
            "input_ids": encoding["input_ids"].squeeze(),
            "attention_mask": encoding["attention_mask"].squeeze(),
            "labels": torch.tensor(label, dtype=torch.long),
        }

        if self.categories and idx < len(self.categories) and self.categories[idx]:
            cat_id = self.category_to_id.get(self.categories[idx], 0)
            item["category_labels"] = torch.tensor(cat_id, dtype=torch.long)

        return item


class AuditIssueModel(PreTrainedModel):
    """审计问题识别模型 - 多任务学习"""

    config_class = AutoConfig

    def __init__(self, config, num_categories: int = 6):
        super().__init__(config)

        self.bert = AutoModel.from_config(config)
        self.dropout = nn.Dropout(config.hidden_dropout_prob)

        self.classifier = nn.Sequential(
            nn.Linear(config.hidden_size, config.hidden_size // 2),
            nn.ReLU(),
            nn.Dropout(config.hidden_dropout_prob),
            nn.Linear(config.hidden_size // 2, 2),
        )

        self.category_classifier = nn.Sequential(
            nn.Linear(config.hidden_size, config.hidden_size // 2),
            nn.ReLU(),
            nn.Dropout(config.hidden_dropout_prob),
            nn.Linear(config.hidden_size // 2, num_categories),
        )

        self.severity_regressor = nn.Sequential(
            nn.Linear(config.hidden_size, 128), nn.ReLU(), nn.Linear(128, 1), nn.Sigmoid()
        )

        # 情感分析
        self.sentiment_classifier = nn.Sequential(
            nn.Linear(config.hidden_size, 128),
            nn.ReLU(),
            nn.Dropout(config.hidden_dropout_prob),
            nn.Linear(128, 3),  # 积极、中性、消极
        )

        # 实体识别
        self.entity_classifier = nn.Sequential(
            nn.Linear(config.hidden_size, 128),
            nn.ReLU(),
            nn.Dropout(config.hidden_dropout_prob),
            nn.Linear(128, 5),  # 实体类型：金额、日期、组织、人员、其他
        )

        self.init_weights()

    def forward(
        self,
        input_ids: torch.Tensor = None,
        attention_mask: torch.Tensor = None,
        labels: torch.Tensor = None,
        category_labels: torch.Tensor = None,
        **kwargs,
    ) -> Dict[str, torch.Tensor]:

        outputs = self.bert(input_ids=input_ids, attention_mask=attention_mask)

        pooled_output = outputs.pooler_output
        pooled_output = self.dropout(pooled_output)

        logits = self.classifier(pooled_output)
        category_logits = self.category_classifier(pooled_output)
        severity_pred = self.severity_regressor(pooled_output)
        sentiment_logits = self.sentiment_classifier(pooled_output)
        entity_logits = self.entity_classifier(pooled_output)

        loss = None
        if labels is not None:
            loss_fct = nn.CrossEntropyLoss()
            loss = loss_fct(logits, labels)

            if category_labels is not None:
                cat_loss = loss_fct(category_logits, category_labels)
                loss = loss + 0.5 * cat_loss

        return {
            "loss": loss,
            "logits": logits,
            "category_logits": category_logits,
            "severity_pred": severity_pred,
            "sentiment_logits": sentiment_logits,
            "entity_logits": entity_logits,
            "hidden_states": outputs.hidden_states if hasattr(outputs, "hidden_states") else None,
            "attentions": outputs.attentions if hasattr(outputs, "attentions") else None,
        }


class AuditModelTrainer:
    """审计模型训练器"""

    CATEGORY_MAP = {
        "财务违规": 0,
        "程序违规": 1,
        "管理问题": 2,
        "资金问题": 3,
        "质量问题": 4,
        "其他问题": 5,
    }

    def _augment_text(self, text: str) -> list:
        """文本数据增强"""
        import random
        import jieba
        
        augmented = [text]
        
        # 分词
        words = list(jieba.cut(text))
        
        # 随机交换词序
        if len(words) > 3:
            for _ in range(2):
                new_words = words.copy()
                i, j = random.sample(range(len(words)), 2)
                new_words[i], new_words[j] = new_words[j], new_words[i]
                augmented.append(''.join(new_words))
        
        # 随机插入
        if len(words) > 2:
            insert_pos = random.randint(0, len(words))
            insert_word = random.choice(words)
            new_words = words[:insert_pos] + [insert_word] + words[insert_pos:]
            augmented.append(''.join(new_words))
        
        # 随机删除
        if len(words) > 3:
            delete_pos = random.randint(0, len(words)-1)
            new_words = words[:delete_pos] + words[delete_pos+1:]
            augmented.append(''.join(new_words))
        
        return list(set(augmented[:5]))

    def __init__(
        self, model_config: ModelConfig = None, output_dir: str = "./models", device: str = None
    ):
        self.config = model_config or ModelConfig()
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        logger.info(f"使用设备: {self.device}")

        self.tokenizer = None
        self.model = None
        self.best_metrics = {}

    def initialize_model(self):
        """初始化模型和分词器"""
        logger.info(f"加载模型: {self.config.model_name}")

        self.tokenizer = AutoTokenizer.from_pretrained(self.config.model_name)

        model_config = AutoConfig.from_pretrained(self.config.model_name)
        model_config.num_labels = self.config.num_labels
        model_config.hidden_dropout_prob = self.config.dropout_rate

        self.model = AuditIssueModel(model_config, num_categories=self.config.num_categories)

        self.model.to(self.device)
        logger.info("模型初始化完成")

    def prepare_datasets(
        self, train_data: List[Dict], val_data: List[Dict], test_data: List[Dict] = None
    ) -> Tuple[Dataset, Dataset, Dataset]:
        """准备数据集"""

        def create_dataset(data: List[Dict], augment: bool = False) -> AuditIssueDataset:
            texts = []
            labels = []
            categories = []

            for d in data:
                text = d["text"]
                label = d["label"]
                category = d.get("category")

                if augment:
                    # 对训练数据进行增强
                    augmented_texts = self._augment_text(text)
                    for aug_text in augmented_texts:
                        texts.append(aug_text)
                        labels.append(label)
                        categories.append(category)
                else:
                    # 验证和测试数据不增强
                    texts.append(text)
                    labels.append(label)
                    categories.append(category)

            return AuditIssueDataset(
                texts=texts,
                labels=labels,
                categories=categories,
                tokenizer=self.tokenizer,
                max_length=self.config.max_length,
                category_to_id=self.CATEGORY_MAP,
            )

        train_dataset = create_dataset(train_data, augment=True)
        val_dataset = create_dataset(val_data, augment=False)
        test_dataset = create_dataset(test_data, augment=False) if test_data else None

        return train_dataset, val_dataset, test_dataset

    def train(
        self, train_dataset: Dataset, val_dataset: Dataset, resume_from_checkpoint: str = None
    ) -> Dict[str, Any]:
        """训练模型"""

        training_args = TrainingArguments(
            output_dir=str(self.output_dir),
            num_train_epochs=self.config.num_epochs,
            per_device_train_batch_size=self.config.batch_size,
            per_device_eval_batch_size=self.config.batch_size,
            learning_rate=self.config.learning_rate,
            warmup_ratio=self.config.warmup_ratio,
            weight_decay=self.config.weight_decay,
            gradient_accumulation_steps=self.config.gradient_accumulation_steps,
            max_grad_norm=self.config.max_grad_norm,
            evaluation_strategy="steps",
            eval_steps=100,
            save_strategy="steps",
            save_steps=100,
            load_best_model_at_end=True,
            metric_for_best_model="f1",
            greater_is_better=True,
            save_total_limit=3,
            logging_dir=str(self.output_dir / "logs"),
            logging_steps=50,
            report_to="none",
            fp16=True,
            dataloader_num_workers=4,
        )

        def compute_metrics(eval_pred):
            from sklearn.metrics import accuracy_score, precision_recall_fscore_support

            predictions, labels = eval_pred
            predictions = np.argmax(predictions, axis=1)

            precision, recall, f1, _ = precision_recall_fscore_support(
                labels, predictions, average="binary"
            )
            acc = accuracy_score(labels, predictions)

            return {"accuracy": acc, "precision": precision, "recall": recall, "f1": f1}

        trainer = Trainer(
            model=self.model,
            args=training_args,
            train_dataset=train_dataset,
            eval_dataset=val_dataset,
            compute_metrics=compute_metrics,
            callbacks=[EarlyStoppingCallback(early_stopping_patience=3)],
        )

        logger.info("开始训练...")
        train_result = trainer.train(resume_from_checkpoint=resume_from_checkpoint)

        self.best_metrics = train_result.metrics
        self._save_training_results(train_result)

        logger.info(f"训练完成，最佳指标: {self.best_metrics}")
        return self.best_metrics

    def evaluate(self, test_dataset: Dataset) -> Dict[str, Any]:
        """评估模型"""

        training_args = TrainingArguments(
            output_dir=str(self.output_dir),
            per_device_eval_batch_size=self.config.batch_size,
            report_to="none",
        )

        def compute_detailed_metrics(eval_pred):
            from sklearn.metrics import (
                accuracy_score, precision_recall_fscore_support,
                confusion_matrix, roc_auc_score, classification_report
            )
            import numpy as np

            logits, labels = eval_pred
            predictions = np.argmax(logits, axis=1)

            precision, recall, f1, _ = precision_recall_fscore_support(
                labels, predictions, average="binary"
            )
            acc = accuracy_score(labels, predictions)
            
            # 计算ROC AUC
            try:
                auc = roc_auc_score(labels, logits[:, 1])
            except Exception:
                auc = 0.0

            # 计算混淆矩阵
            cm = confusion_matrix(labels, predictions).tolist()

            # 详细分类报告
            try:
                report = classification_report(labels, predictions, output_dict=True)
            except Exception:
                report = {}

            return {
                "accuracy": acc,
                "precision": precision,
                "recall": recall,
                "f1": f1,
                "roc_auc": auc,
                "confusion_matrix": cm,
                "classification_report": report
            }

        trainer = Trainer(
            model=self.model,
            args=training_args,
            compute_metrics=compute_detailed_metrics,
        )

        logger.info("开始评估...")
        results = trainer.evaluate(test_dataset)

        self._save_evaluation_results(results)
        return results

    def monitor_model_performance(self, test_data: List[Dict]) -> Dict[str, Any]:
        """监控模型性能"""
        test_dataset = self.prepare_datasets([], test_data, test_data)[2]
        results = self.evaluate(test_dataset)
        
        # 检查准确率是否达到95%以上
        accuracy = results.get("eval_accuracy", 0)
        is_accurate = accuracy >= 0.95
        
        performance_report = {
            "accuracy": accuracy,
            "f1_score": results.get("eval_f1", 0),
            "precision": results.get("eval_precision", 0),
            "recall": results.get("eval_recall", 0),
            "is_accurate": is_accurate,
            "message": "模型准确率达到95%以上" if is_accurate else "模型准确率未达到95%",
            "timestamp": datetime.now().isoformat()
        }
        
        # 保存性能报告
        report_path = self.output_dir / "performance_monitoring.json"
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(performance_report, f, ensure_ascii=False, indent=2)
        
        logger.info(f"模型性能监控完成: 准确率={accuracy:.4f}, 是否达标={is_accurate}")
        return performance_report

    def predict(self, texts: List[str], batch_size: int = 32) -> List[Dict[str, Any]]:
        """批量预测"""
        self.model.eval()
        predictions = []

        # 批量处理
        for i in range(0, len(texts), batch_size):
            batch_texts = texts[i:i+batch_size]
            
            # 批量编码
            encodings = self.tokenizer(
                batch_texts,
                max_length=self.config.max_length,
                padding="max_length",
                truncation=True,
                return_tensors="pt",
            )

            input_ids = encodings["input_ids"].to(self.device)
            attention_mask = encodings["attention_mask"].to(self.device)

            with torch.no_grad():
                outputs = self.model(input_ids=input_ids, attention_mask=attention_mask)

                # 批量处理结果
                logits = outputs["logits"]
                probs = torch.softmax(logits, dim=-1)
                pred_labels = torch.argmax(probs, dim=-1).tolist()
                confidences = torch.max(probs, dim=-1).values.tolist()

                category_logits = outputs["category_logits"]
                category_probs = torch.softmax(category_logits, dim=-1)
                category_preds = torch.argmax(category_probs, dim=-1).tolist()
                category_confidences = torch.max(category_probs, dim=-1).values.tolist()

                severity_scores = outputs["severity_pred"].squeeze().tolist()
                if isinstance(severity_scores, float):
                    severity_scores = [severity_scores]

                # 情感分析
                sentiment_probs = torch.softmax(outputs["sentiment_logits"], dim=-1)
                sentiment_preds = torch.argmax(sentiment_probs, dim=-1).tolist()
                sentiment_confidences = torch.max(sentiment_probs, dim=-1).values.tolist()
                
                # 实体识别
                entity_probs = torch.softmax(outputs["entity_logits"], dim=-1)
                entity_preds = torch.argmax(entity_probs, dim=-1).tolist()
                entity_confidences = torch.max(entity_probs, dim=-1).values.tolist()
                
                # 情感标签映射
                sentiment_labels = ["消极", "中性", "积极"]
                # 实体标签映射
                entity_labels = ["金额", "日期", "组织", "人员", "其他"]

                id_to_category = {v: k for k, v in self.CATEGORY_MAP.items()}

                for j, text in enumerate(batch_texts):
                    predictions.append(
                        {
                            "text": text,
                            "label": pred_labels[j],
                            "label_name": "有问题" if pred_labels[j] == 1 else "无问题",
                            "confidence": confidences[j],
                            "category": id_to_category.get(category_preds[j], "未知"),
                            "category_confidence": category_confidences[j],
                            "severity_score": severity_scores[j],
                            "sentiment": sentiment_labels[sentiment_preds[j]],
                            "sentiment_confidence": sentiment_confidences[j],
                            "entity": entity_labels[entity_preds[j]],
                            "entity_confidence": entity_confidences[j],
                        }
                    )

        return predictions

    def save_model(self, path: str = None):
        """保存模型"""
        save_path = Path(path) if path else self.output_dir / "best_model"
        save_path.mkdir(parents=True, exist_ok=True)

        self.model.save_pretrained(save_path)
        self.tokenizer.save_pretrained(save_path)

        config_path = save_path / "training_config.json"
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(self.config.to_dict(), f, ensure_ascii=False, indent=2)

        logger.info(f"模型已保存到: {save_path}")

    def load_model(self, path: str, quantize: bool = False):
        """加载模型"""
        load_path = Path(path)

        self.tokenizer = AutoTokenizer.from_pretrained(load_path)

        model_config = AutoConfig.from_pretrained(load_path)
        self.model = AuditIssueModel(model_config, num_categories=self.config.num_categories)
        self.model = AutoModel.from_pretrained(load_path)
        
        # 模型量化
        if quantize:
            self.quantize_model()
        
        self.model.to(self.device)

        logger.info(f"模型已从 {load_path} 加载")

    def quantize_model(self):
        """模型量化"""
        try:
            import torch.quantization
            
            # 动态量化
            self.model = torch.quantization.quantize_dynamic(
                self.model,
                {torch.nn.Linear},
                dtype=torch.qint8
            )
            logger.info("模型量化成功")
        except Exception as e:
            logger.warning(f"模型量化失败: {e}")

    def optimize_model(self):
        """模型优化"""
        try:
            # 模型推理优化
            if torch.cuda.is_available():
                self.model = torch.jit.trace(self.model, (
                    torch.randint(0, 10000, (1, self.config.max_length)).to(self.device),
                    torch.ones(1, self.config.max_length).to(self.device)
                ))
                logger.info("模型JIT优化成功")
        except Exception as e:
            logger.warning(f"模型优化失败: {e}")

    def _save_training_results(self, train_result):
        """保存训练结果"""
        results_path = self.output_dir / "training_results.json"

        results = {
            "metrics": train_result.metrics,
            "config": self.config.to_dict(),
            "timestamp": datetime.now().isoformat(),
        }

        with open(results_path, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)

    def _save_evaluation_results(self, results: Dict):
        """保存评估结果"""
        results_path = self.output_dir / "evaluation_results.json"

        with open(results_path, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)


def create_model_pipeline(
    train_data: List[Dict],
    val_data: List[Dict],
    test_data: List[Dict] = None,
    output_dir: str = "./models",
    config: ModelConfig = None,
) -> Tuple[AuditModelTrainer, Dict[str, Any]]:
    """创建模型训练管道"""

    trainer = AuditModelTrainer(config, output_dir)
    trainer.initialize_model()

    train_dataset, val_dataset, test_dataset = trainer.prepare_datasets(
        train_data, val_data, test_data
    )

    metrics = trainer.train(train_dataset, val_dataset)

    if test_dataset:
        test_results = trainer.evaluate(test_dataset)
        metrics["test_results"] = test_results

    trainer.save_model()

    return trainer, metrics


if __name__ == "__main__":
    logger.info("模型架构模块已加载")
