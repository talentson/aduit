"""
审计系统性能简化测试脚�?直接测试各模块的核心功能
"""

import asyncio
import time
import sys
from pathlib import Path
from typing import Dict, List, Any
import statistics

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))


class SimplePerformanceTest:
    """简化性能测试"""
    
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
            self.results["大模�?] = {"success": False, "error": str(e)}
    
    def test_vector_model(self):
        """测试向量模型"""
        print("\n" + "="*60)
        print("测试向量模型性能")
        print("="*60)
        
        times = []
        
        try:
            from app.services.vector_model import VectorModel
            
            # 初始�?            print("初始化向量模�?..")
            start = time.time()
            vector_model = VectorModel()
            init_time = time.time() - start
            print(f"初始化耗时: {init_time:.3f}s")
            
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
            
            # 测试相似度计�?            print("\n测试相似度计�?")
            start = time.time()
            similarity = vector_model.compute_similarity(test_texts[0], test_texts[1])
            elapsed = time.time() - start
            times.append(elapsed)
            print(f"  相似度计�? {elapsed:.3f}s, 相似�? {similarity:.4f}")
            
            self.results["向量模型"] = {
                "times": times,
                "avg": statistics.mean(times),
                "min": min(times),
                "max": max(times),
                "success": True
            }
            
        except Exception as e:
            print(f"测试失败: {e}")
            self.results["向量模型"] = {"success": False, "error": str(e)}
    
    def test_hybrid_search(self):
        """测试混合搜索"""
        print("\n" + "="*60)
        print("测试混合搜索性能")
        print("="*60)
        
        times = []
        
        try:
            from app.services.hybrid_search import create_hybrid_searcher
            
            # 初始�?            print("初始化混合搜索器...")
            start = time.time()
            searcher = create_hybrid_searcher()
            init_time = time.time() - start
            print(f"初始化耗时: {init_time:.3f}s")
            
            # 测试搜索
            print("\n测试搜索功能:")
            test_queries = [
                "预算执行审计",
                "固定资产管理违规",
                "专项资金挪用",
                "政府采购程序",
                "三公经费超标"
            ]
            
            for query in test_queries:
                start = time.time()
                results = searcher.search(query, top_k=5)
                elapsed = time.time() - start
                times.append(elapsed)
                print(f"  查询 '{query}': {elapsed:.3f}s, 结果�? {len(results)}")
            
            self.results["混合搜索"] = {
                "times": times,
                "avg": statistics.mean(times),
                "min": min(times),
                "max": max(times),
                "success": True
            }
            
        except Exception as e:
            print(f"测试失败: {e}")
            self.results["混合搜索"] = {"success": False, "error": str(e)}
    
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
            if not result.get("success", False):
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
        
        # 优化建议
        print("\n" + "="*80)
        print("优化建议")
        print("="*80)
        
        suggestions = []
        
        # 基于测试结果给出建议
        if "法规�? in self.results and self.results["法规�?].get("success"):
            if self.results["法规�?]["avg"] > 0.1:
                suggestions.append("法规库优�?")
                suggestions.append("  - 考虑使用更高效的索引结构")
                suggestions.append("  - 增加查询结果缓存")
        
        if "知识图谱" in self.results and self.results["知识图谱"].get("success"):
            if self.results["知识图谱"]["avg"] > 0.5:
                suggestions.append("知识图谱优化:")
                suggestions.append("  - 使用Neo4j等专业图数据�?)
                suggestions.append("  - 优化实体和关系的索引")
                suggestions.append("  - 使用更高效的图算�?)
        
        if "大模�? in self.results and self.results["大模�?].get("success"):
            if self.results["大模�?]["avg"] > 3.0:
                suggestions.append("大模型优�?")
                suggestions.append("  - 增加响应缓存")
                suggestions.append("  - 使用流式输出提升体验")
                suggestions.append("  - 考虑模型量化减少推理时间")
        
        if "向量模型" in self.results and self.results["向量模型"].get("success"):
            if self.results["向量模型"]["avg"] > 0.5:
                suggestions.append("向量模型优化:")
                suggestions.append("  - 使用GPU加速嵌入计�?)
                suggestions.append("  - 增加嵌入向量缓存")
                suggestions.append("  - 考虑使用更轻量的模型")
        
        if suggestions:
            for suggestion in suggestions:
                print(suggestion)
        else:
            print("\n系统性能良好，建�?")
            print("  1. 定期监控性能指标")
            print("  2. 建立性能基线")
            print("  3. 在负载增加时考虑水平扩展")
        
        print("\n" + "="*80)
    
    def run_all_tests(self):
        """运行所有测�?""
        print("\n" + "="*80)
        print("审计系统性能测试")
        print("="*80)
        print(f"测试时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"测试环境: {sys.platform}")
        
        # 执行测试
        self.test_audit_rules_database()
        self.test_knowledge_graph()
        self.test_llm_manager()
        self.test_vector_model()
        self.test_hybrid_search()
        
        # 生成报告
        self.generate_report()


def main():
    """主函�?""
    tester = SimplePerformanceTest()
    tester.run_all_tests()


if __name__ == "__main__":
    main()
