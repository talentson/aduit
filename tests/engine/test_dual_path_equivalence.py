# -*- coding: utf-8 -*-
"""双路等价装置（重构 M1-W3 升格为常驻判据）。

为什么必须常驻：M2 的第一件事就是把 `--root` / `AUDIT_ROOT` / `DEFAULT_ROOT`
收敛成单点解析，那会**打破 M1 的"逐字搬迁"判据**（`diff <(tr -d CR <技能侧) <仓内副本>`
从此不再为空）。届时唯一还能证明"搬过来的东西行为没变"的东西，就是这台装置：
同一棵树复制两份，A 份跑技能侧旧脚本、B 份跑 `python -m auditengine`，
比较 rc、归一化后的 stdout+stderr、以及树内产物清单。

比较器的归一只准做三件事：文件名里的时间戳、内容里的日期时间、内容里的根路径。
`.docx` 是产物本体，按原始字节比，防止"渲染内容变了但归一后看不出来"。

两个方向的牙都在：
  * 反判据臂 `test_vacuity_comparator_can_see_a_real_difference` ——
    故意让两边参数不同，它**必须**报出差异；报不出来说明这台装置失明，
    那前面所有 EQUIVALENT 都是空的。
  * 退役闸 `test_old_path_still_exists_or_this_file_must_be_retired` ——
    M6 删掉技能侧 scripts 之后这条必须变红，逼人来删本文件；
    否则留下的是一堆指向不存在对象的 skip。
"""
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

VENV_PY = Path(r"D:/工作/audit/.venv/Scripts/python.exe")
REPO = Path(r"D:/工作/audit")
SK_SCRIPTS = Path(r"C:/Users/admin/.qoder-cn/skills/audit-standards/scripts")
CODE = "2026-001"

# 时间戳形状实测来自真产物：门禁_all_20261103_103900.md / error_20261103T103617.622043.txt
TS_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}:\d{2})?(?:\.\d+)?"
    r"|\d{8}_\d{6}|\d{8}T\d{6}(?:\.\d+)?")
# 只给"机器自己盖的时间戳"那几类产物放宽到分钟。起因是实测：`lib.log()` 写的是
# `- %Y-%m-%d %H:%M 动作`（2026-11-04 整套跑到后半段红的那条就是它）—— 上面那条要求秒，
# 于是 `16:32` 这种"有分到秒没"的形状只被换掉日期，残留的分钟让两臂日志哈希不等。
# A/B 两棵树是在不同分钟里建的，跨分钟就假红；单独跑又快，所以平时看不出来。
#
# 为什么不把 TS_RE 直接放宽到全局：那会顺手把 `行为时点="2025-06-30 14:00"` 这类
# **数据列里的时间**也抹平，而那恰恰是两臂真正该比出差别的地方。放宽只落在
# `_系统/日志/`、`门禁_*`、`error_*` 这三类由机器盖章的文件上，CSV 一行都不放过。
LOG_TS_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?(?:\.\d+)?"
    r"|\d{8}_\d{6}|\d{8}T\d{6}(?:\.\d+)?")
STAMPED_RE = re.compile(r"_系统/日志/|(^|/)门禁_|(^|/)error_")

PLAN_MD = ("---\n文书类型: 审计实施方案\n成文日期: 2026-10-20\n落款单位: 某某审计局\n---\n"
           "# 审计实施方案\n\n## 一、审计重点\n\n覆盖 SX-001。\n")


def _run(argv, cwd=None):
    proc = subprocess.run([str(VENV_PY), "-B"] + argv,
                          cwd=str(cwd) if cwd else None, capture_output=True)
    text = proc.stdout.decode("utf-8", "replace") + proc.stderr.decode("utf-8", "replace")
    return proc.returncode, text


def _norm(text, root):
    text = text.replace(str(root), "<ROOT>").replace(root.as_posix(), "<ROOT>")
    return TS_RE.sub("<TS>", text)


