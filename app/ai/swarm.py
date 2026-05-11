"""
AI Swarm Collaboration Module

This module implements AI Swarm Collaboration from Vibe Coding Guide,
enabling multiple AI agents to work together under human coordination.
"""

import asyncio
from app.core.logger import logger
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple

# logger migrated to app.core.logger
class AgentType(Enum):
    """AI Agent types"""

    ANALYZER = "analyzer"  # 审计分析代理
    DOCUMENT = "document"  # 文档处理代理
    REPORT = "report"  # 报告生成代理
    RESEARCHER = "researcher"  # 研究和数据收集代理
    COORDINATOR = "coordinator"  # 协调代理
    EXPERT = "expert"  # 领域专家代理


class TaskStatus(Enum):
    """Task status"""

    PENDING = "pending"  # 待处理
    IN_PROGRESS = "in_progress"  # 处理中
    COMPLETED = "completed"  # 已完成
    FAILED = "failed"  # 失败
    CANCELLED = "cancelled"  # 已取消


@dataclass
class Task:
    """Task data class"""

    id: str  # 任务ID
    type: str  # 任务类型
    description: str  # 任务描述
    priority: int = 1  # 优先级 (1-5, higher is more urgent)
    status: TaskStatus = TaskStatus.PENDING  # 任务状态
    assignee: Optional[str] = None  # 分配的代理
    data: Dict[str, Any] = field(default_factory=dict)  # 任务数据
    result: Optional[Any] = None  # 任务结果
    error: Optional[str] = None  # 错误信息
    created_at: float = field(default_factory=lambda: asyncio.get_event_loop().time())  # 创建时间
    started_at: Optional[float] = None  # 开始时间
    completed_at: Optional[float] = None  # 完成时间


@dataclass
class Agent:
    """AI Agent data class"""

    id: str  # 代理ID
    name: str  # 代理名称
    type: AgentType  # 代理类型
    capabilities: List[str]  # 代理能力
    is_available: bool = True  # 是否可用
    current_task: Optional[str] = None  # 当前任务ID
    performance: Dict[str, Any] = field(default_factory=dict)  # 性能统计


