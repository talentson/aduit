"""
人机协同框架
实施七工程方法论：提示工程、上下文工程、驾驭工程、数据工程、知识工程、智能体工程、AI工程
"""

import time
import asyncio
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Callable, Tuple
from enum import Enum
from datetime import datetime

from app.core.logger import logger
from app.services.prompt_engineering import get_prompt_engine, PromptType, AuditScene
from app.services.ai_service_manager import chat, embed


class CollaborationMode(Enum):
    """协同模式"""
    HUMAN_LEAD = "human_lead"  # 人类主导
    AI_ASSIST = "ai_assist"     # AI辅助
    HYBRID = "hybrid"           # 混合模式
    AUTONOMOUS = "autonomous"   # 自主模式


class ContextType(Enum):
    """上下文类型"""
    AUDIT_PROJECT = "audit_project"  # 审计项目
    DOCUMENT = "document"            # 文档
    CONVERSATION = "conversation"    # 对话
    REGULATION = "regulation"        # 法规
    RISK = "risk"                    # 风险


@dataclass
class AuditContext:
    """审计上下文"""
    context_id: str
    context_type: ContextType
    content: Dict[str, Any]
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)


@dataclass
class HarnessConstraint:
    """驾驭约束"""
    constraint_id: str
    name: str
    description: str
    type: str  # 安全、合规、伦理等
    severity: str  # 高、中、低
    check_function: Callable[[Any], bool]
    violation_message: str


@dataclass
class KnowledgeSource:
    """知识源"""
    source_id: str
    name: str
    type: str  # 法规、案例、标准等
    content: str
    reliability: float  # 0-1
    last_updated: datetime = field(default_factory=datetime.now)


@dataclass
class AgentInfo:
    """智能体信息"""
    agent_id: str
    name: str
    role: str
    capabilities: List[str]
    responsibilities: List[str]
    collaboration_rules: Dict[str, Any]


class ContextEngine:
    """上下文工程"""
    
    def __init__(self):
        self.contexts: Dict[str, AuditContext] = {}
    
    def create_context(self, context_type: ContextType, content: Dict[str, Any]) -> str:
        """创建上下文"""
        context_id = f"ctx_{int(time.time() * 1000)}"
        context = AuditContext(
            context_id=context_id,
            context_type=context_type,
            content=content
        )
        self.contexts[context_id] = context
        return context_id
    
    def get_context(self, context_id: str) -> Optional[AuditContext]:
        """获取上下文"""
        return self.contexts.get(context_id)
    
    def update_context(self, context_id: str, updates: Dict[str, Any]) -> bool:
        """更新上下文"""
        if context_id not in self.contexts:
            return False
        
        context = self.contexts[context_id]
        context.content.update(updates)
        context.updated_at = datetime.now()
        return True
    
    def enrich_context(self, context_id: str, data_type: str, data: Any) -> bool:
        """丰富上下文"""
        if context_id not in self.contexts:
            return False
        
        context = self.contexts[context_id]
        if "enrichments" not in context.metadata:
            context.metadata["enrichments"] = {}
        
        context.metadata["enrichments"][data_type] = data
        context.updated_at = datetime.now()
        return True
    
    def get_relevant_contexts(self, query: str, context_types: List[ContextType] = None) -> List[AuditContext]:
        """获取相关上下文"""
        relevant_contexts = []
        
        for context in self.contexts.values():
            if context_types and context.context_type not in context_types:
                continue
            
            # 简单的相关性检查，实际应用中可以使用更复杂的算法
            content_str = str(context.content)
            if query.lower() in content_str.lower():
                relevant_contexts.append(context)
        
        return relevant_contexts