def _docx_fingerprint(path):
    """把 .docx 归一成"各 zip part 的内容"，不含容器时间戳。

    为什么不能按原始字节比（实测踩到的）：.docx 是 zip，每个 entry 带秒级
    `date_time`，`docProps/core.xml` 里还有 dcterms 创建/修改时刻。A、B 两侧
    分别渲染时只要跨了秒，字节就不同——单独跑过、整套跑就红，就是这个原因。
    比容器时间戳等于在比时钟，不是比行为。

    仍然抓得住真实漂移：part 名单（少一个 part、多一个 part）、任一 part 的
    字节内容（正文、样式、图片）都进指纹；只有时间戳被归一掉。
    """
    import hashlib
    import zipfile
    try:
        with zipfile.ZipFile(path) as z:
            parts = sorted(z.namelist())
            blobs = []
            for name in parts:
                raw = z.read(name)
                if name.endswith(".xml") or name.endswith(".rels"):
                    txt = raw.decode("utf-8", "replace")
                    txt = TS_RE.sub("<TS>", txt)
                    raw = txt.encode("utf-8")
                blobs.append(name.encode("utf-8") + b"\0" + hashlib.sha256(raw).digest())
    except (zipfile.BadZipFile, OSError) as exc:
        return f"NOT-A-DOCX:{exc}".encode()
    return hashlib.sha256(b"|".join(blobs)).hexdigest().encode("utf-8")


def _artifact_payload(f, root):
    """把树里的一个产物归一成可比字节。见 `LOG_TS_RE` 上方那段：放宽只给机器盖章的文件。"""
    import hashlib
    data = f.read_bytes()
    if f.suffix.lower() == ".docx":
        return _docx_fingerprint(f)
    text = data.decode("utf-8", "replace").replace(str(root), "<ROOT>")
    text = text.replace(root.as_posix(), "<ROOT>")
    rel = f.relative_to(root).as_posix()
    pat = LOG_TS_RE if STAMPED_RE.search(rel) else TS_RE
    return pat.sub("<TS>", text).encode("utf-8")


def _snapshot(root):
    import hashlib
    rows = []
    for f in sorted(root.rglob("*")):
        if not f.is_file():
            continue
        raw_rel = f.relative_to(root).as_posix()
        rel = TS_RE.sub("<TS>", raw_rel)
        rows.append(f"{rel} {hashlib.sha256(_artifact_payload(f, root)).hexdigest()}")
    return rows


def _project_dir(root):
    """真实项目目录是 `<编号>_<单位简称>_<类型简称>`，不能拿裸编号拼路径。

    早先用 `CODE + "/02_准备/…"` 时 mkdir 会顺手造出一个假目录，
    两路可能在同一个错误上"一致失败"，那条等价是假的。
    """
    cands = [d for d in root.glob(CODE + "_*") if d.is_dir()]
    assert len(cands) == 1, f"项目目录不唯一/不存在：{[str(c) for c in cands]}"
    return cands[0]


class DocxFingerprintTest(unittest.TestCase):
    """`_docx_fingerprint` 的判别力自检：忽略时钟，但必须看得见内容。

    只加"忽略时间戳"而不验判别力，等于把判据从"比行为"退化成"比个大概"。
    """

    @staticmethod
    def _make_docx(path, body_xml, stamp):
        """stamp 是 ZipInfo 的 date_time；core.xml 里写**真实 ISO8601** 时刻。

        python-docx 落的就是 `2026-11-03T10:00:07Z` 这种形状。fixture 若写成
        tuple 的 repr，归一正则匹配不上，自检就会给出假失败——例子必须真实。
        """
        import zipfile
        iso = "%04d-%02d-%02dT%02d:%02d:%02dZ" % stamp
        with zipfile.ZipFile(path, "w") as z:
            zi = zipfile.ZipInfo("word/document.xml", date_time=stamp)
            z.writestr(zi, f"<doc>{body_xml}</doc>")
            zi2 = zipfile.ZipInfo("docProps/core.xml", date_time=stamp)
            z.writestr(zi2, '<cp:coreProperties xmlns:cp="x" '
                           'xmlns:dcterms="y"><dcterms:created>' + iso +
                           '</dcterms:created></cp:coreProperties>')

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def test_same_content_different_clock_fingerprints_equal(self):
        a = self.base / "a.docx"
        b = self.base / "b.docx"
        self._make_docx(a, "正文", (2026, 11, 3, 10, 0, 0))
        self._make_docx(b, "正文", (2026, 11, 3, 10, 0, 7))
        self.assertEqual(_docx_fingerprint(a), _docx_fingerprint(b),
                         "只差容器/dcterms 时钟就被判成不等价 ⇒ 装置仍在比时钟")

    def test_different_content_fingerprints_differ(self):
        a = self.base / "a.docx"
        b = self.base / "b.docx"
        self._make_docx(a, "正文A", (2026, 11, 3, 10, 0, 0))
        self._make_docx(b, "正文B", (2026, 11, 3, 10, 0, 0))
        self.assertNotEqual(_docx_fingerprint(a), _docx_fingerprint(b),
                            "正文变了却判成等价 ⇒ 放宽比较层把判据放空了")

    def test_missing_part_fingerprints_differ(self):
        import zipfile
        a = self.base / "a.docx"
        b = self.base / "b.docx"
        self._make_docx(a, "正文", (2026, 11, 3, 10, 0, 0))
        with zipfile.ZipFile(a) as src, zipfile.ZipFile(b, "w") as dst:
            for n in src.namelist():
                if n != "docProps/core.xml":
                    dst.writestr(n, src.read(n))
        self.assertNotEqual(_docx_fingerprint(a), _docx_fingerprint(b),
                            "少一个 part 却判成等价 ⇒ 结构差异看不见")


