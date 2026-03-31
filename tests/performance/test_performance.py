"""
性能测试套件
测试API响应时间、并发能力、向量检索性能
"""

import asyncio
import time
import statistics
from typing import List, Dict, Any
import httpx
from loguru import logger


class PerformanceTest:
    """性能测试类"""
    
    def __init__(self, base_url: str = "http://localhost:4080"):
        self.base_url = base_url
        self.results: Dict[str, Any] = {}
    
    async def test_api_response_time(self, endpoint: str, iterations: int = 100) -> Dict[str, float]:
        """
        测试API响应时间
        
        Args:
            endpoint: API端点
            iterations: 测试次数
        
        Returns:
            响应时间统计
        """
        logger.info(f"测试API响应时间: {endpoint}, 迭代次数: {iterations}")
        
        response_times = []
        async with httpx.AsyncClient(timeout=30.0) as client:
            for i in range(iterations):
                start_time = time.time()
                try:
                    response = await client.get(f"{self.base_url}{endpoint}")
                    end_time = time.time()
                    response_time = (end_time - start_time) * 1000  # 转换为毫秒
                    response_times.append(response_time)
                except Exception as e:
                    logger.error(f"请求失败: {e}")
        
        if not response_times:
            return {"error": "所有请求失败"}
        
        return {
            "endpoint": endpoint,
            "iterations": len(response_times),
            "mean": statistics.mean(response_times),
            "median": statistics.median(response_times),
            "stdev": statistics.stdev(response_times) if len(response_times) > 1 else 0,
            "min": min(response_times),
            "max": max(response_times),
            "p95": sorted(response_times)[int(len(response_times) * 0.95)] if response_times else 0,
            "p99": sorted(response_times)[int(len(response_times) * 0.99)] if response_times else 0,
        }
    
    async def test_concurrent_requests(self, endpoint: str, concurrent_users: int = 10) -> Dict[str, Any]:
        """
        测试并发请求能力
        
        Args:
            endpoint: API端点
            concurrent_users: 并发用户数
        
        Returns:
            并发测试结果
        """
        logger.info(f"测试并发能力: {endpoint}, 并发用户数: {concurrent_users}")
        
        async def make_request(client: httpx.AsyncClient) -> float:
            start_time = time.time()
            try:
                response = await client.get(f"{self.base_url}{endpoint}")
                end_time = time.time()
                return (end_time - start_time) * 1000
            except Exception:
                return -1
        
        start_time = time.time()
        async with httpx.AsyncClient(timeout=30.0) as client:
            tasks = [make_request(client) for _ in range(concurrent_users)]
            response_times = await asyncio.gather(*tasks)
        end_time = time.time()
        
        total_time = (end_time - start_time) * 1000
        successful_requests = [rt for rt in response_times if rt > 0]
        
        return {
            "endpoint": endpoint,
            "concurrent_users": concurrent_users,
            "total_time_ms": total_time,
            "successful_requests": len(successful_requests),
            "failed_requests": len(response_times) - len(successful_requests),
            "requests_per_second": len(successful_requests) / (total_time / 1000) if total_time > 0 else 0,
            "avg_response_time": statistics.mean(successful_requests) if successful_requests else 0,
        }
    
    async def test_vector_search_performance(self, query: str = "审计问题", iterations: int = 50) -> Dict[str, Any]:
        """
        测试向量检索性能
        
        Args:
            query: 搜索查询
            iterations: 测试次数
        
        Returns:
            检索性能结果
        """
        logger.info(f"测试向量检索性能: 查询='{query}', 迭代次数: {iterations}")
        
        response_times = []
        async with httpx.AsyncClient(timeout=30.0) as client:
            for i in range(iterations):
                start_time = time.time()
                try:
                    response = await client.post(
                        f"{self.base_url}/api/v1/knowledge/search",
                        json={"query": query, "top_k": 10}
                    )
                    end_time = time.time()
                    response_time = (end_time - start_time) * 1000
                    response_times.append(response_time)
                except Exception as e:
                    logger.error(f"向量检索失败: {e}")
        
        if not response_times:
            return {"error": "所有检索失败"}
        
        return {
            "query": query,
            "iterations": len(response_times),
            "mean": statistics.mean(response_times),
            "median": statistics.median(response_times),
            "p95": sorted(response_times)[int(len(response_times) * 0.95)] if response_times else 0,
        }
    
    async def run_all_tests(self) -> Dict[str, Any]:
        """运行所有性能测试"""
        logger.info("开始运行所有性能测试...")
        
        # 测试关键API端点
        endpoints = [
            "/api/v1/dashboard/widgets/kpi-cards",
            "/api/v1/audit/projects",
            "/api/v1/document/list",
            "/api/v1/settings/profile",
        ]
        
        # API响应时间测试
        api_results = {}
        for endpoint in endpoints:
            result = await self.test_api_response_time(endpoint, iterations=50)
            api_results[endpoint] = result
        
        # 并发测试
        concurrent_results = {}
        for endpoint in endpoints[:2]:  # 只测试前两个端点
            result = await self.test_concurrent_requests(endpoint, concurrent_users=20)
            concurrent_results[endpoint] = result
        
        # 向量检索测试
        vector_result = await self.test_vector_search_performance(iterations=30)
        
        self.results = {
            "api_response_time": api_results,
            "concurrent_performance": concurrent_results,
            "vector_search": vector_result,
            "test_time": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        
        return self.results
    
    def generate_report(self) -> str:
        """生成性能测试报告"""
        if not self.results:
            return "未执行测试"
        
        report = []
        report.append("=" * 60)
        report.append("性能测试报告")
        report.append("=" * 60)
        report.append(f"测试时间: {self.results['test_time']}")
        report.append("")
        
        # API响应时间报告
        report.append("1. API响应时间测试")
        report.append("-" * 60)
        for endpoint, result in self.results["api_response_time"].items():
            if "error" in result:
                report.append(f"  {endpoint}: {result['error']}")
            else:
                report.append(f"  {endpoint}:")
                report.append(f"    平均: {result['mean']:.2f}ms")
                report.append(f"    中位数: {result['median']:.2f}ms")
                report.append(f"    P95: {result['p95']:.2f}ms")
                report.append(f"    P99: {result['p99']:.2f}ms")
        report.append("")
        
        # 并发性能报告
        report.append("2. 并发性能测试")
        report.append("-" * 60)
        for endpoint, result in self.results["concurrent_performance"].items():
            report.append(f"  {endpoint}:")
            report.append(f"    并发用户: {result['concurrent_users']}")
            report.append(f"    成功请求: {result['successful_requests']}")
            report.append(f"    失败请求: {result['failed_requests']}")
            report.append(f"    吞吐量: {result['requests_per_second']:.2f} req/s")
        report.append("")
        
        # 向量检索报告
        report.append("3. 向量检索性能测试")
        report.append("-" * 60)
        vector_result = self.results["vector_search"]
        if "error" in vector_result:
            report.append(f"  {vector_result['error']}")
        else:
            report.append(f"  查询: {vector_result['query']}")
            report.append(f"  平均: {vector_result['mean']:.2f}ms")
            report.append(f"  中位数: {vector_result['median']:.2f}ms")
            report.append(f"  P95: {vector_result['p95']:.2f}ms")
        
        report.append("=" * 60)
        
        return "\n".join(report)


async def main():
    """主函数"""
    tester = PerformanceTest()
    
    # 运行所有测试
    results = await tester.run_all_tests()
    
    # 生成报告
    report = tester.generate_report()
    print(report)
    
    # 保存结果
    import json
    with open("performance_test_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    
    logger.info("性能测试完成,结果已保存到 performance_test_results.json")


if __name__ == "__main__":
    asyncio.run(main())
