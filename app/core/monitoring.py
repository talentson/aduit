"""
监控告警系统
实现系统监控、指标收集和告警通知
"""

import asyncio
import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

from app.core.logger import logger


class AlertLevel(Enum):
    """告警级别"""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class MetricType(Enum):
    """指标类型"""
    COUNTER = "counter"      # 计数器
    GAUGE = "gauge"          # 仪表盘
    HISTOGRAM = "histogram"  # 直方图
    TIMER = "timer"          # 计时器


@dataclass
class Metric:
    """指标数据"""
    name: str
    value: float
    metric_type: MetricType
    timestamp: float = field(default_factory=time.time)
    tags: Dict[str, str] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "value": self.value,
            "type": self.metric_type.value,
            "timestamp": self.timestamp,
            "tags": self.tags
        }


@dataclass
class Alert:
    """告警数据"""
    name: str
    level: AlertLevel
    message: str
    source: str
    timestamp: float = field(default_factory=time.time)
    details: Dict[str, Any] = field(default_factory=dict)
    acknowledged: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "level": self.level.value,
            "message": self.message,
            "source": self.source,
            "timestamp": self.timestamp,
            "details": self.details,
            "acknowledged": self.acknowledged
        }


class MetricsCollector:
    """指标收集器"""
    
    def __init__(self):
        self._metrics: Dict[str, List[Metric]] = {}
        self._counters: Dict[str, float] = {}
        self._gauges: Dict[str, float] = {}
        self._histograms: Dict[str, List[float]] = {}
        self._timers: Dict[str, List[float]] = {}
    
    def counter(self, name: str, value: float = 1, tags: Optional[Dict[str, str]] = None):
        """增加计数器"""
        if name not in self._counters:
            self._counters[name] = 0
        
        self._counters[name] += value
        
        self._record_metric(Metric(
            name=name,
            value=self._counters[name],
            metric_type=MetricType.COUNTER,
            tags=tags or {}
        ))
    
    def gauge(self, name: str, value: float, tags: Optional[Dict[str, str]] = None):
        """设置仪表盘值"""
        self._gauges[name] = value
        
        self._record_metric(Metric(
            name=name,
            value=value,
            metric_type=MetricType.GAUGE,
            tags=tags or {}
        ))
    
    def histogram(self, name: str, value: float, tags: Optional[Dict[str, str]] = None):
        """记录直方图值"""
        if name not in self._histograms:
            self._histograms[name] = []
        
        self._histograms[name].append(value)
        
        # 只保留最近1000个值
        if len(self._histograms[name]) > 1000:
            self._histograms[name] = self._histograms[name][-1000:]
        
        self._record_metric(Metric(
            name=name,
            value=value,
            metric_type=MetricType.HISTOGRAM,
            tags=tags or {}
        ))
    
    def timer(self, name: str, value: float, tags: Optional[Dict[str, str]] = None):
        """记录计时"""
        if name not in self._timers:
            self._timers[name] = []
        
        self._timers[name].append(value)
        
        # 只保留最近1000个值
        if len(self._timers[name]) > 1000:
            self._timers[name] = self._timers[name][-1000:]
        
        self._record_metric(Metric(
            name=name,
            value=value,
            metric_type=MetricType.TIMER,
            tags=tags or {}
        ))
    
    def time_it(self, name: str, tags: Optional[Dict[str, str]] = None):
        """计时上下文管理器"""
        class TimerContext:
            def __init__(ctx, collector, n, t):
                ctx.collector = collector
                ctx.name = n
                ctx.tags = t
                ctx.start = None
            
            def __enter__(ctx):
                ctx.start = time.time()
                return ctx
            
            def __exit__(ctx, *args):
                elapsed = time.time() - ctx.start
                ctx.collector.timer(ctx.name, elapsed, ctx.tags)
        
        return TimerContext(self, name, tags)
    
    def _record_metric(self, metric: Metric):
        """记录指标"""
        if metric.name not in self._metrics:
            self._metrics[metric.name] = []
        
        self._metrics[metric.name].append(metric)
        
        # 只保留最近100个记录
        if len(self._metrics[metric.name]) > 100:
            self._metrics[metric.name] = self._metrics[metric.name][-100:]
    
    def get_metric(self, name: str) -> Optional[List[Metric]]:
        """获取指标历史"""
        return self._metrics.get(name)
    
    def get_counter(self, name: str) -> float:
        """获取计数器值"""
        return self._counters.get(name, 0)
    
    def get_gauge(self, name: str) -> float:
        """获取仪表盘值"""
        return self._gauges.get(name, 0)
    
    def get_histogram_stats(self, name: str) -> Dict[str, float]:
        """获取直方图统计"""
        values = self._histograms.get(name, [])
        
        if not values:
            return {}
        
        import numpy as np
        values_np = np.array(values)
        
        return {
            "count": len(values),
            "min": float(np.min(values_np)),
            "max": float(np.max(values_np)),
            "mean": float(np.mean(values_np)),
            "std": float(np.std(values_np)),
            "p50": float(np.percentile(values_np, 50)),
            "p90": float(np.percentile(values_np, 90)),
            "p99": float(np.percentile(values_np, 99))
        }
    
    def get_all_metrics(self) -> Dict[str, Any]:
        """获取所有指标摘要"""
        return {
            "counters": dict(self._counters),
            "gauges": dict(self._gauges),
            "histograms": {name: self.get_histogram_stats(name) for name in self._histograms},
            "timers": {name: self.get_histogram_stats(name) for name in self._timers}
        }


