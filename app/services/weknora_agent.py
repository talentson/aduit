"""
WeKnora-style ReACT Agent
基于 ReACT (Reasoning + Acting) 范式的审计问题推理代理
"""

import json
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Callable

from app.core.logger import logger


class AgentAction(str, Enum):
    """代理动作类型"""
    SEARCH_REGULATION = "search_regulation"
    SEARCH_ISSUE = "search_issue"
    SEARCH_CASE = "search_case"
    SEARCH_ALL = "search_all"
    HYBRID_SEARCH = "hybrid_search"
    GET_RELATED = "get_related"
    ANALYZE = "analyze"
    ANSWER = "answer"


@dataclass
class AgentStep:
    """推理步骤"""
    step: int
    thought: str
    action: AgentAction
    observation: str
    is_final: bool = False


@dataclass
class AgentResponse:
    """代理响应"""
    query: str
    answer: str
    reasoning_steps: List[AgentStep]
    sources: List[Dict[str, Any]]
    confidence: float
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


class WeKnoraReACTAgent:
    """WeKnora 风格 ReACT 代理"""
    
    def __init__(self, knowledge_base=None):
        self.kb = knowledge_base
        self.max_iterations = 5
        self._ensure_kb()
    
    def _ensure_kb(self):
        """确保知识库已初始化"""
        if self.kb is None:
            from app.services.weknora_knowledge import weknora_kb
            self.kb = weknora_kb
    
    def _detect_intent(self, query: str) -> List[AgentAction]:
        """检测查询意图"""
        query_lower = query.lower()
        actions = []
        
        if any(kw in query_lower for kw in ["法规", "法律", "规定", "条例", "政策"]):
            actions.append(AgentAction.SEARCH_REGULATION)
        
        if any(kw in query_lower for kw in ["问题", "违规", "风险", "缺陷"]):
            actions.append(AgentAction.SEARCH_ISSUE)
        
        if any(kw in query_lower for kw in ["案例", "实例", "典型"]):
            actions.append(AgentAction.SEARCH_CASE)
        
        if any(kw in query_lower for kw in ["相关", "关联", "涉及"]):
            actions.append(AgentAction.GET_RELATED)
        
        if any(kw in query_lower for kw in ["分析", "解释", "为什么", "如何"]):
            actions.append(AgentAction.ANALYZE)
        
        if not actions:
            actions.append(AgentAction.HYBRID_SEARCH)
        
        return actions
    
    def _execute_action(self, action: AgentAction, query: str) -> str:
        """执行动作"""
        try:
            if action == AgentAction.SEARCH_REGULATION:
                results = self.kb.search_regulations(query)
                return f"找到 {len(results)} 条相关法规"
            
            elif action == AgentAction.SEARCH_ISSUE:
                results = self.kb.search_issues(query)
                return f"找到 {len(results)} 条相关问题"
            
            elif action == AgentAction.SEARCH_CASE:
                results = self.kb.search_cases(query)
                return f"找到 {len(results)} 条相关案例"
            
            elif action == AgentAction.HYBRID_SEARCH:
                results = self.kb.hybrid_search(query)
                return f"混合检索找到 {len(results)} 条相关知识"
            
            elif action == AgentAction.GET_RELATED:
                related = self.kb.get_related_knowledge(query)
                total = sum(len(v) for v in related.values())
                return f"找到 {total} 条关联知识"
            
            elif action == AgentAction.ANALYZE:
                related = self.kb.get_related_knowledge(query)
                return self._generate_analysis(query, related)
            
            return "未执行任何动作"
        
        except Exception as e:
            logger.error(f"执行动作失败: {e}")
            return f"执行出错: {str(e)}"
    
    def _generate_analysis(self, query: str, related: Dict) -> str:
        """生成分析结果"""
        parts = []
        
        if related.get("regulations"):
            regs = related["regulations"][:3]
            parts.append(f"相关法规: {', '.join([r.title for r in regs])}")
        
        if related.get("issues"):
            issues = related["issues"][:3]
            parts.append(f"涉及问题: {', '.join([i.title for i in issues])}")
        
        if related.get("cases"):
            cases = related["cases"][:2]
            parts.append(f"参考案例: {', '.join([c.title for c in cases])}")
        
        return "; ".join(parts) if parts else "未找到相关信息"
    
    def _generate_answer(self, query: str, related: Dict) -> str:
        """生成最终答案"""
        if not any(related.values()):
            return f"抱歉，未找到与「{query}」相关的审计知识。请尝试调整查询关键词。"
        
        answer_parts = [f"根据查询「{query}」:"]
        
        regs = related.get("regulations", [])
        if regs:
            answer_parts.append(f"\n【法规依据】")
            for reg in regs[:2]:
                answer_parts.append(f"- {reg.title}: {reg.content[:100]}...")
        
        issues = related.get("issues", [])
        if issues:
            answer_parts.append(f"\n【相关问题】")
            for issue in issues[:2]:
                answer_parts.append(f"- {issue.title}: {issue.content[:100]}...")
        
        cases = related.get("cases", [])
        if cases:
            answer_parts.append(f"\n【参考案例】")
            for case in cases[:2]:
                answer_parts.append(f"- {case.title}")
        
        return "\n".join(answer_parts)
    
    def _calculate_confidence(self, related: Dict) -> float:
        """计算置信度"""
        total = sum(len(v) for v in related.values())
        
        if total >= 5:
            return 0.9
        elif total >= 3:
            return 0.7
        elif total >= 1:
            return 0.5
        else:
            return 0.2
    
    def _collect_sources(self, related: Dict) -> List[Dict]:
        """收集来源"""
        sources = []
        
        for item in related.get("regulations", [])[:3]:
            sources.append({
                "type": "regulation",
                "title": item.title,
                "score": item.score,
                "source": item.source
            })
        
        for item in related.get("issues", [])[:3]:
            sources.append({
                "type": "issue",
                "title": item.title,
                "score": item.score,
                "source": item.source
            })
        
        for item in related.get("cases", [])[:2]:
            sources.append({
                "type": "case",
                "title": item.title,
                "score": item.score,
                "source": item.source
            })
        
        return sources
    
    def chat(self, query: str, use_reasoning: bool = True) -> AgentResponse:
        """
        聊天接口
        
        Args:
            query: 用户查询
            use_reasoning: 是否使用推理
        
        Returns:
            AgentResponse: 包含答案、推理步骤、来源等
        """
        reasoning_steps = []
        
        if use_reasoning:
            actions = self._detect_intent(query)
            
            for i, action in enumerate(actions[:self.max_iterations]):
                thought = f"我需要{action.value}来回答这个问题"
                observation = self._execute_action(action, query)
                
                step = AgentStep(
                    step=i + 1,
                    thought=thought,
                    action=action,
                    observation=observation,
                    is_final=(i == len(actions) - 1)
                )
                reasoning_steps.append(step)
                
                logger.info(f"Step {i+1}: {action.value} -> {observation}")
        
        related = self.kb.get_related_knowledge(query)
        
        answer = self._generate_answer(query, related)
        confidence = self._calculate_confidence(related)
        sources = self._collect_sources(related)
        
        return AgentResponse(
            query=query,
            answer=answer,
            reasoning_steps=reasoning_steps,
            sources=sources,
            confidence=confidence
        )
    
    def stream_chat(self, query: str) -> str:
        """流式响应 (简化版)"""
        response = self.chat(query)
        return response.answer


weknora_agent = WeKnoraReACTAgent()
