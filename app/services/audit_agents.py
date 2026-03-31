from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from enum import Enum
import json


class AgentType(Enum):
    ISSUE_ANALYSIS = "issue_analysis"
    REGULATION_RECOMMENDATION = "regulation_recommendation"
    CASE_MATCHING = "case_matching"
    GENERAL_CHAT = "general_chat"


@dataclass
class AgentRequest:
    query: str
    context: Dict[str, Any]
    agent_type: AgentType
    metadata: Optional[Dict] = None


@dataclass
class AgentResponse:
    success: bool
    result: Any
    agent_type: AgentType
    sources: List[str]
    confidence: float
    metadata: Dict


class BaseAuditAgent(ABC):
    """Base class for audit agents"""
    
    def __init__(self, name: str, description: str):
        self.name = name
        self.description = description
    
    @abstractmethod
    async def process(self, request: AgentRequest) -> AgentResponse:
        pass
    
    def _format_sources(self, sources: List[Dict]) -> str:
        formatted = []
        for s in sources[:5]:
            formatted.append(f"- {s.get('title', 'N/A')} (score: {s.get('score', 0):.2f})")
        return "\n".join(formatted)


class IssueAnalysisAgent(BaseAuditAgent):
    """审计问题分析Agent"""
    
    def __init__(self):
        super().__init__("IssueAnalysisAgent", "Analyzes audit issues and provides recommendations")
        self.llm_service = None
        self.hybrid_retrieval = None
    
    def set_services(self, llm_service, hybrid_retrieval):
        self.llm_service = llm_service
        self.hybrid_retrieval = hybrid_retrieval
    
    async def process(self, request: AgentRequest) -> AgentResponse:
        query = request.query
        context = request.context
        
        issue_description = context.get("description", query)
        category = context.get("category", "")
        severity = context.get("severity", "中等")
        amount = context.get("amount", 0)
        
        regulations = []
        cases = []
        
        if self.hybrid_retrieval:
            reg_results = self.hybrid_retrieval.search_regulations(
                issue_description, 
                status="有效"
            )
            regulations = [
                {"id": r.get("id"), "title": r.get("metadata", {}).get("title", ""), "score": r.get("final_score", 0)}
                for r in reg_results[:5]
            ]
            
            case_results = self.hybrid_retrieval.search(
                issue_description,
                category="审计案例",
                top_k=3
            )
            cases = [
                {"id": c.get("id"), "title": c.get("metadata", {}).get("title", ""), "score": c.get("final_score", 0)}
                for c in case_results[:3]
            ]
        
        prompt = f"""请分析以下审计问题:

问题描述: {issue_description}
问题类别: {category}
严重程度: {severity}
涉及金额: {amount}元

相关法规:
{json.dumps(regulations, ensure_ascii=False)}

相似案例:
{json.dumps(cases, ensure_ascii=False)}

请提供:
1. 问题定性分析
2. 法规依据引用
3. 处理建议
4. 风险评估"""

        try:
            result = await self._call_llm(prompt)
            confidence = 0.85
        except Exception as e:
            result = f"分析失败: {str(e)}"
            confidence = 0.3
        
        return AgentResponse(
            success=True,
            result=result,
            agent_type=AgentType.ISSUE_ANALYSIS,
            sources=["knowledge_base", "regulations", "cases"],
            confidence=confidence,
            metadata={
                "category": category,
                "severity": severity,
                "regulations_found": len(regulations),
                "cases_found": len(cases)
            }
        )
    
    async def _call_llm(self, prompt: str) -> str:
        if not self.llm_service:
            return "LLM服务未配置"
        return f"分析结果: {prompt[:100]}..."


class RegulationRecommendationAgent(BaseAuditAgent):
    """法规智能推荐Agent"""
    
    def __init__(self):
        super().__init__("RegulationRecommendationAgent", "Recommends relevant regulations")
        self.llm_service = None
        self.hybrid_retrieval = None
    
    def set_services(self, llm_service, hybrid_retrieval):
        self.llm_service = llm_service
        self.hybrid_retrieval = hybrid_retrieval
    
    async def process(self, request: AgentRequest) -> AgentResponse:
        query = request.query
        context = request.context
        
        keywords = context.get("keywords", query.split())
        audit_context = context.get("audit_context", query)
        preferred_status = context.get("status", "有效")
        level = context.get("level", "")
        
        regulations = []
        if self.hybrid_retrieval:
            results = self.hybrid_retrieval.search_regulations(
                " ".join(keywords),
                status=preferred_status if preferred_status != "全部" else None,
                level=level if level else None,
                top_k=10
            )
            
            regulations = [
                {
                    "id": r.get("id"),
                    "title": r.get("metadata", {}).get("title", ""),
                    "status": r.get("metadata", {}).get("status", ""),
                    "level": r.get("metadata", {}).get("level", ""),
                    "score": r.get("final_score", 0)
                }
                for r in results
            ]

        prompt = f"""请判断这些法规是否适用于当前审计场景:

审计场景: {audit_context}

待判断法规:
{json.dumps(regulations[:5], ensure_ascii=False)}

请分析每条法规的适用性并说明具体条款。"""

        try:
            result = await self._call_llm(prompt)
            confidence = 0.8
        except Exception as e:
            result = f"推荐失败: {str(e)}"
            confidence = 0.3

        return AgentResponse(
            success=True,
            result=result,
            agent_type=AgentType.REGULATION_RECOMMENDATION,
            sources=["knowledge_base"],
            confidence=confidence,
            metadata={
                "keywords": keywords,
                "regulations_found": len(regulations),
                "filters": {"status": preferred_status, "level": level}
            }
        )

    async def _call_llm(self, prompt: str) -> str:
        if not self.llm_service:
            return "LLM服务未配置"
        return f"推荐结果: {prompt[:100]}..."


