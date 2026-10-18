"""LLM 分析输出的结构契约。

此前 ai_service 对模型返回只做 json.loads + .get()，字段缺失、severity 拼错、
issues 不是列表都会静默通过，最后被当作审计结论呈现。本模块把"模型必须返回什么"
写成可执行的契约：过不了校验的输出一律退回规则引擎，不允许进入结论字段。
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AIIssue(BaseModel):
    """单条模型识别出的审计问题。

    可选文本字段一律默认 None 而不是 ""：消费方（报告生成、技能）用
    ``dict.get(key, fallback)`` 取"未分类"这类兜底标签，键必须"缺字段时才
    缺席"。序列化时配合 ``model_dump(exclude_none=True)`` 恢复这一语义。
    """

    model_config = ConfigDict(extra="ignore")

    issue: str = Field(min_length=2)
    severity: Literal["high", "medium", "low"] = "medium"
    # allow_inf_nan=False：Infinity/NaN 一旦进入结论，JSONResponse
    # (allow_nan=False) 会在序列化时抛错，POST /analysis/analyze 直接 500。
    # 不加 ge=0：审计调整/冲抵里负金额是合法值。
    amount: float | None = Field(default=None, allow_inf_nan=False)
    regulation_basis: str | None = None
    category: str | None = None
    description: str | None = None

    @field_validator("severity", mode="before")
    @classmethod
    def _norm(cls, v: object) -> object:
        # 模型常带尾随空白或大小写混写（" HIGH "），归一化后再比对枚举。
        return v.strip().lower() if isinstance(v, str) else v

    @field_validator("amount", mode="before")
    @classmethod
    def _reject_bool(cls, v: object) -> object:
        # pydantic 宽松模式会把 True/False 静默转成 1.0/0.0，凭空造出金额；
        # 布尔不是金额，整次输出按不合契约退回规则引擎。
        if isinstance(v, bool):
            raise ValueError("amount 不接受布尔值")
        return v


class AIAnalysisPayload(BaseModel):
    """一次文档分析的模型输出整体。

    `model_validate_json` 对非法 JSON 与契约违规都抛 ValidationError，
    调用方只需 catch ValidationError，不需要再单独 catch
    `json.JSONDecodeError`。
    """

    model_config = ConfigDict(extra="ignore")

    issues: list[AIIssue] = Field(default_factory=list)
    summary: str = ""
    risk_level: Literal["high", "medium", "low"] = "medium"

    @field_validator("risk_level", mode="before")
    @classmethod
    def _norm_risk(cls, v: object) -> object:
        return v.strip().lower() if isinstance(v, str) else v


__all__ = ["AIAnalysisPayload", "AIIssue"]
