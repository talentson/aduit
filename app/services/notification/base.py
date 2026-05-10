from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from enum import Enum


class Priority(str, Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class Message:
    title: str
    content: str
    recipients: List[str] = field(default_factory=list)
    priority: Priority = Priority.NORMAL
    channel_hints: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    template: str = ""
    template_vars: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SendResult:
    success: bool
    channel: str
    message_id: Optional[str] = None
    error: Optional[str] = None
    latency_ms: float = 0.0


@dataclass
class DispatchResult:
    message: Message
    results: List[SendResult]
    all_success: bool = False


class BaseChannel(ABC):
    @abstractmethod
    async def send(self, message: Message) -> SendResult:
        ...

    @abstractmethod
    async def is_available(self) -> bool:
        ...

    @property
    @abstractmethod
    def channel_name(self) -> str:
        ...