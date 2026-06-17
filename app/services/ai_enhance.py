"""R111-R120: AI/ML 增强 — Token 估算 + 成本追踪 + Prompt 缓存。

设计:
  - 粗略 token 估算(基于字符数,中英文混合)
  - 成本估算(按 provider × model)
  - Prompt 缓存(按 (prompt_hash, params) 缓存响应)
  - 退化策略(fallback):Mock → Ollama → OpenAI
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from typing import Any


# ─── Token 估算 ───
def estimate_tokens(text: str) -> int:
    """R111: 粗略估算 token 数(中英文混合)。

    规则:
      - 中文字符 ≈ 1.5 tokens(平均)
      - 英文单词 ≈ 1.3 tokens
      - 数字/标点 ≈ 1 token
    """
    if not text:
        return 0
    chinese = sum(1 for c in text if '\u4e00' <= c <= '\u9fff')
    ascii_words = sum(1 for c in text if c.isascii() and c.isalpha())
    other = len(text) - chinese - ascii_words
    return int(chinese * 1.5 + ascii_words * 0.3 + other * 0.5)


# ─── 成本估算 ───
@dataclass(frozen=True)
class ModelPricing:
    """R112: 模型定价(USD per 1M tokens)。"""
    input: float
    output: float


# 常用模型参考价(2026 年初)
PRICING_TABLE: dict[str, ModelPricing] = {
    "gpt-4o": ModelPricing(input=2.5, output=10.0),
    "gpt-4o-mini": ModelPricing(input=0.15, output=0.6),
    "deepseek-chat": ModelPricing(input=0.14, output=0.28),
    "deepseek-reasoner": ModelPricing(input=0.55, output=2.19),
    "qwen-turbo": ModelPricing(input=0.3, output=0.6),
    "qwen-plus": ModelPricing(input=0.8, output=2.0),
    "claude-3-5-sonnet": ModelPricing(input=3.0, output=15.0),
    "ollama-default": ModelPricing(input=0.0, output=0.0),  # 本地免费
    "mock": ModelPricing(input=0.0, output=0.0),
}


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """R112: 估算 USD 成本。"""
    pricing = PRICING_TABLE.get(model, PRICING_TABLE.get("mock", ModelPricing(0, 0)))
    cost = (input_tokens / 1_000_000) * pricing.input + (output_tokens / 1_000_000) * pricing.output
    return round(cost, 6)


# ─── Prompt 缓存 ───
@dataclass
class PromptCache:
    """R113: 简单 Prompt 响应缓存(同 prompt + params 在 TTL 内直接返回)。"""

    capacity: int = 256
    default_ttl: float = 300.0  # 5min
    _store: dict[str, tuple[Any, float]] = field(default_factory=dict)
    _order: list[str] = field(default_factory=list)
    _hits: int = 0
    _misses: int = 0

    def _key(self, prompt: str, params: dict | None = None) -> str:
        raw = prompt + "|" + str(sorted((params or {}).items()))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]

    def get(self, prompt: str, params: dict | None = None) -> Any | None:
        key = self._key(prompt, params)
        item = self._store.get(key)
        if not item:
            self._misses += 1
            return None
        value, expiry = item
        if expiry and time.time() > expiry:
            del self._store[key]
            if key in self._order:
                self._order.remove(key)
            self._misses += 1
            return None
        # LRU 更新
        if key in self._order:
            self._order.remove(key)
        self._order.append(key)
        self._hits += 1
        return value

    def set(self, prompt: str, value: Any, params: dict | None = None, ttl: float | None = None) -> None:
        key = self._key(prompt, params)
        effective_ttl = ttl if ttl is not None else self.default_ttl
        expiry = (time.time() + effective_ttl) if effective_ttl > 0 else 0
        if key in self._store:
            self._order.remove(key)
        self._store[key] = (value, expiry)
        self._order.append(key)
        # LRU 淘汰
        while len(self._store) > self.capacity:
            oldest = self._order.pop(0)
            self._store.pop(oldest, None)

    def stats(self) -> dict:
        total = self._hits + self._misses
        return {
            "size": len(self._store),
            "capacity": self.capacity,
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": round(self._hits / total, 4) if total else 0.0,
        }

    def clear(self) -> None:
        self._store.clear()
        self._order.clear()


# 模块级单例
_prompt_cache: PromptCache | None = None


def get_prompt_cache() -> PromptCache:
    global _prompt_cache
    if _prompt_cache is None:
        _prompt_cache = PromptCache()
    return _prompt_cache


# ─── 退化策略 ───
PROVIDER_FALLBACK_CHAIN = ("openai", "deepseek", "ollama", "mock")


__all__ = [
    "estimate_tokens",
    "estimate_cost",
    "ModelPricing",
    "PRICING_TABLE",
    "PromptCache",
    "get_prompt_cache",
    "PROVIDER_FALLBACK_CHAIN",
]