class AlertNotifier(ABC):
    """告警通知器基类"""
    
    @abstractmethod
    async def notify(self, alert: Alert) -> bool:
        """发送告警通知"""
        pass


class LogNotifier(AlertNotifier):
    """日志通知器"""
    
    async def notify(self, alert: Alert) -> bool:
        if alert.level == AlertLevel.CRITICAL:
            logger.critical(f"[ALERT] {alert.name}: {alert.message}")
        elif alert.level == AlertLevel.ERROR:
            logger.error(f"[ALERT] {alert.name}: {alert.message}")
        elif alert.level == AlertLevel.WARNING:
            logger.warning(f"[ALERT] {alert.name}: {alert.message}")
        else:
            logger.info(f"[ALERT] {alert.name}: {alert.message}")
        
        return True


class WebhookNotifier(AlertNotifier):
    """Webhook通知器"""
    
    def __init__(self, webhook_url: str):
        self.webhook_url = webhook_url
    
    async def notify(self, alert: Alert) -> bool:
        try:
            import aiohttp
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.webhook_url,
                    json=alert.to_dict(),
                    timeout=aiohttp.ClientTimeout(total=10)
                ) as response:
                    return response.status == 200
        except Exception as e:
            logger.error(f"Webhook通知失败: {e}")
            return False


class AlertRule:
    """告警规则"""
    
    def __init__(
        self,
        name: str,
        condition: Callable[[MetricsCollector], bool],
        level: AlertLevel = AlertLevel.WARNING,
        message_template: str = "",
        cooldown: float = 300.0  # 冷却时间（秒）
    ):
        self.name = name
        self.condition = condition
        self.level = level
        self.message_template = message_template
        self.cooldown = cooldown
        self._last_triggered = 0.0
    
    def check(self, collector: MetricsCollector) -> Optional[Alert]:
        """检查规则"""
        now = time.time()
        
        # 检查冷却时间
        if now - self._last_triggered < self.cooldown:
            return None
        
        # 检查条件
        if self.condition(collector):
            self._last_triggered = now
            
            return Alert(
                name=self.name,
                level=self.level,
                message=self.message_template or f"告警规则 {self.name} 触发",
                source="alert_rule"
            )
        
        return None


class AlertManager:
    """告警管理器"""
    
    def __init__(self):
        self.rules: List[AlertRule] = []
        self.notifiers: List[AlertNotifier] = [LogNotifier()]
        self.alerts: List[Alert] = []
        self._max_alerts = 1000
    
    def add_rule(self, rule: AlertRule):
        """添加告警规则"""
        self.rules.append(rule)
    
    def add_notifier(self, notifier: AlertNotifier):
        """添加通知器"""
        self.notifiers.append(notifier)
    
    async def check_rules(self, collector: MetricsCollector):
        """检查所有规则"""
        for rule in self.rules:
            alert = rule.check(collector)
            
            if alert:
                await self.send_alert(alert)
    
    async def send_alert(self, alert: Alert):
        """发送告警"""
        # 记录告警
        self.alerts.append(alert)
        
        # 限制告警数量
        if len(self.alerts) > self._max_alerts:
            self.alerts = self.alerts[-self._max_alerts:]
        
        # 发送通知
        for notifier in self.notifiers:
            try:
                await notifier.notify(alert)
            except Exception as e:
                logger.error(f"告警通知失败: {e}")
    
    def get_alerts(self, level: Optional[AlertLevel] = None, limit: int = 100) -> List[Alert]:
        """获取告警列表"""
        alerts = self.alerts
        
        if level:
            alerts = [a for a in alerts if a.level == level]
        
        return alerts[-limit:]
    
    def acknowledge_alert(self, index: int) -> bool:
        """确认告警"""
        if 0 <= index < len(self.alerts):
            self.alerts[index].acknowledged = True
            return True
        return False


