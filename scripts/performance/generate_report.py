#!/usr/bin/env python
"""性能测试报告生成脚本。

读取测试结果，生成Markdown格式报告：
  - 测试时间和环境
  - 测试场景描述
  - 性能指标汇总
  - 历史趋势对比
  - 性能瓶颈分析
  - 优化建议

使用方法：
    python scripts/performance/generate_report.py
    python scripts/performance/generate_report.py --date 2026-06-23
    python scripts/performance/generate_report.py --output reports/performance/2026-06-23-benchmark.md
"""
from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from config import BenchmarkConfig, load_baseline


# ─────────────────────────────────────────────────────────────────────
# 数据加载
# ─────────────────────────────────────────────────────────────────────

def load_test_results(results_path: str) -> dict:
    """加载测试结果"""
    if not os.path.exists(results_path):
        raise FileNotFoundError(f"测试结果文件不存在: {results_path}")
    
    with open(results_path, encoding="utf-8") as f:
        return json.load(f)


def load_historical_results(output_dir: str, days: int = 7) -> list[dict]:
    """加载历史测试结果"""
    historical = []
    output_path = Path(output_dir)
    
    if not output_path.exists():
        return historical
    
    # 查找最近N天的结果文件
    for i in range(days):
        date = datetime.now() - timedelta(days=i)
        date_str = date.strftime("%Y-%m-%d")
        filename = f"{date_str}-benchmark-results.json"
        filepath = output_path / filename
        
        if filepath.exists():
            try:
                with open(filepath, encoding="utf-8") as f:
                    data = json.load(f)
                    data["date"] = date_str
                    historical.append(data)
            except Exception as e:
                print(f"加载历史数据失败 {filepath}: {e}")
    
    return historical


# ─────────────────────────────────────────────────────────────────────
# 报告生成
# ─────────────────────────────────────────────────────────────────────

