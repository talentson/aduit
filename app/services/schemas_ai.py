"""LLM 分析输出的结构契约。

此前 ai_service 对模型返回只做 json.loads + .get()，字段缺失、severity 拼错、
issues 不是列表都会静默通过，最后被当作审计结论呈现。本模块把"模型必须返回什么"
写成可执行的契约：过不了校验的输出一律退回规则引擎，不允许进入结论字段。
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AIIssue(BaseModel):
    """单条模型识别出的审计问题。"""

    model_config = ConfigDict(extra="ignore")

    issue: str = Field(min_length=2)
    severity: Literal["high", "medium", "low"] = "medium"
    amount: float | None = None
    regulation_basis: str = ""
    category: str = ""
    description: str = ""

    @field_validator("severity", mode="before")
    @classmethod
    def _norm(cls, v: object) -> object:
        return v.lower() if isinstance(v, str) else v


class AIAnalysisPayload(BaseModel):
    """一次文档分析的模型输出整体。

    `model_validate_json` 会把非法 JSON 也包装成 ValidationError，所以调用方只需
    catch ValidationError（以及等价的 json.JSONDecodeError）。
    """

    model_config = ConfigDict(extra="ignore")

    issues: list[AIIssue] = Field(default_factory=list)
    summary: str = ""
    risk_level: Literal["high", "medium", "low"] = "medium"

    @field_validator("risk_level", mode="before")
    @classmethod
    def _norm_risk(cls, v: object) -> object:
        return v.lower() if isinstance(v, str) else v


__all__ = ["AIAnalysisPayload", "AIIssue"]