class AISwarmManager:
    """AI Swarm Manager"""

    def __init__(self, max_workers: int = 5):
        self.agents: Dict[str, Agent] = {}
        self.tasks: Dict[str, Task] = {}
        self.task_queue: List[Task] = []
        self.executor = ThreadPoolExecutor(max_workers=max_workers)
        self.lock = asyncio.Lock()
        self.event_loop = asyncio.get_event_loop()
        logger.info("AI Swarm Manager initialized")

    def register_agent(self, agent: Agent) -> bool:
        """
        Register a new agent

        Args:
            agent: Agent to register

        Returns:
            Whether registration was successful
        """
        if agent.id in self.agents:
            logger.warning(f"Agent {agent.id} already registered")
            return False

        self.agents[agent.id] = agent
        logger.info(f"Agent registered: {agent.name} ({agent.type.value})")
        return True

    def create_task(self, task: Task) -> str:
        """
        Create a new task

        Args:
            task: Task to create

        Returns:
            Task ID
        """
        self.tasks[task.id] = task
        self.task_queue.append(task)
        logger.info(f"Task created: {task.id} - {task.description}")
        return task.id

    async def assign_tasks(self) -> int:
        """
        Assign pending tasks to available agents

        Returns:
            Number of tasks assigned
        """
        async with self.lock:
            assigned = 0
            available_agents = [agent for agent in self.agents.values() if agent.is_available]

            # Sort tasks by priority (highest first)
            sorted_tasks = sorted(
                [t for t in self.task_queue if t.status == TaskStatus.PENDING],
                key=lambda x: -x.priority,
            )

            for task in sorted_tasks:
                if not available_agents:
                    break

                # Find the most suitable agent for the task
                agent = self._find_suitable_agent(task, available_agents)
                if agent:
                    # Assign task to agent
                    task.status = TaskStatus.IN_PROGRESS
                    task.assignee = agent.id
                    task.started_at = self.event_loop.time()
                    agent.is_available = False
                    agent.current_task = task.id

                    # Remove agent from available list
                    available_agents.remove(agent)

                    # Start task execution
                    self.event_loop.create_task(self._execute_task(task, agent))
                    assigned += 1
                    logger.info(f"Task {task.id} assigned to agent {agent.name}")

            return assigned

    def _find_suitable_agent(self, task: Task, available_agents: List[Agent]) -> Optional[Agent]:
        """
        Find the most suitable agent for a task

        Args:
            task: Task to assign
            available_agents: List of available agents

        Returns:
            Most suitable agent or None
        """
        # Simple matching based on agent type and task type
        for agent in available_agents:
            # Match agent type to task type
            if self._agent_matches_task(agent, task):
                return agent

        # If no perfect match, return any available agent
        return available_agents[0] if available_agents else None

    def _agent_matches_task(self, agent: Agent, task: Task) -> bool:
        """
        Check if agent matches task requirements

        Args:
            agent: Agent to check
            task: Task to check

        Returns:
            Whether agent matches task
        """
        # Map task types to agent types
        task_agent_mapping = {
            "analyze": AgentType.ANALYZER,
            "parse": AgentType.DOCUMENT,
            "generate": AgentType.REPORT,
            "research": AgentType.RESEARCHER,
            "coordinate": AgentType.COORDINATOR,
            "expert": AgentType.EXPERT,
        }

        # Get required agent type for task
        required_type = task_agent_mapping.get(task.type)
        if required_type:
            return agent.type == required_type

        # If no specific requirement, any agent can handle it
        return True

    async def _execute_task(self, task: Task, agent: Agent):
        """
        Execute a task with an agent

        Args:
            task: Task to execute
            agent: Agent to use
        """
        try:
            # Simulate task execution (replace with actual agent logic)
            await self._simulate_task_execution(task, agent)

            # Mark task as completed
            task.status = TaskStatus.COMPLETED
            task.completed_at = self.event_loop.time()

            # Update agent status
            agent.is_available = True
            agent.current_task = None

            # Update agent performance
            if "tasks_completed" not in agent.performance:
                agent.performance["tasks_completed"] = 0
            agent.performance["tasks_completed"] += 1

            logger.info(f"Task {task.id} completed by agent {agent.name}")

        except Exception as e:
            # Mark task as failed
            task.status = TaskStatus.FAILED
            task.error = str(e)
            task.completed_at = self.event_loop.time()

            # Update agent status
            agent.is_available = True
            agent.current_task = None

            logger.error(f"Task {task.id} failed: {e}")

    async def _simulate_task_execution(self, task: Task, agent: Agent):
        """
        Simulate task execution

        Args:
            task: Task to execute
            agent: Agent executing the task
        """
        # Simulate processing time based on task priority
        processing_time = 1.0 / task.priority
        await asyncio.sleep(processing_time)

        # Generate a simple result
        task.result = {
            "agent": agent.name,
            "task_type": task.type,
            "message": f"Task {task.id} processed by {agent.name}",
        }

    async def get_task_status(self, task_id: str) -> Optional[Task]:
        """
        Get task status

        Args:
            task_id: Task ID

        Returns:
            Task object or None
        """
        return self.tasks.get(task_id)

    async def get_agent_status(self, agent_id: str) -> Optional[Agent]:
        """
        Get agent status

        Args:
            agent_id: Agent ID

        Returns:
            Agent object or None
        """
        return self.agents.get(agent_id)

    async def get_all_tasks(self) -> List[Task]:
        """
        Get all tasks

        Returns:
            List of tasks
        """
        return list(self.tasks.values())

    async def get_all_agents(self) -> List[Agent]:
        """
        Get all agents

        Returns:
            List of agents
        """
        return list(self.agents.values())

    def shutdown(self):
        """
        Shutdown the swarm manager
        """
        self.executor.shutdown()
        logger.info("AI Swarm Manager shutdown")


