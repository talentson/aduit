r"""M5 的写路径切库层：某些台账能力的**真相改成 SQLite**，CSV 降级为渲染产物。

一句话规则（这是整个退出口的承重点，写清楚比写代码重要）：

    切过的能力：DB 是唯一写目标；CSV 由 `csvstore.export_csv` 从库里渲染出来。
    没切的能力：CSV 仍是写目标，本层一概不碰。
    任何时候都不存在"两边都写"——那正是决策 6 里被明令禁止的双写。
    而"渲染"有个必须先成立的前提：**打开库的那一刻，库里就是盘上的内容**。
    这条不是显然的，M5-③ 之前它根本不成立，见下面第 4 条。

所以本模块的 `upsert_row` / `replace_rows` 各只做两件事：**把那一批行落进库**，然后
**把业务根的 CSV 重渲染一遍**。重渲染不是双写，因为盘上那份不再是真相来源，它和 docx 一样
是产物；区别只在于它是被逐字节比对的那个产物，所以"渲染出来的字节 == 旧路写出来的字节"
这条性质必须由 M3/M4 的双跑与往返判据守住，而不是靠我希望它相等。

四条实现取向，都是被现有代码的语义逼出来的，不是风格选择：

1. **逐行 upsert，不做整表替换。** `_add/_update` 旧写法是"读全表—改—写全表"，
   照搬到库里就变成 `DELETE FROM issue WHERE project_code=?` 再插回 —— 而 `evidence`
   有外键指向 `issue`，`ON DELETE RESTRICT` 会当场拒掉这次删除。逐行 upsert 既不删
   别的行，也就不触发那层保护，FK 语义与 CSV 时代一致。
   字典三张反过来走 `replace_rows`（整批换）：它们没有任何表引用，删了重插是安全的，
   而旧路对它们本来就是整份重写。两张函数各拒绝对面那类表，半径写在代码里不在注释里。
2. **编号仍按旧路的算法算**（`lib.next_id` 数已有编号取最大值）。库里的 `id_seq`
   这一趟**不用**：那是 M6 之后"不再渲染 CSV、纯库内写"才需要的东西。现在就切到
   `id_seq` 会让新旧两路对同一个案子发出不同的号 —— 而那正是双跑要报的差。
   `id_seq` 的播种仍然照做（`csvstore.seed_sequences`），它是"以后要用时的基线"，
   不是现在这条路径的依据。
3. **链接列空串存 NULL**（`issue.来源事项`、`evidence.问题编号`），与导入侧同一个口径：
   空是"还没挂上"，不是"挂到一个空字符串上"。渲染回 CSV 时 NULL 再变回空串。
4. **开库先对齐盘**（M5-③，`0002_load_state.sql`）。过渡期里旧脚本与人工编辑仍是合法写者
   （SKILL.md 还没翻，见 N100），而 export 是整批渲染：库里旧一分，被它摸到的那一份文件
   就被写回旧内容。第一刀对此只做了**行数**比对，实测漏两类静默覆盖（同表原地改值、
   以及一次字典写抹掉 事项清单.csv 的带外编辑），所以现在逐文件对 sha256。
   代价说清楚：每次开库都要读一遍这批 CSV 的摘要；换来的是"引擎不会吃掉别人的编辑"，
   以及 N105 那条残差就此结案。

`AUDIT_ROOT` / `--root` 的解析与退出码全部沿用 `lib.resolve_root` 与各调用方的既有口径；
本层不引入新的退出码，也不新增第三方依赖。
"""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

from auditengine import csvstore, db, lib

# 已切库的能力表。**空 = 谁都没切**；真正的开关在 `enabled()` 这个上下文里，
# 因为只有 CLI 入口（`engine ledger …`）才是日常写路径。理由见 `enabled()` 的说明。
SWITCHED: frozenset[str] = frozenset(
    {"project", "item", "issue", "evidence", "dict_item", "dict_category", "dict_aux"})
