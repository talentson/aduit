"""
系统监控与可观测性模块
集成Prometheus指标采集和OpenTelemetry链路追踪
"""

import time
import psutil
import threading
from datetime import datetime
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field
from enum import Enum

from app.core.logger import logger


class MetricType(Enum):
    """指标类型"""
    COUNTER = "counter"           # 计数器
    GAUGE = "gauge"             # 仪表
    HISTOGRAM = "histogram"     # 直方图
    SUMMARY = "summary"          # 摘要


@dataclass
class Metric:
    """指标"""
    name: str
    value: float
    metric_type: MetricType
    labels: Dict[str, str] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


class MetricsCollector:
    """指标采集器"""
    
    def __init__(self):
        self._metrics: Dict[str, List[Metric]] = {}
        self._counters: Dict[str, float] = {}
        self._gauges: Dict[str, float] = {}
        self._lock = threading.Lock()
    
    def counter_inc(self, name: str, value: float = 1, labels: Dict[str, str] = None):
        """增加计数器"""
        key = self._make_key(name, labels)
        with self._lock:
            self._counters[key] = self._counters.get(key, 0) + value
    
    def gauge_set(self, name: str, value: float, labels: Dict[str, str] = None):
        """设置仪表值"""
        key = self._make_key(name, labels)
        with self._lock:
            self._gauges[key] = value
    
    def record_histogram(self, name: str, value: float, labels: Dict[str, str] = None):
        """记录直方图"""
        key = self._make_key(name, labels)
        with self._lock:
            if key not in self._metrics:
                self._metrics[key] = []
            self._metrics[key].append(Metric(
                name=name,
                value=value,
                metric_type=MetricType.HISTOGRAM,
                labels=labels or {}
            ))
    
    def _make_key(self, name: str, labels: Dict[str, str] = None) -> str:
        """生成指标键"""
        if not labels:
            return name
        label_str = ",".join(f"{k}={v}" for k, v in sorted(labels.items()))
        return f"{name}{{{label_str}}}"
    
    def get_metrics(self) -> List[Metric]:
        """获取所有指标"""
        with self._lock:
            metrics = []
            
            # 添加计数器
            for key, value in self._counters.items():
                metrics.append(Metric(
                    name=key.split("{")[0],
                    value=value,
                    metric_type=MetricType.COUNTER
                ))
            
            # 添加仪表
            for key, value in self._gauges.items():
                metrics.append(Metric(
                    name=key.split("{")[0],
                    value=value,
                    metric_type=MetricType.GAUGE
                ))
            
            return metrics
    
    def export_prometheus_format(self) -> str:
        """导出Prometheus格式"""
        lines = []
        
        for metric in self.get_metrics():
            if metric.metric_type == MetricType.COUNTER:
                lines.append(f"# TYPE {metric.name} counter")
            elif metric.metric_type == MetricType.GAUGE:
                lines.append(f"# TYPE {metric.name} gauge")
            
            if metric.labels:
                label_str = ",".join(f'{k}="{v}"' for k, v in metric.labels.items())
                lines.append(f"{metric.name}{{{label_str}}} {metric.value}")
            else:
                lines.append(f"{metric.name} {metric.value}")
        
        return "\n".join(lines)


class SystemMonitor:
    """系统监控器"""
    
    def __init__(self):
        self._collector = MetricsCollector()
        self._monitoring = False
        self._monitor_thread: Optional[threading.Thread] = None
    
    def start(self, interval: int = 30):
        """启动监控"""
        if self._monitoring:
            return
        
        self._monitoring = True
        self._monitor_thread = threading.Thread(
            target=self._monitor_loop,
            args=(interval,),
            daemon=True
        )
        self._monitor_thread.start()
        logger.info("系统监控已启动")
    
    def stop(self):
        """停止监控"""
        self._monitoring = False
        if self._monitor_thread:
            self._monitor_thread.join(timeout=5)
        logger.info("系统监控已停止")
    
    def _monitor_loop(self, interval: int):
        """监控循环"""
        while self._monitoring:
            try:
                self._collect_system_metrics()
            except Exception as e:
                logger.error(f"收集系统指标失败: {e}")
            
            time.sleep(interval)
    
    def _collect_system_metrics(self):
        """收集系统指标"""
        # CPU指标
        cpu_percent = psutil.cpu_percent(interval=1)
        self._collector.gauge_set("system_cpu_usage_percent", cpu_percent)
        
        # 内存指标
        memory = psutil.virtual_memory()
        self._collector.gauge_set("system_memory_total_bytes", memory.total)
        self._collector.gauge_set("system_memory_used_bytes", memory.used)
        self._collector.gauge_set("system_memory_usage_percent", memory.percent)
        
        # 磁盘指标
        disk = psutil.disk_usage('/')
        self._collector.gauge_set("system_disk_total_bytes", disk.total)
        self._collector.gauge_set("system_disk_used_bytes", disk.used)
        self._collector.gauge_set("system_disk_usage_percent", disk.percent)
        
        # 网络指标
        net_io = psutil.net_io_counters()
        self._collector.counter_inc("system_network_bytes_sent", net_io.bytes_sent)
        self._collector.counter_inc("system_network_bytes_recv", net_io.bytes_recv)
    
    def get_system_status(self) -> Dict:
        """获取系统状态"""
        return {
            "cpu": {
                "percent": psutil.cpu_percent(interval=0.1),
                "count": psutil.cpu_count(),
                "per_cpu": psutil.cpu_percent(interval=0.1, percpu=True)
            },
            "memory": {
                "total": psutil.virtual_memory().total,
                "used": psutil.virtual_memory().used,
                "percent": psutil.virtual_memory().percent,
                "available": psutil.virtual_memory().available
            },
            "disk": {
                "total": psutil.disk_usage('/').total,
                "used": psutil.disk_usage('/').used,
                "percent": psutil.disk_usage('/').percent
            },
            "timestamp": datetime.now().isoformat()
        }
    
    def get_metrics(self) -> List[Metric]:
        """获取指标"""
        return self._collector.get_metrics()
    
    def export_prometheus(self) -> str:
        """导出Prometheus格式"""
        return self._collector.export_prometheus_format()