class HarnessEngine:
    """驾驭工程"""
    
    def __init__(self):
        self.constraints: List[HarnessConstraint] = []
        self._initialize_default_constraints()
    
    def _initialize_default_constraints(self):
        """初始化默认约束"""
        # 安全约束
        self.constraints.append(HarnessConstraint(
            constraint_id="sec_001",
            name="敏感信息保护",
            description="防止敏感信息泄露",
            type="安全",
            severity="高",
            check_function=lambda x: not any(keyword in str(x).lower() for keyword in ["密码", "密钥", "token"]),
            violation_message="检测到敏感信息，请移除后重试"
        ))
        
        # 合规约束
        self.constraints.append(HarnessConstraint(
            constraint_id="comp_001",
            name="审计法规合规",
            description="确保审计过程符合法规要求",
            type="合规",
            severity="高",
            check_function=lambda x: "合规" not in str(x) and "法规" not in str(x),
            violation_message="审计过程需要符合相关法规要求"
        ))
        
        # 伦理约束
        self.constraints.append(HarnessConstraint(
            constraint_id="eth_001",
            name="伦理审查",
            description="确保AI使用符合伦理规范",
            type="伦理",
            severity="中",
            check_function=lambda x: "伦理" not in str(x) and "公平" not in str(x),
            violation_message="AI使用需要符合伦理规范"
        ))
    
    def add_constraint(self, constraint: HarnessConstraint):
        """添加约束"""
        self.constraints.append(constraint)
    
    def check_constraints(self, data: Any) -> List[Tuple[HarnessConstraint, bool, str]]:
        """检查约束"""
        results = []
        
        for constraint in self.constraints:
            try:
                is_compliant = constraint.check_function(data)
                message = "" if is_compliant else constraint.violation_message
                results.append((constraint, is_compliant, message))
            except Exception as e:
                results.append((constraint, False, f"检查失败: {str(e)}"))
        
        return results
    
    def get_non_compliant_constraints(self, data: Any) -> List[Tuple[HarnessConstraint, str]]:
        """获取不合规的约束"""
        results = self.check_constraints(data)
        return [(constraint, message) for constraint, compliant, message in results if not compliant]


class DataEngine:
    """数据工程"""
    
    def __init__(self):
        self.data_sources: Dict[str, Any] = {}
    
    def register_data_source(self, source_id: str, source: Any, metadata: Dict[str, Any]):
        """注册数据源"""
        self.data_sources[source_id] = {
            "source": source,
            "metadata": metadata,
            "last_accessed": None
        }
    
    def get_data_source(self, source_id: str) -> Optional[Any]:
        """获取数据源"""
        if source_id not in self.data_sources:
            return None
        
        self.data_sources[source_id]["last_accessed"] = datetime.now()
        return self.data_sources[source_id]["source"]
    
    async def process_data(self, source_id: str, processing_function: Callable[[Any], Any]) -> Any:
        """处理数据"""
        source = self.get_data_source(source_id)
        if not source:
            return None
        
        try:
            result = processing_function(source)
            return result
        except Exception as e:
            logger.error(f"数据处理失败: {e}")
            return None
    
    def get_data_quality(self, source_id: str) -> Dict[str, Any]:
        """获取数据质量"""
        if source_id not in self.data_sources:
            return {"error": "数据源不存在"}
        
        source_info = self.data_sources[source_id]
        return {
            "source_id": source_id,
            "metadata": source_info["metadata"],
            "last_accessed": source_info["last_accessed"],
            "status": "active" if source_info["source"] else "inactive"
        }


class KnowledgeEngine:
    """知识工程"""
    
    def __init__(self):
        self.knowledge_sources: Dict[str, KnowledgeSource] = {}
    
    def add_knowledge_source(self, source: KnowledgeSource):
        """添加知识源"""
        self.knowledge_sources[source.source_id] = source
    
    def get_knowledge_source(self, source_id: str) -> Optional[KnowledgeSource]:
        """获取知识源"""
        return self.knowledge_sources.get(source_id)
    
    def search_knowledge(self, query: str, top_k: int = 5) -> List[KnowledgeSource]:
        """搜索知识"""
        results = []
        
        for source in self.knowledge_sources.values():
            # 简单的文本匹配，实际应用中可以使用更复杂的搜索算法
            if query.lower() in source.content.lower() or query.lower() in source.name.lower():
                results.append((source, source.reliability))
        
        # 按可靠性排序
        results.sort(key=lambda x: x[1], reverse=True)
        return [source for source, _ in results[:top_k]]
    
    async def enhance_with_knowledge(self, content: str, knowledge_type: str = None) -> str:
        """使用知识增强内容"""
        # 搜索相关知识
        relevant_knowledge = self.search_knowledge(content)
        
        if not relevant_knowledge:
            return content
        
        # 构建知识增强提示
        knowledge_context = "\n\n## 相关知识\n"
        for i, knowledge in enumerate(relevant_knowledge[:3]):
            knowledge_context += f"{i+1}. {knowledge.name}: {knowledge.content[:200]}...\n"
        
        return content + knowledge_context