class SystemMonitor:
    """系统监控器"""
    
    def __init__(self):
        self.metrics = MetricsCollector()
        self.alerts = AlertManager()
        self._running = False
        self._task = None
        
        # 添加默认告警规则
        self._setup_default_rules()
    
    def _setup_default_rules(self):
        """设置默认告警规则"""
        # CPU使用率告警
        self.alerts.add_rule(AlertRule(
            name="high_cpu_usage",
            condition=lambda c: c.get_gauge("system.cpu_percent") > 80,
            level=AlertLevel.WARNING,
            message_template="CPU使用率超过80%",
            cooldown=300
        ))
        
        # 内存使用率告警
        self.alerts.add_rule(AlertRule(
            name="high_memory_usage",
            condition=lambda c: c.get_gauge("system.memory_percent") > 85,
            level=AlertLevel.WARNING,
            message_template="内存使用率超过85%",
            cooldown=300
        ))
        
        # 错误率告警
        self.alerts.add_rule(AlertRule(
            name="high_error_rate",
            condition=lambda c: c.get_gauge("api.error_rate") > 0.1,
            level=AlertLevel.ERROR,
            message_template="API错误率超过10%",
            cooldown=60
        ))
        
        # 响应时间告警
        self.alerts.add_rule(AlertRule(
            name="slow_response",
            condition=lambda c: c.get_gauge("api.avg_response_time") > 2.0,
            level=AlertLevel.WARNING,
            message_template="API平均响应时间超过2秒",
            cooldown=120
        ))
    
    async def start(self, interval: float = 60.0):
        """启动监控"""
        if self._running:
            return
        
        self._running = True
        self._task = asyncio.create_task(self._monitor_loop(interval))
        logger.info("系统监控已启动")
    
    async def stop(self):
        """停止监控"""
        self._running = False
        
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        
        logger.info("系统监控已停止")
    
    async def _monitor_loop(self, interval: float):
        """监控循环"""
        while self._running:
            try:
                # 收集系统指标
                await self._collect_system_metrics()
                
                # 检查告警规则
                await self.alerts.check_rules(self.metrics)
                
            except Exception as e:
                logger.error(f"监控循环错误: {e}")
            
            await asyncio.sleep(interval)
    
    async def _collect_system_metrics(self):
        """收集系统指标"""
        try:
            import psutil
            
            # CPU
            cpu_percent = psutil.cpu_percent(interval=1)
            self.metrics.gauge("system.cpu_percent", cpu_percent)
            
            # 内存
            memory = psutil.virtual_memory()
            self.metrics.gauge("system.memory_percent", memory.percent)
            self.metrics.gauge("system.memory_used", memory.used)
            self.metrics.gauge("system.memory_available", memory.available)
            
            # 磁盘
            disk = psutil.disk_usage('/')
            self.metrics.gauge("system.disk_percent", disk.percent)
            self.metrics.gauge("system.disk_used", disk.used)
            self.metrics.gauge("system.disk_free", disk.free)
            
            # 网络
            net_io = psutil.net_io_counters()
            self.metrics.gauge("system.bytes_sent", net_io.bytes_sent)
            self.metrics.gauge("system.bytes_recv", net_io.bytes_recv)
            
        except ImportError:
            # psutil未安装，使用基础指标
            pass
        except Exception as e:
            logger.error(f"收集系统指标失败: {e}")
    
    def record_api_request(self, endpoint: str, method: str, status_code: int, duration: float):
        """记录API请求"""
        # 请求计数
        self.metrics.counter("api.requests_total", tags={"endpoint": endpoint, "method": method})
        
        # 错误计数
        if status_code >= 400:
            self.metrics.counter("api.errors_total", tags={"endpoint": endpoint, "status": str(status_code)})
        
        # 响应时间
        self.metrics.histogram(f"api.response_time.{endpoint}", duration)
        
        # 更新错误率
        total = self.metrics.get_counter("api.requests_total")
        errors = self.metrics.get_counter("api.errors_total")
        error_rate = errors / total if total > 0 else 0
        self.metrics.gauge("api.error_rate", error_rate)
    
    def get_status(self) -> Dict[str, Any]:
        """获取监控状态"""
        return {
            "running": self._running,
            "metrics": self.metrics.get_all_metrics(),
            "recent_alerts": [a.to_dict() for a in self.alerts.get_alerts(limit=10)]
        }


# 全局监控实例
system_monitor = SystemMonitor()
