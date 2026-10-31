"""审计类型识别（`classify_audit_type` / `POST /projects/classify`）的特征化测试 + 一枚修复。

这票之前**一条用例都没有**（`git grep -l "classify_audit_type\\|projects/classify" HEAD -- tests` 空），
而它决定的是新建项目时选哪套审计类型模板 —— 也就是后面所有文书的形状。

值得单独钉的是那个 `confidence` 到底是什么（现量，非推测）：
`app/services/project_setup.py:323` 是 `round(best_score / total, 3)`，
分子分母都是**关键词按 `_FIELD_WEIGHTS`（name/audit_object=3、description=2、extra=1）加权后的命中数之和**。
所以它是"这一类占全部权重的份额"，不是概率：本文件第 2 条里，
"领导干部经济责任履行情况审计" 只命中 2 个关键词就拿到 `confidence = 1.0`，
因为其余类型一个都没命中 —— 这个 100% 说的是"没有竞争者"，不是"有把握"。
展示层把它乘 100 印成「可信度 100%」就是 N112 那一族的病，所以那处同时改掉。

第 3 条钉的是另一件容易被读错的事：`reasons` 按关键词**去重**，而分数按**字段逐个累加**，
所以同一个词出现在名称与描述里会得 5 分却只列 1 条依据 —— 依据列表低估了份额的来源。
这不是 bug（去重是对的），但"可信度 62%（依据：1 个关键词）"必须能被读者看穿。

第 4 条是本次的**修复**：`use_llm=True` 那一支把 `type_key`/`type_name`/`method` 换成 LLM 的结果，
却原来**不重算 `confidence`** —— 于是"规则给旧胜者的份额"被贴在 LLM 选的新类型上。
今天从 HTTP 面打不到（`app/api/audit.py:247` 的 `use_llm` 默认 False，前端也没有任何调用点送它），
属于潜伏；改成 LLM 覆盖时 `confidence` 置 `None`（我们并没有任何校准过的把握可给）。
"""

from __future__ import annotations

import pytest

from app.services import project_setup
from app.services.project_setup import classify_audit_type


def test_empty_input_falls_back_to_general_with_zero_share() -> None:
    """什么都不命中时不许编出把握：`general` + 份额 0 + 零依据 + 零候选。"""
    result = classify_audit_type()
    assert (result["type_key"], result["type_name"]) == ("general", "通用审计")
    assert result["confidence"] == 0.0, result
    assert result["reasons"] == [] and result["candidates"] == []
    assert result["method"] == "rule_based"


def test_the_share_is_a_keyword_weight_share_not_a_probability() -> None:
    """两个词、没有竞争者 ⇒ 份额 1.0。它说的是"没别的可能"，不是"识别得准"。"""
    only_econ = classify_audit_type(name="领导干部经济责任履行情况审计")
    assert only_econ["type_key"] == "economic_responsibility"
    assert only_econ["reasons"] == ["经济责任", "领导干部"], only_econ["reasons"]
    assert only_econ["confidence"] == 1.0, (
        f"命中 2 个关键词就报满份额，正是「可信度 100%」这个标签骗人的地方：{only_econ}"
    )

    # 有竞争者时份额下降：budget 得 6 分、fiscal 得 3 分 ⇒ 6/9 = 0.667
    budget = classify_audit_type(name="预算执行与财政决算审计")
    assert budget["type_key"] == "budget"
    assert [c["score"] for c in budget["candidates"]] == [6, 3], budget["candidates"]
    assert budget["confidence"] == round(6 / 9, 3) == 0.667, budget


def test_reasons_dedup_while_the_score_counts_the_same_keyword_per_field() -> None:
    """同一个词在两个字段里各算一次分，但依据只列一条 —— 份额与依据数量不成比例，钉住防误读。"""
    mixed = classify_audit_type(
        name="预算执行", audit_object="经济责任", description="预算 经济责任 预算"
    )
    assert mixed["type_key"] == "economic_responsibility", mixed
    assert [c["score"] for c in mixed["candidates"]][0] == 5, mixed["candidates"]
    assert mixed["reasons"] == ["经济责任"], mixed["reasons"]
    assert mixed["confidence"] == 0.625, mixed  # 5 / (5+3)


def test_llm_override_does_not_inherit_the_rule_share(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """LLM 换了类型就不许继续挂着规则给旧胜者的份额（本票的修复）。"""
    monkeypatch.setattr(
        project_setup,
        "_classify_with_llm",
        lambda *_a, **_k: {"type_key": "fiscal", "reasons": ["模型说像财政"]},
    )
    result = classify_audit_type(name="预算执行与财政决算审计", use_llm=True)
    assert (result["type_key"], result["method"]) == ("fiscal", "llm"), result
    assert result["confidence"] is None, (
        f"类型已换成 LLM 的结论，`confidence` 还留着规则给 budget 算出的份额就是张冠李戴：{result}"
    )
    assert result["llm_reasons"] == ["模型说像财政"], result


def test_llm_failure_degrades_to_the_rule_result_with_the_share_intact(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """降级那一支：类型仍是规则的，份额也就仍然是规则算的那个 —— 不许因为修复而丢掉。"""
    def _boom(*_a: object, **_k: object) -> dict:
        raise RuntimeError("LLM 不可用")

    monkeypatch.setattr(project_setup, "_classify_with_llm", _boom)
    result = classify_audit_type(name="预算执行与财政决算审计", use_llm=True)
    assert result["method"] == "rule_based", result
    assert result["type_key"] == "budget", result
    assert result["confidence"] == 0.667, result
