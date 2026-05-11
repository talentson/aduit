"""
自我进化学习模块
该模块实现了系统的自我进化学习能力
"""

import hashlib
import json
from app.core.logger import logger
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

# logger migrated to app.core.logger
@dataclass
class EvolutionConfig:
    learning_rate: float = 0.01
    min_confidence: float = 0.6
    pattern_min_occurrences: int = 3
    rule_update_interval: int = 24


@dataclass
class AuditPattern:
    id: str
    category: str
    pattern: str
    confidence: float
    occurrences: int
    last_detected: float
    related_rules: List[str] = field(default_factory=list)


@dataclass
class LearningData:
    audit_id: str
    project_name: str
    audit_target: str
    audit_period: str
    issues: List[Dict[str, Any]]
    timestamp: float
    metadata: Dict[str, Any] = field(default_factory=dict)


class SelfEvolutionEngine:
    def __init__(self, config: Optional[EvolutionConfig] = None):
        self.config = config or EvolutionConfig()
        self.patterns: Dict[str, AuditPattern] = {}
        self.learning_data: List[LearningData] = []
        self.last_rule_update: float = 0
        self.training_history: List[Dict] = []
        self._model_cache = None
        from app.core.config import config as app_config
        self.data_storage_path = app_config.BASE_DIR / "data" / "evolution"
        self.data_storage_path.mkdir(parents=True, exist_ok=True)
        self._load_data()
        self._load_model_cache()
        logger.info("自我进化学习引擎初始化完成")

    def _load_data(self):
        try:
            patterns_file = self.data_storage_path / "patterns.json"
            if patterns_file.exists():
                with open(patterns_file, "r", encoding="utf-8") as f:
                    for pd in json.load(f):
                        self.patterns[pd["id"]] = AuditPattern(**pd)

            learning_file = self.data_storage_path / "learning_data.json"
            if learning_file.exists():
                with open(learning_file, "r", encoding="utf-8") as f:
                    for d in json.load(f):
                        self.learning_data.append(LearningData(**d))

            # 加载训练历史
            training_file = self.data_storage_path / "training_history.json"
            if training_file.exists():
                with open(training_file, "r", encoding="utf-8") as f:
                    self.training_history = json.load(f)

            logger.info(f"加载了 {len(self.patterns)} 个模式")
        except Exception as e:
            logger.error(f"加载数据失败: {e}")

    def _save_data(self):
        try:
            with open(self.data_storage_path / "patterns.json", "w", encoding="utf-8") as f:
                json.dump(
                    [
                        {
                            "id": p.id,
                            "category": p.category,
                            "pattern": p.pattern,
                            "confidence": p.confidence,
                            "occurrences": p.occurrences,
                            "last_detected": p.last_detected,
                            "related_rules": p.related_rules,
                        }
                        for p in self.patterns.values()
                    ],
                    f,
                    ensure_ascii=False,
                    indent=2,
                )

            with open(self.data_storage_path / "learning_data.json", "w", encoding="utf-8") as f:
                json.dump(
                    [
                        {
                            "audit_id": d.audit_id,
                            "project_name": d.project_name,
                            "audit_target": d.audit_target,
                            "audit_period": d.audit_period,
                            "issues": d.issues,
                            "timestamp": d.timestamp,
                            "metadata": d.metadata,
                        }
                        for d in self.learning_data[-100:]
                    ],
                    f,
                    ensure_ascii=False,
                    indent=2,
                )

            # 保存训练历史
            with open(self.data_storage_path / "training_history.json", "w", encoding="utf-8") as f:
                json.dump(self.training_history, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"保存数据失败: {e}")

    def _load_model_cache(self):
        """加载模型到缓存"""
        try:
            models_dir = self.data_storage_path / "models"
            latest_model_path = models_dir / "latest_model.joblib"
            if latest_model_path.exists():
                import joblib
                self._model_cache = joblib.load(latest_model_path)
                logger.info("模型缓存加载成功")
        except Exception as e:
            logger.warning(f"模型缓存加载失败: {e}")
            self._model_cache = None

    def add_learning_data(
        self,
        audit_id: str,
        project_name: str,
        audit_target: str,
        audit_period: str,
        issues: List[Dict[str, Any]],
        metadata: Optional[Dict] = None,
    ):
        self.learning_data.append(
            LearningData(
                audit_id=audit_id,
                project_name=project_name,
                audit_target=audit_target,
                audit_period=audit_period,
                issues=issues,
                timestamp=time.time(),
                metadata=metadata or {},
            )
        )
        
        # 增强的模式提取
        for issue in issues:
            desc = issue.get("description", "")
            cat = issue.get("category", "unknown")
            sev = issue.get("severity", "一般")
            
            # 提取不同长度的模式
            pattern_lengths = [3, 4, 5]
            for length in pattern_lengths:
                for i in range(len(desc) - length + 1):
                    pat = desc[i : i + length]
                    pid = hashlib.md5((pat + cat + sev).encode()).hexdigest()
                    if pid in self.patterns:
                        self.patterns[pid].occurrences += 1
                        # 基于严重程度调整置信度增长
                        severity_factor = {"重大": 0.03, "重要": 0.02, "一般": 0.01}[sev]
                        self.patterns[pid].confidence = min(self.patterns[pid].confidence + severity_factor, 1.0)
                    else:
                        # 基于严重程度设置初始置信度
                        initial_confidence = {"重大": 0.7, "重要": 0.6, "一般": 0.5}[sev]
                        self.patterns[pid] = AuditPattern(pid, cat, pat, initial_confidence, 1, time.time())
        
        # 清理低置信度模式
        self._clean_patterns()
        self._save_data()

    def _clean_patterns(self):
        """清理低置信度和低出现频率的模式"""
        patterns_to_remove = []
        for pid, pattern in self.patterns.items():
            if pattern.confidence < 0.3 or pattern.occurrences < 2:
                patterns_to_remove.append(pid)
        
        for pid in patterns_to_remove:
            del self.patterns[pid]
        
        if patterns_to_remove:
            logger.info(f"清理了 {len(patterns_to_remove)} 个低质量模式")

    def prioritize_issues(self, issues: List[Dict]) -> List[Dict]:
        for issue in issues:
            sev = {"重大": 3.0, "重要": 2.0, "一般": 1.0}
            score = sev.get(issue.get("severity", "一般"), 1.0)
            score += issue.get("confidence", 0.5) * 2
            issue["priority_score"] = score
        return sorted(issues, key=lambda x: -x.get("priority_score", 0))

    def assess_risk(self, issues: List[Dict]) -> Dict:
        total = sum(self.prioritize_issues([i])[0].get("priority_score", 0) for i in issues)
        return {
            "overall_risk": min(total / max(len(issues), 1), 5.0),
            "category_risks": {},
            "risk_factors": {},
        }

    def update_rules(self):
        self.last_rule_update = time.time()
        logger.info("规则已更新")

    def get_evolution_statistics(self) -> Dict:
        return {
            "total_patterns": len(self.patterns),
            "total_learning_data": len(self.learning_data),
            "recent_learning_data": len(self.learning_data),
            "last_rule_update": self.last_rule_update,
            "config": {"learning_rate": self.config.learning_rate},
        }

    def train_model_from_documents(
        self, documents: List[Dict], issues: List[Dict], category: str = None
    ) -> Dict:
        logger.info(f"训练模型: {len(documents)} 文档, {len(issues)} 问题")

        # 创建必要的目录
        train_dir = self.data_storage_path / "training_data"
        train_dir.mkdir(parents=True, exist_ok=True)
        models_dir = self.data_storage_path / "models"
        models_dir.mkdir(parents=True, exist_ok=True)

        # 保存训练数据
        train_file = train_dir / f"train_{int(time.time())}.json"
        samples = [
            {"text": i.get("description", ""), "category": i.get("category", "其他问题")}
            for i in issues
        ]

        with open(train_file, "w", encoding="utf-8") as f:
            json.dump(samples, f, ensure_ascii=False)

        if not hasattr(self, "training_history"):
            self.training_history = []
        self.training_history.append({"samples": len(samples), "time": time.time()})

        # ML训练结果
        model_info = {"method": "simple", "success": False, "message": "数据不足无法训练"}
        model_files_created = []
        evaluation_metrics = {}

        try:
            if len(issues) >= 5 and len(set(i.get("category", "其他问题") for i in issues)) >= 2:
                # 尝试使用深度学习模型
                try:
                    from app.deep_learning.model import create_model_pipeline, ModelConfig
                    
                    # 准备训练数据
                    train_data = []
                    for issue in issues:
                        text = issue.get("description", "")
                        category = issue.get("category", "其他问题")
                        # 标签映射
                        label = 1 if category != "其他问题" else 0
                        train_data.append({"text": text, "label": label, "category": category})
                    
                    # 分割训练集和验证集
                    from sklearn.model_selection import train_test_split
                    train_data, val_data = train_test_split(train_data, test_size=0.2, random_state=42)
                    
                    # 配置模型
                    config = ModelConfig(
                        model_name="hfl/chinese-roberta-wwm-ext-large",
                        max_length=512,
                        batch_size=8,
                        num_epochs=15,
                        learning_rate=1e-5
                    )
                    
                    # 训练模型
                    trainer, metrics = create_model_pipeline(
                        train_data=train_data,
                        val_data=val_data,
                        output_dir=str(models_dir / "deep_learning"),
                        config=config
                    )
                    
                    # 评估模型
                    if val_data:
                        eval_results = trainer.evaluate(trainer.prepare_datasets([], val_data, val_data)[2])
                        evaluation_metrics = eval_results
                    
                    logger.info(f"深度学习模型评估结果: {evaluation_metrics}")
                    
                    # 保存模型元数据
                    model_timestamp = int(time.time())
                    metadata = {
                        "version": f"v{model_timestamp}",
                        "timestamp": model_timestamp,
                        "samples": len(train_data),
                        "categories": list(set([i.get("category") for i in issues])),
                        "metrics": evaluation_metrics,
                        "model_type": "deep_learning",
                        "model_files": [str(models_dir / "deep_learning")]
                    }
                    
                    metadata_path = models_dir / f"metadata_{model_timestamp}.json"
                    with open(metadata_path, "w", encoding="utf-8") as f:
                        json.dump(metadata, f, ensure_ascii=False, indent=2)
                    
                    model_files_created = [str(metadata_path)]
                    model_info = {
                        "method": "deep_learning",
                        "success": True,
                        "message": f"深度学习模型训练成功",
                        "metrics": evaluation_metrics
                    }
                    
                except Exception as dl_error:
                    logger.warning(f"深度学习模型训练失败，回退到传统机器学习: {dl_error}")
                    # 回退到传统机器学习
                    from sklearn.feature_extraction.text import TfidfVectorizer
                    from sklearn.linear_model import LogisticRegression
                    from sklearn.model_selection import train_test_split
                    from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score

                    texts = [i.get("description", "")[:200] for i in issues if i.get("description")]
                    labels = [i.get("category", "其他问题") for i in issues if i.get("description")]
                    
                    if texts:
                        # 分割训练集和测试集
                        X_train, X_test, y_train, y_test = train_test_split(
                            texts, labels, test_size=0.3, random_state=42
                        )
                        
                        # 训练模型 - 优化参数
                        vec = TfidfVectorizer(
                            max_features=3000,
                            ngram_range=(1, 4),
                            min_df=1,
                            max_df=0.85,
                            use_idf=True,
                            smooth_idf=True,
                            sublinear_tf=True
                        )
                        X_train_vec = vec.fit_transform(X_train)
                        clf = LogisticRegression(
                            max_iter=2000,
                            C=0.8,
                            penalty='l2',
                            solver='lbfgs',
                            class_weight='balanced'
                        )
                        clf.fit(X_train_vec, y_train)
                        
                        # 评估模型
                        X_test_vec = vec.transform(X_test)
                        y_pred = clf.predict(X_test_vec)
                        
                        evaluation_metrics = {
                            "accuracy": accuracy_score(y_test, y_pred),
                            "precision": precision_score(y_test, y_pred, average='weighted', zero_division=0),
                            "recall": recall_score(y_test, y_pred, average='weighted', zero_division=0),
                            "f1_score": f1_score(y_test, y_pred, average='weighted', zero_division=0),
                            "test_samples": len(X_test)
                        }
                        
                        logger.info(f"传统机器学习模型评估结果: {evaluation_metrics}")
                        import pickle
                        import joblib

                        # 保存模型文件
                        model_timestamp = int(time.time())
                        model_path = models_dir / f"model_{model_timestamp}.pkl"
                        vec_path = models_dir / f"vectorizer_{model_timestamp}.pkl"

                        with open(model_path, "wb") as f:
                            pickle.dump(clf, f)
                        with open(vec_path, "wb") as f:
                            pickle.dump(vec, f)

                        # 保存完整的模型组合
                        full_model_path = models_dir / f"full_model_{model_timestamp}.joblib"
                        joblib.dump({"classifier": clf, "vectorizer": vec, "metrics": evaluation_metrics}, full_model_path)

                        # 创建模型元数据
                        metadata = {
                            "version": f"v{model_timestamp}",
                            "timestamp": model_timestamp,
                            "samples": len(texts),
                            "categories": list(set(labels)),
                            "metrics": evaluation_metrics,
                            "model_files": [str(model_path), str(vec_path), str(full_model_path)],
                        }

                        metadata_path = models_dir / f"metadata_{model_timestamp}.json"
                        with open(metadata_path, "w", encoding="utf-8") as f:
                            json.dump(metadata, f, ensure_ascii=False, indent=2)

                        # 更新最新的模型符号链接
                        latest_path = models_dir / "latest_model.joblib"
                        try:
                            import os

                            if os.path.exists(latest_path):
                                os.remove(latest_path)
                            import shutil

                            shutil.copy(full_model_path, latest_path)
                            # 清除模型缓存，确保下次使用新模型
                            self._model_cache = None
                        except Exception as link_error:
                            logger.warning(f"无法创建最新模型链接: {link_error}")

                        model_files_created = [
                            str(model_path),
                            str(vec_path),
                            str(full_model_path),
                            str(metadata_path),
                        ]
                        model_info = {
                            "method": "logistic_regression",
                            "success": True,
                            "message": f"传统机器学习训练成功，创建{len(model_files_created)}个文件",
                            "metrics": evaluation_metrics
                        }
            else:
                model_info["message"] = (
                    f"数据不足: {len(issues)}个问题, {len(set(i.get('category', '其他问题') for i in issues))}个类别"
                )
        except Exception as e:
            model_info["message"] = f"ML训练失败: {e}"
            logger.error(f"ML训练失败: {e}")

        self._save_data()
        return {
            "success": True,
            "model_version": f"v{int(time.time())}",
            "training_samples": len(samples),
            "model_info": model_info,
            "model_files": model_files_created,
            "metrics": evaluation_metrics,
            "message": "训练完成，模型已保存到app/data/evolution/models/",
        }

    def get_model_status(self) -> Dict:
        models_dir = self.data_storage_path / "models"
        has_models = models_dir.exists() and len(list(models_dir.glob("*.pkl"))) > 0

        model_files = []
        if models_dir.exists():
            model_files = [str(f.name) for f in models_dir.glob("*.*") if f.is_file()]

        return {
            "is_trained": has_models,
            "training_sessions": len(getattr(self, "training_history", [])),
            "training_samples": sum(
                h.get("samples", 0) for h in getattr(self, "training_history", [])
            ),
            "patterns_count": len(self.patterns),
            "models_directory_exists": models_dir.exists(),
            "model_files": model_files,
            "model_count": len(model_files),
        }

    def predict(self, text: str) -> Dict:
        """使用训练好的模型进行预测"""
        models_dir = self.data_storage_path / "models"
        latest_model_path = models_dir / "latest_model.joblib"
        
        if not latest_model_path.exists():
            return {
                "success": False,
                "message": "模型未训练",
                "prediction": None
            }
        
        try:
            # 使用缓存的模型
            if self._model_cache is None:
                self._load_model_cache()
            
            if self._model_cache:
                clf = self._model_cache.get("classifier")
                vec = self._model_cache.get("vectorizer")
            else:
                import joblib
                model_data = joblib.load(latest_model_path)
                clf = model_data.get("classifier")
                vec = model_data.get("vectorizer")
                self._model_cache = model_data
            
            if not clf or not vec:
                return {
                    "success": False,
                    "message": "模型加载失败",
                    "prediction": None
                }
            
            # 进行预测
            X = vec.transform([text])
            prediction = clf.predict(X)[0]
            probabilities = clf.predict_proba(X)[0]
            max_prob = max(probabilities)
            
            return {
                "success": True,
                "message": "预测成功",
                "prediction": prediction,
                "confidence": float(max_prob),
                "probabilities": dict(zip(clf.classes_, probabilities.tolist()))
            }
        except Exception as e:
            logger.error(f"预测失败: {e}")
            return {
                "success": False,
                "message": f"预测失败: {e}",
                "prediction": None
            }

    def batch_predict(self, texts: List[str]) -> List[Dict]:
        """批量预测多个文本"""
        results = []
        for text in texts:
            results.append(self.predict(text))
        return results


evolution_engine = SelfEvolutionEngine()