def generate_markdown_report(
    results: dict,
    baselines: dict,
    historical: list[dict],
    output_path: str,
) -> str:
    """生成Markdown格式报告"""
    
    timestamp = results.get("timestamp", time.strftime("%Y-%m-%d %H:%M:%S"))
    test_results = results.get("results", [])
    
    # 计算汇总统计
    total_requests = sum(r.get("total_requests", 0) for r in test_results)
    total_successful = sum(r.get("successful_requests", 0) for r in test_results)
    total_failed = sum(r.get("failed_requests", 0) for r in test_results)
    overall_error_rate = (total_failed / total_requests * 100) if total_requests > 0 else 0
    
    avg_qps = sum(r.get("requests_per_second", 0) for r in test_results) / len(test_results) if test_results else 0
    avg_p50 = sum(r.get("p50_latency_ms", 0) for r in test_results) / len(test_results) if test_results else 0
    avg_p90 = sum(r.get("p90_latency_ms", 0) for r in test_results) / len(test_results) if test_results else 0
    avg_p99 = sum(r.get("p99_latency_ms", 0) for r in test_results) / len(test_results) if test_results else 0
    
    # 生成报告内容
    report = f"""# 性能测试报告

**测试时间**: {timestamp}  
**报告生成时间**: {time.strftime("%Y-%m-%d %H:%M:%S")}

---

## 1. 测试概述

### 1.1 测试环境

- **测试工具**: 自定义异步性能测试脚本 + Locust
- **测试场景**: API接口性能测试
- **并发用户数**: 1, 5, 10, 25, 50
- **测试持续时间**: 10秒/场景

### 1.2 测试指标

- **响应时间**: P50/P90/P99（毫秒）
- **吞吐量**: QPS（每秒请求数）
- **错误率**: 失败请求占比（%）
- **并发用户数**: 同时发起请求的用户数

---

## 2. 性能指标汇总

### 2.1 整体统计

| 指标 | 数值 |
|------|------|
| 总请求数 | {total_requests:,} |
| 成功请求数 | {total_successful:,} |
| 失败请求数 | {total_failed:,} |
| 整体错误率 | {overall_error_rate:.2f}% |
| 平均QPS | {avg_qps:.1f} |
| 平均P50响应时间 | {avg_p50:.1f}ms |
| 平均P90响应时间 | {avg_p90:.1f}ms |
| 平均P99响应时间 | {avg_p99:.1f}ms |

### 2.2 各端点详细结果

| 端点名称 | 并发数 | QPS | P50(ms) | P90(ms) | P99(ms) | 错误率(%) |
|---------|--------|-----|---------|---------|---------|----------|
"""
    
    # 添加各端点详细数据
    for result in test_results:
        report += f"| {result['endpoint_name']} | {result['concurrent_users']} | {result['requests_per_second']:.1f} | {result['p50_latency_ms']:.1f} | {result['p90_latency_ms']:.1f} | {result['p99_latency_ms']:.1f} | {result['error_rate']:.2f} |\n"
    
    # 基线对比
    report += """
---

## 3. 性能基线对比

### 3.1 与基线对比

| 端点 | 指标 | 当前值 | 基线值 | 变化 | 状态 |
|------|------|--------|--------|------|------|
"""
    
    regressions = []
    for result in test_results:
        endpoint_key = result.get("endpoint_key")
        baseline = baselines.get(endpoint_key)
        
        if not baseline:
            continue
        
        # P99对比
        p99_current = result.get("p99_latency_ms", 0)
        p99_baseline = baseline.get("p99_ms", 0)
        p99_change = ((p99_current - p99_baseline) / p99_baseline * 100) if p99_baseline > 0 else 0
        p99_status = "⚠️ 回归" if p99_change > 10 else "✓ 正常"
        
        if p99_change > 10:
            regressions.append(result["endpoint_name"])
        
        report += f"| {result['endpoint_name']} | P99(ms) | {p99_current:.1f} | {p99_baseline:.1f} | {p99_change:+.1f}% | {p99_status} |\n"
        
        # QPS对比
        qps_current = result.get("requests_per_second", 0)
        qps_baseline = baseline.get("qps", 0)
        qps_change = ((qps_current - qps_baseline) / qps_baseline * 100) if qps_baseline > 0 else 0
        qps_status = "⚠️ 回归" if qps_change < -10 else "✓ 正常"
        
        if qps_change < -10:
            if result["endpoint_name"] not in regressions:
                regressions.append(result["endpoint_name"])
        
        report += f"| {result['endpoint_name']} | QPS | {qps_current:.1f} | {qps_baseline:.1f} | {qps_change:+.1f}% | {qps_status} |\n"
        
        # 错误率对比
        error_current = result.get("error_rate", 0)
        error_baseline = baseline.get("error_rate", 1.0)
        error_change = error_current - error_baseline
        error_status = "⚠️ 回归" if error_change > error_baseline else "✓ 正常"
        
        report += f"| {result['endpoint_name']} | 错误率(%) | {error_current:.2f} | {error_baseline:.2f} | {error_change:+.2f} | {error_status} |\n"
    
    # 历史趋势
    report += """
---

## 4. 历史趋势对比

### 4.1 最近7天性能趋势

| 日期 | 总请求数 | 平均QPS | 平均P99(ms) | 错误率(%) |
|------|----------|---------|-------------|----------|
"""
    
    for hist in historical[:7]:  # 最近7天
        hist_date = hist.get("date", "未知")
        hist_results = hist.get("results", [])
        hist_total = sum(r.get("total_requests", 0) for r in hist_results)
        hist_avg_qps = sum(r.get("requests_per_second", 0) for r in hist_results) / len(hist_results) if hist_results else 0
        hist_avg_p99 = sum(r.get("p99_latency_ms", 0) for r in hist_results) / len(hist_results) if hist_results else 0
        hist_total_failed = sum(r.get("failed_requests", 0) for r in hist_results)
        hist_error_rate = (hist_total_failed / hist_total * 100) if hist_total > 0 else 0
        
        report += f"| {hist_date} | {hist_total:,} | {hist_avg_qps:.1f} | {hist_avg_p99:.1f} | {hist_error_rate:.2f} |\n"
    
    # 性能瓶颈分析
    report += """
---

## 5. 性能瓶颈分析

### 5.1 识别的瓶颈

"""
    
    # 找出响应时间最长的端点
    if test_results:
        slowest = max(test_results, key=lambda r: r.get("p99_latency_ms", 0))
        report += f"**最慢端点**: {slowest['endpoint_name']}  \n"
        report += f"- P99响应时间: {slowest['p99_latency_ms']:.1f}ms  \n"
        report += f"- 并发用户数: {slowest['concurrent_users']}  \n"
        report += f"- 可能原因: 数据库查询慢、外部服务调用、复杂计算  \n\n"
    
    # 找出错误率最高的端点
    high_error = [r for r in test_results if r.get("error_rate", 0) > 5]
    if high_error:
        report += "**高错误率端点**:\n"
        for r in high_error:
            report += f"- {r['endpoint_name']}: {r['error_rate']:.2f}%  \n"
        report += "\n"
    
    # 找出QPS最低的端点
    if test_results:
        lowest_qps = min(test_results, key=lambda r: r.get("requests_per_second", float("inf")))
        report += f"**最低吞吐量端点**: {lowest_qps['endpoint_name']}  \n"
        report += f"- QPS: {lowest_qps['requests_per_second']:.1f}  \n"
        report += f"- 可能原因: 资源竞争、锁等待、连接池耗尽  \n\n"
    
    # 优化建议
    report += """
---

## 6. 优化建议

### 6.1 短期优化（1-2周）

"""
    
    if regressions:
        report += f"**性能回归端点**: {', '.join(regressions)}  \n"
        report += "- 检查最近的代码变更  \n"
        report += "- 分析慢查询日志  \n"
        report += "- 检查数据库索引  \n\n"
    
    report += """**通用优化建议**:
- 优化数据库查询，添加必要的索引
- 启用缓存（Redis）减少重复查询
- 优化热点接口的响应时间
- 调整连接池配置

### 6.2 中期优化（1-2月）

- 引入异步处理，提升并发能力
- 优化知识库搜索算法
- 实现报告生成任务队列
- 添加性能监控告警

### 6.3 长期优化（3-6月）

- 数据库读写分离
- 引入消息队列处理耗时任务
- 实现分布式缓存
- 微服务拆分

---

## 7. 结论

"""
    
    if regressions:
        report += f"⚠️ **检测到 {len(regressions)} 个性能回归**: {', '.join(regressions)}  \n"
        report += "建议立即分析并修复。  \n\n"
    else:
        report += "✓ **所有端点性能正常**，未发现明显回归。  \n\n"
    
    report += f"""**整体评估**:
- 总请求数: {total_requests:,}
- 平均QPS: {avg_qps:.1f}
- 平均P99响应时间: {avg_p99:.1f}ms
- 整体错误率: {overall_error_rate:.2f}%

"""
    
    if overall_error_rate < 1 and avg_p99 < 500:
        report += "✓ **性能表现良好**，满足生产环境要求。"
    elif overall_error_rate < 5 and avg_p99 < 1000:
        report += "⚠️ **性能表现一般**，建议优化后上线。"
    else:
        report += "❌ **性能表现较差**，需要优化后再上线。"
    
    report += """

---

**报告生成工具**: 审计系统性能测试框架  
**联系方式**: 开发团队
"""
    
    # 保存报告
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(report)
    
    return output_path


