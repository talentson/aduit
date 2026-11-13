"""N111：抽取结果的 `method` 必须带 provider 身份，`mock` 不得记成 `llm`。

修前形状（2026-11-13 实测，`LLM_PROVIDER=mock`）：
`provider.provider_name = "mock"` 而 `result.method = "llm"`，且 `ExtractionResult`
根本没有 provider 字段；`app/api/graph.py` 按 `method == "llm"` 累加 `llm_extracted`，
于是一份 canned 正则产物会被记成"大模型抽取"。

这两个用例钉住修后的口径：
  - provider 是 mock ⇒ `method == "mock"`、`provider == "mock"`，绝不是 `"llm"`；
  - provider 是别家 ⇒ `method == "llm"` 且 `provider` 如实记名字（不能为了去掉 mock
    把整条 LLM 路径都改成 rule，那会变成另一种失真）。
"""
from __future__ import annotations

import json
from typing import Any

import pytest

from app.infrastructure.llm.mock import MockProvider
from app.services.graph_extractor import GraphExtractor

TEXT = (
    "某市审计局2024年度预算执行审计：市住建局以EPC方式发包，"
    "中标金额1200万元，项目负责人张建国。"
)


async def test_mock_provider_is_labelled_mock_never_llm() -> None:
    extractor = GraphExtractor(llm_provider=MockProvider())
    result = await extractor.extract(TEXT, source="n111-mock")

    assert result.provider == "mock", result.provider
    assert result.method == "mock", f"mock provider 被记成了 {result.method!r}"
    assert result.method != "llm"


async def test_a_real_provider_is_still_labelled_llm_with_its_name() -> None:
    """对照组：去掉 mock 身份不能把真实 LLM 路径也改成 rule。"""

    class _NamedProvider:
        provider_name = "openai"
        model_name = "probe-model"

        async def chat(self, messages: list[dict[str, Any]], **kwargs: Any) -> str:
            # 第一次（实体）与第二次（关系）都返回可解析的空列表，只关心标签。
            return json.dumps([], ensure_ascii=False)

    extractor = GraphExtractor(llm_provider=_NamedProvider())
    result = await extractor.extract(TEXT, source="n111-openai")

    assert result.provider == "openai", result.provider
    assert result.method == "llm", result.method


@pytest.mark.parametrize("absent", [None, ""])
async def test_a_provider_without_a_name_still_counts_as_llm(absent: str | None) -> None:
    """没声明 `provider_name` 的实现不能被误判成 mock（未知 ≠ 假）。"""

    class _Anonymous:
        provider_name = absent

        async def chat(self, messages: list[dict[str, Any]], **kwargs: Any) -> str:
            return "[]"

    extractor = GraphExtractor(llm_provider=_Anonymous())
    result = await extractor.extract(TEXT, source="n111-anon")

    assert result.method == "llm", result.method
