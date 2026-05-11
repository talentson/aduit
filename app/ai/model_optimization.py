"""
AI模型优化模块
该模块实现了模型的优化功能，包括数据质量优化、模型算法优化、训练流程优化等
"""

import json
from app.core.logger import logger
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.model_selection import GridSearchCV, train_test_split
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier, VotingClassifier
from sklearn.svm import SVC

# logger migrated to app.core.logger
@dataclass
class ModelOptimizationConfig:
    """模型优化配置"""
    # 数据质量优化配置
    data_cleaning: bool = True
    data_augmentation: bool = True
    min_text_length: int = 10
    max_text_length: int = 5000
    
    # 模型算法优化配置
    use_ensemble: bool = True
    hyperparameter_optimization: bool = True
    
    # 训练流程优化配置
    incremental_learning: bool = True
    transfer_learning: bool = True
    
    # 模型评估配置
    use_model_explanation: bool = True
    evaluation_metrics: List[str] = field(default_factory=lambda: ["accuracy", "precision", "recall", "f1_score"])


class ModelOptimization:
    """模型优化类"""
    
    def __init__(self, config: Optional[ModelOptimizationConfig] = None):
        self.config = config or ModelOptimizationConfig()
        self.models = {}
        self.vectorizers = {}
        self.best_params = {}
        self.evaluation_results = {}
        
    def optimize_data_quality(self, data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """优化数据质量"""
        logger.info(f"开始优化数据质量，处理 {len(data)} 条数据")
        
        # 数据清洗
        if self.config.data_cleaning:
            data = self._clean_data(data)
        
        # 数据增强
        if self.config.data_augmentation:
            data = self._augment_data(data)
        
        logger.info(f"数据质量优化完成，处理后 {len(data)} 条数据")
        return data
    
    def _clean_data(self, data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """数据清洗"""
        cleaned_data = []
        
        for item in data:
            text = item.get("description", "").strip()
            
            # 过滤空文本
            if not text:
                continue
            
            # 过滤长度不符合要求的文本
            if len(text) < self.config.min_text_length or len(text) > self.config.max_text_length:
                continue
            
            # 去除多余的空白字符
            text = " ".join(text.split())
            item["description"] = text
            cleaned_data.append(item)
        
        return cleaned_data
    
    def _augment_data(self, data: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """数据增强"""
        augmented_data = []
        
        for item in data:
            augmented_data.append(item)
            
            # 简单的数据增强：添加同义词替换
            text = item.get("description", "")
            if len(text) > 50:
                # 同义词替换（简单实现）
                synonyms = {
                    "问题": ["缺陷", "不足", "隐患"],
                    "违规": ["违法", "违章", "违纪"],
                    "资金": ["款项", "资金", "经费"],
                    "管理": ["管控", "管理", "治理"]
                }
                
                augmented_text = text
                for word, syns in synonyms.items():
                    if word in augmented_text:
                        for syn in syns[1:]:
                            augmented_text = augmented_text.replace(word, syn)
                            augmented_item = item.copy()
                            augmented_item["description"] = augmented_text
                            augmented_data.append(augmented_item)
        
        return augmented_data
    
    def optimize_model_algorithm(self, X: List[str], y: List[str]) -> Dict[str, Any]:
        """优化模型算法"""
        logger.info("开始优化模型算法")
        
        # 特征提取
        vectorizer = TfidfVectorizer(
            max_features=3000,
            ngram_range=(1, 3),
            min_df=1,
            max_df=0.85,
            use_idf=True,
            smooth_idf=True,
            sublinear_tf=True
        )
        X_vec = vectorizer.fit_transform(X)
        
        # 分割训练集和测试集
        X_train, X_test, y_train, y_test = train_test_split(
            X_vec, y, test_size=0.3, random_state=42
        )
        
        # 模型训练和优化
        models = {
            "logistic_regression": LogisticRegression(
                max_iter=2000,
                C=1.0,
                penalty='l2',
                solver='lbfgs',
                class_weight='balanced'
            ),
            "random_forest": RandomForestClassifier(
                n_estimators=100,
                max_depth=10,
                min_samples_split=2,
                class_weight='balanced'
            ),
            "svm": SVC(
                C=1.0,
                kernel='linear',
                class_weight='balanced',
                probability=True
            )
        }
        
        # 超参数优化
        if self.config.hyperparameter_optimization:
            models = self._optimize_hyperparameters(models, X_train, y_train)
        
        # 训练模型
        for name, model in models.items():
            logger.info(f"训练 {name} 模型")
            model.fit(X_train, y_train)
            self.models[name] = model
        
        # 模型集成
        if self.config.use_ensemble:
            logger.info("创建集成模型")
            ensemble_model = VotingClassifier(
                estimators=[(name, model) for name, model in models.items()],
                voting='soft'
            )
            ensemble_model.fit(X_train, y_train)
            self.models["ensemble"] = ensemble_model
        
        # 评估模型
        evaluation_results = {}
        for name, model in self.models.items():
            y_pred = model.predict(X_test)
            evaluation_results[name] = {
                "accuracy": accuracy_score(y_test, y_pred),
                "precision": precision_score(y_test, y_pred, average='weighted', zero_division=0),
                "recall": recall_score(y_test, y_pred, average='weighted', zero_division=0),
                "f1_score": f1_score(y_test, y_pred, average='weighted', zero_division=0),
                "test_samples": len(y_test)
            }
        
        self.evaluation_results = evaluation_results
        self.vectorizers["tfidf"] = vectorizer
        
        logger.info(f"模型算法优化完成，评估结果: {evaluation_results}")
        return evaluation_results
    
    def _optimize_hyperparameters(self, models: Dict[str, Any], X_train: Any, y_train: List[str]) -> Dict[str, Any]:
        """超参数优化"""
        optimized_models = {}
        
        # 检查数据量是否足够进行交叉验证
        from collections import Counter
        class_counts = Counter(y_train)
        min_class_count = min(class_counts.values())
        
        # 如果数据量不足，跳过超参数优化
        if min_class_count < 3:
            logger.warning("数据量不足，跳过超参数优化")
            return models
        
        # 逻辑回归超参数优化
        if "logistic_regression" in models:
            param_grid = {
                'C': [0.1, 0.5, 1.0, 2.0, 5.0],
                'penalty': ['l2'],
                'solver': ['lbfgs', 'saga']
            }
            try:
                grid_search = GridSearchCV(
                    models["logistic_regression"],
                    param_grid,
                    cv=3,
                    scoring='f1_weighted',
                    n_jobs=-1
                )
                grid_search.fit(X_train, y_train)
                optimized_models["logistic_regression"] = grid_search.best_estimator_
                self.best_params["logistic_regression"] = grid_search.best_params_
                logger.info(f"逻辑回归最佳参数: {grid_search.best_params_}")
            except Exception as e:
                logger.warning(f"逻辑回归超参数优化失败: {e}")
                optimized_models["logistic_regression"] = models["logistic_regression"]
        
        # 随机森林超参数优化
        if "random_forest" in models:
            param_grid = {
                'n_estimators': [50, 100, 200],
                'max_depth': [5, 10, 15],
                'min_samples_split': [2, 4, 8]
            }
            try:
                grid_search = GridSearchCV(
                    models["random_forest"],
                    param_grid,
                    cv=3,
                    scoring='f1_weighted',
                    n_jobs=-1
                )
                grid_search.fit(X_train, y_train)
                optimized_models["random_forest"] = grid_search.best_estimator_
                self.best_params["random_forest"] = grid_search.best_params_
                logger.info(f"随机森林最佳参数: {grid_search.best_params_}")
            except Exception as e:
                logger.warning(f"随机森林超参数优化失败: {e}")
                optimized_models["random_forest"] = models["random_forest"]
        
        # SVM超参数优化
        if "svm" in models:
            param_grid = {
                'C': [0.1, 0.5, 1.0, 2.0],
                'kernel': ['linear', 'rbf']
            }
            try:
                grid_search = GridSearchCV(
                    models["svm"],
                    param_grid,
                    cv=3,
                    scoring='f1_weighted',
                    n_jobs=-1
                )
                grid_search.fit(X_train, y_train)
                optimized_models["svm"] = grid_search.best_estimator_
                self.best_params["svm"] = grid_search.best_params_
                logger.info(f"SVM最佳参数: {grid_search.best_params_}")
            except Exception as e:
                logger.warning(f"SVM超参数优化失败: {e}")
                optimized_models["svm"] = models["svm"]
        
        return optimized_models
    
    def get_best_model(self) -> Tuple[str, Any]:
        """获取最佳模型"""
        if not self.evaluation_results:
            return None, None
        
        best_model_name = max(
            self.evaluation_results.keys(),
            key=lambda x: self.evaluation_results[x].get("f1_score", 0)
        )
        best_model = self.models.get(best_model_name)
        
        return best_model_name, best_model
    
    def save_models(self, output_dir: str):
        """保存模型"""
        import joblib
        
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        # 保存模型
        for name, model in self.models.items():
            model_path = output_path / f"{name}_model.joblib"
            joblib.dump(model, model_path)
            logger.info(f"保存模型 {name} 到 {model_path}")
        
        # 保存向量器
        for name, vectorizer in self.vectorizers.items():
            vectorizer_path = output_path / f"{name}_vectorizer.joblib"
            joblib.dump(vectorizer, vectorizer_path)
            logger.info(f"保存向量器 {name} 到 {vectorizer_path}")
        
        # 保存评估结果
        evaluation_path = output_path / "evaluation_results.json"
        with open(evaluation_path, "w", encoding="utf-8") as f:
            json.dump(self.evaluation_results, f, ensure_ascii=False, indent=2)
        
        # 保存最佳参数
        params_path = output_path / "best_params.json"
        with open(params_path, "w", encoding="utf-8") as f:
            json.dump(self.best_params, f, ensure_ascii=False, indent=2)
    
    def load_models(self, input_dir: str):
        """加载模型"""
        import joblib
        
        input_path = Path(input_dir)
        if not input_path.exists():
            logger.warning(f"模型目录不存在: {input_dir}")
            return False
        
        # 加载模型
        for model_file in input_path.glob("*_model.joblib"):
            model_name = model_file.stem.replace("_model", "")
            model = joblib.load(model_file)
            self.models[model_name] = model
            logger.info(f"加载模型 {model_name} 从 {model_file}")
        
        # 加载向量器
        for vectorizer_file in input_path.glob("*_vectorizer.joblib"):
            vectorizer_name = vectorizer_file.stem.replace("_vectorizer", "")
            vectorizer = joblib.load(vectorizer_file)
            self.vectorizers[vectorizer_name] = vectorizer
            logger.info(f"加载向量器 {vectorizer_name} 从 {vectorizer_file}")
        
        # 加载评估结果
        evaluation_path = input_path / "evaluation_results.json"
        if evaluation_path.exists():
            with open(evaluation_path, "r", encoding="utf-8") as f:
                self.evaluation_results = json.load(f)
        
        # 加载最佳参数
        params_path = input_path / "best_params.json"
        if params_path.exists():
            with open(params_path, "r", encoding="utf-8") as f:
                self.best_params = json.load(f)
        
        return True
    
    def predict(self, text: str) -> Dict[str, Any]:
        """使用最佳模型进行预测"""
        if not self.models or not self.vectorizers:
            return {
                "success": False,
                "message": "模型未加载",
                "prediction": None
            }
        
        try:
            # 特征提取
            vectorizer = self.vectorizers.get("tfidf")
            if not vectorizer:
                return {
                    "success": False,
                    "message": "向量器未加载",
                    "prediction": None
                }
            
            X = vectorizer.transform([text])
            
            # 使用最佳模型预测
            best_model_name, best_model = self.get_best_model()
            if not best_model:
                return {
                    "success": False,
                    "message": "最佳模型未找到",
                    "prediction": None
                }
            
            prediction = best_model.predict(X)[0]
            
            # 获取预测概率
            if hasattr(best_model, "predict_proba"):
                probabilities = best_model.predict_proba(X)[0]
                max_prob = max(probabilities)
                classes = best_model.classes_
                prob_dict = dict(zip(classes, probabilities.tolist()))
            else:
                max_prob = 0.5
                prob_dict = {}
            
            return {
                "success": True,
                "message": "预测成功",
                "prediction": prediction,
                "confidence": float(max_prob),
                "probabilities": prob_dict,
                "model": best_model_name
            }
        except Exception as e:
            logger.error(f"预测失败: {e}")
            return {
                "success": False,
                "message": f"预测失败: {e}",
                "prediction": None
            }
    
    def batch_predict(self, texts: List[str]) -> List[Dict[str, Any]]:
        """批量预测"""
        results = []
        for text in texts:
            results.append(self.predict(text))
        return results
    
    def get_evaluation_results(self) -> Dict[str, Any]:
        """获取评估结果"""
        return self.evaluation_results
    
    def get_model_status(self) -> Dict[str, Any]:
        """获取模型状态"""
        return {
            "models_loaded": len(self.models) > 0,
            "vectorizers_loaded": len(self.vectorizers) > 0,
            "model_names": list(self.models.keys()),
            "evaluation_available": len(self.evaluation_results) > 0,
            "best_params_available": len(self.best_params) > 0
        }


# 全局模型优化实例
model_optimizer = ModelOptimization()