# ─────────────────────────────────────────────────────────────────────
# 主入口
# ─────────────────────────────────────────────────────────────────────

def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(description="生成性能测试报告")
    parser.add_argument("--date", default=None, help="测试日期（YYYY-MM-DD）")
    parser.add_argument("--results-path", default=None, help="测试结果文件路径")
    parser.add_argument("--output", default=None, help="报告输出路径")
    parser.add_argument("--output-dir", default=None, help="输出目录")
    parser.add_argument("--baseline-path", default=None, help="基线文件路径")
    parser.add_argument("--history-days", type=int, default=7, help="历史数据天数")
    return parser.parse_args()


def main():
    """主函数"""
    args = parse_args()
    
    # 加载配置
    config = BenchmarkConfig()
    
    # 确定日期
    if args.date:
        date_str = args.date
    else:
        date_str = time.strftime("%Y-%m-%d")
    
    # 确定结果文件路径
    if args.results_path:
        results_path = args.results_path
    else:
        output_dir = args.output_dir or config.output_dir
        results_path = f"{output_dir}/{date_str}-benchmark-results.json"
    
    # 确定报告输出路径
    if args.output:
        report_path = args.output
    else:
        output_dir = args.output_dir or config.output_dir
        report_path = f"{output_dir}/{date_str}-benchmark.md"
    
    # 基线路径
    baseline_path = args.baseline_path or config.baseline_path
    
    print(f"生成性能测试报告")
    print(f"测试结果: {results_path}")
    print(f"报告输出: {report_path}")
    print(f"基线文件: {baseline_path}")
    
    try:
        # 加载测试结果
        results = load_test_results(results_path)
        print(f"✓ 加载测试结果成功")
        
        # 加载基线
        baselines = load_baseline(baseline_path)
        print(f"✓ 加载基线成功")
        
        # 加载历史数据
        output_dir = args.output_dir or config.output_dir
        historical = load_historical_results(output_dir, args.history_days)
        print(f"✓ 加载历史数据成功（{len(historical)}天）")
        
        # 生成报告
        report_path = generate_markdown_report(results, baselines, historical, report_path)
        print(f"✓ 报告生成成功: {report_path}")
        
        return 0
        
    except FileNotFoundError as e:
        print(f"❌ 文件未找到: {e}")
        return 1
    except Exception as e:
        print(f"❌ 生成报告失败: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit_code = main()
    exit(exit_code)
