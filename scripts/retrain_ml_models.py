"""
ML模型重训练脚本
解决100%准确率过拟合问题
"""

import pandas as pd
import numpy as np
from sklearn.model_selection import train_test_split, cross_val_score, StratifiedKFold
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.svm import SVC
from sklearn.metrics import classification_report, confusion_matrix, accuracy_score
from sklearn.preprocessing import LabelEncoder
import joblib
import json
from pathlib import Path
from loguru import logger


class MLModelRetrainer:
    """ML模型重训练器"""
    
    def __init__(self, data_path: str = "audit_models/training_data.csv"):
        self.data_path = Path(data_path)
        self.models_dir = Path("audit_models")
        self.models_dir.mkdir(exist_ok=True)
        
    def load_and_clean_data(self) -> tuple:
        """加载并清洗数据"""
        logger.info("加载训练数据...")
        
        if not self.data_path.exists():
            logger.error(f"训练数据文件不存在: {self.data_path}")
            # 创建示例数据
            return self._create_sample_data()
        
        # 加载数据
        df = pd.read_csv(self.data_path)
        logger.info(f"原始数据量: {len(df)}")
        
        # 数据清洗
        # 1. 移除重复样本
        df = df.drop_duplicates()
        logger.info(f"移除重复后数据量: {len(df)}")
        
        # 2. 移除缺失值
        df = df.dropna()
        logger.info(f"移除缺失值后数据量: {len(df)}")
        
        # 3. 检查类别平衡
        if 'category' in df.columns:
            category_counts = df['category'].value_counts()
            logger.info(f"类别分布:\n{category_counts}")
        
        return df
    
    def _create_sample_data(self) -> pd.DataFrame:
        """创建示例数据(如果没有真实数据)"""
        logger.warning("创建示例数据用于演示...")
        
        # 创建示例数据
        np.random.seed(42)
        n_samples = 1000
        
        data = {
            'text_length': np.random.randint(50, 500, n_samples),
            'keyword_count': np.random.randint(0, 10, n_samples),
            'amount_count': np.random.randint(0, 5, n_samples),
            'date_count': np.random.randint(0, 3, n_samples),
            'category': np.random.choice([
                '财务违规', '预算管理', '采购违规', 
                '违反八项规定', '资产管理', '其他'
            ], n_samples)
        }
        
        df = pd.DataFrame(data)
        logger.info(f"创建示例数据: {len(df)}条")
        
        return df
    
    def prepare_features(self, df: pd.DataFrame) -> tuple:
        """准备特征和标签"""
        logger.info("准备特征和标签...")
        
        # 特征列
        feature_cols = [col for col in df.columns if col != 'category']
        X = df[feature_cols].values
        
        # 标签编码
        le = LabelEncoder()
        y = le.fit_transform(df['category'].values)
        
        logger.info(f"特征数量: {X.shape[1]}")
        logger.info(f"类别数量: {len(le.classes_)}")
        logger.info(f"类别: {le.classes_}")
        
        return X, y, le
    
    def split_data(self, X, y) -> tuple:
        """分割数据集"""
        logger.info("分割数据集...")
        
        # 使用分层采样确保类别平衡
        X_train, X_temp, y_train, y_temp = train_test_split(
            X, y, test_size=0.3, random_state=42, stratify=y
        )
        
        X_val, X_test, y_val, y_test = train_test_split(
            X_temp, y_temp, test_size=0.5, random_state=42, stratify=y_temp
        )
        
        logger.info(f"训练集: {len(X_train)}")
        logger.info(f"验证集: {len(X_val)}")
        logger.info(f"测试集: {len(X_test)}")
        
        return X_train, X_val, X_test, y_train, y_val, y_test
    
    def train_model(self, X_train, y_train, X_val, y_val, model_type: str = "rf"):
        """训练模型"""
        logger.info(f"训练{model_type}模型...")
        
        if model_type == "rf":
            # Random Forest with regularization
            model = RandomForestClassifier(
                n_estimators=100,
                max_depth=10,  # 限制树深度
                min_samples_split=5,  # 增加分裂最小样本数
                min_samples_leaf=2,
                max_features='sqrt',  # 限制特征数量
                class_weight='balanced',  # 处理类别不平衡
                random_state=42,
                n_jobs=-1
            )
        elif model_type == "lr":
            # Logistic Regression
            model = LogisticRegression(
                max_iter=1000,
                class_weight='balanced',
                random_state=42
            )
        elif model_type == "svm":
            # SVM
            model = SVC(
                kernel='rbf',
                class_weight='balanced',
                random_state=42
            )
        else:
            raise ValueError(f"未知模型类型: {model_type}")
        
        # 训练
        model.fit(X_train, y_train)
        
        # 验证
        train_acc = accuracy_score(y_train, model.predict(X_train))
        val_acc = accuracy_score(y_val, model.predict(X_val))
        
        logger.info(f"训练集准确率: {train_acc:.4f}")
        logger.info(f"验证集准确率: {val_acc:.4f}")
        
        # 检查过拟合
        if train_acc - val_acc > 0.1:
            logger.warning("检测到过拟合,建议增加正则化")
        
        return model
    
    def cross_validate(self, model, X, y):
        """交叉验证"""
        logger.info("执行交叉验证...")
        
        cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
        scores = cross_val_score(model, X, y, cv=cv, scoring='accuracy')
        
        logger.info(f"交叉验证准确率: {scores.mean():.4f} (+/- {scores.std():.4f})")
        
        return scores
    
    def evaluate_model(self, model, X_test, y_test, le):
        """评估模型"""
        logger.info("评估模型...")
        
        y_pred = model.predict(X_test)
        
        # 准确率
        test_acc = accuracy_score(y_test, y_pred)
        logger.info(f"测试集准确率: {test_acc:.4f}")
        
        # 分类报告
        report = classification_report(
            y_test, y_pred,
            target_names=le.classes_,
            output_dict=True
        )
        
        # 混淆矩阵
        cm = confusion_matrix(y_test, y_pred)
        
        return {
            "test_accuracy": test_acc,
            "classification_report": report,
            "confusion_matrix": cm.tolist()
        }
    
    def save_model(self, model, le, model_type: str):
        """保存模型"""
        logger.info("保存模型...")
        
        # 保存模型
        model_path = self.models_dir / f"{model_type}_model.joblib"
        joblib.dump(model, model_path)
        
        # 保存标签编码器
        le_path = self.models_dir / f"{model_type}_label_encoder.joblib"
        joblib.dump(le, le_path)
        
        logger.info(f"模型已保存到: {model_path}")
    
    def save_training_report(self, results: dict):
        """保存训练报告"""
        report_path = self.models_dir / "training_report.json"
        
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(results, f, indent=2, ensure_ascii=False)
        
        logger.info(f"训练报告已保存到: {report_path}")
    
    def run_full_training(self):
        """运行完整训练流程"""
        logger.info("开始ML模型重训练...")
        
        # 1. 加载和清洗数据
        df = self.load_and_clean_data()
        
        # 2. 准备特征
        X, y, le = self.prepare_features(df)
        
        # 3. 分割数据
        X_train, X_val, X_test, y_train, y_val, y_test = self.split_data(X, y)
        
        # 4. 训练模型
        results = {}
        for model_type in ["rf", "lr"]:
            model = self.train_model(X_train, y_train, X_val, y_val, model_type)
            
            # 5. 交叉验证
            cv_scores = self.cross_validate(model, X, y)
            
            # 6. 评估
            eval_results = self.evaluate_model(model, X_test, y_test, le)
            
            # 7. 保存
            self.save_model(model, le, model_type)
            
            results[model_type] = {
                "cross_validation": {
                    "mean": float(cv_scores.mean()),
                    "std": float(cv_scores.std())
                },
                "evaluation": eval_results
            }
        
        # 8. 保存报告
        self.save_training_report(results)
        
        logger.info("ML模型重训练完成!")
        
        return results


def main():
    """主函数"""
    retrainer = MLModelRetrainer()
    results = retrainer.run_full_training()
    
    print("\n" + "=" * 60)
    print("训练结果摘要")
    print("=" * 60)
    for model_type, result in results.items():
        print(f"\n{model_type.upper()} 模型:")
        print(f"  交叉验证准确率: {result['cross_validation']['mean']:.4f} (+/- {result['cross_validation']['std']:.4f})")
        print(f"  测试集准确率: {result['evaluation']['test_accuracy']:.4f}")


if __name__ == "__main__":
    main()
