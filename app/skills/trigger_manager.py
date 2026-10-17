"""审计技能智能融合Agent - 触发器管理器

管理多种触发源，在合适时机自动触发Agent执行技能组合。
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.core.logging import get_logger

logger = get_logger("audit.skills.trigger")


class TriggerEvent:
    def __init__(
        self,
        event_type: str,
        scene: str,
        query: str = "",
        documents: list[dict[str, Any]] | None = None,
        project_id: str | None = None,
        user_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ):
        self.event_type = event_type
        self.scene = scene
        self.query = query
        self.documents = documents or []
        self.project_id = project_id
        self.user_id = user_id
        self.metadata = metadata or {}


class TriggerManager:
    _instance = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, agent: Any = None):
        if hasattr(self, "_initialized") and self._initialized:
            if agent:
                self.agent = agent
            return
        self.agent = agent
        self._handlers: dict[str, list[Callable]] = {}
        self._event_log: list[dict[str, Any]] = []
        self._initialized = True
        logger.info("TriggerManager初始化完成")

    @classmethod
    def get_instance(cls) -> TriggerManager:
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def register_handler(self, event_type: str, handler: Callable) -> None:
        if event_type not in self._handlers:
            self._handlers[event_type] = []
        self._handlers[event_type].append(handler)
        logger.info(f"注册事件处理器: {event_type}")

    async def trigger(self, event: TriggerEvent) -> Any:
        logger.info(f"触发事件: type={event.event_type}, scene={event.scene}")

        self._event_log.append({
            "event_type": event.event_type,
            "scene": event.scene,
            "query": event.query[:100],
            "project_id": event.project_id,
        })

        for handler in self._handlers.get(event.event_type, []):
            try:
                await handler(event)
            except Exception as e:
                logger.error(f"事件处理器{event.event_type}执行失败: {e}")

        if self.agent:
            try:
                result = await self.agent.run(
                    query=event.query,
                    scene=event.scene,
                    event_type=event.event_type,
                    auto_trigger=True,
                    documents=event.documents,
                    project_id=event.project_id,
                    user_id=event.user_id,
                    metadata=event.metadata,
                )
                logger.info(
                    f"事件{event.event_type}自动触发完成: "
                    f"success={result.success}, "
                    f"skills={result.skills_used[:3] if result.skills_used else []}"
                )
                return result
            except Exception as e:
                logger.error(f"自动触发Agent执行失败: {e}", exc_info=True)
                return None

        return None

    @staticmethod
    def chat_message(
        message: str,
        user_id: str | None = None,
        project_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> TriggerEvent:
        query = message
        return TriggerEvent(
            event_type="chat_message",
            scene="chat",
            query=query,
            user_id=user_id,
            project_id=project_id,
            metadata=metadata or {},
        )

    @staticmethod
    def document_uploaded(
        document_info: dict[str, Any],
        project_id: str | None = None,
        user_id: str | None = None,
    ) -> TriggerEvent:
        doc_name = document_info.get("filename", document_info.get("name", "文档"))
        query = f"分析上传的文档: {doc_name}"
        return TriggerEvent(
            event_type="document_uploaded",
            scene="document_upload",
            query=query,
            documents=[document_info],
            project_id=project_id,
            user_id=user_id,
            metadata={"document": document_info},
        )

    @staticmethod
    def document_analysis_complete(
        analysis_result: dict[str, Any],
        project_id: str | None = None,
        user_id: str | None = None,
    ) -> TriggerEvent:
        query = "文档分析完成，进行风险评估和法规引用"
        return TriggerEvent(
            event_type="document_analysis_complete",
            scene="document_upload",
            query=query,
            documents=analysis_result.get("documents", []),
            project_id=project_id,
            user_id=user_id,
            metadata={"analysis": analysis_result},
        )

    @staticmethod
    def project_created(
        project_type: str = "general",
        project_name: str = "",
        project_id: str | None = None,
        user_id: str | None = None,
    ) -> TriggerEvent:
        query = f"新审计项目创建: {project_name or project_type}，提供审计方法论指导和方案建议"
        return TriggerEvent(
            event_type="project_created",
            scene="project_created",
            query=query,
            project_id=project_id,
            user_id=user_id,
            metadata={"project_type": project_type, "project_name": project_name},
        )

    @staticmethod
    def issue_identified(
        issues: list[dict[str, Any]],
        context_summary: str = "",
        project_id: str | None = None,
        user_id: str | None = None,
    ) -> TriggerEvent:
        issue_count = len(issues)
        query = f"识别出{issue_count}个审计问题，进行定性、法规引用和风险评级。{context_summary}"
        return TriggerEvent(
            event_type="issue_identified",
            scene="issue_identified",
            query=query,
            project_id=project_id,
            user_id=user_id,
            metadata={"issues": issues, "context_summary": context_summary},
        )

    @staticmethod
    def report_requested(
        report_type: str,
        context_info: dict[str, Any] | None = None,
        project_id: str | None = None,
        user_id: str | None = None,
    ) -> TriggerEvent:
        query = f"生成{report_type}审计报告"
        return TriggerEvent(
            event_type="report_requested",
            scene="report_generation",
            query=query,
            project_id=project_id,
            user_id=user_id,
            metadata={"report_type": report_type, "context": context_info or {}},
        )

    @staticmethod
    def rectification_started(
        issues: list[dict[str, Any]] | None = None,
        project_id: str | None = None,
        user_id: str | None = None,
    ) -> TriggerEvent:
        query = "整改阶段开始，提供整改建议、责任认定和制度完善方案"
        return TriggerEvent(
            event_type="rectification_started",
            scene="rectification",
            query=query,
            project_id=project_id,
            user_id=user_id,
            metadata={"issues": issues or []},
        )
