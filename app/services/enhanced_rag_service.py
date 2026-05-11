"""
增强的 RAG 服务
集成法规数据库、事实校验和来源标注
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.core.logger import logger
from app.core.settings import settings


@dataclass
class RegulationCitation:
    """法规引用"""

    regulation_id: str
    regulation_name: str
    article_number: str
    content: str
    relevance_score: float
    is_verified: bool = False
    verification_status: str = "unknown"
    source: str = ""


@dataclass
class RAGResponse:
    """RAG 响应"""

    query: str
    answer: str
    citations: List[RegulationCitation]
    related_issues: List[Dict[str, Any]]
    related_cases: List[Dict[str, Any]]
    verification_result: Dict[str, Any]
    confidence_score: float
    timestamp: str


class EnhancedRAGService:
    """增强的 RAG 服务"""

    def __init__(self, storage_path: str = "data/vector_store"):
        self.vector_store_name = "audit_knowledge"
        self.storage_path = storage_path
        self._init_components()

    def _init_components(self):
        """初始化组件"""
        try:
            from app.bid_review.core.legal_db import LegalRegulationDB
            from app.services.knowledge_base import AuditKnowledgeBase
            from app.services.regulation_validator import regulation_validator
            from app.services.vector_model import get_embedding_pipeline, vector_store_manager

            self.vector_store_manager = vector_store_manager
            self.embedding_pipeline = get_embedding_pipeline()
            self.knowledge_base = AuditKnowledgeBase()
            self.regulation_validator = regulation_validator

            # 连接法规数据库
            try:
                self.legal_db = LegalRegulationDB()
                logger.info("法规数据库连接成功")
            except Exception as e:
                logger.warning(f"法规数据库连接失败: {e}")
                self.legal_db = None

            self._init_vector_store()

        except Exception as e:
            logger.error(f"初始化 RAG 服务失败: {e}")
            # 设置默认值避免后续访问时出错
            self.knowledge_base = None
            self.legal_db = None
            self.vector_store_manager = None
            self.embedding_pipeline = None
            self.regulation_validator = None

    def _init_vector_store(self):
        """初始化向量存储"""
        try:
            from app.services.vector_model import VectorModelConfig

            if self.vector_store_name not in self.vector_store_manager.list_stores():
                config = VectorModelConfig(
                    model_name=self.embedding_pipeline.model.__class__.__name__,
                    dimension=self.embedding_pipeline.model.get_dimension(),
                    index_type="hnsw",
                )
                self.vector_store_manager.create_vector_store(
                    self.vector_store_name, self.embedding_pipeline.model, config, self.storage_path
                )
                self._add_knowledge_to_vector_store()
        except Exception as e:
            logger.error(f"初始化向量存储失败: {e}")

    def _add_knowledge_to_vector_store(self):
        """向向量存储添加知识库内容"""
        documents = []

        # 添加法规库
        for regulation in self.knowledge_base.regulation_db:
            documents.append(
                {
                    "text": f"{regulation.get('name', '')}: {regulation.get('content', '')}",
                    "type": "regulation",
                    "id": regulation.get("id", ""),
                    "name": regulation.get("name", ""),
                    "category": regulation.get("type", "法律"),
                    "source": "knowledge_base",
                }
            )

        # 从法规数据库添加
        if self.legal_db:
            try:
                from app.bid_review.core.legal_db import RegulationCategory

                for category in RegulationCategory:
                    regulations = self.legal_db.get_by_category(category)
                    for reg in regulations:
                        documents.append(
                            {
                                "text": f"{reg.title} {reg.article_number}: {reg.content}",
                                "type": "regulation",
                                "id": reg.id,
                                "name": reg.title,
                                "category": reg.category.value,
                                "article": reg.article_number,
                                "source": "legal_db",
                            }
                        )
            except Exception as e:
                logger.warning(f"从法规数据库加载数据失败: {e}")

        # 添加问题库
        for issue in self.knowledge_base.issue_db:
            documents.append(
                {
                    "text": f"{issue.get('name', '')}: {issue.get('description', '')}",
                    "type": "issue",
                    "id": issue.get("id", ""),
                    "name": issue.get("name", ""),
                    "category": issue.get("category", ""),
                    "severity": issue.get("severity", ""),
                    "source": "knowledge_base",
                }
            )

        # 添加案例库
        for case in self.knowledge_base.case_db:
            documents.append(
                {
                    "text": f"{case.get('title', '')}: {case.get('summary', '')}",
                    "type": "case",
                    "id": case.get("id", ""),
                    "title": case.get("title", ""),
                    "category": case.get("category", ""),
                    "source": "knowledge_base",
                }
            )

        if documents:
            self.vector_store_manager.add_documents(self.vector_store_name, documents)
            logger.info(f"添加 {len(documents)} 条知识到向量存储")

    async def search_with_citations(
        self, query: str, k: int = 5, include_verification: bool = True
    ) -> RAGResponse:
        """
        搜索并返回带引用的结果

        Args:
            query: 查询
            k: 返回结果数量
            include_verification: 是否包含验证结果

        Returns:
            RAGResponse
        """
        # Query expansion - add synonyms and related terms
        expanded_query = self._expand_query(query)

        # 向量搜索
        vector_results = []
        try:
            if self.vector_store_manager is not None:
                vector_results = self.vector_store_manager.search(
                    self.vector_store_name, expanded_query, k * 2
                )
            else:
                logger.warning("Vector store manager not available, using fallback search")
                vector_results = await self._fallback_search(expanded_query, k * 2)
        except Exception as e:
            logger.error(f"Vector search failed, using fallback: {e}")
            vector_results = await self._fallback_search(query, k * 2)

        # 分类结果
        citations = []
        related_issues = []
        related_cases = []

        for result in vector_results[:k]:
            metadata = result.get("metadata", {})
            doc_type = metadata.get("type")

            if doc_type == "regulation":
                citation = RegulationCitation(
                    regulation_id=metadata.get("id", ""),
                    regulation_name=metadata.get("name", ""),
                    article_number=metadata.get("article", ""),
                    content=result.get("text", ""),
                    relevance_score=result.get("similarity", 0),
                    source=metadata.get("source", "unknown"),
                )
                citations.append(citation)
            elif doc_type == "issue":
                related_issues.append(
                    {
                        "id": metadata.get("id"),
                        "name": metadata.get("name"),
                        "category": metadata.get("category"),
                        "severity": metadata.get("severity"),
                        "text": result.get("text", ""),
                    }
                )
            elif doc_type == "case":
                related_cases.append(
                    {
                        "id": metadata.get("id"),
                        "title": metadata.get("title"),
                        "category": metadata.get("category"),
                        "text": result.get("text", ""),
                    }
                )

        # 验证法规引用
        verification_result = {}
        if include_verification and citations:
            regulation_names = [c.regulation_name for c in citations if c.regulation_name]
            if regulation_names:
                try:
                    validation = self.regulation_validator.validate_citation(regulation_names)
                    verification_result = {
                        "status": validation.status.value,
                        "message": validation.message,
                        "suggestions": validation.suggestions,
                    }

                    # 更新引用的验证状态
                    for citation in citations:
                        citation.is_verified = validation.status.value in [
                            "valid",
                            "partially_valid",
                        ]
                        citation.verification_status = validation.status.value
                except Exception as e:
                    logger.warning(f"法规验证失败: {e}")

        # 计算置信度
        confidence_score = self._calculate_confidence(citations, related_issues, related_cases)

        return RAGResponse(
            query=query,
            answer="",  # 需要 LLM 生成
            citations=citations,
            related_issues=related_issues[:k],
            related_cases=related_cases[:k],
            verification_result=verification_result,
            confidence_score=confidence_score,
            timestamp=datetime.now().isoformat(),
        )

    def _expand_query(self, query: str) -> str:
        """Expand query with related terms for better recall"""
        # Audit domain synonym mapping
        synonyms = {
            "审计": ["审查", "检查", "核查", "稽核"],
            "风险": ["隐患", "漏洞", "问题", "缺陷"],
            "违规": ["违法", "违纪", "不规范", "不当"],
            "财务": ["资金", "经费", "收支", "账目"],
            "采购": ["招标", "投标", "竞标"],
            "合同": ["协议", "契约"],
            "预算": ["决算", "资金计划"],
            "资产": ["财产", "物资", "设备"],
        }

        expanded = query
        added_terms = set()
        for key, vals in synonyms.items():
            if key in query:
                for v in vals:
                    if v not in query:
                        added_terms.add(v)

        if added_terms:
            expanded = f"{query} {' '.join(added_terms)}"
            logger.debug(f"Query expanded: {query} -> {expanded[:100]}...")

        return expanded

    async def _fallback_search(self, query: str, k: int = 10) -> list:
        """Fallback search using FAISS index directly"""
        results = []
        try:
            import json
            import os
            import asyncio

            import faiss
            import numpy as np

            index_path = os.path.join(
                os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                "data",
                "vector_index",
            )

            index_file = os.path.join(index_path, "faiss.index")
            id_map_file = os.path.join(index_path, "id_map.json")

            if not os.path.exists(index_file) or not os.path.exists(id_map_file):
                logger.warning("Fallback: No FAISS index found")
                return results

            def _do_search():
                index = faiss.read_index(index_file)

                with open(id_map_file, "r", encoding="utf-8") as f:
                    id_map = json.load(f)

                import httpx
                with httpx.Client(timeout=30, verify=False) as client:
                    r = client.post(
                        f"{settings.OLLAMA_BASE_URL}/api/embeddings",
                        json={"model": settings.LLM_EMBEDDING_MODEL, "prompt": query},
                    )
                if r.status_code != 200:
                    return None, None, None

                query_emb = np.array([r.json()["embedding"]], dtype=np.float32)
                faiss.normalize_L2(query_emb)

                distances, indices = index.search(query_emb, k)
                return distances, indices, id_map

            loop = asyncio.get_running_loop()
            distances, indices, id_map = await loop.run_in_executor(None, _do_search)

            if distances is None:
                logger.error("Fallback: Embedding failed")
                return results

            ids = id_map.get("ids", [])
            texts = id_map.get("texts", [])

            for i in range(len(indices[0])):
                idx = indices[0][i]
                if idx >= 0 and idx < len(ids):
                    results.append(
                        {
                            "text": texts[idx] if idx < len(texts) else "",
                            "similarity": float(distances[0][i]),
                            "metadata": {
                                "id": ids[idx],
                                "type": (
                                    "regulation"
                                    if ids[idx].startswith("reg_")
                                    else "case" if ids[idx].startswith("case_") else "kg"
                                ),
                                "name": texts[idx][:50] if idx < len(texts) else "",
                                "source": "vector_index",
                            },
                        }
                    )

            logger.info(f"Fallback search returned {len(results)} results")

        except Exception as e:
            logger.error(f"Fallback search failed: {e}")

        return results

    async def generate_with_rag(
        self, query: str, llm_service: Any = None, include_citations: bool = True
    ) -> RAGResponse:
        """
        使用 RAG 生成回答

        Args:
            query: 用户查询
            llm_service: LLM 服务
            include_citations: 是否在回答中包含引用

        Returns:
            RAGResponse
        """
        # 搜索相关知识
        rag_response = await self.search_with_citations(query, k=5, include_verification=True)

        # 构建提示
        prompt = self._build_rag_prompt(query, rag_response, include_citations)

        # 调用 LLM 生成回答
        if llm_service:
            try:
                import asyncio
from app.core.logger import logger
# logger migrated to app.core.logger
                if hasattr(llm_service, 'chat') and asyncio.iscoroutinefunction(llm_service.chat):
                    messages = [{"role": "user", "content": prompt}]
                    answer = await llm_service.chat(messages)
                elif hasattr(llm_service, 'generate'):
                    if asyncio.iscoroutinefunction(llm_service.generate):
                        answer = await llm_service.generate(prompt)
                    else:
                        loop = asyncio.get_running_loop()
                        answer = await loop.run_in_executor(None, llm_service.generate, prompt)
                else:
                    answer = self._generate_fallback_answer(rag_response)
                rag_response.answer = answer
            except Exception as e:
                logger.error(f"LLM 生成失败: {e}")
                rag_response.answer = self._generate_fallback_answer(rag_response)
        else:
            rag_response.answer = self._generate_fallback_answer(rag_response)

        return rag_response

    def _build_rag_prompt(
        self, query: str, rag_response: RAGResponse, include_citations: bool
    ) -> str:
        """构建 RAG 提示"""
        prompt = f"""你是一个专业的审计 AI 助手。请基于以下信息回答用户的问题。

