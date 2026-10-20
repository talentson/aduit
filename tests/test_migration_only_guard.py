"""N72 回归：`alembic/migration_only.py` 的豁免登记表必须挡住 table / column，
而不只是 index。

为什么要有这个文件：原 `alembic/env.py` 里的守卫是
`if type_ == "index" and name in _MIGRATION_ONLY_INDEXES`，PG 上 `alembic check`
因此提议 `remove_table('query_stats')` / `remove_column('knowledge_items.search_vector')`
/ `remove_index('ix_query_stats_created')` / `remove_index('ix_knowledge_search_vector')`
—— 直接 FAILED（实测退出码 127），而下一次 `--autogenerate` 就会把这四条 DROP 写进
迁移，在 PG 上销毁全文检索数据。这两个对象族（table / column）此前**没有任何用例**，
所以本文件是新增防线，不是补装饰。

`alembic/` 不是包（`alembic.ini` 的 `script_location` 是目录，alembic 用
`spec_from_file_location` 加载 env.py），所以这里按文件路径加载登记表模块，
不去污染 `sys.path`。
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest
from sqlalchemy import Column, Float, Index, MetaData, String, Table, UniqueConstraint, text

REPO_ROOT = Path(__file__).resolve().parent.parent
REGISTRY_PATH = REPO_ROOT / "alembic" / "migration_only.py"

# 登记表里允许"迁移源码中已不再创建"的条目：只有存量库还有它的对象。
# 新增条目要写清理由（哪个引擎/哪些存量库里仍存在），否则本用例就该失败 ——
# 目的是防止豁免清单变成没人知道为什么还挂着的僵尸名单（N72 的根因正是没人注意
# 到清单只挡了一种 type_）。
KNOWN_LEGACY_EXEMPTIONS = {"ix_users_email"}


@pytest.fixture(scope="module")
def migration_only() -> ModuleType:
    spec = importlib.util.spec_from_file_location("migration_only_under_test", REGISTRY_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _call(module: ModuleType, obj: object, name: str, type_: str) -> bool:
    """按 alembic 的回调签名调用；reflected=True 模拟"库里反射出来的对象"。"""
    return module.include_object(obj, name, type_, True, None)


def test_registered_table_is_excluded(migration_only: ModuleType) -> None:
    md = MetaData()
    query_stats = Table(
        "query_stats",
        md,
        Column("id", Float, primary_key=True),
        Column("query_hash", String(64), nullable=False),
    )
    assert _call(migration_only, query_stats, "query_stats", "table") is False


def test_registered_column_is_excluded(migration_only: ModuleType) -> None:
    md = MetaData()
    knowledge_items = Table(
        "knowledge_items",
        md,
        Column("id", String(36), primary_key=True),
        Column("search_vector", String),
    )
    column = knowledge_items.columns["search_vector"]
    assert _call(migration_only, column, "search_vector", "column") is False


def test_registered_index_is_excluded(migration_only: ModuleType) -> None:
    md = MetaData()
    knowledge_items = Table(
        "knowledge_items",
        md,
        Column("id", String(36), primary_key=True),
        Column("search_vector", String),
        Index("ix_knowledge_search_vector", text("search_vector")),
    )
    index = next(iter(knowledge_items.indexes))
    assert _call(migration_only, index, "ix_knowledge_search_vector", "index") is False


def test_children_of_excluded_table_are_excluded(migration_only: ModuleType) -> None:
    """`query_stats` 整表豁免后，它的列/索引/约束不该再单独登记也被挡掉。"""
    md = MetaData()
    query_stats = Table(
        "query_stats",
        md,
        Column("id", Float, primary_key=True),
        Column("created_at", String),
        Column("query_hash", String(64)),
        Index("ix_query_stats_created", "created_at"),
        UniqueConstraint("query_hash", name="uq_query_stats_hash"),
    )
    assert _call(migration_only, query_stats.columns["id"], "id", "column") is False
    assert _call(migration_only, next(iter(query_stats.indexes)), "ix_query_stats_created", "index") is False
    constraint = next(iter(query_stats.constraints))
    assert _call(migration_only, constraint, "uq_query_stats_hash", "unique_constraint") is False


def test_unregistered_objects_still_participate(migration_only: ModuleType) -> None:
    """守卫不能顺手把别的对象也挡掉 —— 那等于关掉漂移门禁。"""
    md = MetaData()
    reports = Table(
        "reports",
        md,
        Column("id", String(36), primary_key=True),
        Column("title", String(500)),
        Column("search_vector", String),  # 同名但不属于登记的那张表
        Index("ix_reports_whatever", "title"),
    )
    assert _call(migration_only, reports, "reports", "table") is True
    assert _call(migration_only, reports.columns["title"], "title", "column") is True
    assert _call(migration_only, reports.columns["search_vector"], "search_vector", "column") is True
    assert _call(migration_only, next(iter(reports.indexes)), "ix_reports_whatever", "index") is True


def test_n72_object_families_are_all_covered(migration_only: ModuleType) -> None:
    """N72 那四个对象一个都不能漏；这条用例是"守卫从 index 扩到 table/column"的锚。"""
    registry = migration_only.MIGRATION_ONLY_OBJECTS
    assert ("table", "query_stats") in registry
    assert ("column", "search_vector") in registry
    assert ("index", "ix_knowledge_search_vector") in registry
    assert ("index", "ix_query_stats_created") in registry
    types = {type_ for type_, _ in registry}
    assert types >= {"table", "column", "index"}, "守卫又退化成只挡 index 了"


def test_every_exemption_has_a_source(migration_only: ModuleType) -> None:
    """每条豁免都要在 alembic/versions 的源码里找得到出处，否则必须进白名单。"""
    sources = "\n".join(p.read_text(encoding="utf-8") for p in (REPO_ROOT / "alembic" / "versions").glob("*.py"))
    orphans: list[str] = []
    for (type_, name) in sorted(migration_only.MIGRATION_ONLY_OBJECTS):
        if name in KNOWN_LEGACY_EXEMPTIONS:
            continue
        if name not in sources:
            orphans.append(f"{type_}:{name}")
    assert not orphans, f"豁免登记表里这些条目没有任何迁移源码支撑：{orphans}"


def test_non_table_entries_are_parent_qualified(migration_only: ModuleType) -> None:
    """column / index 这类可重名对象必须限定父表，否则一张表的豁免会波及其它表。"""
    unqualified = [
        (type_, name)
        for (type_, name), parent in migration_only.MIGRATION_ONLY_OBJECTS.items()
        if type_ != "table" and parent is None
    ]
    assert unqualified == [], f"这些豁免没有限定所属表：{unqualified}"
