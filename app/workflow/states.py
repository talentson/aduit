"""状态机 - Round 51。

轻量级状态机实现,支持守卫检查与转换验证。
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.workflow.types import (
    AuditStage,
    AuditState,
    Transition,
    WorkflowDefinition,
    WorkflowInstance,
)


class InvalidTransitionError(ValueError):
    """非法状态转换异常。"""


@dataclass
class StateMachine:
    """状态机。

    将 WorkflowDefinition 包装为可执行的状态机,
    验证转换合法性、应用守卫条件、产出新实例。
    """

    definition: WorkflowDefinition
    _guard_registry: dict[str, Callable[..., bool]] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self._guard_registry is None:
            self._guard_registry = {}

    def register_guard(self, name: str, func: Callable[..., bool]) -> None:
        """注册守卫函数。"""
        self._guard_registry[name] = func

    def available_transitions(
        self,
        instance: WorkflowInstance,
        role: str = "",
    ) -> list[Transition]:
        """列出从当前阶段可执行的所有转换。

        Args:
            instance:工作流实例
            role:当前操作者角色,用于过滤有权执行的转换
        """
        candidates = self.definition.find_transitions(instance.current_stage)
        if not role:
            return candidates
        return [t for t in candidates if not t.required_role or t.required_role == role]

    def can_transition(
        self,
        instance: WorkflowInstance,
        target: AuditStage,
        role: str = "",
    ) -> tuple[bool, str]:
        """检查是否可转换到目标阶段。返回 (ok, reason)。"""
        if instance.state == AuditState.COMPLETED:
            return False, "工作流已完成"
        if instance.state == AuditState.CANCELLED:
            return False, "工作流已取消"

        candidates = self.available_transitions(instance, role=role)
        for t in candidates:
            if t.to_stage == target:
                # 守卫
                if t.guard and t.guard in self._guard_registry:
                    try:
                        ok = self._guard_registry[t.guard](instance)
                    except Exception as e:  # noqa: BLE001
                        return False, f"守卫执行失败: {e}"
                    if not ok:
                        return False, f"守卫 {t.guard} 不通过"
                return True, ""
        return False, f"没有从 {instance.current_stage.value} 到 {target.value} 的合法转换"

    def transition(
        self,
        instance: WorkflowInstance,
        target: AuditStage,
        role: str = "",
        actor: str = "",
    ) -> Transition:
        """执行转换。返回触发的 Transition,失败抛出异常。"""
        ok, reason = self.can_transition(instance, target, role=role)
        if not ok:
            raise InvalidTransitionError(reason)
        for t in self.definition.find_transitions(instance.current_stage):
            if t.to_stage == target:
                instance.current_stage = target
                if target in self.definition.terminal_stages:
                    instance.state = AuditState.COMPLETED
                instance.metadata["last_actor"] = actor
                instance.metadata["last_event"] = t.event
                return t
        # 理论上不会到这里(can_transition 已验证)
        raise InvalidTransitionError("未找到对应转换")

    def is_terminal(self, stage: AuditStage) -> bool:
        """判断阶段是否为终态。"""
        return stage in self.definition.terminal_stages

    def to_dict(self) -> dict[str, Any]:
        return {
            "definition": self.definition.to_dict(),
            "guards": list(self._guard_registry.keys()),
        }


__all__ = ["StateMachine", "InvalidTransitionError"]
