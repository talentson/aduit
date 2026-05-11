"""
异常检测功能模块
实现多维度异常检测，包括统计检测、聚类检测和时序检测
"""

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
from enum import Enum

import numpy as np

from app.core.logger import logger


class AnomalyType(Enum):
    """异常类型"""
    STATISTICAL = "statistical"  # 统计异常
    CLUSTERING = "clustering"    # 聚类异常
    TEMPORAL = "temporal"        # 时序异常
    PATTERN = "pattern"          # 模式异常


class Severity(Enum):
    """严重程度"""
    CRITICAL = "重大"
    HIGH = "重要"
    MEDIUM = "一般"
    LOW = "提示"


@dataclass
class Anomaly:
    """异常数据结构"""
    anomaly_type: AnomalyType
    severity: Severity
    description: str
    location: str
    value: Any
    expected_range: Optional[Tuple[float, float]] = None
    confidence: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)


class AnomalyDetectorBase(ABC):
    """异常检测器基类"""
    
    @abstractmethod
    def detect(self, data: Any, **kwargs) -> List[Anomaly]:
        """检测异常"""
        pass
    
    @property
    @abstractmethod
    def detector_name(self) -> str:
        """检测器名称"""
        pass


class StatisticalDetector(AnomalyDetectorBase):
    """统计异常检测器
    
    使用Z-score和IQR方法检测统计异常
    """
    
    def __init__(self, z_threshold: float = 3.0, iqr_multiplier: float = 1.5):
        """
        Args:
            z_threshold: Z-score阈值
            iqr_multiplier: IQR乘数
        """
        self.z_threshold = z_threshold
        self.iqr_multiplier = iqr_multiplier
    
    @property
    def detector_name(self) -> str:
        return "statistical_detector"
    
    def detect(self, data: List[float], **kwargs) -> List[Anomaly]:
        """检测统计异常"""
        if not data or len(data) < 3:
            return []
        
        anomalies = []
        data_np = np.array(data)
        
        # 计算统计量
        mean = np.mean(data_np)
        std = np.std(data_np)
        
        # Z-score检测
        if std > 0:
            z_scores = np.abs((data_np - mean) / std)
            outlier_indices = np.where(z_scores > self.z_threshold)[0]
            
            for idx in outlier_indices:
                value = data[idx]
                z_score = z_scores[idx]
                
                severity = Severity.CRITICAL if z_score > 4 else Severity.HIGH
                
                anomalies.append(Anomaly(
                    anomaly_type=AnomalyType.STATISTICAL,
                    severity=severity,
                    description=f"Z-score异常检测：值 {value:.2f} 的Z-score为 {z_score:.2f}，超过阈值 {self.z_threshold}",
                    location=f"索引 {idx}",
                    value=value,
                    expected_range=(mean - self.z_threshold * std, mean + self.z_threshold * std),
                    confidence=min(z_score / 5.0, 1.0),
                    metadata={
                        "z_score": float(z_score),
                        "mean": float(mean),
                        "std": float(std)
                    }
                ))
        
        # IQR检测
        q1 = np.percentile(data_np, 25)
        q3 = np.percentile(data_np, 75)
        iqr = q3 - q1
        
        if iqr > 0:
            lower_bound = q1 - self.iqr_multiplier * iqr
            upper_bound = q3 + self.iqr_multiplier * iqr
            
            for idx, value in enumerate(data):
                if value < lower_bound or value > upper_bound:
                    # 避免重复检测
                    if not any(a.location == f"索引 {idx}" for a in anomalies):
                        anomalies.append(Anomaly(
                            anomaly_type=AnomalyType.STATISTICAL,
                            severity=Severity.MEDIUM,
                            description=f"IQR异常检测：值 {value:.2f} 超出四分位范围 [{lower_bound:.2f}, {upper_bound:.2f}]",
                            location=f"索引 {idx}",
                            value=value,
                            expected_range=(float(lower_bound), float(upper_bound)),
                            confidence=0.7,
                            metadata={
                                "q1": float(q1),
                                "q3": float(q3),
                                "iqr": float(iqr)
                            }
                        ))
        
        return anomalies


