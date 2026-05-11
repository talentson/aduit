"""
知识驱动AI分析服务
将知识检索结果注入AI分析上下文，提供知识增强的审计分析
"""

import asyncio
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
from app.core.logger import logger

from .unified_knowledge_base import get_knowledge_base, UnifiedKnowledgeBase
from .vector_index import get_vector_index, FAISSVectorIndex


class AIAnalysisConfig:
    """AI分析配置"""
    
    # 知识检索参数
    KNOWLEDGE_TOP_K = 10
    MIN_SIMILARITY = 0.7
    
    # 上下文限制
    MAX_CONTEXT_TOKENS = 8000
    CONTEXT_TEMPLATE = """
【相关知识上下文】
{knowledge_context}

【审计分析任务】
{audit_task}

请基于上述知识上下文，对审计任务进行分析。
"""
    
    # 降级策略
    ENABLE_FALLBACK = True  # 知识库不可用时是否降级


class KnowledgeDrivenAnalysis:
    """知识驱动AI分析服务"""
    
    def __init__(
        self,
        knowledge_base: UnifiedKnowledgeBase,
        vector_index: FAISSVectorIndex
    ):
        self.kb = knowledge_base
        self.vector_index = vector_index
        self.config = AIAnalysisConfig()
    
    async def analyze(
        self,
        audit_data: Dict[str, Any],
        analysis_options: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        执行知识驱动的AI分析
        
        Args:
            audit_data: 审计数据
            analysis_options: 分析选项
            
        Returns:
            分析结果
        """
        logger.info("开始知识驱动AI分析...")
        
        # 合并选项
        options = {
            "knowledge_top_k": self.config.KNOWLEDGE_TOP_K,
            "min_similarity": self.config.MIN_SIMILARITY,
            "max_context_tokens": self.config.MAX_CONTEXT_TOKENS,
            "include_sources": True
        }
        if analysis_options:
            options.update(analysis_options)
        
        # 1. 提取审计场景关键词
        keywords = await self._extract_keywords(audit_data)
        logger.info(f"提取关键词: {keywords}")
        
        # 2. 检索相关知识
        knowledge_list = await self._retrieve_knowledge(
            keywords,
            top_k=options["knowledge_top_k"],
            min_similarity=options["min_similarity"]
        )
        
        # 3. 组装知识上下文
        context, context_tokens = await self._assemble_context(
            knowledge_list,
            max_tokens=options["max_context_tokens"]
        )
        
        # 4. 调用AI推理引擎
        analysis_result = await self._call_ai_engine(
            audit_data,
            knowledge_context=context
        )
        
        # 5. 标注知识来源
        if options["include_sources"]:
            knowledge_sources = [
                {
                    "knowledge_id": k["knowledge_id"],
                    "title": k["title"],
                    "version": k["version"],
                    "similarity": k["similarity"]
                }
                for k in knowledge_list
            ]
            analysis_result["knowledge_sources"] = knowledge_sources
        
        analysis_result["context_tokens"] = context_tokens
        analysis_result["analysis_time"] = datetime.now(timezone.utc).isoformat()
        
        logger.info(f"AI分析完成，使用 {len(knowledge_list)} 条知识，上下文 {context_tokens} tokens")
        
        return analysis_result
    
    async def _extract_keywords(self, audit_data: Dict[str, Any]) -> List[str]:
        """
        提取审计场景关键词
        
        Args:
            audit_data: 审计数据
            
        Returns:
            关键词列表
        """
        keywords = []
        
        # 提取事件类型
        if "event_type" in audit_data:
            keywords.append(audit_data["event_type"])
        
        # 提取日志条目的关键信息
        if "log_entries" in audit_data:
            for entry in audit_data["log_entries"][:5]:  # 只取前5条
                if isinstance(entry, dict):
                    # 提取操作类型
                    if "operation" in entry:
                        keywords.append(entry["operation"])
                    # 提取用户行为
                    if "action" in entry:
                        keywords.append(entry["action"])
        
        # 添加审计领域关键词
        audit_keywords = ["审计", "风险", "异常", "合规", "安全"]
        keywords.extend(audit_keywords)
        
        # 去重
        unique_keywords = list(set(keywords))
        
        return unique_keywords
    
    async def _retrieve_knowledge(
        self,
        keywords: List[str],
        top_k: int,
        min_similarity: float
    ) -> List[Dict[str, Any]]:
        """
        检索相关知识
        
        Args:
            keywords: 关键词列表
            top_k: 返回数量
            min_similarity: 最小相似度
            
        Returns:
            知识列表
        """
        # 构建查询文本
        query_text = " ".join(keywords)
        
        try:
            # 向量检索
            results = await self.kb.search_knowledge(
                query=query_text,
                top_k=top_k,
                min_similarity=min_similarity
            )
            
            logger.info(f"检索到 {len(results)} 条相关知识")
            return results
            
        except Exception as e:
            logger.error(f"知识检索失败: {e}")
            
            # 降级策略：返回空列表
            if self.config.ENABLE_FALLBACK:
                logger.warning("启用降级策略，继续无知识支持的分析")
                return []
            else:
                raise
    
    async def _assemble_context(
        self,
        knowledge_list: List[Dict[str, Any]],
        max_tokens: int
    ) -> tuple[str, int]:
        """
        组装知识上下文
        
        Args:
            knowledge_list: 知识列表
            max_tokens: 最大token数
            
        Returns:
            (上下文文本, 实际token数)
        """
        if not knowledge_list:
            return "", 0
        
        context_parts = []
        total_tokens = 0
        
        for knowledge in knowledge_list:
            # 构建知识片段
            part = f"""
【{knowledge['title']}】
分类: {knowledge['category']}
相似度: {knowledge['similarity']:.2f}
内容: {knowledge['content']}
"""
            
            # 估算token数（简单估算：字符数/2）
            part_tokens = len(part) // 2
            
            # 检查是否超限
            if total_tokens + part_tokens > max_tokens:
                logger.warning(
                    f"上下文超限，截断知识。"
                    f"当前: {total_tokens}, 新增: {part_tokens}, 上限: {max_tokens}"
                )
                break
            
            context_parts.append(part)
            total_tokens += part_tokens
        
        context = "\n".join(context_parts)
        
        return context, total_tokens
    
    async def _call_ai_engine(
        self,
        audit_data: Dict[str, Any],
        knowledge_context: str
    ) -> Dict[str, Any]:
        """
        调用AI推理引擎
        
        Args:
            audit_data: 审计数据
            knowledge_context: 知识上下文
            
        Returns:
            分析结果
        """
        # TODO: 实现实际的AI引擎调用
        # 这里返回模拟结果
        
        logger.info("调用AI推理引擎...")
        
        # 模拟AI分析结果
        result = {
            "risk_level": "中",
            "findings": [
                {
                    "type": "异常行为",
                    "description": "检测到用户在非工作时间进行敏感操作",
                    "severity": "中",
                    "evidence": "日志条目显示用户在凌晨2点执行了数据导出操作"
                }
            ],
            "recommendations": [
                {
                    "action": "加强访问控制",
                    "description": "建议对非工作时间的敏感操作实施多因素认证",
                    "priority": "高"
                },
                {
                    "action": "审计日志审查",
                    "description": "建议定期审查异常时间段的操作日志",
                    "priority": "中"
                }
            ],
            "confidence": 0.85,
            "analysis_method": "knowledge_driven"
        }
        
        # 如果有知识上下文，标注使用了知识增强
        if knowledge_context:
            result["knowledge_enhanced"] = True
            result["analysis_method"] = "knowledge_driven"
        else:
            result["knowledge_enhanced"] = False
            result["analysis_method"] = "basic"
            result["warning"] = "知识库不可用，使用基础分析"
        
        return result
    
    async def batch_analyze(
        self,
        audit_data_list: List[Dict[str, Any]],
        analysis_options: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        批量分析
        
        Args:
            audit_data_list: 审计数据列表
            analysis_options: 分析选项
            
        Returns:
            分析结果列表
        """
        logger.info(f"开始批量分析，数量: {len(audit_data_list)}")
        
        results = []
        for audit_data in audit_data_list:
            try:
                result = await self.analyze(audit_data, analysis_options)
                results.append(result)
            except Exception as e:
                logger.error(f"分析失败: {e}")
                results.append({
                    "error": str(e),
                    "status": "failed"
                })
        
        logger.info(f"批量分析完成，成功: {len([r for r in results if 'error' not in r])}")
        
        return results
    
    async def get_analysis_stats(self) -> Dict[str, Any]:
        """获取分析统计信息"""
        # TODO: 实现统计信息收集
        return {
            "total_analyses": 0,
            "knowledge_enhanced_count": 0,
            "fallback_count": 0,
            "avg_knowledge_used": 0,
            "avg_context_tokens": 0
        }


# 全局分析服务实例
_analysis_service: Optional[KnowledgeDrivenAnalysis] = None


async def get_analysis_service() -> KnowledgeDrivenAnalysis:
    """获取分析服务实例"""
    global _analysis_service
    
    if _analysis_service is None:
        knowledge_base = await get_knowledge_base()
        vector_index = await get_vector_index()
        
        _analysis_service = KnowledgeDrivenAnalysis(
            knowledge_base=knowledge_base,
            vector_index=vector_index
        )
    
    return _analysis_service


if __name__ == "__main__":
    import asyncio
    
    async def test_analysis():
        """测试分析服务"""
        service = await get_analysis_service()
        
        # 测试数据
        audit_data = {
            "event_type": "user_login",
            "log_entries": [
                {"operation": "login", "action": "user_authentication"},
                {"operation": "data_export", "action": "sensitive_data_access"}
            ],
            "timestamp": "2024-03-16T02:00:00Z"
        }
        
        # 执行分析
        result = await service.analyze(audit_data)
        logger.info(f"分析结果: {result}")
    
    asyncio.run(test_analysis())
