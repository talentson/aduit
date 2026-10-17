#!/usr/bin/env python
"""API性能测试脚本 - 使用异步并发测试关键端点。

测试场景：
  - 登录接口并发测试
  - 审计项目列表查询测试
  - 知识库搜索测试
  - 报告生成测试

测试指标：
  - 响应时间（P50/P90/P99）
  - 吞吐量（QPS）
  - 错误率
  - 并发用户数

使用方法：
    python scripts/performance/benchmark_api.py --base-url http://localhost:8000
    python scripts/performance/benchmark_api.py --users 10 --duration 30
    python scripts/performance/benchmark_api.py --save-baseline
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import aiohttp

from config import (
    BenchmarkConfig,
    ENDPOINTS,
    get_config_from_env,
    load_baseline,
    save_baseline,
    PerformanceBaseline,
)


# ─────────────────────────────────────────────────────────────────────
# 数据结构
# ─────────────────────────────────────────────────────────────────────

@dataclass
class EndpointResult:
    """单个端点的测试结果"""
    endpoint_name: str
    endpoint_key: str
    concurrent_users: int
    duration_seconds: float
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    latencies: list[float] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def requests_per_second(self) -> float:
        """计算QPS"""
        if self.duration_seconds <= 0:
            return 0.0
        return self.total_requests / self.duration_seconds

    @property
    def avg_latency_ms(self) -> float:
        """平均响应时间"""
        if not self.latencies:
            return 0.0
        return statistics.mean(self.latencies) * 1000

    @property
    def p50_latency_ms(self) -> float:
        """P50响应时间"""
        if not self.latencies:
            return 0.0
        sorted_latencies = sorted(self.latencies)
        idx = int(len(sorted_latencies) * 0.50)
        return sorted_latencies[min(idx, len(sorted_latencies) - 1)] * 1000

    @property
    def p90_latency_ms(self) -> float:
        """P90响应时间"""
        if not self.latencies:
            return 0.0
        sorted_latencies = sorted(self.latencies)
        idx = int(len(sorted_latencies) * 0.90)
        return sorted_latencies[min(idx, len(sorted_latencies) - 1)] * 1000

    @property
    def p99_latency_ms(self) -> float:
        """P99响应时间"""
        if not self.latencies:
            return 0.0
        sorted_latencies = sorted(self.latencies)
        idx = int(len(sorted_latencies) * 0.99)
        return sorted_latencies[min(idx, len(sorted_latencies) - 1)] * 1000

    @property
    def error_rate(self) -> float:
        """错误率（百分比）"""
        if self.total_requests == 0:
            return 0.0
        return (self.failed_requests / self.total_requests) * 100

    def to_dict(self) -> dict:
        """转换为字典"""
        return {
            "endpoint_name": self.endpoint_name,
            "endpoint_key": self.endpoint_key,
            "concurrent_users": self.concurrent_users,
            "duration_seconds": round(self.duration_seconds, 2),
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "requests_per_second": round(self.requests_per_second, 2),
            "avg_latency_ms": round(self.avg_latency_ms, 2),
            "p50_latency_ms": round(self.p50_latency_ms, 2),
            "p90_latency_ms": round(self.p90_latency_ms, 2),
            "p99_latency_ms": round(self.p99_latency_ms, 2),
            "error_rate": round(self.error_rate, 2),
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        }


# ─────────────────────────────────────────────────────────────────────
# 端点映射
# ─────────────────────────────────────────────────────────────────────

ENDPOINT_KEY_MAP = {
    "登录接口": "login",
    "审计项目列表": "list_projects",
    "知识库搜索": "search_knowledge",
    "报告生成": "generate_report",
    "健康检查": "health_check",
    "仪表盘统计": "dashboard_stats",
}


# ─────────────────────────────────────────────────────────────────────
# 测试引擎
# ─────────────────────────────────────────────────────────────────────

async def benchmark_endpoint(
    config: BenchmarkConfig,
    endpoint: dict,
    concurrent_users: int,
    auth_token: Optional[str] = None,
) -> EndpointResult:
    """测试单个端点"""
    endpoint_key = ENDPOINT_KEY_MAP.get(endpoint["name"], endpoint["name"])
    result = EndpointResult(
        endpoint_name=endpoint["name"],
        endpoint_key=endpoint_key,
        concurrent_users=concurrent_users,
        duration_seconds=config.duration,
    )

    headers = {"Content-Type": "application/json"}
    if endpoint.get("requires_auth") and auth_token:
        headers["Authorization"] = f"Bearer {auth_token}"

    url = f"{config.base_url}{endpoint['path']}"
    method = endpoint["method"].upper()
    body = endpoint.get("body")
    end_time = time.monotonic() + config.duration

    async def worker():
        """工作协程"""
        async with aiohttp.ClientSession() as session:
            while time.monotonic() < end_time:
                try:
                    start = time.monotonic()
                    
                    if method == "GET":
                        async with session.get(url, headers=headers) as resp:
                            await resp.read()
                            result.total_requests += 1
                            if resp.status < 400:
                                result.successful_requests += 1
                            else:
                                result.failed_requests += 1
                                result.errors.append(f"HTTP {resp.status}")
                    elif method == "POST":
                        async with session.post(url, headers=headers, json=body) as resp:
                            await resp.read()
                            result.total_requests += 1
                            if resp.status < 400:
                                result.successful_requests += 1
                            else:
                                result.failed_requests += 1
                                result.errors.append(f"HTTP {resp.status}")
                    
                    elapsed = time.monotonic() - start
                    result.latencies.append(elapsed)
                except Exception as e:
                    result.total_requests += 1
                    result.failed_requests += 1
                    result.errors.append(str(e))

    # 启动并发工作协程
    workers = [asyncio.create_task(worker()) for _ in range(concurrent_users)]
    await asyncio.gather(*workers)
    return result


async def get_auth_token(config: BenchmarkConfig) -> Optional[str]:
    """获取认证token"""
    if config.auth_token:
        return config.auth_token

    # 尝试登录获取token
    login_endpoint = next((e for e in ENDPOINTS if e["name"] == "登录接口"), None)
    if not login_endpoint:
        return None

    try:
        async with aiohttp.ClientSession() as session:
            url = f"{config.base_url}{login_endpoint['path']}"
            async with session.post(url, json=login_endpoint.get("body", {})) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    # 尝试从响应中提取token
                    return data.get("access_token") or data.get("token")
    except Exception as e:
        print(f"获取认证token失败: {e}")
    
    return None


async def run_benchmark_suite(config: BenchmarkConfig) -> list[EndpointResult]:
    """运行完整的测试套件"""
    all_results = []
    
    # 获取认证token
    auth_token = await get_auth_token(config)
    if auth_token:
        print(f"✓ 成功获取认证token")
    else:
        print("⚠ 未获取到认证token，将测试无需认证的端点")

    for concurrent_users in config.users:
        print(f"\n{'='*70}")
        print(f"测试并发用户数: {concurrent_users}")
        print(f"{'='*70}")

        for endpoint in ENDPOINTS:
            # 跳过需要认证但没有token的端点
            if endpoint.get("requires_auth") and not auth_token:
                print(f"  ⊘ {endpoint['name']} (需要认证，跳过)")
                continue

            print(f"  ▶ {endpoint['name']}...", end=" ", flush=True)
            
            result = await benchmark_endpoint(
                config, endpoint, concurrent_users, auth_token
            )
            
            print(f"QPS={result.requests_per_second:.1f}, "
                  f"P50={result.p50_latency_ms:.1f}ms, "
                  f"P90={result.p90_latency_ms:.1f}ms, "
                  f"P99={result.p99_latency_ms:.1f}ms, "
                  f"错误率={result.error_rate:.1f}%")
            
            all_results.append(result)

    return all_results


# ─────────────────────────────────────────────────────────────────────
# 基线对比
# ─────────────────────────────────────────────────────────────────────

def compare_with_baseline(
    results: list[EndpointResult],
    baselines: dict[str, PerformanceBaseline],
    threshold_pct: float = 10.0,
) -> dict[str, dict]:
    """与基线对比，检测性能回归"""
    comparisons = {}
    
    for result in results:
        baseline = baselines.get(result.endpoint_key)
        if not baseline:
            continue
        
        # 计算性能变化百分比
        p99_change = ((result.p99_latency_ms - baseline.p99_ms) / baseline.p99_ms * 100
                      if baseline.p99_ms > 0 else 0)
        qps_change = ((result.requests_per_second - baseline.qps) / baseline.qps * 100
                      if baseline.qps > 0 else 0)
        error_change = result.error_rate - baseline.error_rate
        
        # 判断是否回归
        regression = (
            p99_change > threshold_pct or  # 响应时间增加超过阈值
            qps_change < -threshold_pct or  # QPS下降超过阈值
            error_change > baseline.error_rate  # 错误率超过基线
        )
        
        comparisons[result.endpoint_key] = {
            "endpoint_name": result.endpoint_name,
            "baseline": baseline.to_dict(),
            "current": result.to_dict(),
            "p99_change_pct": round(p99_change, 2),
            "qps_change_pct": round(qps_change, 2),
            "error_change": round(error_change, 2),
            "regression": regression,
        }
    
    return comparisons


# ─────────────────────────────────────────────────────────────────────
# 结果保存
# ─────────────────────────────────────────────────────────────────────

def save_results(
    results: list[EndpointResult],
    output_dir: str,
    timestamp: Optional[str] = None,
) -> str:
    """保存测试结果到JSON文件"""
    if not timestamp:
        timestamp = time.strftime("%Y-%m-%d")
    
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    filename = f"{timestamp}-benchmark-results.json"
    filepath = output_path / filename
    
    data = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "results": [r.to_dict() for r in results],
    }
    
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    
    return str(filepath)


# ─────────────────────────────────────────────────────────────────────
# 主入口
# ─────────────────────────────────────────────────────────────────────

def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(description="审计系统API性能测试")
    parser.add_argument("--base-url", default=None, help="API基础URL")
    parser.add_argument("--users", type=int, nargs="+", default=None, help="并发用户数列表")
    parser.add_argument("--duration", type=float, default=None, help="每个测试持续时间（秒）")
    parser.add_argument("--token", default=None, help="认证token")
    parser.add_argument("--output-dir", default=None, help="输出目录")
    parser.add_argument("--baseline-path", default=None, help="基线文件路径")
    parser.add_argument("--save-baseline", action="store_true", help="保存当前结果为基线")
    parser.add_argument("--compare-baseline", action="store_true", help="与基线对比")
    return parser.parse_args()


async def main():
    """主函数"""
    args = parse_args()
    
    # 加载配置
    config = get_config_from_env()
    
    # 命令行参数覆盖
    if args.base_url:
        config.base_url = args.base_url
    if args.users:
        config.users = args.users
    if args.duration:
        config.duration = args.duration
    if args.token:
        config.auth_token = args.token
    if args.output_dir:
        config.output_dir = args.output_dir
    if args.baseline_path:
        config.baseline_path = args.baseline_path
    
    print(f"审计系统API性能测试")
    print(f"目标URL: {config.base_url}")
    print(f"并发用户数: {config.users}")
    print(f"测试持续时间: {config.duration}秒")
    print(f"输出目录: {config.output_dir}")
    
    # 运行测试
    start_time = time.time()
    results = await run_benchmark_suite(config)
    elapsed = time.time() - start_time
    
    print(f"\n{'='*70}")
    print(f"测试完成，总耗时: {elapsed:.1f}秒")
    print(f"{'='*70}")
    
    # 保存结果
    results_path = save_results(results, config.output_dir)
    print(f"✓ 测试结果已保存: {results_path}")
    
    # 保存基线
    if args.save_baseline:
        baselines = {}
        for result in results:
            baselines[result.endpoint_key] = PerformanceBaseline(
                endpoint=result.endpoint_key,
                p50_ms=result.p50_latency_ms,
                p90_ms=result.p90_latency_ms,
                p99_ms=result.p99_latency_ms,
                qps=result.requests_per_second,
                error_rate=result.error_rate,
            )
        save_baseline(baselines, config.baseline_path)
        print(f"✓ 基线已保存: {config.baseline_path}")
    
    # 与基线对比
    if args.compare_baseline:
        baselines = load_baseline(config.baseline_path)
        if baselines:
            comparisons = compare_with_baseline(results, baselines)
            
            print(f"\n{'='*70}")
            print("性能基线对比")
            print(f"{'='*70}")
            
            regressions = []
            for key, comp in comparisons.items():
                status = "⚠ 回归" if comp["regression"] else "✓ 正常"
                print(f"\n{comp['endpoint_name']} [{status}]")
                print(f"  P99响应时间: {comp['current']['p99_latency_ms']:.1f}ms "
                      f"(基线: {comp['baseline']['p99_ms']:.1f}ms, "
                      f"变化: {comp['p99_change_pct']:+.1f}%)")
                print(f"  QPS: {comp['current']['requests_per_second']:.1f} "
                      f"(基线: {comp['baseline']['qps']:.1f}, "
                      f"变化: {comp['qps_change_pct']:+.1f}%)")
                print(f"  错误率: {comp['current']['error_rate']:.1f}% "
                      f"(基线: {comp['baseline']['error_rate']:.1f}%)")
                
                if comp["regression"]:
                    regressions.append(key)
            
            if regressions:
                print(f"\n⚠ 检测到 {len(regressions)} 个性能回归: {', '.join(regressions)}")
                return 1
            else:
                print(f"\n✓ 所有端点性能正常")
        else:
            print(f"\n⚠ 未找到基线文件: {config.baseline_path}")
    
    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    exit(exit_code)