class AgentEngine:
    """智能体工程"""
    
    def __init__(self):
        self.agents: Dict[str, AgentInfo] = {}
        self._initialize_default_agents()
    
    def _initialize_default_agents(self):
        """初始化默认智能体"""
        # 审计分析智能体
        self.agents["agent_audit_analyzer"] = AgentInfo(
            agent_id="agent_audit_analyzer",
            name="审计分析智能体",
            role="审计专家",
            capabilities=["文档分析", "问题识别", "风险评估"],
            responsibilities=["分析审计资料", "识别违规问题", "评估风险等级"],
            collaboration_rules={
                "primary": True,
                "can_delegate": True,
                "max_response_time": 30
            }
        )
        
        # 法规匹配智能体
        self.agents["agent_regulation"] = AgentInfo(
            agent_id="agent_regulation",
            name="法规匹配智能体",
            role="法务专家",
            capabilities=["法规检索", "条款匹配", "合规评估"],
            responsibilities=["查找相关法规", "匹配违规条款", "评估合规程度"],
            collaboration_rules={
                "primary": False,
                "can_delegate": False,
                "max_response_time": 20
            }
        )
        
        # 报告生成智能体
        self.agents["agent_report"] = AgentInfo(
            agent_id="agent_report",
            name="报告生成智能体",
            role="报告专家",
            capabilities=["报告撰写", "格式优化", "内容整合"],
            responsibilities=["撰写审计报告", "优化报告结构", "整合审计发现"],
            collaboration_rules={
                "primary": False,
                "can_delegate": False,
                "max_response_time": 45
            }
        )
    
    def add_agent(self, agent: AgentInfo):
        """添加智能体"""
        self.agents[agent.agent_id] = agent
    
    def get_agent(self, agent_id: str) -> Optional[AgentInfo]:
        """获取智能体"""
        return self.agents.get(agent_id)
    
    def select_agents_for_task(self, task_type: str) -> List[AgentInfo]:
        """选择适合任务的智能体"""
        suitable_agents = []
        
        task_capability_map = {
            "analysis": ["文档分析", "问题识别", "风险评估"],
            "regulation": ["法规检索", "条款匹配", "合规评估"],
            "report": ["报告撰写", "格式优化", "内容整合"]
        }
        
        required_capabilities = task_capability_map.get(task_type, [])
        
        for agent in self.agents.values():
            if any(cap in agent.capabilities for cap in required_capabilities):
                suitable_agents.append(agent)
        
        return suitable_agents
    
    async def orchestrate_agents(self, task: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """编排智能体协同"""
        # 选择适合的智能体
        suitable_agents = self.select_agents_for_task(task)
        
        if not suitable_agents:
            return {"error": "没有适合的智能体"}
        
        # 确定主智能体
        primary_agent = next((agent for agent in suitable_agents if agent.collaboration_rules.get("primary", False)), suitable_agents[0])
        
        # 构建协作计划
        plan = {
            "primary_agent": primary_agent.agent_id,
            "supporting_agents": [agent.agent_id for agent in suitable_agents if agent.agent_id != primary_agent.agent_id],
            "steps": []
        }
        
        # 为每个智能体分配任务
        for agent in suitable_agents:
            if agent.agent_id == primary_agent.agent_id:
                plan["steps"].append({
                    "agent_id": agent.agent_id,
                    "task": f"主导{task}任务",
                    "role": "primary"
                })
            else:
                plan["steps"].append({
                    "agent_id": agent.agent_id,
                    "task": f"辅助{task}任务",
                    "role": "supporting"
                })
        
        return plan


class HumanAICollaboration:
    """人机协同框架"""
    
    def __init__(self):
        self.context_engine = ContextEngine()
        self.harness_engine = HarnessEngine()
        self.data_engine = DataEngine()
        self.knowledge_engine = KnowledgeEngine()
        self.agent_engine = AgentEngine()
        self.prompt_engine = get_prompt_engine()
    
    async def collaborate(
        self,
        task: str,
        user_input: str,
        collaboration_mode: CollaborationMode = CollaborationMode.HYBRID,
        context_id: Optional[str] = None,
        options: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """执行人机协同"""
        options = options or {}
        
        # 1. 上下文处理
        if not context_id:
            context_id = self.context_engine.create_context(
                ContextType.CONVERSATION,
                {"user_input": user_input, "task": task}
            )
        else:
            self.context_engine.update_context(context_id, {"user_input": user_input})
        
        # 2. 约束检查
        constraints = self.harness_engine.get_non_compliant_constraints(user_input)
        if constraints:
            return {
                "success": False,
                "error": "约束检查失败",
                "constraints": [
                    {"name": c.name, "message": m} for c, m in constraints
                ]
            }
        
        # 3. 知识增强
        enhanced_input = await self.knowledge_engine.enhance_with_knowledge(user_input)
        
        # 4. 智能体编排
        agent_plan = await self.agent_engine.orchestrate_agents(task, {"input": enhanced_input})
        
        # 5. 提示词生成
        prompt_type = self._map_task_to_prompt_type(task)
        template = self.prompt_engine.select_best_template(prompt_type, AuditScene.FINANCIAL_AUDIT)
        
        if not template:
            return {"success": False, "error": "没有找到适合的提示词模板"}
        
        # 6. AI响应
        variables = {
            "user_input": enhanced_input,
            "task": task,
            "agent_plan": str(agent_plan),
            **options
        }
        
        prompt = self.prompt_engine.render_prompt(template.id, variables)
        
        # 7. 调用AI服务
        messages = [
            {"role": "system", "content": "你是一个专业的审计助手，与人类审计人员协同工作。"},
            {"role": "user", "content": prompt}
        ]
        
        try:
            ai_response = await chat(messages)
        except Exception as e:
            logger.error(f"AI响应失败: {e}")
            return {"success": False, "error": f"AI响应失败: {str(e)}"}
        
        # 8. 结果处理
        result = {
            "success": True,
            "context_id": context_id,
            "task": task,
            "user_input": user_input,
            "ai_response": ai_response,
            "agent_plan": agent_plan,
            "collaboration_mode": collaboration_mode.value
        }
        
        # 9. 更新上下文
        self.context_engine.update_context(context_id, {
            "ai_response": ai_response,
            "agent_plan": agent_plan
        })
        
        return result
    
    def _map_task_to_prompt_type(self, task: str) -> PromptType:
        """将任务映射到提示词类型"""
        task_map = {
            "分析": PromptType.AUDIT_ANALYSIS,
            "识别": PromptType.ISSUE_IDENTIFICATION,
            "法规": PromptType.REGULATION_MATCHING,
            "风险": PromptType.RISK_ASSESSMENT,
            "建议": PromptType.SUGGESTION_GENERATION,
            "报告": PromptType.REPORT_GENERATION,
            "问答": PromptType.KNOWLEDGE_QA,
            "实体": PromptType.ENTITY_EXTRACTION,
            "关系": PromptType.RELATION_EXTRACTION
        }
        
        for key, prompt_type in task_map.items():
            if key in task:
                return prompt_type
        
        return PromptType.AUDIT_ANALYSIS
    
    def get_collaboration_status(self, context_id: str) -> Dict[str, Any]:
        """获取协同状态"""
        context = self.context_engine.get_context(context_id)
        if not context:
            return {"error": "上下文不存在"}
        
        return {
            "context_id": context_id,
            "context_type": context.context_type.value,
            "created_at": context.created_at.isoformat(),
            "updated_at": context.updated_at.isoformat(),
            "content": context.content,
            "metadata": context.metadata
        }
    
    def register_data_source(self, source_id: str, source: Any, metadata: Dict[str, Any]):
        """注册数据源"""
        self.data_engine.register_data_source(source_id, source, metadata)
    
    def add_knowledge_source(self, source: KnowledgeSource):
        """添加知识源"""
        self.knowledge_engine.add_knowledge_source(source)
    
    def add_agent(self, agent: AgentInfo):
        """添加智能体"""
        self.agent_engine.add_agent(agent)
    
    def add_constraint(self, constraint: HarnessConstraint):
        """添加约束"""
        self.harness_engine.add_constraint(constraint)


# 全局人机协同框架实例
human_ai_collaboration = HumanAICollaboration()