用户问题：{query}

相关法规：
"""

        if rag_response.citations:
            for i, citation in enumerate(rag_response.citations[:3], 1):
                prompt += f"{i}. {citation.regulation_name}"
                if citation.article_number:
                    prompt += f" {citation.article_number}"
                prompt += f"\n   {citation.content[:200]}...\n"
                if citation.is_verified:
                    prompt += f"   [已验证: {citation.verification_status}]\n"
        else:
            prompt += "未找到直接相关的法规条款\n"

        if rag_response.related_issues:
            prompt += "\n相关审计问题：\n"
            for issue in rag_response.related_issues[:2]:
                prompt += f"- {issue.get('name', '')}: {issue.get('text', '')[:100]}...\n"

        if rag_response.related_cases:
            prompt += "\n相关案例：\n"
            for case in rag_response.related_cases[:2]:
                prompt += f"- {case.get('title', '')}: {case.get('text', '')[:100]}...\n"

        if include_citations:
            prompt += "\n请在回答中明确引用相关法规条款，格式为：《法规名称》第X条"

        if rag_response.verification_result:
            status = rag_response.verification_result.get("status", "")
            if status in ["expired", "invalid"]:
                prompt += "\n注意：部分引用的法规可能已失效或无效，请谨慎使用。"

        prompt += "\n\n请提供专业、准确、有据可查的回答："

        return prompt

    def _generate_fallback_answer(self, rag_response: RAGResponse) -> str:
        """生成降级回答"""
        answer = f"关于「{rag_response.query}」的问题，我找到以下相关信息：\n\n"

        if rag_response.citations:
            answer += "相关法规依据：\n"
            for citation in rag_response.citations[:3]:
                answer += f"• {citation.regulation_name}"
                if citation.article_number:
                    answer += f" {citation.article_number}"
                answer += "\n"
                if citation.is_verified:
                    answer += f"  [验证状态: {citation.verification_status}]\n"

        if rag_response.related_issues:
            answer += "\n相关审计问题：\n"
            for issue in rag_response.related_issues[:2]:
                answer += f"• {issue.get('name', '')}\n"

        if rag_response.verification_result.get("suggestions"):
            answer += "\n建议：\n"
            for suggestion in rag_response.verification_result["suggestions"][:2]:
                answer += f"• {suggestion}\n"

        return answer

    def _calculate_confidence(
        self, citations: List[RegulationCitation], issues: List[Dict], cases: List[Dict]
    ) -> float:
        """计算置信度分数"""
        score = 0.0

        # 基于引用数量和质量
        if citations:
            score += min(len(citations) * 0.15, 0.4)
            verified_count = sum(1 for c in citations if c.is_verified)
            score += verified_count * 0.1

        # 基于相关问题
        if issues:
            score += min(len(issues) * 0.1, 0.2)

        # 基于相关案例
        if cases:
            score += min(len(cases) * 0.1, 0.2)

        return min(score, 1.0)

    def verify_citation(self, citation_text: str) -> Dict[str, Any]:
        """
        验证单个法规引用

        Args:
            citation_text: 引用文本，如"《审计法》第3条"

        Returns:
            验证结果
        """
        try:
            result = self.regulation_validator.validate_citation([citation_text])
            return {
                "valid": result.status.value in ["valid", "partially_valid"],
                "status": result.status.value,
                "message": result.message,
                "suggestions": result.suggestions,
            }
        except Exception as e:
            return {
                "valid": False,
                "status": "error",
                "message": f"验证失败: {str(e)}",
                "suggestions": [],
            }

    def suggest_regulations_for_issue(
        self, issue_name: str, issue_category: str, limit: int = 5
    ) -> List[Dict[str, Any]]:
        """
        为审计问题推荐适用的法规

        Args:
            issue_name: 问题名称
            issue_category: 问题类别
            limit: 返回数量限制

        Returns:
            推荐的法规列表
        """
        try:
            regulations = self.regulation_validator.suggest_regulations(
                issue_name, issue_category, limit
            )
            return [
                {
                    "id": reg.id,
                    "name": reg.name,
                    "type": reg.type.value,
                    "effective_date": reg.effective_date,
                    "issuing_authority": reg.issuing_authority,
                    "relevance_score": reg.relevance_score,
                }
                for reg in regulations
            ]
        except Exception as e:
            logger.error(f"推荐法规失败: {e}")
            return []

    def get_regulation_statistics(self) -> Dict[str, Any]:
        """获取法规统计信息"""
        stats = {"knowledge_base": 0, "legal_db": 0, "vector_store": 0}

        if self.knowledge_base and hasattr(self.knowledge_base, "regulation_db"):
            stats["knowledge_base"] = len(self.knowledge_base.regulation_db)

        if self.legal_db:
            try:
                db_stats = self.legal_db.get_statistics()
                stats["legal_db"] = db_stats.get("total_regulations", 0)
            except Exception as exc:
                logger.warning(f"[services.enhanced_rag_service] Unhandled Exception: {exc}", exc_info=True)
                pass

        return stats


# 全局实例
_enhanced_rag_service: Optional[EnhancedRAGService] = None


def get_enhanced_rag_service() -> EnhancedRAGService:
    """获取增强的 RAG 服务单例"""
    global _enhanced_rag_service
    if _enhanced_rag_service is None:
        _enhanced_rag_service = EnhancedRAGService()
    return _enhanced_rag_service
