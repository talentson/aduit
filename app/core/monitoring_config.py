"""
性能监控集成配置
将性能监控集成到生产环境
"""

import os
from datetime import datetime, timedelta
from typing import Any, Dict, List
from app.core.logger import logger


# 性能监控配置
MONITORING_CONFIG = {
    # 基础配置
    "enabled": os.getenv("PERFORMANCE_MONITORING_ENABLED", "true").lower() == "true",
    "log_level": os.getenv("PERFORMANCE_LOG_LEVEL", "INFO"),
    # 指标采集配置
    "metrics": {
        "max_metrics_per_operation": 10000,  # 每个操作最多保留的指标数
        "export_interval": 300,  # 指标导出间隔（秒）
        "export_path": "logs/performance_metrics.json",  # 指标导出路径
    },
    # 慢操作检测
    "slow_operation": {
        "threshold": 1.0,  # 慢操作阈值（秒）
        "log_slow_operations": True,  # 是否记录慢操作
        "alert_threshold": 5.0,  # 告警阈值（秒）
    },
    # 缓存监控
    "cache_monitoring": {
        "enabled": True,
        "hit_rate_threshold": 80.0,  # 缓存命中率告警阈值（%）
        "monitor_interval": 60,  # 监控间隔（秒）
    },
    # API监控
    "api_monitoring": {
        "enabled": True,
        "track_all_endpoints": True,  # 是否跟踪所有端点
        "exclude_endpoints": ["/health", "/metrics", "/docs"],  # 排除的端点
        "track_request_body": False,  # 是否记录请求体
        "track_response_body": False,  # 是否记录响应体
    },
}

# 性能基线配置
PERFORMANCE_BASELINE = {
    # 基线数据保留时间
    "retention_days": 30,
    # 各操作的性能基线（单位：秒）
    "baselines": {
        # 法规库操作
        "audit_rules.query_by_category": {"p50": 0.001, "p95": 0.005, "p99": 0.01},
        "audit_rules.search_by_keyword": {"p50": 0.001, "p95": 0.005, "p99": 0.01},
        # 知识图谱操作
        "knowledge_graph.find_entity": {"p50": 0.001, "p95": 0.005, "p99": 0.01},
        "knowledge_graph.find_relations": {"p50": 0.001, "p95": 0.005, "p99": 0.01},
        "knowledge_graph.find_path": {"p50": 0.01, "p95": 0.05, "p99": 0.1},
        # 大模型操作
        "llm.chat": {"p50": 0.5, "p95": 2.0, "p99": 5.0},
        "llm.embed": {"p50": 0.05, "p95": 0.1, "p99": 0.2},
        # 向量操作
        "vector.embed_single": {"p50": 0.05, "p95": 0.1, "p99": 0.2},
        "vector.embed_batch": {"p50": 0.1, "p95": 0.3, "p99": 0.5},
        "vector.search": {"p50": 0.01, "p95": 0.05, "p99": 0.1},
        # 混合搜索
        "hybrid_search.search": {"p50": 0.01, "p95": 0.05, "p99": 0.1},
        # API端点
        "api.audit.analyze": {"p50": 1.0, "p95": 3.0, "p99": 5.0},
        "api.knowledge.search": {"p50": 0.5, "p95": 1.0, "p99": 2.0},
        "api.document.generate": {"p50": 2.0, "p95": 5.0, "p99": 10.0},
    },
    # 基线偏差告警阈值
    "deviation_threshold": {
        "warning": 1.5,  # 警告：超过基线50%
        "critical": 2.0,  # 严重：超过基线100%
    },
}