# 逐行 upsert 只适用于"有项目作用域"的那几张表；字典三张走 `replace_rows`（整批换），
# 因为它们没有子表外键，且旧路对它们本来就是整份重写。名单在**调用时**才算，不写成
# 模块级常量：`store → csvstore → ledger → store` 是个真环，"csvstore 先被 import"那个
# 顺序下模块级读 `csvstore.PER_PROJECT` 会读到半个模块（同类事故已发生过一次，
# 见下面 `StoreError` 的说明与 `test_cutover_ledger.py` 的 PackageImportTest）。
def _scoped_tables() -> frozenset:
    return frozenset(t for t, _h, _w in csvstore.PER_PROJECT)


HEADER_BY_TABLE = {}          # 运行时从 lib 取，避免这里再抄一份列名
# 只登记**真被读到**的表：这张表同时是 `upsert_row` 的准入名单（见那里的拒绝）与
# `current_row_no` 的主键来源，不是"库里所有表的名册"。字典侧的键在 0001 的
# PRIMARY KEY 里，由 schema 漂移闸管，这里不另抄一份。
ID_BY_TABLE = {"project": "项目编号", "item": "事项编号", "issue": "问题编号",
               "evidence": "证据编号"}
_LOCAL = threading.local()
# 装载日志的形状。这个名字是导出的：`test_cutover_ledger.py` 与
# `test_dual_path_equivalence.py` 都要认出这一行。让判据去 grep 一个字面量，
# 等于允许写侧随时改文案而判据照样绿 —— 所以字面量只能有一份，且在写侧。
LOAD_LINE = "cutover 首次装载"
# 渲染没跑完时那一条日志的前缀。它和 LOAD_LINE 一样是**导出的字面量**：双跑装置按前缀
# 滤掉库层独有的行（`test_dual_path_equivalence.ENGINE_LOG_PREFIXES`），判据也按它认账，
# 所以文案只能有一份、改它必须两处同步 —— 把判据去 grep 一个字面量的坏处正在于此。
RENDER_PENDING_LINE = "cutover 渲染未完成"

class StoreError(Exception):
    """切库这一层的拒绝（缺源文件、库里已有别的写者、非法文件名……）。

    为什么不写 `StoreError = csvstore.StoreError` 去复用同一个类（我第一版就是这么干的）：
    那是一次**模块级属性访问**，而 `ledger → store → csvstore → ledger` 构成循环导入，
    csvstore 的类还没定义就被读到，整包当场 `AttributeError: partially initialized module`
    —— 实测把 11 条设备臂全打成 rc=1。改成自己的类，并在下面把 csvstore 的同类异常
    **转抛**成它，既保住"两路同一个退出码 4"，也保住包能 import。
    """


@contextmanager
def enabled(tables=()):
    """在这个上下文里，`tables` 那几张表的读写走库；出去之后一律走 CSV。

    为什么是上下文而不是一个模块常量：日常写路径只有一条 —— CLI。把开关做成环境常量，
    `engine ledger add` 会切库，**但几百条直接调 `ledger.add_item()` 的用例也会一起切**，
    于是每一次写都变成"建库 + 整体装载 + 重渲染"：日志里多出装载行、临时根里多出库文件，
    一片与本意无关的断言被牵连。切库这件事该有爆炸半径，但那圈必须是**画出来的**，
    不是顺手扩散出来的。
    所以 `ledger.main()` 进来时开、出去时关；库外的调用方（bootstrap、各类判据）
    保持 CSV 语义不变，直到 M5 后续刀逐个明说。
    """
    prev = getattr(_LOCAL, "tables", frozenset())
    _LOCAL.tables = frozenset(prev) | frozenset(tables)
    try:
        yield
    finally:
        _LOCAL.tables = prev


def switch_off() -> None:
    """测试夹具专用：把当前线程的开关清空，避免上下文泄漏到别的用例。"""
    _LOCAL.tables = frozenset()


def is_switched(table: str) -> bool:
    return table in getattr(_LOCAL, "tables", frozenset()) and table in SWITCHED


