r"""M5 的写路径切库层：某些台账能力的**真相改成 SQLite**，CSV 降级为渲染产物。

一句话规则（这是整个退出口的承重点，写清楚比写代码重要）：

    切过的能力：DB 是唯一写目标；CSV 由 `csvstore.export_csv` 从库里渲染出来。
    没切的能力：CSV 仍是写目标，本层一概不碰。
    任何时候都不存在"两边都写"——那正是决策 6 里被明令禁止的双写。

所以本模块的 `insert_row/update_row` 只做两件事：**写那一行进库**，然后**把该案的
CSV 重渲染一遍**。重渲染不是双写，因为盘上那份不再是真相来源，它和 docx 一样是产物；
区别只在于它是被逐字节比对的那个产物，所以"渲染出来的字节 == 旧路写出来的字节"
这条性质必须由 M3/M4 的双跑与往返判据守住，而不是靠我希望它相等。

三条实现取向，都是被现有代码的语义逼出来的，不是风格选择：

1. **逐行 upsert，不做整表替换。** `_add/_update` 旧写法是"读全表—改—写全表"，
   照搬到库里就变成 `DELETE FROM issue WHERE project_code=?` 再插回 —— 而 `evidence`
   有外键指向 `issue`，`ON DELETE RESTRICT` 会当场拒掉这次删除。逐行 upsert 既不删
   别的行，也就不触发那层保护，FK 语义与 CSV 时代一致。
2. **编号仍按旧路的算法算**（`lib.next_id` 数已有编号取最大值）。库里的 `id_seq`
   这一趟**不用**：那是 M6 之后"不再渲染 CSV、纯库内写"才需要的东西。现在就切到
   `id_seq` 会让新旧两路对同一个案子发出不同的号 —— 而那正是双跑要报的差。
   `id_seq` 的播种仍然照做（`csvstore.seed_sequences`），它是"以后要用时的基线"，
   不是现在这条路径的依据。
3. **链接列空串存 NULL**（`issue.来源事项`、`evidence.问题编号`），与导入侧同一个口径：
   空是"还没挂上"，不是"挂到一个空字符串上"。渲染回 CSV 时 NULL 再变回空串。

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
SWITCHED: frozenset[str] = frozenset({"item", "issue", "evidence"})
TABLE_BY_KIND = {"问题": "issue", "事项": "item", "证据": "evidence", "project": "project"}
HEADER_BY_TABLE = {}          # 运行时从 lib 取，避免这里再抄一份列名
ID_BY_TABLE = {"project": "项目编号", "item": "事项编号", "issue": "问题编号",
               "evidence": "证据编号"}
_LOCAL = threading.local()
# 装载日志的形状。这个名字是导出的：`test_cutover_ledger.py` 与
# `test_dual_path_equivalence.py` 都要认出这一行。让判据去 grep 一个字面量，
# 等于允许写侧随时改文案而判据照样绿 —— 所以字面量只能有一份，且在写侧。
LOAD_LINE = "cutover 首次装载"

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
        })
    return HEADER_BY_TABLE[table]


def open_conn(root) -> sqlite3.Connection:
    """开库并确保有内容：第一次接触这个业务根时，从 CSV 整体装载。

    这一步必须是自动的，否则"切了库但这台机器还没建过库"会让 `engine ledger add`
    直接拒绝写入 —— 而日常办案不能因为库不存在就停手。装载动作用 `lib.log` 记进
    变更日志：它是"这块盘从此以库为真相"的时刻，不该只在报错里出现。
    """
    root = Path(root)
    fresh = not db.db_path(root).is_file()
    conn = db.connect(root)
    db.migrate(conn)
    if fresh or conn.execute("SELECT COUNT(*) FROM project").fetchone()[0] == 0:
        conn.close()
        # 装载之前先做旧路读操作一直顺手做的那件事：**补 CSV 表头**。
        # 少了这一步，切库就把一条真实能力弄丢了 —— 实测：旧路 `ledger query` 会对
        # 老表头的 事项清单/问题台账/证据台账 各记一条 `bootstrap 迁移表头：…` 然后正常返回；
        # 切库后我第一版直接走库，`import_csv` 撞上 HeaderError 变成 rc=4，
        # 于是一个老案卷从"能查"变成"查不了"。这是回归，不是新路的洁癖。
        from auditengine import bootstrap          # 延迟 import：避开 ledger↔store↔csvstore 的环
        for row in lib.read_csv(root / csvstore.PROJECT_FILE, lib.PROJECT_HEADER):
            bootstrap.migrate_ledger_headers(root, row["项目编号"])
        try:
            csvstore.import_csv(root, replace=True)
        except csvstore.StoreError as exc:       # 转抛：调用方只需要认一种"被拒绝"
            raise StoreError(str(exc)) from exc
        lib.log(root, f"{LOAD_LINE}：从 CSV 整体导入台账库，此后库为该能力的真相")
        conn = db.connect(root)
    return conn


def load_rows(root, code, table) -> list[dict]:
    """按 row_no 顺序读回某案的行（CSV 的形状：全部是字符串，缺值给空串）。

    读之前先做一次**陈旧检查**：M5 期间技能侧旧脚本仍在写 CSV（SKILL.md 还没翻，见 N100），
    所以"库是真相"只对走 CLI 的写有效。盘上行数与库里行数不一致，说明中间有别人写过 ——
    这时必须从 CSV 重载再答，不能拿旧库答：拿旧库答是**静默错答**，正是本次重构要消灭的类。
    检查只看行数（抓得到 add / 删行），抓不到"行数不变的原地改值"；那半条残差登记在
    KNOWN_GAPS N105，收口条件是改成内容指纹比对。
    """
    root = Path(root)
    conn = open_conn(root)
    try:
        if _is_stale(conn, root, code, table):
            conn.close()
            _reload(root)
            conn = open_conn(root)
        header = header_of(table)
        return csvstore._fetch(conn, table, header,
                               where="project_code", value=code) \
            if table != "project" else csvstore._fetch(conn, table, header)
    finally:
        conn.close()


def _is_stale(conn, root, code, table) -> bool:
    """该表的 CSV 行数与库内行数不一致 = 库已经不代表盘上内容。"""
    path_of = {t: w for t, h, w in csvstore.PER_PROJECT}.get(table)
    if path_of is None:
        if table != "project":
            return False
        path = root / csvstore.PROJECT_FILE
    else:
        try:
            path = csvstore._ledger_path(path_of, root, code)
        except ValueError:                      # 案目录不在：让 import 侧去报
            return False
    if not path.is_file():
        return False
    return len(lib.read_csv(path, header_of(table))) != _count(conn, table, code)


def _reload(root) -> None:
    """从 CSV 整体重载（不发"半新半旧"的状态）。"""
    conn = db.connect(root)
    try:
        db.migrate(conn)
        try:
            csvstore.import_csv(root, replace=True)
        except csvstore.StoreError as exc:
            raise StoreError(str(exc)) from exc
        lib.log(root, f"{LOAD_LINE}：盘上 CSV 比库新，已重新装载")
    finally:
        conn.close()


def _count(conn, table, code):
    if table == "project":
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    return conn.execute(f"SELECT COUNT(*) FROM {table} WHERE project_code=?",
                        (code,)).fetchone()[0]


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
    """
    header = header_of(table)
    id_col = ID_BY_TABLE[table]
    cols = (["project_code"] if table != "project" else []) + list(header)
    vals = ([code] if table != "project" else []) + _row_payload(table, row)
    if table == "project":
        conflict_cols = [id_col]
    else:
        # 复合主键的列序必须与 0001_ledger.sql 里 `PRIMARY KEY (project_code, "编号")`
        # 完全一致，否则 SQLite 说"没有匹配该 ON CONFLICT 的唯一索引"，直接报错。
        conflict_cols = ["project_code", id_col]
    setter = ", ".join(f'"{c}"=excluded."{c}"' for c in cols if c != id_col)
    sql = (f'INSERT INTO {table} ({_q(cols + ["row_no"])}) VALUES ({_ph(len(cols) + 1)}) '
           f'ON CONFLICT ({_q(conflict_cols)}) DO UPDATE SET {setter}')
    conn = open_conn(root)
    try:
        conn.execute(sql, tuple(vals) + (row_no,))
        conn.commit()
    finally:
        conn.close()
    try:
        csvstore.export_csv(root)
    except csvstore.StoreError as exc:            # 同上：渲染失败也是一种"被拒绝"
        raise StoreError(str(exc)) from exc


def _q(cols):
    return ", ".join('"%s"' % c for c in cols)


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