class ApplicationMonitor:
    """应用监控器"""
    
    def __init__(self):
        self._collector = MetricsCollector()
        self._request_counts: Dict[str, int] = {}
        self._response_times: List[float] = []
        self._lock = threading.Lock()
    
    def record_request(self, endpoint: str, method: str, status_code: int, duration: float):
        """记录请求"""
        labels = {"endpoint": endpoint, "method": method, "status": str(status_code)}
        
        # 计数器
        self._collector.counter_inc("http_requests_total", 1, labels)
        
        # 响应时间直方图
        self._collector.record_histogram("http_request_duration_seconds", duration, labels)
        
        with self._lock:
            key = f"{method}_{endpoint}"
            self._request_counts[key] = self._request_counts.get(key, 0) + 1
            self._response_times.append(duration)
            
            # 保留最近1000条
            if len(self._response_times) > 1000:
                self._response_times = self._response_times[-1000:]
    
    def record_task(self, task_name: str, status: str, duration: float):
        """记录任务"""
        labels = {"task": task_name, "status": status}
        self._collector.counter_inc("task_total", 1, labels)
        self._collector.record_histogram("task_duration_seconds", duration, labels)
    
    def record_ai_call(self, model: str, success: bool, duration: float):
        """记录AI调用"""
        labels = {"model": model, "success": str(success)}
        self._collector.counter_inc("ai_calls_total", 1, labels)
        self._collector.record_histogram("ai_call_duration_seconds", duration, labels)
    
    def get_request_stats(self) -> Dict:
        """获取请求统计"""
        with self._lock:
            if not self._response_times:
                return {
                    "total_requests": sum(self._request_counts.values()),
                    "avg_response_time": 0,
                    "p50_response_time": 0,
                    "p95_response_time": 0,
                    "p99_response_time": 0
                }
            
            sorted_times = sorted(self._response_times)
            n = len(sorted_times)
            
            return {
                "total_requests": sum(self._request_counts.values()),
                "avg_response_time": sum(sorted_times) / n,
                "p50_response_time": sorted_times[int(n * 0.5)],
                "p95_response_time": sorted_times[int(n * 0.95)],
                "p99_response_time": sorted_times[int(n * 0.99)]
            }
    
    def get_metrics(self) -> List[Metric]:
        """获取指标"""
        return self._collector.get_metrics()
    
    def export_prometheus(self) -> str:
        """导出Prometheus格式"""
        return self._collector.export_prometheus_format()


# 全局监控器
system_monitor = SystemMonitor()
app_monitor = ApplicationMonitor()


# 便捷函数
def start_monitoring(interval: int = 30):
    """启动监控"""
    system_monitor.start(interval)


def stop_monitoring():
    """停止监控"""
    system_monitor.stop()


def get_system_status() -> Dict:
    """获取系统状态"""
    return system_monitor.get_system_status()


def record_request(endpoint: str, method: str, status_code: int, duration: float):
    """记录HTTP请求"""
    app_monitor.record_request(endpoint, method, status_code, duration)


def record_ai_call(model: str, success: bool, duration: float):
    """记录AI调用"""
    app_monitor.record_ai_call(model, success, duration)


def get_metrics_prometheus() -> str:
    """获取Prometheus格式指标"""
    system_metrics = system_monitor.export_prometheus()
    app_metrics = app_monitor.export_prometheus()
    
    return f"# 系统指标\n{system_metrics}\n\n# 应用指标\n{app_metrics}"