def header_of(table: str) -> list[str]:
    if not HEADER_BY_TABLE:
        HEADER_BY_TABLE.update({
            "project": lib.PROJECT_HEADER, "item": lib.ITEM_HEADER,
            "issue": lib.ISSUE_HEADER, "evidence": lib.EVIDENCE_HEADER,
            "dict_item": lib.ITEM_DICT_HEADER, "dict_category": lib.CATEGORY_HEADER,
            "dict_aux": lib.AUX_HEADER,
            "dict_data_category": lib.DATA_CATEGORY_HEADER,
        })
    if table not in HEADER_BY_TABLE:
        raise StoreError(f"store 不认识表 {table!r}；已登记的有 "
                        f"{sorted(HEADER_BY_TABLE)}")
    return HEADER_BY_TABLE[table]


def open_conn(root) -> sqlite3.Connection:
    """开库，并保证**打开的那一刻库就代表盘**。

    两件事让这一步不能只是"文件不在就建库"：

    1. 第一次接触这个业务根时要从 CSV 整体装载，否则"切了库但这台机器还没建过库"会让
       `engine ledger add` 直接拒绝写入 —— 而日常办案不能因为库不存在就停手。装载动作用
       `lib.log` 记进变更日志：它是"这块盘从此以库为真相"的时刻，不该只在报错里出现。
    2. M5-③ 加的那条：**盘上有文件比库里的内容新，就先重载再答**。`export_csv` 是整批渲染，
       库里旧一分，被它摸到的那一份就被写回旧内容 —— 实测两种（同表原地改值、以及一次字典
       写抹掉 事项清单.csv 的带外编辑）。所以"库代表盘"不能靠推测（"最近一次写是我做的"），
       必须逐文件对摘要；`csvstore.drift_scopes` 就是那本账。

    装载之前先做旧路读操作一直顺手做的那件事：**补 CSV 表头**。少了这一步，切库就把一条
    真实能力弄丢了 —— 实测：旧路 `ledger query` 会对老表头的 事项清单/问题台账/证据台账
    各记一条 `bootstrap 迁移表头：…` 然后正常返回；切库后我第一版直接走库，`import_csv`
    撞上 HeaderError 变成 rc=4，于是一个老案卷从"能查"变成"查不了"。这是回归，不是新路的洁癖。
    """
    root = Path(root)
    fresh = not db.db_path(root).is_file()
    conn = db.connect(root)
    db.migrate(conn)
    empty = conn.execute("SELECT COUNT(*) FROM project").fetchone()[0] == 0
    drift = [] if (fresh or empty) else csvstore.drift_scopes(conn, root)
    if fresh or empty or drift:
        conn.close()
        _load_from_disk(root, first=(fresh or empty), drift=drift)
        conn = db.connect(root)
    return conn


def _load_from_disk(root, *, first: bool, drift=()) -> None:
    """从 CSV 整体重载并记账；不发"半新半旧"的状态，也不留"半覆盖"的盘。"""
    from auditengine import bootstrap          # 延迟 import：避开 ledger↔store↔csvstore 的环
    for row in lib.read_csv(root / csvstore.PROJECT_FILE, lib.PROJECT_HEADER):
        bootstrap.migrate_ledger_headers(root, row["项目编号"])
    try:
        csvstore.import_csv(root, replace=True)
    except csvstore.StoreError as exc:       # 转抛：调用方只需要认一种"被拒绝"
        raise StoreError(str(exc)) from exc
    if first:
        lib.log(root, f"{LOAD_LINE}：从 CSV 整体导入台账库，此后库为该能力的真相")
    else:
        lib.log(root, f"{LOAD_LINE}：盘上 CSV 比库新（{len(drift)} 处：{','.join(drift[:4])}"
                      f"{'…' if len(drift) > 4 else ''}），已重新装载")