class ClusteringDetector(AnomalyDetectorBase):
    """聚类异常检测器
    
    使用简化的聚类方法检测异常点
    """
    
    def __init__(self, contamination: float = 0.1):
        """
        Args:
            contamination: 预期异常比例
        """
        self.contamination = contamination
    
    @property
    def detector_name(self) -> str:
        return "clustering_detector"
    
    def detect(self, data: List[List[float]], **kwargs) -> List[Anomaly]:
        """检测聚类异常"""
        if not data or len(data) < 5:
            return []
        
        anomalies = []
        data_np = np.array(data)
        
        # 计算每个点到其他点的平均距离
        n = len(data_np)
        distances = np.zeros(n)
        
        for i in range(n):
            point_distances = np.sqrt(np.sum((data_np - data_np[i]) ** 2, axis=1))
            distances[i] = np.mean(point_distances[point_distances > 0])
        
        # 使用距离的统计特性识别异常
        mean_dist = np.mean(distances)
        std_dist = np.std(distances)
        
        if std_dist > 0:
            threshold = mean_dist + 2 * std_dist
            outlier_indices = np.where(distances > threshold)[0]
            
            for idx in outlier_indices:
                anomalies.append(Anomaly(
                    anomaly_type=AnomalyType.CLUSTERING,
                    severity=Severity.HIGH,
                    description=f"聚类异常检测：点 {idx} 到其他点的平均距离 {distances[idx]:.2f} 显著大于均值 {mean_dist:.2f}",
                    location=f"数据点 {idx}",
                    value=data[idx].tolist() if len(data[idx]) > 1 else data[idx][0],
                    confidence=min((distances[idx] - mean_dist) / (2 * std_dist), 1.0),
                    metadata={
                        "avg_distance": float(distances[idx]),
                        "mean_distance": float(mean_dist),
                        "threshold": float(threshold)
                    }
                ))
        
        return anomalies


class TemporalDetector(AnomalyDetectorBase):
    """时序异常检测器
    
    检测时间序列中的异常模式
    """
    
    def __init__(self, window_size: int = 5, threshold: float = 2.0):
        """
        Args:
            window_size: 滑动窗口大小
            threshold: 变化阈值
        """
        self.window_size = window_size
        self.threshold = threshold
    
    @property
    def detector_name(self) -> str:
        return "temporal_detector"
    
    def detect(self, data: List[Tuple[float, float]], **kwargs) -> List[Anomaly]:
        """检测时序异常
        
        Args:
            data: 时间序列数据，格式为 [(timestamp, value), ...]
        """
        if not data or len(data) < self.window_size * 2:
            return []
        
        anomalies = []
        values = np.array([d[1] for d in data])
        timestamps = [d[0] for d in data]
        
        # 计算滑动窗口统计量
        for i in range(self.window_size, len(values) - self.window_size):
            # 前窗口
            prev_window = values[i - self.window_size:i]
            prev_mean = np.mean(prev_window)
            prev_std = np.std(prev_window)
            
            # 后窗口
            next_window = values[i:i + self.window_size]
            next_mean = np.mean(next_window)
            
            # 检测突变
            if prev_std > 0:
                change = abs(next_mean - prev_mean) / prev_std
                
                if change > self.threshold:
                    anomalies.append(Anomaly(
                        anomaly_type=AnomalyType.TEMPORAL,
                        severity=Severity.HIGH if change > 3 else Severity.MEDIUM,
                        description=f"时序异常检测：在时间点 {timestamps[i]} 检测到突变，变化幅度为 {change:.2f} 个标准差",
                        location=f"时间点 {timestamps[i]}",
                        value=float(values[i]),
                        confidence=min(change / 4.0, 1.0),
                        metadata={
                            "change_magnitude": float(change),
                            "prev_mean": float(prev_mean),
                            "next_mean": float(next_mean),
                            "timestamp": timestamps[i]
                        }
                    ))
        
        # 检测趋势异常
        if len(values) >= 10:
            # 计算整体趋势
            x = np.arange(len(values))
            slope, intercept = np.polyfit(x, values, 1)
            
            # 检测偏离趋势的点
            predicted = slope * x + intercept
            residuals = np.abs(values - predicted)
            residual_mean = np.mean(residuals)
            residual_std = np.std(residuals)
            
            if residual_std > 0:
                for i, residual in enumerate(residuals):
                    if residual > residual_mean + 2 * residual_std:
                        anomalies.append(Anomaly(
                            anomaly_type=AnomalyType.TEMPORAL,
                            severity=Severity.MEDIUM,
                            description=f"趋势异常检测：时间点 {timestamps[i]} 的值偏离趋势线 {residual:.2f} 个单位",
                            location=f"时间点 {timestamps[i]}",
                            value=float(values[i]),
                            expected_range=(float(predicted[i] - residual_std), float(predicted[i] + residual_std)),
                            confidence=min(residual / (residual_mean + 3 * residual_std), 1.0),
                            metadata={
                                "trend_slope": float(slope),
                                "residual": float(residual)
                            }
                        ))
        
        return anomalies


