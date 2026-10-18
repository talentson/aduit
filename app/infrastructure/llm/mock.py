"""增强的 Mock LLM Provider - 用于测试与无 LLM 时的降级。

Round 27 增强:
  - 多模式响应:通用问答 / 审计问题识别 / 法规匹配
  - 可注入模式匹配器
  - 完全异步,无外部依赖
  - 可配置响应延迟模拟网络
"""
from __future__ import annotations

import asyncio
import random
import re
from typing import Any

# 审计问题模式 - 与 rule_engine 协同
_AUDIT_PATTERNS: list[tuple[re.Pattern[str], dict[str, str]]] = [
    (re.compile(r"化整为零|拆分标段|肢解"), {"type": "化整为零规避招标", "category": "招投标审计", "severity": "high", "regulation": "《招标投标法》第三条"}),
    (re.compile(r"白条入账|无票支出"), {"type": "白条入账", "category": "财务审计", "severity": "high", "regulation": "《会计法》第十四条"}),
    (re.compile(r"小金库|账外账"), {"type": "小金库", "category": "财务审计", "severity": "high", "regulation": "《审计法》第十八条"}),
    (re.compile(r"虚报|虚列"), {"type": "虚列支出", "category": "财务审计", "severity": "high", "regulation": "《财政违法行为处罚处分条例》"}),
    (re.compile(r"围标|串标|陪标"), {"type": "围标串标", "category": "招投标审计", "severity": "high", "regulation": "《招标投标法》第三十二条"}),
    (re.compile(r"阴阳合同"), {"type": "阴阳合同", "category": "合同审计", "severity": "high", "regulation": "《合同法》/《民法典》"}),
    (re.compile(r"截留|挪用"), {"type": "截留挪用专项资金", "category": "资金审计", "severity": "high", "regulation": "《审计法》第十七条"}),
    (re.compile(r"违规分包|违法分包"), {"type": "违规分包", "category": "工程审计", "severity": "medium", "regulation": "《建筑法》"}),
    (re.compile(r"重复计费|重复报销"), {"type": "重复计费", "category": "财务审计", "severity": "high", "regulation": "《会计法》第十四条"}),
    (re.compile(r"三公经费|公款吃喝"), {"type": "三公经费违规", "category": "经费审计", "severity": "medium", "regulation": "《党政机关厉行节约反对浪费条例》"}),
]


def _analyze_audit_text(text: str) -> str:
    """对审计文本做模式匹配 - 模拟 LLM 输出的 JSON。"""
    import json
    issues = []
    for pat, info in _AUDIT_PATTERNS:
        if pat.search(text):
            issues.append({
                "issue": info["type"],
                "category": info.get("category", "其他"),
                "severity": info["severity"],
                "regulation_basis": info["regulation"],
                "description": f"检测到关键词匹配: {pat.pattern}",
                # MockProvider 的正则命中，不是模型推理。此前写成 "llm"，
                # 会让审计员把 canned 文本当作 AI 结论引用（KNOWN_GAPS N16）。
                "source": "mock",
            })
    if not issues:
        # 通用回应
        return json.dumps({
            "issues": [],
            "summary": "未识别到明显审计问题,建议人工复核。",
        }, ensure_ascii=False)
    return json.dumps({
        "issues": issues,
        "summary": f"检测到 {len(issues)} 类审计问题,详见 issues 字段。",
    }, ensure_ascii=False)


def _estimate_tokens(text: str) -> int:
    """粗略估算 token 数(中英混合 ≈ len // 2)。"""
    return max(1, len(text) // 2)


class MockProvider:
    """Mock LLM Provider - 完全本地,无网络。"""

    def __init__(
        self,
        name: str = "mock",
        default_response: str | None = None,
        simulate_latency_ms: float = 0.0,
        error_rate: float = 0.0,
    ):
        self.provider_name = name
        self.model_name = "mock-model"
        self._default_response = default_response
        self._simulate_latency = simulate_latency_ms
        self._error_rate = max(0.0, min(1.0, error_rate))
        self._call_count = 0

    @property
    def name(self) -> str:
        return self.provider_name

    async def _maybe_simulate(self) -> None:
        if self._simulate_latency > 0:
            jitter = self._simulate_latency * 0.2
            delay = self._simulate_latency + random.uniform(-jitter, jitter)
            await asyncio.sleep(max(0.0, delay / 1000.0))

    def _maybe_error(self) -> None:
        if self._error_rate > 0 and random.random() < self._error_rate:
            from app.core.exceptions import LLMConnectionError
            raise LLMConnectionError("mock_provider_simulated_error")

    async def chat(self, messages: list[dict[str, Any]], temperature: float = 0.1) -> str:
        await self._maybe_simulate()
        self._maybe_error()
        self._call_count += 1
        return self._generate_response(messages)

    async def chat_stream(self, messages: list[dict[str, Any]], temperature: float = 0.1):
        await self._maybe_simulate()
        self._maybe_error()
        self._call_count += 1
        response = self._generate_response(messages)
        # 模拟流式输出 - 按词切片
        for chunk in [response[i:i + 20] for i in range(0, len(response), 20)]:
            await asyncio.sleep(0.01)
            yield chunk

    async def embed(self, text: str) -> list[float]:
        # 简单哈希向量(384 维)
        import hashlib
        h = hashlib.sha256(text.encode("utf-8")).digest()
        # 重复 12 次得到 384 字节
        raw = h * 12
        # 归一化到 [-1, 1]
        return [(b - 128) / 128.0 for b in raw[:384]]

    def _generate_response(self, messages: list[dict[str, Any]]) -> str:
        if self._default_response:
            return self._default_response
        # 提取最后一条 user 消息
        user_msg = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                user_msg = m.get("content", "")
                break
        if not user_msg:
            return "我已收到您的请求,但未提供具体内容。"
        # 判断是否审计分析任务
        if any(kw in user_msg for kw in ("审阅", "审计材料", "证据", "问题", "定性")):
            return _analyze_audit_text(user_msg)
        if any(kw in user_msg for kw in ("法规", "条款", "依据")):
            return '{"regulations": [{"name": "《审计法》", "article": "第十六条", "text": "审计机关对本级预算执行情况和其他财政收支情况进行审计监督。"}]}'
        # 通用回复
        return f"已处理您的请求: {user_msg[:50]}{'...' if len(user_msg) > 50 else ''}"


__all__ = ["MockProvider", "_AUDIT_PATTERNS", "_analyze_audit_text"]
