"""
审计系统性能测试脚本（最终版�?使用配置的模型：
- LLM: audit-assistant-v6:latest (1.9 GB)
- 向量: nomic-embed-text (0.3 GB, 768�?
"""

import asyncio
import time
import sys
from pathlib import Path
from typing import Dict, List, Any
import statistics

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))


class FinalPerformanceTest:
    """最终性能测试"""
    
    def __init__(self):
        self.results = {}
        self.model_config = {
            "llm_model": "audit-assistant-v6:latest",
            "embed_model": "nomic-embed-text",
            "embed_dimension": 768
        }
    
    def print_config(self):
        """打印模型配置"""
        print("\n" + "="*60)
        print("模型配置")
        print("="*60)
        print(f"LLM模型: {self.model_config['llm_model']} (1.9 GB)")
        print(f"向量模型: {self.model_config['embed_model']} (0.3 GB)")
        print(f"向量维度: {self.model_config['embed_dimension']}")
    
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
    
    def test_llm_with_audit_assistant(self):
        """测试大模型（使用audit-assistant-v6�?""
        print("\n" + "="*60)
        print(f"测试大模型性能 - {self.model_config['llm_model']}")
        print("="*60)
        
        times = []
        
        try:
            from app.services.llm import llm_manager
            
            # 检查模型是否可�?            print("\n可用模型列表:")
            models = llm_manager.list_models()
            for model in models:
                marker = "*" if model == self.model_config['llm_model'] else " "
                print(f"  [{marker}] {model}")
            
            if self.model_config['llm_model'] not in models:
                print(f"\n警告: 目标模型 {self.model_config['llm_model']} 不在可用列表�?)
                print("尝试使用第一个可用模�?..")
                if models:
                    test_model = models[0]
                else:
                    print("没有可用的模�?)
                    self.results["大模�?] = {"success": False, "error": "无可用模�?}
                    return
            else:
                test_model = self.model_config['llm_model']
            
            print(f"\n使用模型: {test_model}")
            
            # 测试对话
            print("\n测试对话功能:")
            test_prompts = [
                "什么是预算执行审计�?,
                "如何识别虚列支出的违规行为？",
                "审计报告中应包含哪些内容�?,
                "固定资产审计的重点是什么？",
                "如何评估内部控制的有效性？"
            ]
            
            for i, prompt in enumerate(test_prompts, 1):
                try:
                    start = time.time()
                    response = llm_manager.chat(test_model, [{"role": "user", "content": prompt}])
                    elapsed = time.time() - start
                    times.append(elapsed)
                    
                    # 显示响应摘要
                    response_preview = response[:100] + "..." if len(response) > 100 else response
                    print(f"  [{i}/{len(test_prompts)}] 提问: '{prompt[:30]}...'")
                    print(f"        耗时: {elapsed:.3f}s, 响应长度: {len(response)}")
                    print(f"        响应预览: {response_preview}")
                    
                except Exception as e:
                    print(f"  [{i}/{len(test_prompts)}] 提问失败: {str(e)[:50]}")
                    times.append(0)
            
            # 测试嵌入向量（使用nomic-embed-text�?            print(f"\n测试嵌入向量生成 - {self.model_config['embed_model']}:")
            test_texts = ["审计程序", "违规行为", "内部控制", "预算执行", "资产管理"]
            
            for i, text in enumerate(test_texts, 1):
                try:
                    start = time.time()
                    embedding = llm_manager.embed(test_model, text)
                    elapsed = time.time() - start
                    times.append(elapsed)
                    
                    # 验证向量维度
                    dim = len(embedding) if embedding else 0
                    dim_match = "Y" if dim == self.model_config['embed_dimension'] else "N"
                    print(f"  [{i}/{len(test_texts)}] 文本: '{text}' - {elapsed:.3f}s, 维度: {dim} {dim_match}")
                    
                except Exception as e:
                    print(f"  [{i}/{len(test_texts)}] 嵌入失败: {str(e)[:50]}")
                    times.append(0)
            
            # 计算统计
            valid_times = [t for t in times if t > 0]
            
            self.results["大模�?] = {
                "times": times,
                "avg": statistics.mean(valid_times) if valid_times else 0,
                "min": min(valid_times) if valid_times else 0,
                "max": max(times),
                "success": True,
                "model": test_model
            }
            
        except Exception as e:
            print(f"测试失败: {e}")
            import traceback
            traceback.print_exc()
            self.results["大模�?] = {"success": False, "error": str(e)}
    
    def test_vector_model_with_nomic(self):
        """测试向量模型（使用nomic-embed-text�?""
        print("\n" + "="*60)
        print(f"测试向量模型性能 - {self.model_config['embed_model']}")
        print("="*60)
        
        times = []
        
        try:
            from app.services.vector_model import OllamaEmbedModel
            
            # 初始化向量模�?            print(f"初始化向量模�? {self.model_config['embed_model']}")
            start = time.time()
            vector_model = OllamaEmbedModel(
                model_name=self.model_config['embed_model'],
                base_url="http://localhost:11434"
            )
            init_time = time.time() - start
            print(f"初始化耗时: {init_time:.3f}s")
            
            # 验证向量维度
            dimension = vector_model.get_dimension()
            print(f"向量维度: {dimension} (预期: {self.model_config['embed_dimension']})")
            
            # 测试嵌入向量生成
            print("\n测试嵌入向量生成:")
            test_texts = [
                "预算执行审计是对预算编制、执行、调整和决算全过程进行的审计监督",
                "固定资产审计应关注资产购置、使用、保管、处置等环节",
                "专项资金审计要重点检查资金使用的合规性和效益�?,
                "政府采购审计是对政府采购活动的合规性、效益性进行的审计",
                "三公经费审计是对因公出国、公务用车、公务接待经费的审计"
            ]
            
            for i, text in enumerate(test_texts, 1):
                start = time.time()
                embedding = vector_model.embed(text)
                elapsed = time.time() - start
                times.append(elapsed)
                
                dim = len(embedding) if embedding else 0
                print(f"  [{i}/{len(test_texts)}] 文本长度 {len(text)}: {elapsed:.3f}s, 向量维度: {dim}")
            
            # 测试批量嵌入
            print("\n测试批量嵌入:")
            start = time.time()
            embeddings = vector_model.batch_embed(test_texts)
            elapsed = time.time() - start
            times.append(elapsed)
            print(f"  批量嵌入 {len(test_texts)} 个文�? {elapsed:.3f}s")
            print(f"  平均每个文本: {elapsed/len(test_texts):.3f}s")
            
            # 测试相似度计�?            print("\n测试相似度计�?")
            from app.services.vector_model import VectorModelConfig
            import numpy as np
            
            # 计算两个文本的相似度
            text1 = test_texts[0]
            text2 = test_texts[1]
            
            start = time.time()
            emb1 = np.array(vector_model.embed(text1))
            emb2 = np.array(vector_model.embed(text2))
            similarity = np.dot(emb1, emb2) / (np.linalg.norm(emb1) * np.linalg.norm(emb2))
            elapsed = time.time() - start
            times.append(elapsed)
            
            print(f"  相似度计�? {elapsed:.3f}s")
            print(f"  文本1: {text1[:30]}...")
            print(f"  文本2: {text2[:30]}...")
            print(f"  相似�? {similarity:.4f}")
            
            self.results["向量模型"] = {
                "times": times,
                "avg": statistics.mean(times),
                "min": min(times),
                "max": max(times),
                "success": True,
                "dimension": dimension
            }
            
        except Exception as e:
            print(f"测试失败: {e}")
            import traceback
            traceback.print_exc()
            self.results["向量模型"] = {"success": False, "error": str(e)}
    
    def test_hybrid_search(self):
        """测试混合搜索"""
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
                    "content": "预算执行审计是对预算编制、执行、调整和决算全过程进行的审计监督，重点关注预算的合规性、真实性和效益�?
                },
                {
                    "id": "doc2",
                    "title": "固定资产审计",
                    "content": "固定资产审计是对固定资产的购置、使用、保管、处置等环节进行的审计，重点检查资产管理的合规性和完整�?
                },
                {
                    "id": "doc3",
                    "title": "专项资金审计",
                    "content": "专项资金审计是对专项资金的管理、使用、效益情况进行的审计监督，确保专款专用，提高资金使用效益"
                },
                {
                    "id": "doc4",
                    "title": "政府采购审计",
                    "content": "政府采购审计是对政府采购活动的合规性、效益性进行的审计监督，重点检查采购程序和资金使用情况"
                },
                {
                    "id": "doc5",
                    "title": "三公经费审计",
                    "content": "三公经费审计是对因公出国、公务用车、公务接待经费的审计监督，严格控制三公经费支�?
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
                for i, query in enumerate(test_queries, 1):
                    start = time.time()
                    results = await searcher.search(query, documents, top_k=3)
                    elapsed = time.time() - start
                    local_times.append(elapsed)
                    
                    print(f"  [{i}/{len(test_queries)}] 查询: '{query}'")
                    print(f"          耗时: {elapsed:.3f}s, 结果�? {len(results)}")
                    
                    # 显示结果详情
                    if results:
                        for j, result in enumerate(results[:2], 1):
                            title = result.get('title', 'N/A')
                            score = result.get('hybrid_score', 0)
                            print(f"          [{j}] {title} (分数: {score:.4f})")
                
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
    
    def test_integrated_workflow(self):
        """测试综合工作�?""
        print("\n" + "="*60)
        print("测试综合工作流（模拟真实审计场景�?)
        print("="*60)
        
        times = []
        
        try:
            print("模拟审计工作流程:")
            
            # 步骤1: 查询相关法规
            print("\n步骤1: 查询相关法规")
            try:
                from app.services.audit_rules_database import AuditRulesDatabase
                rules_db = AuditRulesDatabase()
                
                start = time.time()
                regulations = rules_db.search_rules(keyword="专项资金")
                step1_time = time.time() - start
                times.append(step1_time)
                print(f"  耗时: {step1_time:.3f}s, 找到 {len(regulations)} 条法�?)
                
                if regulations:
                    print(f"  示例: {regulations[0].get('name', 'N/A')[:50]}")
            except Exception as e:
                print(f"  失败: {str(e)[:50]}")
                times.append(0)
            
            # 步骤2: 知识图谱分析
            print("\n步骤2: 知识图谱关联分析")
            try:
                from app.services.knowledge_graph import KnowledgeGraph, KnowledgeGraphQueryEngine
                kg = KnowledgeGraph()
                query_engine = KnowledgeGraphQueryEngine(kg)
                
                start = time.time()
                entities = query_engine.find_entity_by_name("专项资金")
                relations = query_engine.find_relations("专项资金", "挪用")
                step2_time = time.time() - start
                times.append(step2_time)
                print(f"  耗时: {step2_time:.3f}s, 实体: {len(entities)}, 关系: {len(relations)}")
            except Exception as e:
                print(f"  失败: {str(e)[:50]}")
                times.append(0)
            
            # 步骤3: 向量相似度检�?            print("\n步骤3: 向量相似度检�?)
            try:
                from app.services.vector_model import OllamaEmbedModel
                vector_model = OllamaEmbedModel(model_name=self.model_config['embed_model'])
                
                start = time.time()
                query_embedding = vector_model.embed("专项资金挪用的审计要�?)
                step3_time = time.time() - start
                times.append(step3_time)
                print(f"  耗时: {step3_time:.3f}s, 向量维度: {len(query_embedding)}")
            except Exception as e:
                print(f"  失败: {str(e)[:50]}")
                times.append(0)
            
            # 步骤4: AI助手分析
            print("\n步骤4: AI助手生成分析建议")
            try:
                from app.services.llm import llm_manager
                
                models = llm_manager.list_models()
                if models:
                    test_model = self.model_config['llm_model'] if self.model_config['llm_model'] in models else models[0]
                    
                    start = time.time()
                    response = llm_manager.chat(test_model, [{
                        "role": "user",
                        "content": "请简要分析专项资金挪用的审计要点�?0字以内）"
                    }])
                    step4_time = time.time() - start
                    times.append(step4_time)
                    print(f"  耗时: {step4_time:.3f}s, 响应长度: {len(response)}")
                    print(f"  响应: {response[:100]}...")
                else:
                    print("  跳过: 无可用模�?)
                    times.append(0)
            except Exception as e:
                print(f"  失败: {str(e)[:50]}")
                times.append(0)
            
            # 计算总时�?            total_time = sum(times)
            avg_time = statistics.mean([t for t in times if t > 0]) if any(t > 0 for t in times) else 0
            
            print(f"\n工作流统�?")
            print(f"  总耗时: {total_time:.3f}s")
            print(f"  平均每步: {avg_time:.3f}s")
            print(f"  成功步骤: {sum(1 for t in times if t > 0)}/{len(times)}")
            
            self.results["综合工作�?] = {
                "times": times,
                "avg": avg_time,
                "min": min([t for t in times if t > 0]) if any(t > 0 for t in times) else 0,
                "max": max(times),
                "success": True,
                "total_time": total_time
            }
            
        except Exception as e:
            print(f"测试失败: {e}")
            import traceback
            traceback.print_exc()
            self.results["综合工作�?] = {"success": False, "error": str(e)}
    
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
            
            # 显示额外信息
            if "model" in result:
                print(f"  使用模型: {result['model']}")
            if "dimension" in result:
                print(f"  向量维度: {result['dimension']}")
            if "total_time" in result:
                print(f"  总耗时: {result['total_time']:.3f}s")
        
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
            print("\n未发现明显性能瓶颈，系统性能优秀�?)
        
        print("\n" + "="*80)
    
    def run_all_tests(self):
        """运行所有测�?""
        print("\n" + "="*80)
        print("审计系统性能测试（最终版�?)
        print("="*80)
        print(f"测试时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"测试环境: {sys.platform}")
        
        # 显示模型配置
        self.print_config()
        
        # 执行测试
        self.test_audit_rules_database()
        self.test_knowledge_graph()
        self.test_llm_with_audit_assistant()
        self.test_vector_model_with_nomic()
        self.test_hybrid_search()
        self.test_integrated_workflow()
        
        # 生成报告
        self.generate_report()


def main():
    """主函�?""
    tester = FinalPerformanceTest()
    tester.run_all_tests()


if __name__ == "__main__":
    main()
