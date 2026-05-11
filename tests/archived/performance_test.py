"""
审计系统性能综合测试脚本
测试知识库、知识图谱、案例库、法规库和大模型的响应速度和效果
"""

import asyncio
import time
import json
import sys
from pathlib import Path
from typing import Dict, List, Any
import statistics

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

class PerformanceMetrics:
    """性能指标收集器"""
    def __init__(self, name: str):
        self.name = name
        self.times: List[float] = []
        self.success_count = 0
        self.error_count = 0
        self.errors: List[str] = []
        
    def add_result(self, time_cost: float, success: bool, error: str = None):
        self.times.append(time_cost)
        if success:
            self.success_count += 1
        else:
            self.error_count += 1
            if error:
                self.errors.append(error)
    
    def get_stats(self) -> Dict[str, Any]:
        if not self.times:
            return {"name": self.name, "status": "no_data"}
        
        return {
            "name": self.name,
            "total_tests": len(self.times),
            "success_count": self.success_count,
            "error_count": self.error_count,
            "avg_time": round(statistics.mean(self.times), 3),
            "min_time": round(min(self.times), 3),
            "max_time": round(max(self.times), 3),
            "median_time": round(statistics.median(self.times), 3),
            "p95_time": round(sorted(self.times)[int(len(self.times) * 0.95)] if len(self.times) > 20 else max(self.times), 3),
            "std_dev": round(statistics.stdev(self.times), 3) if len(self.times) > 1 else 0,
            "success_rate": round(self.success_count / len(self.times) * 100, 2),
            "errors": self.errors[:3]  # 只显示前3个错误
        }


