"""播种复位常驻用例（KNOWN_GAPS N66 的结构性防线）。

为什么这个文件里**必须有两条**走 `client` 的用例，而且两条断的是同一件事：
`tests/conftest.py` 的 `reset_global_state` 以前清 settings lru_cache / engine / container /
slowapi，**唯独没清** `app/core/knowledge_init.py` 的模块级 `_global_initializer`，
而"已经播种过了"（`_initialized`）挂在那个**实例**上。后果不是崩，是**假绿**：
同一进程里第二条走 `client` 的用例拿到一个空的临时库，lifespan 直接跳过播种，
断言照样全绿（实测形状：`/api/v1/knowledge/stats` 的 `total_items` 第一条 >0、第二条 ==0）。

修之前这套判据的证据是一个"跑完即删"的临时探针，套件里没有常驻用例 —— 也就是说
防线是台账文字而不是用例。下面这两条就是那条用例：**任何把 `_global_initializer`
重新漏掉、或把播种改成"只在全局第一次才做"的改动，都会让第二条红。**

不要为了加速把它们合并成一条，也不要给其中任何一条加 `skipif`。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


def _total_items(client: TestClient, auth_headers: dict[str, str]) -> int:
    r = client.get("/api/v1/knowledge/stats", headers=auth_headers)
    assert r.status_code == 200, r.text[:300]
    return int(r.json()["data"]["total_items"])


def test_knowledge_corpus_is_seeded_for_the_first_client_test(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """进程里第一条 `client` 用例：临时库是播种过的。"""
    total = _total_items(client, auth_headers)
    assert total > 0, f"第一条用例就看到空库，说明 lifespan 播种没跑: total_items={total}"


def test_knowledge_corpus_is_reseeded_for_a_second_client_test(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """**这条才是本文件存在的理由**：同进程第二条 `client` 用例换了一个新临时库，
    必须也播种一次，而不是沿用上一条"已经播过了"的旗标。

    下限取 1000 而不是精确值：`knowledge_base/*.json` 的播种量是 3524（N69 提醒过
    那是播种量、不是开发库的 1641），但断"有没有播种"用不到精确数，写成精确数
    只会让语料一增删就来红一条与本缺陷无关的用例。
    """
    total = _total_items(client, auth_headers)
    assert total >= 1000, (
        f"第二条 client 用例拿到空临时库（N66 回来了）: total_items={total}。"
        "修法是让 tests/conftest.py 的 reset_global_state 也调 reset_global_initializer()。"
    )


@pytest.mark.parametrize("marker", ["repeat-a", "repeat-b"])
def test_knowledge_corpus_survives_two_more_clients(
    marker: str, client: TestClient, auth_headers: dict[str, str]
) -> None:
    """参数化再走两次，确认复位不是"第一次之后恰好还对"，而是每条用例都成立。"""
    total = _total_items(client, auth_headers)
    assert total >= 1000, f"{marker}: 这一条 client 用例的库没播种: total_items={total}"
