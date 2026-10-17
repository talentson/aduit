"""性能测试配置 - 统一管理测试参数和基线。

配置项：
  - 并发用户数
  - 测试持续时间
  - API端点定义
  - 性能基线阈值
  - 报告输出路径
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


# ─────────────────────────────────────────────────────────────────────
# 默认配置
# ─────────────────────────────────────────────────────────────────────

DEFAULT_BASE_URL = "http://localhost:8000"
DEFAULT_USERS = [1, 5, 10, 25, 50]
DEFAULT_DURATION = 10.0  # 秒
DEFAULT_WARMUP = 5  # 预热请求数

# API端点定义
ENDPOINTS = [
    {
        "name": "登录接口",
        "method": "POST",
        "path": "/api/v1/auth/login",
        "body": {"username": "admin", "password": "Admin@123456"},
        "requires_auth": False,
        "category": "auth",
    },
    {
        "name": "审计项目列表",
        "method": "GET",
        "path": "/api/v1/projects",
        "requires_auth": True,
        "category": "project",
    },
    {
        "name": "知识库搜索",
        "method": "GET",
        "path": "/api/v1/knowledge/search?q=审计",
        "requires_auth": True,
        "category": "knowledge",
    },
    {
        "name": "报告生成",
        "method": "POST",
        "path": "/api/v1/reports",
        "body": {
            "project_id": "test-project-id",
            "project_name": "性能测试项目",
            "issues": [],
            "total_amount": 0.0,
        },
        "requires_auth": True,
        "category": "report",
    },
    {
        "name": "健康检查",
        "method": "GET",
        "path": "/api/v1/health",
        "requires_auth": False,
        "category": "system",
    },
    {
        "name": "仪表盘统计",
        "method": "GET",
        "path": "/api/v1/dashboard/stats",
        "requires_auth": True,
        "category": "dashboard",
    },
]


# ─────────────────────────────────────────────────────────────────────
# 数据类
# ─────────────────────────────────────────────────────────────────────

@dataclass
class BenchmarkConfig:
    """性能测试配置"""
    base_url: str = DEFAULT_BASE_URL
    users: list[int] = field(default_factory=lambda: DEFAULT_USERS.copy())
    duration: float = DEFAULT_DURATION
    warmup: int = DEFAULT_WARMUP
    auth_token: Optional[str] = None
    output_dir: str = "reports/performance"
    baseline_path: str = "scripts/performance/baseline.json"

    def ensure_output_dir(self) -> None:
        """确保输出目录存在"""
        Path(self.output_dir).mkdir(parents=True, exist_ok=True)


@dataclass
class PerformanceBaseline:
    """性能基线定义"""
    endpoint: str
    p50_ms: float
    p90_ms: float
    p99_ms: float
    qps: float
    error_rate: float = 1.0  # 默认允许1%错误率

    def to_dict(self) -> dict:
        return {
            "endpoint": self.endpoint,
            "p50_ms": self.p50_ms,
            "p90_ms": self.p90_ms,
            "p99_ms": self.p99_ms,
            "qps": self.qps,
            "error_rate": self.error_rate,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PerformanceBaseline":
        return cls(
            endpoint=data["endpoint"],
            p50_ms=data.get("p50_ms", 0),
            p90_ms=data.get("p90_ms", 0),
            p99_ms=data.get("p99_ms", 0),
            qps=data.get("qps", 0),
            error_rate=data.get("error_rate", 1.0),
        )


# ─────────────────────────────────────────────────────────────────────
# 基线管理
# ─────────────────────────────────────────────────────────────────────

def load_baseline(path: str) -> dict[str, PerformanceBaseline]:
    """加载性能基线配置"""
    if not os.path.exists(path):
        return {}

    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    baselines = {}
    for key, value in data.items():
        value["endpoint"] = key
        baselines[key] = PerformanceBaseline.from_dict(value)
    return baselines


def save_baseline(baselines: dict[str, PerformanceBaseline], path: str) -> None:
    """保存性能基线"""
    data = {k: v.to_dict() for k, v in baselines.items()}
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


# ─────────────────────────────────────────────────────────────────────
# 默认基线配置
# ─────────────────────────────────────────────────────────────────────

DEFAULT_BASELINES = {
    "login": PerformanceBaseline(
        endpoint="login",
        p50_ms=100,
        p90_ms=300,
        p99_ms=500,
        qps=100,
        error_rate=1.0,
    ),
    "list_projects": PerformanceBaseline(
        endpoint="list_projects",
        p50_ms=80,
        p90_ms=200,
        p99_ms=300,
        qps=200,
        error_rate=1.0,
    ),
    "search_knowledge": PerformanceBaseline(
        endpoint="search_knowledge",
        p50_ms=120,
        p90_ms=300,
        p99_ms=400,
        qps=150,
        error_rate=1.0,
    ),
    "generate_report": PerformanceBaseline(
        endpoint="generate_report",
        p50_ms=200,
        p90_ms=500,
        p99_ms=800,
        qps=50,
        error_rate=2.0,
    ),
    "health_check": PerformanceBaseline(
        endpoint="health_check",
        p50_ms=20,
        p90_ms=50,
        p99_ms=100,
        qps=500,
        error_rate=0.5,
    ),
}


# ─────────────────────────────────────────────────────────────────────
# 配置加载
# ─────────────────────────────────────────────────────────────────────

def get_config_from_env() -> BenchmarkConfig:
    """从环境变量加载配置"""
    return BenchmarkConfig(
        base_url=os.getenv("BENCHMARK_BASE_URL", DEFAULT_BASE_URL),
        users=[int(x) for x in os.getenv("BENCHMARK_USERS", "1,5,10,25,50").split(",")],
        duration=float(os.getenv("BENCHMARK_DURATION", str(DEFAULT_DURATION))),
        warmup=int(os.getenv("BENCHMARK_WARMUP", str(DEFAULT_WARMUP))),
        auth_token=os.getenv("BENCHMARK_AUTH_TOKEN"),
        output_dir=os.getenv("BENCHMARK_OUTPUT_DIR", "reports/performance"),
        baseline_path=os.getenv("BENCHMARK_BASELINE_PATH", "scripts/performance/baseline.json"),
    )


__all__ = [
    "BenchmarkConfig",
    "PerformanceBaseline",
    "ENDPOINTS",
    "DEFAULT_BASELINES",
    "load_baseline",
    "save_baseline",
    "get_config_from_env",
]