class SystemPerformanceTester:
    """系统性能测试器"""
    
    def __init__(self):
        self.results: Dict[str, PerformanceMetrics] = {}
        
    async def test_knowledge_base(self):
        """测试知识库性能"""
        print("\n" + "="*60)
        print("测试知识库性能")
        print("="*60)
        
        metrics = PerformanceMetrics("知识库查询")
        
        try:
            # 尝试导入知识库服务
            from app.services.unified_knowledge_base import UnifiedKnowledgeBase
            from app.services.vector_index import get_vector_index
            from app.services.cache_manager import RedisCacheManager
            from app.services.message_queue import MessageQueueManager
            import asyncpg
            import os
            from dotenv import load_dotenv
            
            # 加载环境变量
            load_dotenv()
            
            # 初始化依赖服务
            vector_index = get_vector_index()
            await vector_index.initialize()
            
            # 创建模拟的缓存和消息队列
            class MockCacheManager:
                async def get(self, key):
                    return None
                async def set(self, key, value, ex=None):
                    pass
                async def delete(self, key):
                    pass
            
            class MockMQManager:
                def is_connected(self):
                    return False
                async def publish_knowledge_event(self, **kwargs):
                    pass
            
            cache_manager = MockCacheManager()
            mq_manager = MockMQManager()
            
            # 创建模拟的数据库连接
            class MockDBConnection:
                async def fetch(self, query, *params):
                    return []
                async def fetchrow(self, query, *params):
                    return None
                async def execute(self, query, *params):
                    pass
                async def fetchval(self, query, *params):
                    return 0
            
            db_connection = MockDBConnection()
            
            kb = UnifiedKnowledgeBase(db_connection, vector_index, cache_manager, mq_manager)
            await kb.initialize()
            
            # 测试查询
            test_queries = [
                "预算执行审计",
                "固定资产管理",
                "财政专项资金",
                "三公经费",
                "政府采购违规",
                "虚列支出",
                "挪用公款",
                "审计程序",
                "内部控制缺陷",
                "财务报表审计"
            ]
            
            print(f"执行 {len(test_queries)} 个测试查询...")
            
            for i, query in enumerate(test_queries, 1):
                try:
                    start_time = time.time()
                    
                    # 执行搜索
                    results = await kb.search_knowledge(query, top_k=5)
                    
                    end_time = time.time()
                    time_cost = end_time - start_time
                    
                    # 记录结果
                    result_count = len(results) if results else 0
                    metrics.add_result(time_cost, True)
                    
                    print(f"  [{i}/{len(test_queries)}] 查询: '{query}' - 耗时: {time_cost:.3f}s, 结果数: {result_count}")
                    
                except Exception as e:
                    end_time = time.time()
                    time_cost = end_time - start_time
                    metrics.add_result(time_cost, False, str(e))
                    print(f"  [{i}/{len(test_queries)}] 查询: '{query}' - 错误: {str(e)[:50]}")
            
            self.results["knowledge_base"] = metrics
            
        except ImportError as e:
            print(f"  无法导入知识库模块: {e}")
            metrics.add_result(0, False, f"导入失败: {e}")
            self.results["knowledge_base"] = metrics
        except Exception as e:
            print(f"  知识库测试失败: {e}")
            metrics.add_result(0, False, str(e))
            self.results["knowledge_base"] = metrics
    
    async def test_knowledge_graph(self):
        """测试知识图谱性能"""
        print("\n" + "="*60)
        print("测试知识图谱性能")
        print("="*60)
        
        metrics = PerformanceMetrics("知识图谱查询")
        
        try:
            from app.services.knowledge_graph import KnowledgeGraph, KnowledgeGraphQueryEngine
            
            # 初始化知识图谱
            kg = KnowledgeGraph()
            query_engine = KnowledgeGraphQueryEngine(kg)
            
            # 测试实体查询
            test_entities = [
                "财政局",
                "审计局",
                "局长",
                "会计",
                "审计法"
            ]
            
            print(f"执行 {len(test_entities)} 个实体查询...")
            
            for i, entity_name in enumerate(test_entities, 1):
                try:
                    start_time = time.time()
                    
                    # 查找实体
                    entities = query_engine.find_entity_by_name(entity_name)
                    
                    end_time = time.time()
                    time_cost = end_time - start_time
                    
                    metrics.add_result(time_cost, True)
                    print(f"  [{i}/{len(test_entities)}] 实体: '{entity_name}' - 耗时: {time_cost:.3f}s, 找到: {len(entities)}个")
                    
                except Exception as e:
                    end_time = time.time()
                    time_cost = end_time - start_time
                    metrics.add_result(time_cost, False, str(e))
                    print(f"  [{i}/{len(test_entities)}] 实体: '{entity_name}' - 错误: {str(e)[:50]}")
            
            # 测试关系查询
            print("\n测试关系查询...")
            test_relations = [
                ("财政局", "审计局"),
                ("局长", "财政局"),
                ("会计", "审计法")
            ]
            
            for i, (source, target) in enumerate(test_relations, 1):
                try:
                    start_time = time.time()
                    
                    # 查找关系
                    relations = query_engine.find_relations(source, target)
                    
                    end_time = time.time()
                    time_cost = end_time - start_time
                    
                    metrics.add_result(time_cost, True)
                    print(f"  [{i}/{len(test_relations)}] 关系: '{source}' -> '{target}' - 耗时: {time_cost:.3f}s")
                    
                except Exception as e:
                    end_time = time.time()
                    time_cost = end_time - start_time
                    metrics.add_result(time_cost, False, str(e))
                    print(f"  [{i}/{len(test_relations)}] 关系查询错误: {str(e)[:50]}")
            
            self.results["knowledge_graph"] = metrics
            
        except ImportError as e:
            print(f"  无法导入知识图谱模块: {e}")
            metrics.add_result(0, False, f"导入失败: {e}")
            self.results["knowledge_graph"] = metrics
        except Exception as e:
            print(f"  知识图谱测试失败: {e}")
            metrics.add_result(0, False, str(e))
            self.results["knowledge_graph"] = metrics
    
    async def test_case_library(self):
        """测试案例库性能"""
        print("\n" + "="*60)
        print("测试案例库性能")
        print("="*60)
        
        metrics = PerformanceMetrics("案例库查询")
        
        try:
            from app.services.unified_knowledge_base import UnifiedKnowledgeBase
            from app.services.vector_index import get_vector_index
            
            # 初始化依赖服务
            vector_index = get_vector_index()
            await vector_index.initialize()
            
            # 使用与知识库测试相同的模拟服务
            class MockCacheManager:
                async def get(self, key):
                    return None
                async def set(self, key, value, ex=None):
                    pass
                async def delete(self, key):
                    pass
            
            class MockMQManager:
                def is_connected(self):
                    return False
                async def publish_knowledge_event(self, **kwargs):
                    pass
            
            class MockDBConnection:
                async def fetch(self, query, *params):
                    return []
                async def fetchrow(self, query, *params):
                    return None
                async def execute(self, query, *params):
                    pass
                async def fetchval(self, query, *params):
                    return 0
            
            cache_manager = MockCacheManager()
            mq_manager = MockMQManager()
            db_connection = MockDBConnection()
            
            kb = UnifiedKnowledgeBase(db_connection, vector_index, cache_manager, mq_manager)
            await kb.initialize()
            
            # 测试案例查询
            test_queries = [
                "虚列支出案例",
                "挪用专项资金案例",
                "政府采购违规案例",
                "三公经费超标案例",
                "固定资产流失案例"
            ]
            
            print(f"执行 {len(test_queries)} 个案例查询...")
            
            for i, query in enumerate(test_queries, 1):
                try:
                    start_time = time.time()
                    
                    # 搜索案例
                    results = await kb.search_knowledge(query, category="案例", top_k=3)
                    
                    end_time = time.time()
                    time_cost = end_time - start_time
                    
                    result_count = len(results) if results else 0
                    metrics.add_result(time_cost, True)
                    print(f"  [{i}/{len(test_queries)}] 查询: '{query}' - 耗时: {time_cost:.3f}s, 结果数: {result_count}")
                    
                except Exception as e:
                    end_time = time.time()
                    time_cost = end_time - start_time
                    metrics.add_result(time_cost, False, str(e))
                    print(f"  [{i}/{len(test_queries)}] 查询: '{query}' - 错误: {str(e)[:50]}")
            
            self.results["case_library"] = metrics
            
        except ImportError as e:
            print(f"  无法导入案例库模块: {e}")
            metrics.add_result(0, False, f"导入失败: {e}")
            self.results["case_library"] = metrics
        except Exception as e:
            print(f"  案例库测试失败: {e}")
            metrics.add_result(0, False, str(e))
            self.results["case_library"] = metrics
    
    async def test_regulation_library(self):
        """测试法规库性能"""
        print("\n" + "="*60)
        print("测试法规库性能")
        print("="*60)
        
        metrics = PerformanceMetrics("法规库查询")
        
        try:
            from app.services.audit_rules_database import AuditRulesDatabase
            
            # 初始化法规库
            rules_db = AuditRulesDatabase()
            
            # 测试关键词查询
            test_keywords = [
                "预算执行",
                "固定资产",
                "专项资金",
                "政府采购",
                "三公经费"
            ]
            
            print(f"执行 {len(test_keywords)} 个关键词查询...")
            
            for i, keyword in enumerate(test_keywords, 1):
                try:
                    start_time = time.time()
                    
                    # 按关键词查询
                    results = rules_db.search_by_keywords([keyword])
                    
                    end_time = time.time()
                    time_cost = end_time - start_time
                    
                    result_count = len(results) if results else 0
                    metrics.add_result(time_cost, True)
                    print(f"  [{i}/{len(test_keywords)}] 关键词: '{keyword}' - 耗时: {time_cost:.3f}s, 结果数: {result_count}")
                    
                except Exception as e:
                    end_time = time.time()
                    time_cost = end_time - start_time
                    metrics.add_result(time_cost, False, str(e))
                    print(f"  [{i}/{len(test_keywords)}] 关键词: '{keyword}' - 错误: {str(e)[:50]}")
            
            # 测试类别查询
            print("\n测试类别查询...")
            test_categories = ["fixed_assets", "budget_execution", "special_funds"]
            
            for i, category in enumerate(test_categories, 1):
                try:
                    start_time = time.time()
                    
                    # 按类别查询
                    results = rules_db.get_rules_by_category(category)
                    
                    end_time = time.time()
                    time_cost = end_time - start_time
                    
                    result_count = len(results) if results else 0
                    metrics.add_result(time_cost, True)
                    print(f"  [{i}/{len(test_categories)}] 类别: '{category}' - 耗时: {time_cost:.3f}s, 结果数: {result_count}")
                    
                except Exception as e:
                    end_time = time.time()
                    time_cost = end_time - start_time
                    metrics.add_result(time_cost, False, str(e))
                    print(f"  [{i}/{len(test_categories)}] 类别查询错误: {str(e)[:50]}")
            
            self.results["regulation_library"] = metrics
            
        except ImportError as e:
            print(f"  无法导入法规库模块: {e}")
            metrics.add_result(0, False, f"导入失败: {e}")
            self.results["regulation_library"] = metrics
        except Exception as e:
            print(f"  法规库测试失败: {e}")
            metrics.add_result(0, False, str(e))
            self.results["regulation_library"] = metrics
    
    async def test_llm_service(self):
        """测试大模型服务性能"""
        print("\n" + "="*60)
        print("测试大模型服务性能")
        print("="*60)
        
        metrics = PerformanceMetrics("大模型调用")
        
        try:
            from app.services.llm import get_llm_service
            
            # 获取LLM服务
            llm_service = get_llm_service()
            
            if not llm_service:
                print("  未配置大模型服务，跳过测试")
                metrics.add_result(0, False, "未配置大模型服务")
                self.results["llm_service"] = metrics
                return
            
            # 测试对话
            test_prompts = [
                "什么是预算执行审计？",
                "如何识别虚列支出的违规行为？",
                "审计报告中应包含哪些内容？",
                "固定资产审计的重点是什么？",
                "如何评估内部控制的有效性？"
            ]
            
            print(f"执行 {len(test_prompts)} 个对话测试...")
            print(f"使用模型: {type(llm_service).__name__}")
            
            for i, prompt in enumerate(test_prompts, 1):
                try:
                    start_time = time.time()
                    
                    # 调用大模型
                    response = await llm_service.chat([{"role": "user", "content": prompt}])
                    
                    end_time = time.time()
                    time_cost = end_time - start_time
                    
                    # 记录结果
                    response_len = len(response) if response else 0
                    metrics.add_result(time_cost, True)
                    print(f"  [{i}/{len(test_prompts)}] 提问: '{prompt[:20]}...' - 耗时: {time_cost:.3f}s, 响应长度: {response_len}")
                    
                except Exception as e:
                    end_time = time.time()
                    time_cost = end_time - start_time
                    metrics.add_result(time_cost, False, str(e))
                    print(f"  [{i}/{len(test_prompts)}] 提问错误: {str(e)[:50]}")
            
            # 测试嵌入向量
            print("\n测试嵌入向量生成...")
            test_texts = ["审计程序", "违规行为", "内部控制"]
            
            for i, text in enumerate(test_texts, 1):
                try:
                    start_time = time.time()
                    
                    # 生成嵌入向量
                    embedding = await llm_service.embed(text)
                    
                    end_time = time.time()
                    time_cost = end_time - start_time
                    
                    embedding_dim = len(embedding) if embedding else 0
                    metrics.add_result(time_cost, True)
                    print(f"  [{i}/{len(test_texts)}] 文本: '{text}' - 耗时: {time_cost:.3f}s, 向量维度: {embedding_dim}")
                    
                except Exception as e:
                    end_time = time.time()
                    time_cost = end_time - start_time
                    metrics.add_result(time_cost, False, str(e))
                    print(f"  [{i}/{len(test_texts)}] 嵌入错误: {str(e)[:50]}")
            
            self.results["llm_service"] = metrics
            
        except ImportError as e:
            print(f"  无法导入大模型服务: {e}")
            metrics.add_result(0, False, f"导入失败: {e}")
            self.results["llm_service"] = metrics
        except Exception as e:
            print(f"  大模型测试失败: {e}")
            metrics.add_result(0, False, str(e))
            self.results["llm_service"] = metrics
    
    async def test_integrated_workflow(self):
        """测试综合工作流性能"""
        print("\n" + "="*60)
        print("测试综合工作流性能（模拟真实用户场景）")
        print("="*60)
        
        metrics = PerformanceMetrics("综合工作流")
        
        try:
            # 模拟用户审计工作流程
            workflow_steps = [
                "1. 查询相关法规",
                "2. 搜索类似案例",
                "3. 知识图谱关联分析",
                "4. AI助手生成建议"
            ]
            
            print("执行完整审计工作流...")
            
            # 步骤1: 查询法规
            print(f"\n  {workflow_steps[0]}")
            try:
                from app.services.audit_rules_database import AuditRulesDatabase
                rules_db = AuditRulesDatabase()
                
                start_time = time.time()
                regulations = rules_db.search_by_keywords(["预算执行", "专项资金"])
                step1_time = time.time() - start_time
                print(f"    耗时: {step1_time:.3f}s, 找到 {len(regulations)} 条法规")
            except Exception as e:
                step1_time = 0
                print(f"    失败: {str(e)[:50]}")
            
            # 步骤2: 搜索案例
            print(f"  {workflow_steps[1]}")
            try:
                from app.services.unified_knowledge_base import UnifiedKnowledgeBase
                from app.services.vector_index import get_vector_index
                
                # 初始化依赖服务
                vector_index = get_vector_index()
                await vector_index.initialize()
                
                # 使用模拟服务
                class MockCacheManager:
                    async def get(self, key):
                        return None
                    async def set(self, key, value, ex=None):
                        pass
                    async def delete(self, key):
                        pass
                
                class MockMQManager:
                    def is_connected(self):
                        return False
                    async def publish_knowledge_event(self, **kwargs):
                        pass
                
                class MockDBConnection:
                    async def fetch(self, query, *params):
                        return []
                    async def fetchrow(self, query, *params):
                        return None
                    async def execute(self, query, *params):
                        pass
                    async def fetchval(self, query, *params):
                        return 0
                
                cache_manager = MockCacheManager()
                mq_manager = MockMQManager()
                db_connection = MockDBConnection()
                
                kb = UnifiedKnowledgeBase(db_connection, vector_index, cache_manager, mq_manager)
                await kb.initialize()
                
                start_time = time.time()
                cases = await kb.search_knowledge("专项资金挪用案例", category="案例", top_k=3)
                step2_time = time.time() - start_time
                print(f"    耗时: {step2_time:.3f}s, 找到 {len(cases) if cases else 0} 个案例")
            except Exception as e:
                step2_time = 0
                print(f"    失败: {str(e)[:50]}")
            
            # 步骤3: 知识图谱分析
            print(f"  {workflow_steps[2]}")
            try:
                from app.services.knowledge_graph import KnowledgeGraph, KnowledgeGraphQueryEngine
                kg = KnowledgeGraph()
                query_engine = KnowledgeGraphQueryEngine(kg)
                
                start_time = time.time()
                entities = query_engine.find_entity_by_name("专项资金")
                relations = query_engine.find_relations("专项资金", "挪用")
                step3_time = time.time() - start_time
                print(f"    耗时: {step3_time:.3f}s, 实体: {len(entities)}, 关系: {len(relations)}")
            except Exception as e:
                step3_time = 0
                print(f"    失败: {str(e)[:50]}")
            
            # 步骤4: AI助手
            print(f"  {workflow_steps[3]}")
            try:
                from app.services.llm import get_llm_service
                llm_service = get_llm_service()
                
                if llm_service:
                    start_time = time.time()
                    response = await llm_service.chat([{
                        "role": "user", 
                        "content": "请分析专项资金挪用的审计要点和应对措施。"
                    }])
                    step4_time = time.time() - start_time
                    print(f"    耗时: {step4_time:.3f}s, 响应长度: {len(response) if response else 0}")
                else:
                    step4_time = 0
                    print(f"    跳过: 未配置大模型")
            except Exception as e:
                step4_time = 0
                print(f"    失败: {str(e)[:50]}")
            
            # 计算总时间
            total_time = step1_time + step2_time + step3_time + step4_time
            metrics.add_result(total_time, True)
            
            print(f"\n  工作流总耗时: {total_time:.3f}s")
            print(f"  平均每步耗时: {total_time/4:.3f}s")
            
            self.results["integrated_workflow"] = metrics
            
        except Exception as e:
            print(f"  综合工作流测试失败: {e}")
            metrics.add_result(0, False, str(e))
            self.results["integrated_workflow"] = metrics
    
    def generate_report(self) -> str:
        """生成性能测试报告"""
        report = []
        report.append("\n" + "="*80)
        report.append("性能测试报告")
        report.append("="*80)
        
        # 总体统计
        total_tests = sum(m.success_count + m.error_count for m in self.results.values())
        total_success = sum(m.success_count for m in self.results.values())
        total_errors = sum(m.error_count for m in self.results.values())
        
        report.append(f"\n总体统计:")
        report.append(f"  总测试数: {total_tests}")
        report.append(f"  成功数: {total_success}")
        report.append(f"  失败数: {total_errors}")
        report.append(f"  成功率: {total_success/total_tests*100:.2f}%" if total_tests > 0 else "  成功率: N/A")
        
        # 各模块详细统计
        report.append("\n各模块性能详情:")
        report.append("-"*80)
        
        for name, metrics in self.results.items():
            stats = metrics.get_stats()
            report.append(f"\n【{stats['name']}】")
            
            if stats.get("status") == "no_data":
                report.append("  状态: 无测试数据")
                continue
            
            report.append(f"  测试次数: {stats['total_tests']}")
            report.append(f"  成功次数: {stats['success_count']}")
            report.append(f"  失败次数: {stats['error_count']}")
            report.append(f"  成功率: {stats['success_rate']}%")
            report.append(f"  平均耗时: {stats['avg_time']}s")
            report.append(f"  最小耗时: {stats['min_time']}s")
            report.append(f"  最大耗时: {stats['max_time']}s")
            report.append(f"  中位数耗时: {stats['median_time']}s")
            report.append(f"  P95耗时: {stats['p95_time']}s")
            report.append(f"  标准差: {stats['std_dev']}s")
            
            if stats.get('errors'):
                report.append(f"  错误示例: {stats['errors'][0][:100]}")
        
        # 性能评估
        report.append("\n" + "="*80)
        report.append("性能评估与建议")
        report.append("="*80)
        
        # 评估各模块性能
        evaluations = []
        
        for name, metrics in self.results.items():
            stats = metrics.get_stats()
            if stats.get("status") == "no_data":
                continue
            
            avg_time = stats['avg_time']
            success_rate = stats['success_rate']
            
            # 性能评级
            if avg_time < 0.5 and success_rate >= 95:
                grade = "优秀"
                comment = "性能优异，响应快速"
            elif avg_time < 1.0 and success_rate >= 90:
                grade = "良好"
                comment = "性能良好，可满足需求"
            elif avg_time < 2.0 and success_rate >= 80:
                grade = "一般"
                comment = "性能一般，有优化空间"
            elif avg_time < 5.0 and success_rate >= 70:
                grade = "较差"
                comment = "性能较差，需要优化"
            else:
                grade = "差"
                comment = "性能差，急需优化"
            
            evaluations.append({
                "name": stats['name'],
                "grade": grade,
                "comment": comment,
                "avg_time": avg_time,
                "success_rate": success_rate
            })
        
        # 输出评估结果
        for eval in evaluations:
            report.append(f"\n【{eval['name']}】")
            report.append(f"  性能评级: {eval['grade']}")
            report.append(f"  评价: {eval['comment']}")
            report.append(f"  平均耗时: {eval['avg_time']}s")
            report.append(f"  成功率: {eval['success_rate']}%")
        
        # 优化建议
        report.append("\n" + "-"*80)
        report.append("优化建议:")
        report.append("-"*80)
        
        suggestions = []
        
        for name, metrics in self.results.items():
            stats = metrics.get_stats()
            if stats.get("status") == "no_data":
                continue
            
            avg_time = stats['avg_time']
            
            if name == "knowledge_base" and avg_time > 1.0:
                suggestions.append("知识库优化:")
                suggestions.append("  - 考虑使用HNSW索引替代IVFFlat，提升检索速度")
                suggestions.append("  - 增加缓存预热，提前加载热点知识")
                suggestions.append("  - 优化BM25算法实现，使用rank-bm25库")
            
            elif name == "knowledge_graph" and avg_time > 0.5:
                suggestions.append("知识图谱优化:")
                suggestions.append("  - 使用Neo4j专业图数据库存储")
                suggestions.append("  - 实现实体和关系的索引优化")
                suggestions.append("  - 使用双向BFS或A*算法优化路径查找")
            
            elif name == "llm_service" and avg_time > 3.0:
                suggestions.append("大模型服务优化:")
                suggestions.append("  - 增加响应缓存，避免重复计算")
                suggestions.append("  - 使用流式输出，提升用户体验")
                suggestions.append("  - 考虑模型量化，减少推理时间")
                suggestions.append("  - 优化并发控制策略")
            
            elif name == "integrated_workflow" and avg_time > 10.0:
                suggestions.append("综合工作流优化:")
                suggestions.append("  - 实现步骤并行化，减少总耗时")
                suggestions.append("  - 增加中间结果缓存")
                suggestions.append("  - 使用异步任务队列处理耗时操作")
        
        if suggestions:
            report.extend(suggestions)
        else:
            report.append("  系统性能良好，暂无明显优化需求。")
        
        report.append("\n" + "="*80)
        
        return "\n".join(report)
    
    async def run_all_tests(self):
        """运行所有测试"""
        print("\n" + "="*80)
        print("审计系统性能综合测试")
        print("="*80)
        print(f"测试时间: {time.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"测试环境: {sys.platform}")
        
        # 执行各项测试
        await self.test_knowledge_base()
        await self.test_knowledge_graph()
        await self.test_case_library()
        await self.test_regulation_library()
        await self.test_llm_service()
        await self.test_integrated_workflow()
        
        # 生成报告
        report = self.generate_report()
        print(report)
        
        # 保存报告到文件
        report_file = Path(__file__).parent / "performance_test_report.txt"
        with open(report_file, "w", encoding="utf-8") as f:
            f.write(report)
        
        print(f"\n报告已保存到: {report_file}")


async def main():
    """主函数"""
    tester = SystemPerformanceTester()
    await tester.run_all_tests()


if __name__ == "__main__":
    asyncio.run(main())
