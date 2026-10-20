"""迁移专属对象的 autogenerate 豁免登记表（N72）.

背景（全部是 PG 17.11 上的实测，见
`.superpowers/sdd/2026-10-19-trustworthy-audit-phase2/task-6a-report.md`）：
`alembic check` 的比对规则是"库里有、`Base.metadata` 没有 => 建议 DROP"。
本仓有一族对象是迁移用 raw `op.execute` 直接建在库上的，模型里根本没有声明：

* `query_stats` 表（`2026_06_08_r171_postgres_perf`，PG 专属）
* `knowledge_items.search_vector` 生成列（同上，`tsvector GENERATED ALWAYS … STORED`）
* 索引 `ix_query_stats_created`、`ix_knowledge_search_vector`（同上，`USING gin`）

原 `env.py` 只把 `type_ == "index"` 的 7 个名字挡掉了，于是 PG 上
`alembic check` 报 4 条 `remove_table` / `remove_column` / `remove_index` 而 FAILED
（退出码非零），漂移门禁等于没有；更糟的是任何人下一次跑
`--autogenerate` 就会把这些 DROP 写进新迁移 —— 在 PG 上直接销毁全文检索数据，
在 SQLite 上无声无息。这就是 N72。

为什么是"扩表"而不是"补模型"（方案 (a) 而非 (b)），两条实测理由：

1. `search_vector` 的类型是 PG 专有的 `tsvector`。把它写进 `Base.metadata` 后，
   SQLite 侧连 DDL 都编译不出来：
   `CompileError (in table 'knowledge_items', column 'search_vector'):
   Compiler SQLiteTypeCompiler can't render element of type TSVECTOR` ——
   而 `app/infrastructure/database.py` 在 dev/test 环境每次启动都跑
   `ModelsBase.metadata.create_all`，等于把 SQLite 开发/测试路径整个打死。
2. 就算只把 `query_stats` 建成模型，SQLite 上 `alembic check` 立刻反过来提议
   `add_table query_stats` + `add_column knowledge_items.search_vector`
   （实测 2 条 op），因为那些迁移语句包在 `if is_postgres:` 里、SQLite 库里根本没有
   这两样东西。要消掉这两条，就得再造一条 SQLite 也能执行的迁移，而 SQLite 无法
   表达 `tsvector` 生成列 —— 死路。

所以这里维持"由迁移管理"的口径，把豁免从"只有 index"扩成按
`(type_, name, 所属表)` 精确匹配的登记表。代价必须写清楚：
**登记表里的对象对 autogenerate 是透明的** —— 如果将来谁想把它升级成受管模型，
必须先删掉对应条目再跑 `alembic check`，否则新模型永远不会被生成进迁移。
`tests/test_migration_only_guard.py` 会校验每条豁免都能在 `alembic/versions/`
的源码里找到出处，防止登记表变成"谁也不知道为什么还留着"的僵尸清单。
"""

from __future__ import annotations

# key = (alembic 的 type_, 对象名)；value = 该对象所属的表名（表自身用 None）。
# 名字必须与库里/迁移源码里的实际拼写一致，父表用于把同名对象限制在该表范围内。
MIGRATION_ONLY_OBJECTS: dict[tuple[str, str], str | None] = {
    # ── 只建在库上的索引（模型里没有 Index 对象）──
    ("index", "idx_knowledge_items_title"): "knowledge_items",
    ("index", "ix_knowledge_category_created"): "knowledge_items",
    ("index", "ix_knowledge_title_trgm"): "knowledge_items",
    ("index", "ix_projects_status_updated"): "projects",
    ("index", "ix_reports_project_created"): "reports",
    ("index", "ix_workpapers_project_status"): "work_papers",
    # 由 0e45299 之前的 r171 里那段 `try: op.create_index("ix_users_email")
    # except Exception: pass` 在 SQLite 开发库上真实建出来过（实测
    # `data/audit.db` 的 sqlite_master 里有这条 index，PG 上没有）。
    # 新库不再会有它，但老库还在 —— 挡掉它是防止 `alembic check` 对存量开发库
    # 提议 DROP（N72 同族、SQLite 侧无声）。
    ("index", "ix_users_email"): "users",
    # ── N72 新增：raw op.execute 建的表 / 生成列 / 函数式索引 ──
    ("table", "query_stats"): None,
    ("column", "search_vector"): "knowledge_items",
    ("index", "ix_knowledge_search_vector"): "knowledge_items",
    ("index", "ix_query_stats_created"): "query_stats",
}

# 被整表豁免的表，其列/约束/索引一并豁免（value 已列出的条目也照样命中，冗余无害）。
_EXEMPT_TABLES: frozenset[str] = frozenset(
    name for (type_, name) in MIGRATION_ONLY_OBJECTS if type_ == "table"
)


_UNSET = object()


def _parent_table_name(obj: object, type_: str, name: str | None) -> str | None:
    """返回对象所属表名；表自身返回自己的名字，定位不到的返回 None。

    属性名是实测出来的，不是猜的（SQLAlchemy 2.0.36 + alembic 的回调会传这些对象）：
    `Column` / `Index` 只有 `.table`，**`.parent` 直接抛 AttributeError**；
    `UniqueConstraint` / `ForeignKeyConstraint` 两个都有。
    （第一版这里只读 `.parent`，于是 column / index 的父表恒为 None，
    `("column", "search_vector")` 这条豁免根本没生效 —— 是
    `tests/test_migration_only_guard.py::test_registered_column_is_excluded` 抓住的。）
    """
    if type_ == "table":
        return name
    for attr in ("table", "parent"):
        candidate = getattr(obj, attr, None)
        table_name = getattr(candidate, "name", None)
        if isinstance(table_name, str):
            return table_name
    return None


def include_object(obj: object, name: str | None, type_: str, reflected: bool, compare_to: object) -> bool:
    """alembic 的 `include_object` 回调：返回 False 表示该对象不参与比对。

    只挡登记表里精确命中的 `(type_, 名字, 所属表)`，其余一律放行 —— 挡太多就等于
    把漂移门禁关掉。`reflected`/`compare_to` 是 alembic 的回调签名要求，本函数
    不区分方向：豁免是双向的（既不会因为"库里有"而提议 DROP，也不会因为
    "模型里有"而提议 CREATE），详见模块 docstring 里那条使用代价。
    """
    if not name:
        return True
    if type_ == "table":
        return name not in _EXEMPT_TABLES
    parent = _parent_table_name(obj, type_, name)
    if parent in _EXEMPT_TABLES:  # 被整表豁免的表，其列/索引/约束一并豁免
        return False
    expected = MIGRATION_ONLY_OBJECTS.get((type_, name), _UNSET)
    if expected is _UNSET:
        return True  # 不在登记表里的对象永远参与比对
    if expected is None:
        return False  # 登记了但不限定父表
    return expected != parent
