"""
审计系统性能测试脚本（修复版�?修复向量模型和混合搜索测试问题，增加性能监控
"""

import asyncio
import time
import sys
from pathlib import Path
from typing import Dict, List, Any
import statistics

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))


class EnhancedPerformanceTest:
    """增强性能测试"""
    
    def __init__(self):
        self.results = {}
    
    def test_audit_rules_database(self):
        """测试法规库性能"""
        print("\n" + "="*60)
        print("测试法规库性能")
        print("="*60)
        
        times = []
        
        try:
            from app.services.audit_rules_database import AuditRulesDatabase
            from app.core.performance_monitor import performance_monitor
            
            # 初始�?            start = time.time()
            rules_db = AuditRulesDatabase()
            init_time = time.time() - start
            print(f"初始化耗时: {init_time:.3f}s")
            print(f"加载规则�? {len(rules_db.rules_db)}")
            
            # 测试类别查询
            print("\n测试类别查询:")
            categories = ["fixed_assets", "budget_execution", "special_funds", "government_procurement"]
            
            for category in categories:
                start = time.time()
                results = rules_db.get_rules_by_category(category)
                elapsed = time.time() - start
                times.append(elapsed)
                print(f"  类别 '{category}': {elapsed:.3f}s, 结果�? {len(results)}")
            
            # 测试关键词搜�?            print("\n测试关键词搜�?")
            keywords = ["预算执行", "固定资产", "专项资金", "政府采购", "三公经费"]
            
            for keyword in keywords:
                start = time.time()
                results = rules_db.search_rules(keyword=keyword)
                elapsed = time.time() - start
                times.append(elapsed)
                print(f"  关键�?'{keyword}': {elapsed:.3f}s, 结果�? {len(results)}")
            
            # 测试严重程度筛�?            print("\n测试严重程度筛�?")
            severities = ["重大", "重要", "一�?]
            
            for severity in severities:
                start = time.time()
                results = rules_db.search_rules(severity=severity)
                elapsed = time.time() - start
                times.append(elapsed)
                print(f"  严重程度 '{severity}': {elapsed:.3f}s, 结果�? {len(results)}")
            
            self.results["法规�?] = {
                "times": times,
                "avg": statistics.mean(times),
                "min": min(times),
                "max": max(times),
                "success": True
            }
            
        except Exception as e:
            print(f"测试失败: {e}")
            import traceback
            traceback.print_exc()
            self.results["法规�?] = {"success": False, "error": str(e)}
    
    def test_knowledge_graph(self):
        """测试知识图谱性能"""
        print("\n" + "="*60)
        print("测试知识图谱性能")
        print("="*60)
        
        times = []
        
        try:
            from app.services.knowledge_graph import KnowledgeGraph, KnowledgeGraphQueryEngine
            
            # 初始�?            start = time.time()
            kg = KnowledgeGraph()
            query_engine = KnowledgeGraphQueryEngine(kg)
            init_time = time.time() - start
            print(f"初始化耗时: {init_time:.3f}s")
            
            # 测试实体查询
            print("\n测试实体查询:")
            entities = ["财政局", "审计局", "局�?, "会计", "审计�?, "专项资金", "挪用"]
            
            for entity_name in entities:
                start = time.time()
                entities_found = query_engine.find_entity_by_name(entity_name)
                elapsed = time.time() - start
                times.append(elapsed)
                print(f"  实体 '{entity_name}': {elapsed:.3f}s, 找到: {len(entities_found)}�?)
            
            # 测试关系查询
            print("\n测试关系查询:")
            relations = [
                ("财政局", "审计局"),
                ("局�?, "财政局"),
                ("会计", "审计�?),
                ("专项资金", "挪用")
            ]
            
            for source, target in relations:
                start = time.time()
                relations_found = query_engine.find_relations(source, target)
                elapsed = time.time() - start
                times.append(elapsed)
                print(f"  关系 '{source}' -> '{target}': {elapsed:.3f}s, 找到: {len(relations_found)}�?)
            
            # 测试路径查找
            print("\n测试路径查找:")
            paths = [
                ("财政局", "审计局", 3),
                ("局�?, "会计", 4)
            ]
            
            for source, target, max_depth in paths:
                start = time.time()
                path_found = query_engine.find_path(source, target, max_depth=max_depth)
                elapsed = time.time() - start
                times.append(elapsed)
                print(f"  路径 '{source}' -> '{target}': {elapsed:.3f}s, 找到: {len(path_found)}�?)
            
            self.results["知识图谱"] = {
                "times": times,
                "avg": statistics.mean(times),
                "min": min(times),
                "max": max(times),
                "success": True
            }
            
        except Exception as e:
            print(f"测试失败: {e}")
            import traceback
            traceback.print_exc()
            self.results["知识图谱"] = {"success": False, "error": str(e)}
    
    def test_llm_manager(self):
        """测试大模型管理器"""
        print("\n" + "="*60)
        print("测试大模型管理器")
        print("="*60)
        
        times = []
        
        try:
            from app.services.llm import llm_manager
            
            # 列出可用模型
            print("\n可用模型:")
            models = llm_manager.list_models()
            for model in models:
                print(f"  - {model}")
            
            if not models:
                print("  未配置任何模�?)
                self.results["大模�?] = {"success": False, "error": "未配置模�?}
                return
            
            # 测试第一个可用模�?            test_model = models[0]
            print(f"\n测试模型: {test_model}")
            
            # 测试对话
            print("\n测试对话功能:")
            test_prompts = [
                "什么是预算执行审计�?,
                "如何识别虚列支出�?,
                "审计报告应包含哪些内容？"
            ]
            
            for prompt in test_prompts:
                try:
                    start = time.time()
                    response = llm_manager.chat(test_model, [{"role": "user", "content": prompt}])
                    elapsed = time.time() - start
                    times.append(elapsed)
                    print(f"  提问: '{prompt[:20]}...' - {elapsed:.3f}s, 响应长度: {len(response)}")
                except Exception as e:
                    print(f"  提问失败: {str(e)[:50]}")
                    times.append(0)
            
            # 测试嵌入向量
            print("\n测试嵌入向量:")
            test_texts = ["审计程序", "违规行为", "内部控制"]
            
            for text in test_texts:
                try:
                    start = time.time()
                    embedding = llm_manager.embed(test_model, text)
                    elapsed = time.time() - start
                    times.append(elapsed)
                    print(f"  文本: '{text}' - {elapsed:.3f}s, 向量维度: {len(embedding)}")
                except Exception as e:
                    print(f"  嵌入失败: {str(e)[:50]}")
                    times.append(0)
            
            self.results["大模�?] = {
                "times": times,
                "avg": statistics.mean([t for t in times if t > 0]) if any(t > 0 for t in times) else 0,
                "min": min([t for t in times if t > 0]) if any(t > 0 for t in times) else 0,
                "max": max(times),
                "success": True
            }
            
        except Exception as e:
            print(f"测试失败: {e}")
            import traceback
            traceback.print_exc()
            self.results["大模�?] = {"success": False, "error": str(e)}
    
    def test_vector_model(self):
        """测试向量模型（修复版�?""
        print("\n" + "="*60)
        print("测试向量模型性能")
        print("="*60)
        
        times = []
        
        try:
            # 使用具体的实现类而不是抽象类
            from app.services.vector_model import OllamaEmbedModel, SentenceTransformersModel
            
            # 尝试使用Ollama嵌入模型
            print("初始化Ollama嵌入模型...")
            try:
                start = time.time()
                vector_model = OllamaEmbedModel(model_name="qwen2.5:7b")
                init_time = time.time() - start
                print(f"初始化耗时: {init_time:.3f}s")
                model_type = "Ollama"
            except Exception as e:
                print(f"Ollama模型初始化失�? {e}")
                print("尝试使用SentenceTransformers模型...")
                try:
                    start = time.time()
                    vector_model = SentenceTransformersModel()
                    init_time = time.time() - start
                    print(f"初始化耗时: {init_time:.3f}s")
                    model_type = "SentenceTransformers"
                except Exception as e2:
                    print(f"SentenceTransformers模型初始化失�? {e2}")
                    raise Exception("无法初始化任何向量模�?)
            
            print(f"使用模型: {model_type}")
            print(f"向量维度: {vector_model.get_dimension()}")
            
            # 测试嵌入向量生成
            print("\n测试嵌入向量生成:")
            test_texts = [
                "预算执行审计的重点是检查预算编制、执行和调整的合规�?,
                "固定资产审计应关注资产购置、使用、处置的全过�?,
                "专项资金审计要重点检查资金使用的合规性和效益�?
            ]
            
            for text in test_texts:
                start = time.time()
                embedding = vector_model.embed(text)
                elapsed = time.time() - start
                times.append(elapsed)
                print(f"  文本长度 {len(text)}: {elapsed:.3f}s, 向量维度: {len(embedding)}")
            
            # 测试批量嵌入
            print("\n测试批量嵌入:")
            start = time.time()
            embeddings = vector_model.batch_embed(test_texts)
            elapsed = time.time() - start
            times.append(elapsed)
            print(f"  批量嵌入 {len(test_texts)} 个文�? {elapsed:.3f}s")
            
            self.results["向量模型"] = {
                "times": times,
                "avg": statistics.mean(times),
                "min": min(times),
                "max": max(times),
                "success": True
            }
            
        except Exception as e:
            print(f"测试失败: {e}")
            import traceback
            traceback.print_exc()
            self.results["向量模型"] = {"success": False, "error": str(e)}
    
    def test_hybrid_search(self):
        """测试混合搜索（修复版�?""
        print("\n" + "="*60)
        print("测试混合搜索性能")
        print("="*60)
        
        times = []
        
        try:
            from app.services.hybrid_search import HybridSearcher
            
            # 初始化混合搜索器
            print("初始化混合搜索器...")
            start = time.time()
            searcher = HybridSearcher(
                vector_weight=0.6,
                bm25_weight=0.4,
                enable_rerank=True
            )
            init_time = time.time() - start
            print(f"初始化耗时: {init_time:.3f}s")
            
            # 准备测试文档
            print("\n准备测试文档...")
            documents = [
                {
                    "id": "doc1",
                    "title": "预算执行审计",
                    "content": "预算执行审计是对预算编制、执行、调整和决算全过程进行的审计监督"
                },
                {
                    "id": "doc2",
                    "title": "固定资产审计",
                    "content": "固定资产审计是对固定资产的购置、使用、保管、处置等环节进行的审�?
                },
                {
                    "id": "doc3",
                    "title": "专项资金审计",
                    "content": "专项资金审计是对专项资金的管理、使用、效益情况进行的审计监督"
                },
                {
                    "id": "doc4",
                    "title": "政府采购审计",
                    "content": "政府采购审计是对政府采购活动的合规性、效益性进行的审计监督"
                },
                {
                    "id": "doc5",
                    "title": "三公经费审计",
                    "content": "三公经费审计是对因公出国、公务用车、公务接待经费的审计监督"
                }
            ]
            print(f"准备文档�? {len(documents)}")
            
            # 测试搜索
            print("\n测试搜索功能:")
            test_queries = [
                "预算执行审计",
                "固定资产管理违规",
                "专项资金挪用",
                "政府采购程序",
                "三公经费超标"
            ]
            
            # 定义异步测试函数
            async def test_search_async():
                local_times = []
                for query in test_queries:
                    start = time.time()
                    # 正确调用search方法，传入documents参数
                    results = await searcher.search(query, documents, top_k=3)
                    elapsed = time.time() - start
                    local_times.append(elapsed)
                    print(f"  查询 '{query}': {elapsed:.3f}s, 结果�? {len(results)}")
                    
                    # 显示结果详情
                    if results:
                        for i, result in enumerate(results[:2], 1):
                            print(f"    [{i}] {result.get('title', 'N/A')} (分数: {result.get('hybrid_score', 0):.4f})")
                return local_times
            
            # 运行异步测试
            times = asyncio.run(test_search_async())
            
            self.results["混合搜索"] = {
                "times": times,
                "avg": statistics.mean(times),
                "min": min(times),
                "max": max(times),
                "success": True
            }
            
        except Exception as e:
            print(f"测试失败: {e}")
            import traceback
            traceback.print_exc()
            self.results["混合搜索"] = {"success": False, "error": str(e)}
    
    def test_performance_monitor(self):
        """测试性能监控功能"""
        print("\n" + "="*60)
        print("测试性能监控功能")
        print("="*60)
        
        try:
            from app.core.performance_monitor import (
                performance_monitor,
                performance_collector,
                monitor_cache,
                get_performance_stats
            )
            
            print("测试性能监控装饰�?..")
            
            # 定义测试函数
            @performance_monitor("test_operation")
            def test_function(duration: float):
                time.sleep(duration)
                return "success"
            
            @performance_monitor("test_async_operation")
            async def test_async_function(duration: float):
                await asyncio.sleep(duration)
                return "async_success"
            
            @monitor_cache("test_cache")
            def test_cache_function(key: str):
                # 模拟缓存查询
                cache = {"key1": "value1", "key2": "value2"}
                return cache.get(key)
            
            # 测试同步函数监控
            print("\n测试同步函数监控:")
            for i in range(3):
                result = test_function(0.1)
                print(f"  调用 {i+1}: {result}")
            
            # 测试异步函数监控
            print("\n测试异步函数监控:")
            async def run_async_test():
                for i in range(3):
                    result = await test_async_function(0.1)
                    print(f"  调用 {i+1}: {result}")
            
            asyncio.run(run_async_test())
            
            # 测试缓存监控
            print("\n测试缓存监控:")
            test_cache_function("key1")  # 命中
            test_cache_function("key2")  # 命中
            test_cache_function("key3")  # 未命�?            test_cache_function("key4")  # 未命�?            
            # 获取统计信息
            print("\n性能统计信息:")
            stats = get_performance_stats()
            
            # 显示操作统计
            print("\n操作统计:")
            for op, op_stats in stats.get("operations", {}).items():
                print(f"  {op}:")
                print(f"    调用次数: {op_stats['count']}")
                print(f"    平均耗时: {op_stats['avg_duration']:.3f}s")
                print(f"    成功�? {op_stats['success_rate']:.1f}%")
            
            # 显示缓存统计
            print("\n缓存统计:")
            for cache, cache_stats in stats.get("caches", {}).items():
                print(f"  {cache}:")
                print(f"    命中次数: {cache_stats['hits']}")
                print(f"    未命中次�? {cache_stats['misses']}")
                print(f"    命中�? {cache_stats['hit_rate']:.1f}%")
            
            self.results["性能监控"] = {"success": True}
            
        except Exception as e:
            print(f"测试失败: {e}")
            import traceback
            traceback.print_exc()
            self.results["性能监控"] = {"success": False, "error": str(e)}
    
    def generate_report(self):
        """生成测试报告"""
        print("\n" + "="*80)
        print("性能测试报告")
        print("="*80)
        
        # 总体统计
        success_count = sum(1 for r in self.results.values() if r.get("success", False))
        total_count = len(self.results)
        
        print(f"\n总体统计:")
        print(f"  测试模块�? {total_count}")
        print(f"  成功模块�? {success_count}")
        print(f"  失败模块�? {total_count - success_count}")
        print(f"  成功�? {success_count/total_count*100:.1f}%")
        
        # 各模块详�?        print("\n各模块性能详情:")
        print("-"*80)
        
        for name, result in self.results.items():
            print(f"\n【{name}�?)
            
            if not result.get("success", False):
                print(f"  状�? 失败")
                print(f"  错误: {result.get('error', 'Unknown')[:100]}")
                continue
            
            if "times" not in result:
                print(f"  状�? 成功")
                continue
            
            print(f"  状�? 成功")
            print(f"  平均耗时: {result['avg']:.3f}s")
            print(f"  最小耗时: {result['min']:.3f}s")
            print(f"  最大耗时: {result['max']:.3f}s")
            print(f"  测试次数: {len(result['times'])}")
            
            # 性能评级
            avg = result['avg']
            if avg < 0.1:
                grade = "优秀"
            elif avg < 0.5:
                grade = "良好"
            elif avg < 1.0:
                grade = "一�?
            elif avg < 2.0:
                grade = "较差"
            else:
                grade = "�?
            
            print(f"  性能评级: {grade}")
        
        # 性能瓶颈分析
        print("\n" + "="*80)
        print("性能瓶颈分析")
        print("="*80)
        
        bottlenecks = []
        
        for name, result in self.results.items():
            if not result.get("success", False) or "times" not in result:
                continue
            
            avg = result['avg']
            max_time = result['max']
            
            if avg > 1.0:
                bottlenecks.append({
                    "name": name,
                    "avg": avg,
                    "max": max_time,
                    "issue": "平均响应时间过长",
                    "suggestion": "需要优化查询算法或增加缓存"
                })
            elif max_time > 5.0:
                bottlenecks.append({
                    "name": name,
                    "avg": avg,
                    "max": max_time,
                    "issue": "最大响应时间过�?,
                    "suggestion": "存在个别慢查询，需要优�?
                })
        
        if bottlenecks:
            print("\n发现以下性能瓶颈:")
            for i, bn in enumerate(bottlenecks, 1):
                print(f"\n{i}. {bn['name']}")
                print(f"   问题: {bn['issue']}")
                print(f"   平均耗时: {bn['avg']:.3f}s")
                print(f"   最大耗时: {bn['max']:.3f}s")
                print(f"   建议: {bn['suggestion']}")
        else:
            print("\n未发现明显性能瓶颈，系统性能良好�?)
        
        print("\n" + "="*80)
    
    def run_all_tests(self):
        """运行所有测�?""
        print("\n" + "="*80)
        print("审计系统性能测试（增强版�?)
        print("="*80)
        print(f"测试时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"测试环境: {sys.platform}")
        
        # 执行测试
        self.test_audit_rules_database()
        self.test_knowledge_graph()
        self.test_llm_manager()
        self.test_vector_model()
        self.test_hybrid_search()
        self.test_performance_monitor()
        
        # 生成报告
        self.generate_report()
        
        # 导出性能指标
        try:
            from app.core.performance_monitor import export_performance_metrics
            export_path = Path(__file__).parent / "performance_metrics.json"
            export_performance_metrics(str(export_path))
            print(f"\n性能指标已导出到: {export_path}")
        except Exception as e:
            print(f"\n导出性能指标失败: {e}")


def main():
    """主函�?""
    tester = EnhancedPerformanceTest()
    tester.run_all_tests()


if __name__ == "__main__":
    main()
