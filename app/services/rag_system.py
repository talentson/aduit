import os
import re
from typing import Dict, List, Any, Optional

from app.services.vector_model import vector_store_manager, get_embedding_pipeline
from app.services.knowledge_base import AuditKnowledgeBase


class RAGSystem:
    """检索增强生成(RAG)系统"""

    def __init__(self):
        self.knowledge_base = AuditKnowledgeBase()
        self.vector_store_name = "audit_knowledge"
        self._init_vector_store()

    def _init_vector_store(self):
        """初始化向量存储"""
        try:
            # 检查向量存储是否存在
            if self.vector_store_name not in vector_store_manager.list_stores():
                # 初始化嵌入流水线
                embedding_pipeline = get_embedding_pipeline()
                
                # 创建向量存储
                vector_store_manager.create_vector_store(
                    self.vector_store_name,
                    embedding_pipeline.model
                )
                
                # 向向量存储添加知识库内容
                self._add_knowledge_to_vector_store()
        except Exception as e:
            logger.info(f"初始化向量存储失败: {e}")

    def _add_knowledge_to_vector_store(self):
        """向向量存储添加知识库内容"""
        documents = []
        
        # 添加法规库
        for regulation in self.knowledge_base.regulation_db:
            documents.append({
                "text": f"{regulation['name']}: {regulation['content']}",
                "type": "regulation",
                "id": regulation['id'],
                "name": regulation['name'],
                "category": regulation.get('type', '法律')
            })
        
        # 添加问题库
        for issue in self.knowledge_base.issue_db:
            documents.append({
                "text": f"{issue['name']}: {issue['description']}",
                "type": "issue",
                "id": issue['id'],
                "name": issue['name'],
                "category": issue['category'],
                "severity": issue['severity']
            })
        
        # 添加案例库
        for case in self.knowledge_base.case_db:
            documents.append({
                "text": f"{case['title']}: {case['summary']}",
                "type": "case",
                "id": case['id'],
                "title": case['title'],
                "category": case['category']
            })
        
        # 批量添加文档到向量存储
        if documents:
            vector_store_manager.add_documents(self.vector_store_name, documents)

    def search(self, query: str, k: int = 5) -> List[Dict[str, Any]]:
        """搜索知识库"""
        try:
            # 向量搜索
            vector_results = vector_store_manager.search(self.vector_store_name, query, k)
            
            # 重排序
            reranked_results = self._rerank_results(query, vector_results)
            
            # 丰富结果
            enriched_results = self._enrich_results(reranked_results)
            
            return enriched_results
        except Exception as e:
            logger.info(f"搜索失败: {e}")
            # 回退到传统搜索
            return self._fallback_search(query, k)

    def _rerank_results(self, query: str, results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """重排序搜索结果"""
        # 简单的重排序逻辑：基于相似度和类型权重
        weighted_results = []
        
        type_weights = {
            "regulation": 1.2,  # 法规权重较高
            "issue": 1.0,       # 问题权重中等
            "case": 0.8         # 案例权重较低
        }
        
        for result in results:
            metadata = result.get('metadata', {})
            similarity = result.get('similarity', 0)
            doc_type = metadata.get('type', 'general')
            
            # 计算加权分数
            weight = type_weights.get(doc_type, 1.0)
            weighted_score = similarity * weight
            
            result['weighted_score'] = weighted_score
            weighted_results.append(result)
        
        # 按加权分数排序
        weighted_results.sort(key=lambda x: x.get('weighted_score', 0), reverse=True)
        
        return weighted_results

    def _enrich_results(self, results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """丰富搜索结果"""
        enriched = []
        
        for result in results:
            metadata = result.get('metadata', {})
            doc_type = metadata.get('type')
            doc_id = metadata.get('id')
            
            # 根据类型获取详细信息
            if doc_type == 'regulation':
                detail = next((r for r in self.knowledge_base.regulation_db if r['id'] == doc_id), None)
            elif doc_type == 'issue':
                detail = next((i for i in self.knowledge_base.issue_db if i['id'] == doc_id), None)
            elif doc_type == 'case':
                detail = next((c for c in self.knowledge_base.case_db if c['id'] == doc_id), None)
            else:
                detail = None
            
            if detail:
                result['detail'] = detail
            
            enriched.append(result)
        
        return enriched

    def _fallback_search(self, query: str, k: int = 5) -> List[Dict[str, Any]]:
        """传统搜索作为回退"""
        results = []
        
        # 搜索法规
        regulation_results = self.knowledge_base.search_regulations(query)
        for reg in regulation_results[:k//3]:
            results.append({
                "metadata": {
                    "type": "regulation",
                    "id": reg['id'],
                    "name": reg['name'],
                    "category": reg.get('type', '法律')
                },
                "detail": reg,
                "similarity": 0.8,  # 模拟相似度
                "weighted_score": 0.8
            })
        
        # 搜索问题
        issue_results = self.knowledge_base.search_issues(query)
        for issue in issue_results[:k//3]:
            results.append({
                "metadata": {
                    "type": "issue",
                    "id": issue['id'],
                    "name": issue['name'],
                    "category": issue['category'],
                    "severity": issue['severity']
                },
                "detail": issue,
                "similarity": 0.7,  # 模拟相似度
                "weighted_score": 0.7
            })
        
        # 搜索案例
        case_results = self.knowledge_base.search_cases(query)
        for case in case_results[:k//3]:
            results.append({
                "metadata": {
                    "type": "case",
                    "id": case['id'],
                    "title": case['title'],
                    "category": case['category']
                },
                "detail": case,
                "similarity": 0.6,  # 模拟相似度
                "weighted_score": 0.6
            })
        
        # 排序
        results.sort(key=lambda x: x.get('weighted_score', 0), reverse=True)
        
        return results[:k]

    def add_document(self, text: str, metadata: Dict[str, Any]) -> bool:
        """添加新文档到知识库"""
        try:
            # 添加到向量存储
            vector_store_manager.add_documents(self.vector_store_name, [{
                "text": text,
                **metadata
            }])
            
            # 根据类型添加到相应的知识库
            doc_type = metadata.get('type')
            if doc_type == 'regulation':
                # 生成新的法规ID
                new_id = f"R{len(self.knowledge_base.regulation_db) + 1:03d}"
                self.knowledge_base.regulation_db.append({
                    "id": new_id,
                    "name": metadata.get('name', '新法规'),
                    "type": metadata.get('category', '法规'),
                    "content": text,
                    "key_points": metadata.get('key_points', []),
                    "related_issues": metadata.get('related_issues', [])
                })
            elif doc_type == 'issue':
                # 生成新的问题ID
                new_id = f"I{len(self.knowledge_base.issue_db) + 1:03d}"
                self.knowledge_base.issue_db.append({
                    "id": new_id,
                    "category": metadata.get('category', '其他'),
                    "name": metadata.get('name', '新问题'),
                    "keywords": metadata.get('keywords', []),
                    "description": text,
                    "severity": metadata.get('severity', '一般'),
                    "regulations": metadata.get('regulations', []),
                    "handling": metadata.get('handling', ''),
                    "suggestion": metadata.get('suggestion', '')
                })
            elif doc_type == 'case':
                # 生成新的案例ID
                new_id = f"C{len(self.knowledge_base.case_db) + 1:03d}"
                self.knowledge_base.case_db.append({
                    "id": new_id,
                    "title": metadata.get('title', '新案例'),
                    "category": metadata.get('category', '其他'),
                    "case_type": metadata.get('case_type', '案例'),
                    "summary": text,
                    "key_facts": metadata.get('key_facts', []),
                    "legal_basis": metadata.get('legal_basis', []),
                    "handling_result": metadata.get('handling_result', ''),
                    "lessons": metadata.get('lessons', '')
                })
            
            return True
        except Exception as e:
            logger.info(f"添加文档失败: {e}")
            return False

    def get_related_knowledge(self, query: str, k: int = 3) -> Dict[str, List[Any]]:
        """获取相关知识"""
        results = self.search(query, k * 3)  # 获取更多结果以分类
        
        related = {
            "regulations": [],
            "issues": [],
            "cases": []
        }
        
        for result in results:
            metadata = result.get('metadata', {})
            doc_type = metadata.get('type')
            detail = result.get('detail')
            
            if detail:
                if doc_type == 'regulation':
                    related['regulations'].append(detail)
                elif doc_type == 'issue':
                    related['issues'].append(detail)
                elif doc_type == 'case':
                    related['cases'].append(detail)
        
        # 限制每个类别的结果数量
        related['regulations'] = related['regulations'][:k]
        related['issues'] = related['issues'][:k]
        related['cases'] = related['cases'][:k]
        
        return related


class AIAssistant:
    """AI助手"""

    def __init__(self):
        self.rag_system = RAGSystem()
        self.llm_manager = None
        self._init_llm_manager()

    def _init_llm_manager(self):
        """初始化LLM管理器"""
        try:
            from app.services.llm_service import llm_manager
            self.llm_manager = llm_manager
        except Exception as e:
            logger.info(f"初始化LLM管理器失败: {e}")

    def answer_question(self, question: str) -> Dict[str, Any]:
        """回答审计相关问题"""
        # 检索相关知识
        related_knowledge = self.rag_system.get_related_knowledge(question)
        
        # 构建提示
        prompt = self._build_prompt(question, related_knowledge)
        
        # 调用LLM生成回答
        if self.llm_manager:
            try:
                # 使用Ollama Qwen3:8B模型
                answer = self.llm_manager.generate("ollama-qwen3-8b", prompt)
            except Exception as e:
                logger.info(f"LLM调用失败: {e}")
                answer = self._fallback_answer(question, related_knowledge)
        else:
            answer = self._fallback_answer(question, related_knowledge)
        
        return {
            "question": question,
            "answer": answer,
            "related_knowledge": related_knowledge
        }

    def _build_prompt(self, question: str, related_knowledge: Dict[str, List[Any]]) -> str:
        """构建提示"""
        prompt = f"你是一个专业的审计助手，请回答以下问题：\n\n{question}\n\n"
        
        if related_knowledge['regulations']:
            prompt += "相关法规：\n"
            for reg in related_knowledge['regulations'][:2]:
                prompt += f"- {reg['name']}: {reg['content'][:200]}...\n"
            prompt += "\n"
        
        if related_knowledge['issues']:
            prompt += "相关问题：\n"
            for issue in related_knowledge['issues'][:2]:
                prompt += f"- {issue['name']}: {issue['description'][:200]}...\n"
            prompt += "\n"
        
        if related_knowledge['cases']:
            prompt += "相关案例：\n"
            for case in related_knowledge['cases'][:2]:
                prompt += f"- {case['title']}: {case['summary'][:200]}...\n"
            prompt += "\n"
        
        prompt += "请基于以上信息，提供专业、准确的回答。"
        
        return prompt

    def _fallback_answer(self, question: str, related_knowledge: Dict[str, List[Any]]) -> str:
        """回退回答"""
        answer = f"关于'{question}'的问题，我找到以下相关信息：\n\n"
        
        if related_knowledge['regulations']:
            answer += "相关法规：\n"
            for reg in related_knowledge['regulations'][:2]:
                answer += f"- {reg['name']}\n"
            answer += "\n"
        
        if related_knowledge['issues']:
            answer += "相关问题：\n"
            for issue in related_knowledge['issues'][:2]:
                answer += f"- {issue['name']}\n"
            answer += "\n"
        
        if related_knowledge['cases']:
            answer += "相关案例：\n"
            for case in related_knowledge['cases'][:2]:
                answer += f"- {case['title']}\n"
            answer += "\n"
        
        answer += "请根据以上信息参考。"
        
        return answer

    def analyze_document(self, document_text: str) -> Dict[str, Any]:
        """分析文档中的审计问题"""
        # 提取关键词
        keywords = self._extract_keywords(document_text)
        
        # 搜索相关问题
        issues = []
        for keyword in keywords[:5]:  # 只使用前5个关键词
            related = self.rag_system.search(keyword, 3)
            for result in related:
                if result.get('metadata', {}).get('type') == 'issue':
                    issues.append(result)
        
        # 去重
        unique_issues = []
        seen_ids = set()
        for issue in issues:
            issue_id = issue.get('metadata', {}).get('id')
            if issue_id and issue_id not in seen_ids:
                seen_ids.add(issue_id)
                unique_issues.append(issue)
        
        # 构建分析结果
        analysis = {
            "keywords": keywords[:10],  # 只返回前10个关键词
            "issues": unique_issues,
            "summary": f"在文档中发现{len(unique_issues)}个潜在审计问题"
        }
        
        return analysis

    def _extract_keywords(self, text: str) -> List[str]:
        """提取关键词"""
        # 简单的关键词提取逻辑
        keywords = []
        
        # 从问题库中提取关键词
        for issue in self.rag_system.knowledge_base.issue_db:
            for kw in issue.get('keywords', []):
                if kw in text and kw not in keywords:
                    keywords.append(kw)
        
        # 如果没有找到关键词，返回一些常见审计关键词
        if not keywords:
            common_keywords = ["违规", "问题", "缺陷", "不足", "建议", "整改", "财务", "预算", "资产", "采购"]
            for kw in common_keywords:
                if kw in text and kw not in keywords:
                    keywords.append(kw)
        
        return keywords


# 全局RAG系统实例
rag_system = RAGSystem()

# 全局AI助手实例
audit_ai_assistant = AIAssistant()