def read_only_rows(root, code, table) -> list[dict] | None:
    """只读地读回某案的行；库不存在 / 版本不符 / 打不开时返回 `None`（调用方回落 CSV）。

    为什么不能用 `open_conn`：它建库、跑迁移、对账，并在发现漂移时 **渲染 CSV** —— 那是
    "写入口"的前置。门禁（`engine check`）是只读命令，在纯 CSV 的根上跑一次就长出一个库，
    等于把"读"变成"写"：双跑装置的 `source_write` 会立刻非 0，而它没有错。

    三个拒绝条件都要单独说清：
    * 文件不存在 —— 没什么可读的，回落；
    * 版本不等于包内 head —— 库比包旧（未迁移）或比包新（降级运行）都不答。基于半个
      schema 下结论比回落更危险，因为两者长得一样（都是"没有那一行"）；
    * 打不开 / 表不存在 —— `OSError` 与 `sqlite3.Error` 都可能，一律当不可用。

    **回落不发日志**：`check` 今天只写两处（门禁报告与 `变更日志.md`），为一条回落再写一行
    会让每次只读检查都改变更日志 —— 那比它要解决的问题更大的副作用。回落是行为（读盘），
    不是异常，也不是告警。
    """
    path = db.db_path(Path(root))
    if not path.is_file():
        return None
    try:
        conn = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
    except (sqlite3.Error, ValueError):
        return None
    try:
        head = max((n for n, _ in db.read_scripts(db.MIGRATIONS_DIR)), default=0)
        if db.current_version(conn) != head:
            return None
        header = header_of(table)
        if table == "project":
            return csvstore._fetch(conn, table, header)
        return csvstore._fetch(conn, table, header, where="project_code", value=code)
    except (sqlite3.Error, StoreError):
        return None
    finally:
        conn.close()


def load_rows(root, code, table) -> list[dict]:
    """按 row_no 顺序读回某案的行（CSV 的形状：全部是字符串，缺值给空串）。

    "库是不是代表盘"不在这里判 —— `open_conn` 已经把这件事做在**每一次**开库上：
    M5 期间技能侧旧脚本仍是合法写者（SKILL.md 还没翻，见 N100），拿旧库答是静默错答，
    拿旧库写更是静默覆盖。把对齐放在打开的那一刻，读与写就共用同一条保证，
    也就不用在这里再数一遍行数（第一版只比行数，比不出"行数不变的原地改值"，
    那半条残差已由 0002 的内容指纹账收掉，见 KNOWN_GAPS N105 的结案段）。
    """
    conn = open_conn(root)
    try:
        header = header_of(table)
        return csvstore._fetch(conn, table, header,
                               where="project_code", value=code) \
            if table != "project" else csvstore._fetch(conn, table, header)
    finally:
        conn.close()


# M5-③ 之前这里放着读侧唯一的陈旧检查 `_is_stale`：只比**行数**。
# 它被 `open_conn` 里的 `csvstore.drift_scopes`（逐文件内容指纹）整段取代 —— 行数一样的
# 原地改值它查不出来，而那恰恰是覆盖发生的那一类（实测见 test_load_state_sync.py）。
# 保留一份"没人调用"的旧检查只会让它悄悄烂掉并误导下一个读代码的人，所以删干净：
# 对齐口径只有一处，在 `open_conn`；账本只有一张，是 `load_state`。


def _row_payload(table, row) -> list:
    """按表头顺序取值；链接列的空串换成 NULL（与导入侧同一口径）。"""
    links = csvstore.LINK_COLS.get(table, ())
    out = []
    for col in header_of(table):
        v = row.get(col, "")
        out.append(None if (v == "" and col in links) else v)
    return out


