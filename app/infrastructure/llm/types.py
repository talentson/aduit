"""LLM 共享类型 - 跨 provider 一致的消息/响应抽象。

Round 21 增强:
  - 统一 Message / Response / Embedding 数据类
  - 消除 dict 散落导致的字段拼写错误
  - 支持序列化(to_dict / from_dict)
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal


Role = Literal["system", "user", "assistant", "tool"]


@dataclass
class Message:
    """统一的对话消息。"""

    role: Role
    content: str
    name: str | None = None  # tool 消息时使用
    tool_call_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"role": self.role, "content": self.content}
        if self.name:
            d["name"] = self.name
        if self.tool_call_id:
            d["tool_call_id"] = self.tool_call_id
        return d

    @classmethod
    def system(cls, content: str) -> "Message":
        return cls(role="system", content=content)

    @classmethod
    def user(cls, content: str) -> "Message":
        return cls(role="user", content=content)

    @classmethod
    def assistant(cls, content: str) -> "Message":
        return cls(role="assistant", content=content)


@dataclass
class Usage:
    """Token 使用统计。"""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            prompt_tokens=self.prompt_tokens + other.prompt_tokens,
            completion_tokens=self.completion_tokens + other.completion_tokens,
            total_tokens=self.total_tokens + other.total_tokens,
        )

    def to_dict(self) -> dict[str, int]:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
        }


@dataclass
class LLMResponse:
    """统一的 LLM 响应。"""

    content: str
    model: str = ""
    provider: str = ""
    usage: Usage = field(default_factory=Usage)
    finish_reason: str = "stop"  # stop / length / tool_calls / error
    request_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    duration_ms: float = 0.0
    cached: bool = False
    raw: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "content": self.content,
            "model": self.model,
            "provider": self.provider,
            "usage": self.usage.to_dict(),
            "finish_reason": self.finish_reason,
            "request_id": self.request_id,
            "duration_ms": self.duration_ms,
            "cached": self.cached,
        }


@dataclass
class EmbeddingResponse:
    """统一的 Embedding 响应。"""

    vector: list[float]
    model: str = ""
    provider: str = ""
    dimension: int = 0
    duration_ms: float = 0.0

    def __post_init__(self) -> None:
        if not self.dimension and self.vector:
            self.dimension = len(self.vector)

    def to_dict(self) -> dict[str, Any]:
        return {
            "dimension": self.dimension,
            "model": self.model,
            "provider": self.provider,
            "duration_ms": self.duration_ms,
        }


@dataclass
class ChatRequest:
    """统一的对话请求。"""

    messages: list[Message]
    temperature: float = 0.1
    max_tokens: int | None = None
    model: str | None = None  # 覆盖默认
    stream: bool = False
    top_p: float = 1.0
    stop: list[str] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_messages_dict(self) -> list[dict[str, Any]]:
        return [m.to_dict() for m in self.messages]


__all__ = [
    "Role",
    "Message",
    "Usage",
    "LLMResponse",
    "EmbeddingResponse",
    "ChatRequest",
]