class StampNormalizationTest(unittest.TestCase):
    """`LOG_TS_RE` 只在机器盖章的文件上放宽，而且必须仍然看得见内容差异。

    这条判据的起因是实测：整套跑到 268s，A/B 两棵树跨了分钟，`_系统/日志/变更日志.md`
    被 `lib.log()` 写成 `- %Y-%m-%d %H:%M …`（没有秒），而 `TS_RE` 要求有秒才整段替换，
    于是只换掉日期、残留 ` 16:32` 使两臂哈希不等 —— `test_ledger_query_item` 红，
    单独跑却绿。修法是放宽，但放宽本身最容易变成"把差异一起抹掉"，所以两头都要判。
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def payload(self, rel, text):
        p = self.base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return _artifact_payload(p, self.base)

    def test_the_old_shape_really_did_leave_the_minute_behind(self):
        """先证明诊断本身：旧口径下 `2026-11-04 16:32` 只被换掉日期。

        不证这一条，"我修的是真因"就只是我的说法。
        """
        self.assertEqual(TS_RE.sub("<TS>", "- 2026-11-04 16:32 台账 新增 SX-001"),
                         "- <TS> 16:32 台账 新增 SX-001")
        self.assertEqual(LOG_TS_RE.sub("<TS>", "- 2026-11-04 16:32 台账 新增 SX-001"),
                         "- <TS> 台账 新增 SX-001")

    def test_same_action_in_different_minutes_is_equal(self):
        """同一棵树、同一个相对路径，只差一分钟 → 整棵快照必须相等（这才是修好的那一半）。"""
        rows = []
        for minute, tag in (("16:32", "a"), ("16:33", "b")):
            root = self.base / tag
            (root / "_系统" / "日志").mkdir(parents=True)
            (root / "_系统" / "日志" / "变更日志.md").write_text(
                f"- 2026-11-04 {minute} 问题台账 2026-001 新增 WT-001\n", encoding="utf-8")
            rows.append(_snapshot(root))
        self.assertEqual(rows[0], rows[1],
                         f"同一分钟之内才算等价 ⇒ 装置在比时钟：\n{rows[0]}\n{rows[1]}")

    def test_different_action_in_the_log_still_differs(self):
        a = self.payload("_系统/日志/x1.md", "- 2026-11-04 16:32 问题台账 新增 WT-001\n")
        b = self.payload("_系统/日志/x2.md", "- 2026-11-04 16:32 问题台账 新增 WT-002\n")
        self.assertNotEqual(a, b, "日志正文不同却被判等 ⇒ 放宽把行为也抹掉了")

    def test_data_columns_are_never_loosened(self):
        """CSV 里的 `行为时点` 带分钟也必须判出来 —— 放宽不许漏进数据列。"""
        a = self.payload("案/问题台账1.csv", "a,2025-06-30 14:00\n")
        b = self.payload("案/问题台账2.csv", "a,2025-06-30 14:01\n")
        self.assertNotEqual(a, b, "数据列里的时间被归一掉了 ⇒ 放宽过头")

    def test_gate_report_names_are_normalized_but_body_is_not(self):
        """门禁报告的文件名带生成时刻（`门禁_all_20261104_163200.md`），必须被归一；
        但报告正文里的条数不能被归一 —— 用整棵快照比，因为文件名只在 `_snapshot` 里参与。

        （第一版我拿 `_artifact_payload` 比两个不同名的文件，那是恒等的：payload 只看
        文件内容，不看名字。断言当时就通过了，却什么都没判 —— 自己写的判据也要先证
        它不是空的。）
        """
        def tree(tag, stamp, body):
            root = self.base / tag
            root.mkdir(parents=True)
            (root / f"门禁_all_{stamp}.md").write_text(body, encoding="utf-8")
            return _snapshot(root)

        a = tree("t1", "20261104_163200", "# 门禁\n\n结果 ERROR 2 条\n")
        b = tree("t2", "20261104_163300", "# 门禁\n\n结果 ERROR 2 条\n")
        self.assertEqual(a, b, "门禁报告只差生成时刻却被判不等")
        c = tree("t3", "20261104_163200", "# 门禁\n\n结果 ERROR 3 条\n")
        self.assertNotEqual(a, c, "门禁正文不同却被判等 ⇒ 第⑤层等价没了牙")


DB_FILES = frozenset({"_系统/台账.db", "_系统/台账.db-wal", "_系统/台账.db-shm"})
# 本文件全程用子进程跑两路，所以不 import 引擎模块；这几条文案因此在这里有一份副本。
# 副本会漂 —— 漂移由 `CutoverVocabularyTest` 当场对质抓，不靠"改的时候记得改两处"。
LOAD_LINE = "cutover 首次装载"
# M5-③b 加的那条：库里已落、CSV 产物没刷出来时写侧留的一行。它同样只出现在新臂，
# 所以必须进滤除名单 —— 否则一次"渲染未完成"就会把整条双跑臂变成假红。
RENDER_PENDING_LINE = "cutover 渲染未完成"
# 库层独有的四类日志：装载时、整体导入时（`import-csv 表数=…`）、重渲染时（`export 文件数=…`），
# 以及装载顺手做的表头补齐（`bootstrap 迁移表头：…`）。
#
# 前三类旧路根本不写。第四类要说清楚为什么也可以滤：旧路的 `add` 走
# `lib.write_csv(path, rows, header)`，用的是**当前**表头常量，所以它同样把老表头补上了，
# 只是不记一行日志；新路是在装载时显式调 `migrate_ledger_headers`，于是多记了三行。
# 也就是说两侧的**产物**本来就要一致（CSV 表头一致由下面的快照逐字节判），差的只是"有没有说"。
# 这不是我的一句推理 —— 实测：查询臂两侧都有这三行（相等，滤不滤都过），
# 新增臂只有新路有（不滤就假红），差异全部来自"谁在什么时候补表头"，不来自结果。
#
# **必须锚在时间戳之后的行首**：`dictionary.py import …`、`find_basis.py --kw …` 这些旧路
# 自己的行里也有 "import"，按子串滤会把真实行为差异一起洗掉 —— 那正是
# "放宽 matcher 治假红、却造出假绿"的老路，`test_the_filter_drops_only_engine_lines` 判这个。
ENGINE_LOG_PREFIXES = ("import-csv", "export", LOAD_LINE, RENDER_PENDING_LINE,
                       "bootstrap 迁移表头")
LOG_LINE_RE = re.compile(r"^- \d{4}-\d{2}-\d{2} \d{2}:\d{2} ("
                         + "|".join(re.escape(p) for p in ENGINE_LOG_PREFIXES) + ")")


def _drop_engine_log_lines(rows, root):
    """变更日志里剔掉库层独有的三类行，其余必须一字不差。

    剔完要**照 `_artifact_payload` 的口径重算哈希**（先做 LOG_TS_RE 归一再哈希）。
    第一版我直接对原文哈希，而快照那侧是归一过的 —— 两边量纲不同，两臂永远不等。
    """
    log_rel = "_系统/日志/变更日志.md"
    out = []
    for row in rows:
        rel, digest = row.split(" ", 1)
        if rel == log_rel:
            path = Path(root) / "_系统" / "日志" / "变更日志.md"
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
            # 与 `_artifact_payload` 同一套归一：先换根路径、再换时间戳。
            # 少了换根路径这一步，两臂的日志行会各自带着 dirA / dirB 的绝对路径，
            # 滤除就永远滤不干净 —— 我第一版正是只做了时间戳那一半。
            text = text.replace(str(root), "<ROOT>").replace(root.as_posix(), "<ROOT>")
            kept = [ln for ln in text.splitlines() if not LOG_LINE_RE.match(ln)]
            payload = LOG_TS_RE.sub("<TS>", "\n".join(kept)).encode("utf-8")
            digest = hashlib.sha256(payload).hexdigest()
        out.append(f"{rel} {digest}")
    return out


def _filter_for_db_backed(sa, sb):
    """切过库的能力：两臂快照之间**只允许**有两类差异 —— 库文件本身，和那条装载日志。

    这不是把比较放宽了事，而是把"新路径确实开始用库了"变成必须发生的证据：调用方
    还要断言 dirB 里库文件**确实存在**、dirA 里**确实不存在**（见 `_compare`）。
    """
    def keep(row):
        return row.split(" ", 1)[0] not in DB_FILES
    return [r for r in sa if keep(r)], [r for r in sb if keep(r)]


class CutoverVocabularyTest(unittest.TestCase):
    """本文件不 import 引擎（它全程起子进程），所以"切库"那几个文案在这里有一份副本。

    副本会漂 —— 所以当场对质。更要紧的是第二条：这份滤除**只能**滤掉库层自己写的行。
    """

    def test_literals_match_the_writer(self):
        sys.path.insert(0, str(REPO))
        from auditengine import store
        self.assertEqual(LOAD_LINE, store.LOAD_LINE,
                         f"装载日志的文案漂了：本文件 {LOAD_LINE!r} / 写侧 {store.LOAD_LINE!r}")
        self.assertEqual(RENDER_PENDING_LINE, store.RENDER_PENDING_LINE,
                         f"渲染未完成那行的文案漂了：本文件 {RENDER_PENDING_LINE!r} / "
                         f"写侧 {store.RENDER_PENDING_LINE!r} —— 漂了就是在掩耳盗铃：滤除名单"
                         "看着像覆盖了，实际一行都滤不掉")
        self.assertTrue({"import-csv", "export"} <= set(ENGINE_LOG_PREFIXES),
                        ENGINE_LOG_PREFIXES)
        want = {"_系统/台账.db", str(store.db.DB_NAME)}
        self.assertTrue(want <= set(DB_FILES),
                        f"库文件名清单漂了：db.DB_NAME={store.db.DB_NAME!r} vs {sorted(DB_FILES)}")
        # 库层确实还在写这几类行；哪天它不写了，这里的滤除就是在掩耳盗铃
        src = (REPO / "auditengine" / "csvstore.py").read_text(encoding="utf-8")
        self.assertIn('lib.log(root, f"import-csv', src, "写侧不再这样记日志，副本该跟着改")
        self.assertIn('lib.log(root, f"export', src, "写侧不再这样记日志，副本该跟着改")
        bsrc = (REPO / "auditengine" / "bootstrap.py").read_text(encoding="utf-8")
        self.assertIn('lib.log(root, f"bootstrap 迁移表头：', bsrc,
                      "装载时补表头这件事不再记日志，副本里的第四条就该删掉")

    def test_the_filter_drops_only_engine_lines(self):
        """旧路的行为行（含 `dictionary.py import …`、含 "export" 字样的叙述）一行都不许滤。"""
        keep = [
            "- 2026-11-04 17:32 dictionary.py import 署字典.xlsx -> 事项字典_本局口径.csv 命中=1",
            "- 2026-11-04 17:32 问题台账 2026-001 新增 WT-001",
            "- 2026-11-04 17:32 read_docx 抽取 报告.docx 共 12 项",
            "- 2026-11-04 17:32 check_project 完成 target=2026-001 红=0",
            "- 2026-11-04 17:32 bootstrap 建项目骨架 2026-001_某某局_预算执行",
        ]
        drop = [
            "- 2026-11-04 17:32 import-csv 表数=9 项目数=1 replace=1",
            "- 2026-11-04 17:32 export 文件数=8 字典条目=1",
            "- 2026-11-04 17:32 cutover 首次装载：从 CSV 整体导入台账库",
            # M5-③ 新增的那条重载文案：它同样必须以 LOAD_LINE 开头，否则双跑的新臂
            # 会因为一条日志而假红。加进 drop 是把它纳入同一只眼。
            "- 2026-11-04 17:32 cutover 首次装载：盘上 CSV 比库新（2 处：item:2026-001,"
            "dict_item:事项字典_本局口径.csv），已重新装载",
            "- 2026-11-04 17:32 cutover 渲染未完成：库已写入而 CSV 产物未刷新，原因：disk full",
            "- 2026-11-04 17:32 bootstrap 迁移表头：C:/x/事项清单.csv",
        ]
        self.assertEqual([ln for ln in keep if LOG_LINE_RE.match(ln)], [],
                         "旧路的行为行被滤掉了 ⇒ 两臂差异会被洗白")
        self.assertEqual(len([ln for ln in drop if LOG_LINE_RE.match(ln)]), 6,
                         "库层的行没被滤掉 ⇒ 切库会把每条臂都变成假红")

    def test_the_log_filter_replaces_the_root_before_hashing(self):
        """滤除必须照 `_artifact_payload` 的口径归一：先换根路径、再换时间戳。

        第一版只做了时间戳那一半，于是两臂各自的绝对路径留在日志行里，滤完永远不等 ——
        假红换了个来源而已，并没有被修掉。这条就是把那次踩坑钉住。
        """
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        rows = ["_系统/日志/变更日志.md 00000000"]   # 摘要给假值：要判的是"重算之后是否一致"
        for tag in ("A", "B"):
            log = base / tag / "_系统" / "日志"
            log.mkdir(parents=True)
            (log / "变更日志.md").write_text(
                f"- 2026-11-04 17:32 bootstrap 迁移表头：{base / tag}/x/事项清单.csv\n",
                encoding="utf-8")
        a = _drop_engine_log_lines(rows, base / "A")
        b = _drop_engine_log_lines(rows, base / "B")
        self.assertNotEqual(a[0].split()[1], "00000000",
                            "摘要没被重算 ⇒ 滤除根本没跑，下面那条相等是白给的")
        self.assertEqual(a, b, f"只有绝对路径不同却没判等：{a} vs {b}")
        # 反向对照：内容真的不同时，仍然必须不等
        (base / "B" / "_系统" / "日志" / "变更日志.md").write_text(
            "- 2026-11-04 17:32 问题台账 2026-001 新增 WT-002\n", encoding="utf-8")
        self.assertNotEqual(a, _drop_engine_log_lines(rows, base / "B"),
                            "内容不同也被归一成相等 ⇒ 滤除过头了")

    def test_the_filter_still_sees_a_real_difference(self):
        """滤除只准拿掉库文件与那三类日志，别的差异一律还得报出来。"""
        rows_a = ["_系统/项目台账.csv deadbeef", "_系统/日志/变更日志.md aaaa"]
        rows_b = ["_系统/台账.db 1111", "_系统/日志/变更日志.md aaaa",
                  "2026-001_x/事项清单.csv bbbb"]
        fa, fb = _filter_for_db_backed(rows_a, rows_b)
        self.assertEqual(fa, ["_系统/项目台账.csv deadbeef", "_系统/日志/变更日志.md aaaa"], fa)
        self.assertEqual(fb, ["_系统/日志/变更日志.md aaaa", "2026-001_x/事项清单.csv bbbb"], fb)
        self.assertNotEqual(fa, fb, "滤完之后两侧判等 ⇒ 滤除把真实差异一起吃掉了")


@unittest.skipUnless(SK_SCRIPTS.is_dir(),
                     f"技能侧旧路径不存在（{SK_SCRIPTS}）——M6 之后本类应被删除，"
                     "退役闸会先变红")
class DualPathEquivalenceTest(unittest.TestCase):
    """旧 `python scripts/<x>.py` vs 新 `python -m auditengine <sub>`。"""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.base = Path(cls._tmp.name)
        cls.addClassCleanup(cls._tmp.cleanup)
        tpl = cls.base / "template"
        tpl.mkdir(parents=True)
        rc, out = _run([str(SK_SCRIPTS / "bootstrap.py"), "--root", str(tpl),
                        "--project", CODE, "--unit", "某某局", "--type", "政府投资审计"])
        assert rc == 0, f"共同起点造不出来 rc={rc}：{out[:200]}"
        cls.tpl = tpl

    def _compare(self, sub, script, args_of, expect_diff=False, extra_setup=None,
                 db_backed=False):
        dirA = self.base / f"A_{self.id().split('.')[-1]}"
        dirB = self.base / f"B_{self.id().split('.')[-1]}"
        for d in (dirA, dirB):
            if d.exists():
                shutil.rmtree(d)
        shutil.copytree(self.tpl, dirA)
        shutil.copytree(self.tpl, dirB)
        if extra_setup:
            extra_setup(dirA)
            extra_setup(dirB)
        rc_a, out_a = _run([str(SK_SCRIPTS / script)] + args_of(dirA))
        rc_b, out_b = _run(["-m", "auditengine", sub] + args_of(dirB), cwd=REPO)
        problems = []
        if rc_a != rc_b:
            problems.append(f"rc 不同：old={rc_a} new={rc_b}")
        na, nb = _norm(out_a, dirA), _norm(out_b, dirB)
        if na != nb:
            problems.append("stdout+stderr 不同")
        sa, sb = _snapshot(dirA), _snapshot(dirB)
        if db_backed:
            # 切过库的能力，新臂会多出 `_系统/台账.db*`，日志里会多一条"首次装载"。
            # 这两类差异是**新行为的证据**，不是噪声，所以下面两行把它正面断言掉再滤。
            made = [n for n in DB_FILES if (dirB / n).exists()]
            self.assertTrue(made, "db_backed=True 但新臂里没有任何库文件 ⇒ 切库没生效，"
                                  "下面的滤除会把『什么都没写』洗成等价")
            self.assertFalse([n for n in DB_FILES if (dirA / n).exists()],
                             "旧臂（技能侧脚本）里出现了台账库 —— 旧路不该被牵连")
            sa = _drop_engine_log_lines(sa, dirA)
            sb = _drop_engine_log_lines(sb, dirB)
            sa, sb = _filter_for_db_backed(sa, sb)
        if sa != sb:
            only_a = [x for x in sa if x not in sb]
            only_b = [x for x in sb if x not in sa]
            problems.append(f"树内产物不同（只old有 {len(only_a)} / 只new有 {len(only_b)}）："
                            f"{(only_a + only_b)[:3]}")
        if expect_diff:
            self.assertTrue(problems,
                            "比较器对故意不同的参数报了等价 ⇒ 装置失明，前面所有 EQUIVALENT 作废")
        else:
            self.assertEqual(problems, [],
                             f"{sub} 两路不等价（old rc={rc_a} / new rc={rc_b}）")
        self.assertEqual(rc_a, rc_b, "等价臂之间 rc 必须一致")

    @staticmethod
    def _write_plan_md(root):
        target = _project_dir(root) / "02_准备" / "审计实施方案.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(PLAN_MD, encoding="utf-8")
        return target

    def test_check_all(self):
        self._compare("check", "check_project.py", lambda r: ["--root", str(r), "--all"])

    def test_check_project_stage(self):
        self._compare("check", "check_project.py",
                      lambda r: ["--root", str(r), "--project", CODE, "--stage", "准备"])

    def test_ledger_query_item(self):
        """item 已切库（M5-①）：查询臂现在是"库为真相、CSV 是渲染产物"这条路。

        注意读也会**建库**：`store.open_conn` 在没有库时从 CSV 整体装载 —— 这是刻意的
        （日常办案不能因为"这台机器还没建过库"就停手），所以连查询臂也要按 db_backed 比。
        """
        self._compare("ledger", "ledger.py",
                      lambda r: ["query", "--root", str(r), "--project", CODE, "--kind", "item"],
                      db_backed=True)

    def test_ledger_add_item_success_path(self):
        """成功臂：编号顺延 + CSV 渲染 + 日志追加都要与旧路一致。

        `完成状态` 必须取 ENUMS 里的 `未开展`；写 `未开始` 会被值域拒绝成 rc=4，
        那样两条臂只是在比较同一种失败。
        """
        self._compare("ledger", "ledger.py", lambda r: [
            "add", "--root", str(r), "--project", CODE, "--kind", "item",
            "--set", "事项名称=双路等价验证", "--set", "对应实施方案条目=一、审计重点",
            "--set", "审计目标=证明两路等价", "--set", "拟用审计方法=检查",
            "--set", "责任人=张三", "--set", "完成状态=未开展"], db_backed=True)

    def test_dict_lookup(self):
        self._compare("dict", "dictionary.py",
                      lambda r: ["lookup", "--root", str(r), "--kw", "变更签证"])

    def test_dict_plan(self):
        self._compare("dict", "dictionary.py",
                      lambda r: ["plan", "--root", str(r), "--project", CODE])

    def test_basis(self):
        self._compare("basis", "find_basis.py",
                      lambda r: ["--root", str(r), "--kw", "超标准接待"])

    def test_project_idempotent_rerun(self):
        self._compare("project", "bootstrap.py", lambda r: [
            "--root", str(r), "--project", CODE, "--unit", "某某局",
            "--type", "政府投资审计"])

    def test_render_md_to_docx(self):
        def setup(root):
            self._write_plan_md(root)
        self._compare("render", "render_docx.py",
                      lambda r: ["--root", str(r),
                                 str(_project_dir(r) / "02_准备" / "审计实施方案.md")],
                      extra_setup=setup)

    def test_extract_docx_roundtrip(self):
        def setup(root):
            target = self._write_plan_md(root)
            rc, out = _run([str(SK_SCRIPTS / "render_docx.py"), str(target),
                            "--root", str(root)])
            if rc != 0 or not target.with_suffix(".docx").exists():
                raise AssertionError(
                    f"前置 render 就没成功，extract 这条臂无从比较：rc={rc} {out[:160]}")
        self._compare("extract", "read_docx.py", lambda r: [
            "--root", str(r),
            "--docx", str(_project_dir(r) / "02_准备" / "审计实施方案.docx"),
            "--md", str(_project_dir(r) / "02_准备" / "审计实施方案.md")],
            extra_setup=setup)

    def test_vacuity_comparator_can_see_a_real_difference(self):
        """反判据：A 侧全量、B 侧单项目 ⇒ 必须报出差异。

        报告文件名一个含 `all` 一个含项目编号，这是真差异；装置看不见它，
        就说明上面十条 EQUIVALENT 可能只是因为比较的是同一份输出。
        """
        dirA = self.base / "V_A"
        dirB = self.base / "V_B"
        for d in (dirA, dirB):
            if d.exists():
                shutil.rmtree(d)
        shutil.copytree(self.tpl, dirA)
        shutil.copytree(self.tpl, dirB)
        rc_a, out_a = _run([str(SK_SCRIPTS / "check_project.py"), "--root", str(dirA), "--all"])
        rc_b, out_b = _run(["-m", "auditengine", "check", "--root", str(dirB),
                            "--project", CODE], cwd=REPO)
        same = (rc_a == rc_b
                and _norm(out_a, dirA) == _norm(out_b, dirB)
                and _snapshot(dirA) == _snapshot(dirB))
        self.assertFalse(same, "故意用不同参数跑出来的两棵树被判成等价 ⇒ 比较器失明")


class DualPathDeviceRetirementTest(unittest.TestCase):
    """退役闸：技能侧旧路径消失时，本文件必须被删而不是被 skip 掉。"""

    def test_old_path_still_exists_or_this_file_must_be_retired(self):
        self.assertTrue(
            SK_SCRIPTS.is_dir(),
            f"技能侧旧路径 {SK_SCRIPTS} 已不存在 —— 双路等价装置已无对象可比。"
            "按重构计划 M6，请删除 tests/engine/test_dual_path_equivalence.py，"
            "并把等价证明交给 M3 的 CSV↔库双跑装置（`engine dual-run`）。"
            "不要让本文件停在一片 skip 上：那正是本仓反复治过的"
            "『结构上不可能变红的判据』。")


if __name__ == "__main__":
    unittest.main(verbosity=2)