class PatternDetector(AnomalyDetectorBase):
    """模式异常检测器
    
    检测文本数据中的异常模式
    """
    
    def __init__(self):
        # 定义异常模式
        self.suspicious_patterns = {
            "重复数字": {
                "pattern": r"(\d)\1{4,}",
                "description": "检测到连续重复的数字，可能为虚假数据",
                "severity": Severity.MEDIUM
            },
            "异常金额": {
                "pattern": r"[0-9,]+\.00",
                "check": lambda x: float(x.replace(",", "")) > 1000000,
                "description": "检测到异常大的整数金额",
                "severity": Severity.HIGH
            },
            "敏感词汇": {
                "keywords": ["暂估", "待定", "待核实", "待确认"],
                "description": "检测到待确认的敏感词汇",
                "severity": Severity.LOW
            }
        }
    
    @property
    def detector_name(self) -> str:
        return "pattern_detector"
    
    def detect(self, data: str, **kwargs) -> List[Anomaly]:
        """检测模式异常"""
        import re
        
        anomalies = []
        
        for pattern_name, pattern_info in self.suspicious_patterns.items():
            # 正则模式检测
            if "pattern" in pattern_info:
                matches = re.findall(pattern_info["pattern"], data)
                
                for match in matches:
                    # 检查是否有额外的检查条件
                    if "check" in pattern_info:
                        try:
                            if not pattern_info["check"](match):
                                continue
                        except Exception:
                            continue
                    
                    anomalies.append(Anomaly(
                        anomaly_type=AnomalyType.PATTERN,
                        severity=pattern_info["severity"],
                        description=f"{pattern_info['description']}：{match}",
                        location=f"匹配: {match}",
                        value=match,
                        confidence=0.8,
                        metadata={
                            "pattern_name": pattern_name
                        }
                    ))
            
            # 关键词检测
            if "keywords" in pattern_info:
                for keyword in pattern_info["keywords"]:
                    if keyword in data:
                        anomalies.append(Anomaly(
                            anomaly_type=AnomalyType.PATTERN,
                            severity=pattern_info["severity"],
                            description=f"{pattern_info['description']}：{keyword}",
                            location=f"关键词: {keyword}",
                            value=keyword,
                            confidence=0.6,
                            metadata={
                                "pattern_name": pattern_name
                            }
                        ))
        
        return anomalies


class AnomalyDetector:
    """综合异常检测器
    
    集成多种检测方法
    """
    
    def __init__(self):
        self.detectors: Dict[str, AnomalyDetectorBase] = {
            "statistical": StatisticalDetector(),
            "clustering": ClusteringDetector(),
            "temporal": TemporalDetector(),
            "pattern": PatternDetector()
        }
    
    def detect(
        self,
        data: Any,
        methods: Optional[List[str]] = None,
        **kwargs
    ) -> List[Anomaly]:
        """执行异常检测
        
        Args:
            data: 待检测数据
            methods: 使用的检测方法列表，None表示使用所有方法
            **kwargs: 传递给检测器的额外参数
            
        Returns:
            检测到的异常列表
        """
        if methods is None:
            methods = list(self.detectors.keys())
        
        all_anomalies = []
        
        for method in methods:
            if method not in self.detectors:
                logger.warning(f"未知的检测方法: {method}")
                continue
            
            detector = self.detectors[method]
            
            try:
                start_time = time.time()
                anomalies = detector.detect(data, **kwargs)
                elapsed = time.time() - start_time
                
                logger.debug(f"{detector.detector_name} 检测完成，发现 {len(anomalies)} 个异常，耗时 {elapsed:.3f}秒")
                
                all_anomalies.extend(anomalies)
                
            except Exception as e:
                logger.error(f"{detector.detector_name} 检测失败: {e}")
        
        # 按置信度排序
        all_anomalies.sort(key=lambda x: x.confidence, reverse=True)
        
        return all_anomalies
    
    def get_detector_info(self) -> List[Dict[str, str]]:
        """获取检测器信息"""
        return [
            {
                "name": detector.detector_name,
                "type": detector.__class__.__name__
            }
            for detector in self.detectors.values()
        ]


# 全局异常检测器实例
anomaly_detector = AnomalyDetector()
