#!/usr/bin/env python3
"""
集成测试脚本
验证系统各组件是否正常运行
"""

import os
import sys
import time
import requests
from typing import Dict, Any

# 添加项目根目录到Python路径
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

class IntegrationTester:
    """集成测试器"""
    
    def __init__(self):
        self.base_url = "http://localhost:4080"
        self.services = {
            "health": "/health",
            "services": "/services",
            "docs": "/docs",
            "vector_store": "/api/knowledge/vector/health",
            "knowledge_base": "/api/knowledge/health",
            "performance": "/monitoring",
        }
    
    def test_service(self, name: str, endpoint: str) -> Dict[str, Any]:
        """测试单个服务"""
        try:
            response = requests.get(f"{self.base_url}{endpoint}", timeout=10)
            response.raise_for_status()
            
            return {
                "name": name,
                "status": "success",
                "status_code": response.status_code,
                "response": response.json() if response.headers.get("Content-Type") == "application/json" else "OK"
            }
        except Exception as e:
            return {
                "name": name,
                "status": "failed",
                "error": str(e)
            }
    
    def run_all_tests(self) -> Dict[str, Any]:
        """运行所有测试"""
        results = {}
        
        print("=" * 60)
        print("集成测试 - 审计系统服务验证")
        print("=" * 60)
        
        # 检查服务是否启动
        print("\n检查服务状态...")
        for name, endpoint in self.services.items():
            print(f"测试 {name} 服务...")
            result = self.test_service(name, endpoint)
            results[name] = result
            
            if result["status"] == "success":
                print(f"  OK: {name}: 正常")
            else:
                print(f"  FAIL: {name}: 失败 - {result['error']}")
        
        # 测试数据填充
        print("\n测试数据填充...")
        try:
            from app.services.data_population import get_data_population_service
            service = get_data_population_service()
            result = service.populate_vector_store()
            print(f"  ✓ 向量库填充: {result.get('success', 'unknown')}")
            print(f"  填充文档数: {result.get('total_documents', 0)}")
            results["data_population"] = {"status": "success", "result": result}
        except Exception as e:
            print(f"  ✗ 向量库填充: 失败 - {str(e)}")
            results["data_population"] = {"status": "failed", "error": str(e)}
        
        # 测试性能监控
        print("\n测试性能监控...")
        try:
            from app.services.performance_monitor import get_performance_monitor
            monitor = get_performance_monitor()
            metrics = monitor.get_all_metrics()
            print(f"  ✓ 性能监控: 正常")
            print(f"  监控指标数: {len(metrics)}")
            results["performance_monitor"] = {"status": "success", "metrics_count": len(metrics)}
        except Exception as e:
            print(f"  ✗ 性能监控: 失败 - {str(e)}")
            results["performance_monitor"] = {"status": "failed", "error": str(e)}
        
        # 测试数据质量评估
        print("\n测试数据质量评估...")
        try:
            from app.services.data_quality import get_data_quality_service
            import json
            import os
            quality_service = get_data_quality_service()
            # 加载知识库数据
            knowledge_data = {}
            knowledge_file = "app/data/knowledge_index.json"
            if os.path.exists(knowledge_file):
                with open(knowledge_file, "r", encoding="utf-8") as f:
                    knowledge_data = json.load(f)
            quality = quality_service.assess_overall_data_quality(knowledge_data)
            print(f"  ✓ 数据质量评估: 正常")
            print(f"  整体质量分数: {quality.get('overall_score', 0):.2f}")
            results["data_quality"] = {"status": "success", "score": quality.get('overall_score', 0)}
        except Exception as e:
            print(f"  ✗ 数据质量评估: 失败 - {str(e)}")
            results["data_quality"] = {"status": "failed", "error": str(e)}
        
        # 测试流程自动化
        print("\n测试流程自动化...")
        try:
            from app.services.pipeline_manager import get_pipeline_manager
            manager = get_pipeline_manager()
            pipelines = manager.list_pipelines()
            print(f"  ✓ 流程管理: 正常")
            print(f"  管道数量: {len(pipelines.get('pipelines', []))}")
            results["pipeline_automation"] = {"status": "success", "pipeline_count": len(pipelines.get('pipelines', []))}
        except Exception as e:
            print(f"  ✗ 流程管理: 失败 - {str(e)}")
            results["pipeline_automation"] = {"status": "failed", "error": str(e)}
        
        # 测试数据更新
        print("\n测试数据更新...")
        try:
            from app.services.data_updater import get_data_updater
            updater = get_data_updater()
            # 测试增量更新，使用空数据
            update_result = updater.incremental_update({})
            print(f"  ✓ 数据更新: 正常")
            print(f"  更新状态: {update_result.get('success', 'unknown')}")
            results["data_update"] = {"status": "success", "result": update_result}
        except Exception as e:
            print(f"  ✗ 数据更新: 失败 - {str(e)}")
            results["data_update"] = {"status": "failed", "error": str(e)}
        
        # 生成测试报告
        print("\n" + "=" * 60)
        print("测试报告")
        print("=" * 60)
        
        success_count = sum(1 for r in results.values() if r.get("status") == "success")
        total_count = len(results)
        success_rate = (success_count / total_count) * 100
        
        print(f"\n总测试项: {total_count}")
        print(f"成功项: {success_count}")
        print(f"失败项: {total_count - success_count}")
        print(f"成功率: {success_rate:.1f}%")
        
        if success_rate >= 90:
            print("\n[成功] 系统集成测试通过！")
        elif success_rate >= 70:
            print("\n[警告] 系统集成测试基本通过，存在部分问题需要解决")
        else:
            print("\n[失败] 系统集成测试失败，需要修复问题")
        
        return {
            "summary": {
                "total": total_count,
                "success": success_count,
                "failure": total_count - success_count,
                "success_rate": success_rate
            },
            "details": results
        }

if __name__ == "__main__":
    print("启动集成测试...")
    print("请确保服务已启动在 http://localhost:4080")
    print("等待3秒后开始测试...")
    time.sleep(3)
    
    tester = IntegrationTester()
    results = tester.run_all_tests()
    
    # 保存测试结果
    import json
    with open("integration_test_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    
    print("\n测试结果已保存到 integration_test_results.json")