class CaseMatchingAgent(BaseAuditAgent):
    """相似案例匹配Agent"""
    
    def __init__(self):
        super().__init__("CaseMatchingAgent", "Finds similar audit cases")
        self.llm_service = None
        self.hybrid_retrieval = None
        self.relationship_engine = None
    
    def set_services(self, llm_service, hybrid_retrieval, relationship_engine=None):
        self.llm_service = llm_service
        self.hybrid_retrieval = hybrid_retrieval
        self.relationship_engine = relationship_engine
    
    async def process(self, request: AgentRequest) -> AgentResponse:
        query = request.query
        context = request.context
        
        current_features = context.get("features", query)
        category = context.get("category", "")
        
        cases = []
        if self.hybrid_retrieval:
            results = self.hybrid_retrieval.search(
                current_features,
                category="审计案例" if category else "",
                top_k=10
            )
            
            cases = [
                {
                    "id": c.get("id"),
                    "title": c.get("metadata", {}).get("title", ""),
                    "summary": c.get("text", "")[:200],
                    "outcome": c.get("metadata", {}).get("outcome", ""),
                    "score": c.get("final_score", 0)
                }
                for c in results
            ]

        if self.relationship_engine and len(cases) > 1:
            similarity_scores = []
            for i in range(len(cases)):
                for j in range(i + 1, len(cases)):
                    sim = self.relationship_engine.infer_case_similarity(cases[i], cases[j])
                    similarity_scores.append((cases[i]["id"], cases[j]["id"], sim))
            
            similarity_scores.sort(key=lambda x: x[2], reverse=True)
            top_similar = similarity_scores[:3] if similarity_scores else []
        else:
            top_similar = []

        prompt = f"""请分析以下审计案例与当前审计的相似度:

当前审计特征: {current_features}

候选案例:
{json.dumps(cases[:5], ensure_ascii=False)}

最相似案例对:
{json.dumps(top_similar, ensure_ascii=False)}

请提供:
1. 最相似案例的详情
2. 当年处理方式
3. 对当前审计的启示
4. 风险相似度评估"""

        try:
            result = await self._call_llm(prompt)
            confidence = 0.75
        except Exception as e:
            result = f"匹配失败: {str(e)}"
            confidence = 0.3

        return AgentResponse(
            success=True,
            result=result,
            agent_type=AgentType.CASE_MATCHING,
            sources=["knowledge_base"],
            confidence=confidence,
            metadata={
                "cases_found": len(cases),
                "similar_pairs": len(top_similar)
            }
        )

    async def _call_llm(self, prompt: str) -> str:
        if not self.llm_service:
            return "LLM服务未配置"
        return f"匹配结果: {prompt[:100]}..."


class AgentOrchestrator:
    """Agent编排器 - 路由和协调"""
    
    def __init__(self):
        self.agents = {}
        self.router_prompt = """请判断用户意图:
- 如果是分析审计问题 -> issue_analysis
- 如果是查找相关法规 -> regulation_recommendation  
- 如果是查找相似案例 -> case_matching
- 其他 -> general_chat

用户问题: {query}

请直接返回意图类型，不要其他内容。"""
    
    def register_agent(self, agent_type: AgentType, agent: BaseAuditAgent):
        self.agents[agent_type] = agent
    
    async def route(self, query: str, context: Dict) -> AgentType:
        for keyword in ["分析", "问题", "定性", "处理"]:
            if keyword in query:
                return AgentType.ISSUE_ANALYSIS
        
        for keyword in ["法规", "条款", "依据", "适用"]:
            if keyword in query:
                return AgentType.REGULATION_RECOMMENDATION
        
        for keyword in ["案例", "相似", "历史", "以前"]:
            if keyword in query:
                return AgentType.CASE_MATCHING
        
        return AgentType.GENERAL_CHAT
    
    async def process(self, query: str, context: Dict = None) -> AgentResponse:
        context = context or {}
        
        agent_type = await self.route(query, context)
        
        agent = self.agents.get(agent_type)
        if not agent:
            return AgentResponse(
                success=False,
                result=f"Agent {agent_type.value} not found",
                agent_type=agent_type,
                sources=[],
                confidence=0.0,
                metadata={}
            )
        
        request = AgentRequest(
            query=query,
            context=context,
            agent_type=agent_type
        )
        
        return await agent.process(request)


_orchestrator = None


def get_agent_orchestrator() -> AgentOrchestrator:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = AgentOrchestrator()
        _orchestrator.register_agent(AgentType.ISSUE_ANALYSIS, IssueAnalysisAgent())
        _orchestrator.register_agent(AgentType.REGULATION_RECOMMENDATION, RegulationRecommendationAgent())
        _orchestrator.register_agent(AgentType.CASE_MATCHING, CaseMatchingAgent())
    return _orchestrator