# 告警配置
ALERT_CONFIG = {
    # 告警启用
    "enabled": True,
    # 告警渠道
    "channels": {
        "log": {"enabled": True, "level": "WARNING"},
        "email": {"enabled": False, "recipients": [], "smtp_server": "", "smtp_port": 587},
        "webhook": {"enabled": False, "url": "", "headers": {}},
    },
    # 告警规则
    "rules": [
        {
            "name": "slow_operation",
            "description": "慢操作告警",
            "condition": "duration > threshold",
            "threshold": 5.0,
            "severity": "warning",
            "cooldown": 300,  # 冷却时间（秒）
        },
        {
            "name": "high_error_rate",
            "description": "高错误率告警",
            "condition": "error_rate > threshold",
            "threshold": 5.0,  # 错误率阈值（%）
            "severity": "critical",
            "cooldown": 600,
        },
        {
            "name": "low_cache_hit_rate",
            "description": "低缓存命中率告警",
            "condition": "hit_rate < threshold",
            "threshold": 80.0,  # 命中率阈值（%）
            "severity": "warning",
            "cooldown": 600,
        },
        {
            "name": "performance_degradation",
            "description": "性能退化告警",
            "condition": "duration > baseline * deviation",
            "baseline_key": "p95",
            "deviation": 1.5,
            "severity": "warning",
            "cooldown": 300,
        },
    ],
    # 告警聚合
    "aggregation": {
        "enabled": True,
        "window": 300,  # 聚合窗口（秒）
        "min_count": 3,  # 最小告警数量
    },
}

# 监控端点配置
MONITORING_ENDPOINTS = {
    # Prometheus指标端点
    "prometheus": {"enabled": True, "path": "/metrics", "port": 9090},
    # 健康检查端点
    "health": {
        "enabled": True,
        "path": "/health",
        "checks": ["database", "redis", "ollama", "models"],
    },
    # 性能统计端点
    "stats": {"enabled": True, "path": "/stats", "auth_required": True},
}


def get_monitoring_config() -> Dict[str, Any]:
    """获取监控配置"""
    return MONITORING_CONFIG


def get_performance_baseline() -> Dict[str, Any]:
    """获取性能基线"""
    return PERFORMANCE_BASELINE


def get_alert_config() -> Dict[str, Any]:
    """获取告警配置"""
    return ALERT_CONFIG


def get_baseline_for_operation(operation: str) -> Dict[str, float]:
    """
    获取指定操作的性能基线

    Args:
        operation: 操作名称

    Returns:
        性能基线字典
    """
    return PERFORMANCE_BASELINE["baselines"].get(operation, {"p50": 0.1, "p95": 0.5, "p99": 1.0})


def check_performance_degradation(operation: str, duration: float) -> Dict[str, Any]:
    """
    检查性能退化

    Args:
        operation: 操作名称
        duration: 实际耗时

    Returns:
        检查结果
    """
    baseline = get_baseline_for_operation(operation)
    p95_baseline = baseline["p95"]

    deviation_threshold = PERFORMANCE_BASELINE["deviation_threshold"]

    ratio = duration / p95_baseline if p95_baseline > 0 else 0

    if ratio >= deviation_threshold["critical"]:
        severity = "critical"
        message = f"严重性能退化: {operation} 耗时 {duration:.3f}s, 超过基线 {ratio:.1f} 倍"
    elif ratio >= deviation_threshold["warning"]:
        severity = "warning"
        message = f"性能退化警告: {operation} 耗时 {duration:.3f}s, 超过基线 {ratio:.1f} 倍"
    else:
        severity = "normal"
        message = f"性能正常: {operation} 耗时 {duration:.3f}s"

    return {
        "operation": operation,
        "duration": duration,
        "baseline": p95_baseline,
        "ratio": ratio,
        "severity": severity,
        "message": message,
    }


def print_monitoring_config():
    """打印监控配置"""
    logger.info("=" * 60)
    logger.info("性能监控配置")
    logger.info("=" * 60)
    logger.info(f"监控启用: {MONITORING_CONFIG['enabled']}")
    logger.info(f"慢操作阈值: {MONITORING_CONFIG['slow_operation']['threshold']}s")
    logger.info(f"告警阈值: {MONITORING_CONFIG['slow_operation']['alert_threshold']}s")
    logger.info(f"缓存命中率阈值: {MONITORING_CONFIG['cache_monitoring']['hit_rate_threshold']}%")
    logger.info(f"基线保留天数: {PERFORMANCE_BASELINE['retention_days']}")
    logger.info(f"告警启用: {ALERT_CONFIG['enabled']}")
    logger.info("=" * 60)
if __name__ == "__main__":
    print_monitoring_config()

    # 测试性能退化检查
    logger.info("\n测试性能退化检查:")
    test_cases = [
        ("llm.chat", 0.5),  # 正常
        ("llm.chat", 3.0),  # 警告
        ("llm.chat", 10.0),  # 严重
    ]

    for operation, duration in test_cases:
        result = check_performance_degradation(operation, duration)
        logger.info(f"  {result['message']}")