def upsert_row(root, code, table, row, *, row_no: int) -> None:
    """写一行进库（新行插入 / 已有行整行覆盖），然后把业务根的 CSV 重渲染。

    `row_no` 只在**插入**时起作用：更新时不改它，被改的那行不会因为写一次就跳到表尾 ——
    行号是"渲染出来的 CSV 与旧路逐字节相同"的支点。
    用 `ON CONFLICT … DO UPDATE`（SQLite 3.24+）而不是"先 DELETE 再 INSERT"：后者会在删除
    那一刻触发 `evidence → issue` 的 `ON DELETE RESTRICT`，把一次普通更新变成 FK 报错。

    顺序有讲究，而且**判据看不见这个讲究**：对账发生在写之前（`open_conn`），记账发生在
    渲染之后（`export_csv` 里）。把对账挪到渲染之后再写，`record_sync` 会把刚被整批覆盖过的
    盘上当成"同步结果"记下来 —— 别人的编辑就此被记成自己的成果，覆盖被合法化，而
    `test_a_value_only_edit_survives_a_later_switched_write` 仍然全绿（它判的是第二次写）。
    所以这一半不对称靠注释与代码位置守；另一半有判据 ——
    `test_a_partial_export_does_not_relabel_unwritten_files_as_synced` 判的就是"渲染之后才记账"
    这一侧：记账范围写成整本而渲染只写了一案时，它会红。
    """
    if table not in ID_BY_TABLE:
        # 字典那张表没有 project_code、主键也不在这个名册里，拿 upsert 的写法去拼 SQL
        # 会生成一条 SQLite 说"没有匹配该 ON CONFLICT 的唯一索引"的语句 —— 离真正的错
        # 很远。更别让它悄悄走到 `ID_BY_TABLE[table]`（dict_aux 的主键是复合的，名册里
        # 根本没有它）。所以这里明说：这张表走 `replace_rows`。
        raise StoreError(f"{table} 不走逐行 upsert（可 upsert 的只有 "
                         f"{sorted(ID_BY_TABLE)}）；字典与词表类请用 replace_rows")
    header = header_of(table)
    id_col = ID_BY_TABLE[table]
    cols = _cols_for_write(table, header)          # 列序与列集只有一份实现，见那里
    vals = ([code] if table in _scoped_tables() else []) + _row_payload(table, row)
    if table == "project":
        conflict_cols = [id_col]
    else:
        # 复合主键的列序必须与 0001_ledger.sql 里 `PRIMARY KEY (project_code, "编号")`
        # 完全一致，否则 SQLite 说"没有匹配该 ON CONFLICT 的唯一索引"，直接报错。
        conflict_cols = ["project_code", id_col]
    # `cols` 已经含 row_no（列序只有一份实现，见 `_cols_for_write`），所以 INSERT 的列与
    # 占位符都用它本身，不再手拼 `cols + ["row_no"]` —— 那样会变成 11 列对 10 个值，
    # 报一句 ProgrammingError 而已，但那正是"两份列序实现各数一遍"的代价。
    # setter 里则**不含** row_no：更新不许把被改那行的原始行号挪位，行号是
    # "渲染出来的 CSV 与旧路逐字节相同"的支点（判据见 test_cutover_ledger 的行号那条）。
    setter = ", ".join(f'"{c}"=excluded."{c}"' for c in cols
                       if c not in (id_col, "row_no"))
    sql = (f'INSERT INTO {table} ({_q(cols)}) VALUES ({_ph(len(cols))}) '
           f'ON CONFLICT ({_q(conflict_cols)}) DO UPDATE SET {setter}')
    conn = open_conn(root)
    try:
        conn.execute(sql, tuple(vals) + (row_no,))
        conn.commit()
    finally:
        conn.close()
    _render_after_write(root)


def _render_after_write(root) -> None:
    """写完必须刷新产物；刷不动时把话说清楚，别让它变成一个没人知道的窗口。

    "库里已落、盘上还旧"这段窗口是**量出来的**，不是设想：2026-11-06 探针里字典多了
    DS-0003 而版本文件没有，门禁的 `DICT_ENTRY_UNKNOWN` 当场就响了 —— 它读的是上一版产物，
    却不会声明自己在读旧东西。所以这里既记一条日志（给补救动作），也照旧把异常抛上去
    （调用方的退出码仍是 4，"这次写没完成"这句不许含糊）。收口在 M6：门禁改读库以后
    这个窗口整体消失，见 KNOWN_GAPS N107。
    """
    try:
        csvstore.export_csv(root)
    except Exception as exc:
        # 捕宽是为了**记这条日志**，异常原样再抛出去。只认 `csvstore.StoreError` 的那种写法
        # 今天被自己的判据抓到了：真实故障多半长成 `OSError`（CSV 被 Excel 锁住、盘满）或
        # `HeaderError`，它们从 `export_csv` 里直接冒出来时不经过任何转抛 —— 结果 rc=4 报了，
        # 日志却一句没有，用户看不到"库里已经写了、产物还没刷"这个中间状态。
        lib.log(root, f"{RENDER_PENDING_LINE}：库已写入而 CSV 产物未刷新，"
                      f"下一次成功的写会整批补齐（或立刻跑 engine export-csv）；"
                      f"原因：{exc}")
        if isinstance(exc, csvstore.StoreError):
            raise StoreError(str(exc)) from exc
        raise