class AISwarmCoordinator:
    """AI Swarm Coordinator"""

    def __init__(self, swarm_manager: AISwarmManager):
        self.swarm_manager = swarm_manager
        self.coordination_tasks = []
        logger.info("AI Swarm Coordinator initialized")

    async def coordinate_audit_analysis(
        self, project_name: str, audit_target: str, audit_period: str, parsed_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Coordinate an audit analysis workflow

        Args:
            project_name: Project name
            audit_target: Audit target
            audit_period: Audit period
            parsed_data: Parsed data

        Returns:
            Coordination result
        """
        # Create tasks for the workflow
        tasks = [
            Task(
                id=f"task_1",
                type="parse",
                description="Parse and extract information from documents",
                priority=3,
                data={"parsed_data": parsed_data},
            ),
            Task(
                id=f"task_2",
                type="analyze",
                description="Analyze audit data for issues",
                priority=5,
                data={
                    "project_name": project_name,
                    "audit_target": audit_target,
                    "audit_period": audit_period,
                },
            ),
            Task(
                id=f"task_3",
                type="research",
                description="Research relevant regulations and standards",
                priority=2,
            ),
            Task(id=f"task_4", type="generate", description="Generate audit report", priority=4),
        ]

        # Create tasks in the swarm
        task_ids = []
        for task in tasks:
            task_id = self.swarm_manager.create_task(task)
            task_ids.append(task_id)

        # Assign tasks
        await self.swarm_manager.assign_tasks()

        # Wait for all tasks to complete
        results = {}
        for task_id in task_ids:
            while True:
                task = await self.swarm_manager.get_task_status(task_id)
                if task.status in [TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED]:
                    results[task_id] = {
                        "status": task.status.value,
                        "result": task.result,
                        "error": task.error,
                    }
                    break
                await asyncio.sleep(0.5)

        return {
            "project_name": project_name,
            "audit_target": audit_target,
            "audit_period": audit_period,
            "tasks": results,
            "status": (
                "completed"
                if all(r["status"] == "completed" for r in results.values())
                else "partial"
            ),
        }

    async def coordinate_document_processing(self, documents: List[str]) -> Dict[str, Any]:
        """
        Coordinate document processing workflow

        Args:
            documents: List of document paths

        Returns:
            Coordination result
        """
        # Create tasks for document processing
        tasks = []
        for i, document in enumerate(documents):
            task = Task(
                id=f"doc_task_{i}",
                type="parse",
                description=f"Process document: {document}",
                priority=3,
                data={"document_path": document},
            )
            tasks.append(task)

        # Create tasks in the swarm
        task_ids = []
        for task in tasks:
            task_id = self.swarm_manager.create_task(task)
            task_ids.append(task_id)

        # Assign tasks
        await self.swarm_manager.assign_tasks()

        # Wait for all tasks to complete
        results = {}
        for task_id in task_ids:
            while True:
                task = await self.swarm_manager.get_task_status(task_id)
                if task.status in [TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED]:
                    results[task_id] = {
                        "status": task.status.value,
                        "result": task.result,
                        "error": task.error,
                    }
                    break
                await asyncio.sleep(0.5)

        return {
            "documents": documents,
            "tasks": results,
            "status": (
                "completed"
                if all(r["status"] == "completed" for r in results.values())
                else "partial"
            ),
        }


# Global swarm manager instance
swarm_manager = AISwarmManager()

# Global swarm coordinator instance
swarm_coordinator = AISwarmCoordinator(swarm_manager)


# Initialize default agents
def initialize_default_agents():
    """
    Initialize default AI agents
    """
    agents = [
        Agent(
            id="agent_analyzer_1",
            name="审计分析代理",
            type=AgentType.ANALYZER,
            capabilities=["规则分析", "语义分析", "上下文分析"],
        ),
        Agent(
            id="agent_document_1",
            name="文档处理代理",
            type=AgentType.DOCUMENT,
            capabilities=["文档解析", "文本提取", "表格处理"],
        ),
        Agent(
            id="agent_report_1",
            name="报告生成代理",
            type=AgentType.REPORT,
            capabilities=["报告生成", "格式处理", "内容组织"],
        ),
        Agent(
            id="agent_researcher_1",
            name="研究代理",
            type=AgentType.RESEARCHER,
            capabilities=["法规研究", "标准查询", "数据收集"],
        ),
        Agent(
            id="agent_coordinator_1",
            name="协调代理",
            type=AgentType.COORDINATOR,
            capabilities=["任务分配", "进度跟踪", "结果整合"],
        ),
    ]

    for agent in agents:
        swarm_manager.register_agent(agent)


# Initialize default agents on module load
initialize_default_agents()