def replace_rows(root, table, rows, src_file=None) -> None:
    """整批替换一张表的行（旧路"读全表—改—写全表"在库里的对应物）。

    为什么字典可以整批换，而 item/issue/evidence 必须逐行 upsert：后者有子表外键
    （`evidence → issue`），`DELETE` 那一刻就撞 `ON DELETE RESTRICT`；字典三张没有任何表
    引用它们，删了重插是安全的。`src_file` 只给 `dict_item` 用 —— 版本文件各算一份行号，
    不然第二份文件的行号会接着第一份往下编，渲染出来的字节就变了。
    """
    root = Path(root)
    if table in _scoped_tables():
        # 与 `upsert_row` 的拒绝是一对：那边不许字典走 upsert，这边不许有子表的表走整批换。
        # 两句话都只写在注释里的话，下一刀就会有一边悄悄松开。
        raise StoreError(f"{table} 有子表外键，整批 DELETE 会当场撞 ON DELETE RESTRICT；"
                         f"请用 upsert_row")
    if table == "dict_item" and src_file is None:
        raise StoreError("dict_item 的整批替换必须指明 src_file："
                         "版本文件各算一份行号，不指明就会把所有版本文件压成一份")
    header = header_of(table)
    conn = open_conn(root)
    try:
        if table == "dict_item":
            conn.execute('DELETE FROM dict_item WHERE src_file=?', (src_file,))
        else:
            conn.execute(f"DELETE FROM {table}")
        cols = _cols_for_write(table, header, with_src=src_file is not None)
        ph = ", ".join("?" for _ in cols)
        for i, row in enumerate(rows):
            vals = _row_payload(table, row)
            if src_file is not None:
                vals = vals + [src_file]
            vals = vals + [i]
            conn.execute(f'INSERT INTO {table} ({_q(cols)}) VALUES ({ph})', tuple(vals))
        conn.commit()
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        raise StoreError(f"字典写库被拒（{table}）：{exc}") from exc
    finally:
        conn.close()
    _render_after_write(root)


def _q(cols):
    """列名一律双引号包起来：表头是中文，SQLite 裸写会当成标识符报错。"""
    return ", ".join('"%s"' % c for c in cols)


def _cols_for_write(table, header, with_src=False):
    """列序只有一份实现：`csvstore._cols_for`。

    这里原来是手抄的第二份（`if table in ("item","issue","evidence")`）。两份"哪张表带
    project_code"迟早会漂，而漂了不会报错 —— 只会让写进去的列与建表的列错位。
    案号作用域那几张表直接从 csvstore 的登记表算出来，不在这儿再列一遍名字。
    """
    return csvstore._cols_for(header, project_code=table in _scoped_tables(),
                              src_file=with_src)


def _ph(n):
    return ", ".join("?" for _ in range(n))


def current_row_no(root, code, table, target_id) -> int | None:
    """更新时保住原行号；找不到就返回 None（调用方据此决定报错）。"""
    conn = open_conn(root)
    try:
        col = ID_BY_TABLE[table]
        if table == "project":
            row = conn.execute(f'SELECT row_no FROM {table} WHERE "{col}"=?',
                               (target_id,)).fetchone()
        else:
            row = conn.execute(f'SELECT row_no FROM {table} WHERE project_code=? '
                               f'AND "{col}"=?', (code, target_id)).fetchone()
        return None if row is None else int(row[0])
    finally:
        conn.close()


def row_count(root, code, table) -> int:
    conn = open_conn(root)
    try:
        if table == "project":
            return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        return conn.execute(f"SELECT COUNT(*) FROM {table} WHERE project_code=?",
                            (code,)).fetchone()[0]
    finally:
        conn.close()
