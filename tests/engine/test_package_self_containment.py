# -*- coding: utf-8 -*-
"""包自足性（重构 M1 复核补漏：`__import__("bootstrap")` 那类残留）。

起因是一条**只有干净检出才会暴露**的缺陷：M1-W1 把模块级 import 换成了包内形式，
却漏了 `ledger._query()` 里的函数内动态导入
`bootstrap = sys.modules.get("bootstrap") or __import__("bootstrap")`。
包里没有叫 `bootstrap` 的顶层模块 ⇒ 真跑起来 `ModuleNotFoundError`。

它在本机一直不红的原因是机制性的而不是偶然的：同仓的 `doc_contract.py`（以及搬进来的
`test_documented_commands.py`）会把**技能侧 scripts 目录**插进 `sys.path`，于是那句
`__import__("bootstrap")` 从技能目录取到了同名模块。也就是说——包在测试时悄悄用了
旧目录的代码，"仓内 374 绿"里有相当一部分不是仓内代码的绿。那 3 处 insert 已随本笔删除。

判据与自检成对：每条"零命中"都必须先证明扫描器认得出正例，否则零只是瞎。

M6-A2 又加了一族**资源清单**判据（`ResourceIntegrityTest`）：清单逐文件的 sha256 与磁盘比对、
包体积的 `git ls-files` 口径、以及对 Task 1 已落地那两条性质的**确认性**断言（`.gitignore` 的
反向豁免真的生效、索引里恰好 28 份）。新加的每一条仍配对一条自检，口径不变。
"""
import ast
import contextlib
import hashlib
import importlib.util
import io
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from auditengine import bootstrap as bs

PKG = Path(__file__).resolve().parents[2] / "auditengine"
VENV_PY = Path(r"D:/工作/audit/.venv/Scripts/python.exe")

# 在独立解释器里走一遍"读问题台账"——这是唯一会命中那句动态导入的调用路径
WITNESS = r"""
import sys, tempfile
from pathlib import Path
sys.path.insert(0, %(repo)r)
from auditengine import bootstrap as bs, ledger as ld
root = Path(tempfile.mkdtemp())
bs.bootstrap_root(root)
bs.ensure_project(root, "2026-001", "某某局", "预算执行审计")
item = ld.add_item(root, "2026-001", {"事项名称": "三公", "对应实施方案条目": "一",
    "审计目标": "t", "拟用审计方法": "检查", "责任人": "张", "完成状态": "未开展"})
ld.add_issue(root, "2026-001", {"来源事项": item, "问题标题": "超标准接待",
    "问题大类": "二·采购招标", "问题类型": "2.4 x", "风险等级": "高风险",
    "依据条款": "第四十九条", "依据全文状态": "有全文", "依据来源": "本地法规库",
    "底稿编号": "DG-001", "证据编号": "ZJ-001", "处理方式": "不予处理",
    "整改要求": "r", "整改状态": "未整改", "流转状态": "草拟", "责任类型": "不适用"})
print("QUERY-OK", len(ld.query_issue(root, "2026-001")))
"""


def _trees():
    return [(p, ast.parse(p.read_text(encoding="utf-8", errors="replace")))
            for p in sorted(PKG.glob("*.py"))]


def _sys_path_inserts(tree):
    """`sys.path.insert(...)` / `sys.path.append(...)` 的调用点行号。"""
    hits = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr in ("insert", "append") \
                and isinstance(node.func.value, ast.Attribute) \
                and node.func.value.attr == "path" \
                and isinstance(node.func.value.value, ast.Name) \
                and node.func.value.value.id == "sys":
            hits.append(node.lineno)
    return hits


def _bare_dynamic_imports(tree, sibling_names):
    """`__import__("X")` / `importlib.import_module("X")` 里 X 是兄弟模块裸名。"""
    hits = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        is_dunder = isinstance(f, ast.Name) and f.id == "__import__"
        is_importlib = isinstance(f, ast.Attribute) and f.attr == "import_module"
        if not (is_dunder or is_importlib) or not node.args:
            continue
        first = node.args[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            name = first.value
            if name in sibling_names or name.startswith(tuple(
                    s + "." for s in sibling_names)):
                hits.append((node.lineno, name))
    return hits


# ── 资源清单（M6-A2）的两个纯函数：判据与自检共用同一份实现 ─────────────────
MANIFEST_NAME = "MANIFEST.md"
TEMPLATE_COUNT = 28            # 包内官方骨架（Task 1 的口径，本文件已在两处钉过）
MANIFEST_ROW_COUNT = 29        # 28 份 .docx + references/类别编码.md
ALLOWED_PKG_SUFFIXES = (".py", ".sql")
ALLOWED_PKG_PREFIX = "auditengine/resources/"
DOCX_GUARD = "*.docx"                             # .gitignore:313 —— 案件文书挡在库外那条
TEMPLATES_EXEMPT = "!auditengine/resources/templates/*.docx"   # .gitignore:321 —— 紧跟其后的反向豁免


def _manifest_rows(text):
    """`MANIFEST.md` 的表体 → {相对路径: (sha256 小写, 清单行号)}。

    文件的**真实形状**是 4 列管道表 `| 相对路径 | sha256 | 包内字节 | 来源字节 |`（Task 1 现算
    写成的账），不是简报里假设的 `<sha256> TAB <路径>`。按简报那种空白分列 + "第 0 列是摘要"
    去读这份文件会得到**空表**：`listed` 为空 ⇒ 判据红在"磁盘上 29 份没人登记"，读起来和
    "资源真被搬走"一模一样；而如果我顺手把断言也放宽，它就变成一条谁都不判的空判据。
    按文件写解析器，不改文件迁就解析器 —— 清单是证据本身。
    """
    rows = {}
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) != 4:
            continue
        rel, sha = cells[0], cells[1]
        if len(sha) != 64 or any(c not in "0123456789abcdefABCDEF" for c in sha):
            continue          # 表头行 `| 文件 | sha256 | … |` 与分隔行 `| --- | … |` 从这里过
        if not rel:
            continue
        rows[rel.replace("\\", "/")] = (sha.lower(), n)
    return rows


def _manifest_vs_disk(text, res):
    """清单文本 vs 磁盘：返回问题文案列表（空 = 集合与摘要两半都相符）。"""
    listed = _manifest_rows(text)
    on_disk = {str(p.relative_to(res)).replace("\\", "/") for p in res.rglob("*")
               if p.is_file() and p.name != MANIFEST_NAME}
    problems = []
    if set(listed) - on_disk:
        problems.append("only_in_manifest=%s" % sorted(set(listed) - on_disk))
    if on_disk - set(listed):
        problems.append("only_on_disk=%s" % sorted(on_disk - set(listed)))
    bad = [k for k in sorted(on_disk & set(listed))
           if hashlib.sha256((res / k).read_bytes()).hexdigest() != listed[k][0]]
    if bad:
        problems.append("sha_mismatch=%s" % bad)
    return problems


def _disallowed_in_package(files):
    """包体积口径：`git ls-files auditengine` 里只许 *.py / *.sql / auditengine/resources/。"""
    return [f for f in files
            if not (f.endswith(ALLOWED_PKG_SUFFIXES) or f.startswith(ALLOWED_PKG_PREFIX))]


def _git_ls_files(pathspec):
    proc = subprocess.run(["git", "-c", "core.quotepath=off", "ls-files", "--", pathspec],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=str(PKG.parent))
    assert proc.returncode == 0, "git ls-files 本身失败，判据没判：" + proc.stderr[-300:]
    return sorted(ln for ln in proc.stdout.splitlines() if ln.strip())


def _ignore_rule(path):
    """`git check-ignore -v --no-index` 的解析 → (命中规则, 出处)；没命中任何规则返回 None。

    `--no-index` 是**必须的**，不是可选的：那 28 份模板此刻在索引里，而 check-ignore 默认认为
    "已跟踪 = 没被忽略"，对它们永远回 `rc=1 + 空输出` —— 与"反向豁免生效所以没被忽略"的读数
    完全相同。少了这个开关，这条确认性断言判的是索引状态而不是忽略规则，恒绿且什么都没确认。
    `-v` 的输出列是 `<出处>:<行号>:<规则> TAB <路径>`；`rc` 在这里也当不了判据，因为**被反向
    豁免命中同样回 0**（那是 git 的既有口径），所以必须读规则本身。带 `core.quotepath=off`
    的理由与 `test_the_bundled_templates_are_tracked_in_git` 同源。
    """
    proc = subprocess.run(["git", "-c", "core.quotepath=off", "check-ignore", "--no-index",
                           "-v", "--", path],
                          capture_output=True, text=True, encoding="utf-8", errors="replace",
                          cwd=str(PKG.parent))
    line = proc.stdout.splitlines()[0] if proc.stdout.strip() else ""
    if not line:
        return None
    head = line.split("\t")[0]
    m = re.match(r"^(.*?):(\d+):(.*)$", head)
    return (m.group(3), "%s:%s" % (m.group(1), m.group(2))) if m else (head, "")


def _load_prove_script():
    """按文件路径加载 `scripts/prove_resource_manifest.py`（它不在 import 级判据的在册清单里）。"""
    path = PKG.parent / "scripts" / "prove_resource_manifest.py"
    spec = importlib.util.spec_from_file_location("_prove_resource_manifest_a2", path)
    assert spec is not None and spec.loader is not None, "加载不出 %s" % path
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class ResourceIntegrityTest(unittest.TestCase):
    """资源"搬进来了"之后：搬**对**了没有，以及包体积的口径是什么（重构 M6-A2）。

    简报的 Step 1 给了两条判据的骨架，两处按现实改过（都写在对应 docstring 里）：
      * 清单解析按 `MANIFEST.md` 的真实表体形状写，不按简报的 TAB 假设写；
      * 原件路径映射按清单抬头的 `{templates, references/data-requests}` 写。
    每一份"零命中/恰好 N"都在这里配了正例可达性证明。
    """

    maxDiff = None

    def test_manifest_covers_every_file_in_resources_and_hashes_match(self):
        """包内资源必须被清单逐文件描述 —— "搬进来了"不等于"搬对了"。

        复制过程是 cp，源是技能目录；没有清单的话，谁也不知道哪天少一份或改过一份。
        本条判的是集合与摘要，两件事各一半：集合漏了会被 `only_in_manifest` / `only_on_disk`
        抓到，字节漂了会被 `sha_mismatch` 抓到。两个方向都在 `_manifest_vs_disk` 的自检里证过。
        """
        res = PKG / "resources"
        text = (res / MANIFEST_NAME).read_text(encoding="utf-8")
        self.assertEqual(_manifest_vs_disk(text, res), [],
                         "清单与磁盘不符（集合或 sha256 任一半漂了）")

    def test_the_manifest_comparator_itself_sees_a_broken_table(self):
        """判据的判据：合成一份小表 + 一个临时目录，四种坏形状必须各自被抓，忠实表必须为空。

        没有这条，`_manifest_vs_disk` 坏成"永远返回 []"时上面那条就是恒绿的安慰剂。
        """
        good = hashlib.sha256(b"PAYLOAD").hexdigest()
        other = hashlib.sha256(b"XYZ").hexdigest()
        with tempfile.TemporaryDirectory() as td:
            res = Path(td)
            (res / "templates").mkdir()
            (res / "references").mkdir()
            (res / "templates/甲.docx").write_bytes(b"PAYLOAD")
            (res / "references/乙.md").write_bytes(b"XYZ")
            table = ("| 文件 | sha256 | 包内字节 | 来源字节 |\n"
                     "| --- | --- | --- | --- |\n"
                     "| templates/甲.docx | %s | 7 | 7 |\n"
                     "| references/乙.md | %s | 3 | 3 |\n" % (good, other))
            # 正例：忠实表 0 个问题（且表头/分隔行没被当成数据行 —— 那会把 2 读成 4）
            self.assertEqual(_manifest_rows(table), {"templates/甲.docx": (good, 3),
                                                     "references/乙.md": (other, 4)})
            self.assertEqual(_manifest_vs_disk(table, res), [])
            # 摘要漂一个字符 ⇒ 必须抓到（"改过一份"那半）
            drift = table.replace(good, good[:-1] + ("0" if good[-1] != "0" else "1"))
            self.assertEqual([p for p in _manifest_vs_disk(drift, res) if p.startswith("sha_mismatch")],
                             ["sha_mismatch=['templates/甲.docx']"])
            # 摘要长度差一位 / 混入非 hex ⇒ 整行作废 ⇒ 集合抓"漏登记"，不许算登记过
            short = table.replace(good, good[:-1])
            self.assertEqual(_manifest_rows(short), {"references/乙.md": (other, 4)})
            self.assertTrue(any(p.startswith("only_on_disk") for p in _manifest_vs_disk(short, res)))
            self.assertEqual(_manifest_rows(table.replace(good, "z" * 64)),
                             {"references/乙.md": (other, 4)})
            # 清单里多写一份磁盘上没有的 ⇒ only_in_manifest
            ghost = table + "| templates/丙.docx | %s | 1 | 1 |\n" % ("a" * 64)
            self.assertTrue(any(p.startswith("only_in_manifest") for p in _manifest_vs_disk(ghost, res)))
            # 磁盘上多出一份没登记 ⇒ only_on_disk
            (res / "templates/丁.docx").write_bytes(b"UNLISTED")
            self.assertTrue(any(p.startswith("only_on_disk") for p in _manifest_vs_disk(table, res)))

    def test_engine_package_has_no_files_outside_the_allowed_dirs(self):
        """包体积的口径：`git ls-files auditengine` 只允许 *.py / *.sql / resources/。"""
        tracked = _git_ls_files("auditengine")
        self.assertGreater(len(tracked), 40,
                           "git ls-files 只读到 %d 项，扫描范围本身可疑（空输入的零命中不算零命中）"
                           % len(tracked))
        self.assertEqual(_disallowed_in_package(tracked), [],
                         "包里出现了没登记过的文件类型/目录")

    def test_the_allowed_dir_filter_itself_sees_a_violation(self):
        """上一条的正例可达性：口径本身认得出"资源外的二进制"与"资源内的错类型"。

        特别地要证 `resources/` 这个前缀**不是**万能通行证：`.docx` 只有在 resources/ 下才算
        登记过，包根上冒出一份 `auditengine/审计报告.docx`（案件文书被塞进包里那种形状）必须红。
        """
        ok = ["auditengine/__init__.py", "auditengine/lib.py",
              "auditengine/migrations/0001_ledger.sql",
              "auditengine/resources/MANIFEST.md",
              "auditengine/resources/templates/审计报告.docx",
              "auditengine/resources/references/类别编码.md"]
        self.assertEqual(_disallowed_in_package(ok), [])
        bad = ["auditengine/notes.txt", "auditengine/审计报告.docx", "auditengine/data.bin"]
        self.assertEqual(_disallowed_in_package(ok + bad), bad,
                         "过滤器对合成违例放了行 —— 那条'零命中'不作数")

    def test_the_ignore_negation_is_live_in_both_directions(self):
        """确认性断言（不重做 Task 1）：`!…templates/*.docx` 真的生效，且 `*.docx` 那闸真的还在。

        三个方向 + 一个对照，全部走 `_ignore_rule`（`--no-index`，理由见那个函数）：
          1. 包内模板命中**反向豁免**本身（规则以 `!` 开头）⇒ 没被忽略；
          2. `templates/` 里再套一层目录的 .docx 命中 `*.docx` ⇒ 被忽略 —— 豁免是**逐文件名**的
             那条规则，不跨目录蔓延（gitignore 的 `*` 不跨越 `/`）；
          3. 工作树里生成的案件文书命中 `*.docx` ⇒ 仍被忽略 —— 豁免没把原来的闸拆掉；
          4. 一个与两条规则都无关的路径**不命中任何规则**（对照：证明仪器不是"永远报命中"）。
        最后一条判 `.gitignore` 里 `*.docx` 在**前**、豁免在**后**：git 是 last-match-wins，
        谁把豁免挪到 `*.docx` 之前，模板就又会被静默忽略一次 —— 而 Task 1 的注释明确要求紧跟其后。
        """
        def matched(path):
            hit = _ignore_rule(path)
            self.assertIsNotNone(hit, "%s 一条规则都没命中 —— 仪器读不到规则，下面的断言都不作数" % path)
            self.assertTrue(hit[1].startswith(".gitignore:"), "命中的规则不是本仓 .gitignore：%r" % (hit,))
            return hit[0]

        self.assertEqual(matched("auditengine/resources/templates/审计报告.docx"), TEMPLATES_EXEMPT,
                         "包内模板没被反向豁免放行 —— `git add` 会静默暂存 0 份模板（00fbb6d 的病根）")
        self.assertEqual(matched("auditengine/resources/templates/inner/案件.docx"), DOCX_GUARD,
                         "豁免跨目录蔓延到了 templates/**（本该只管逐文件名那一层）")
        self.assertEqual(matched("某项目/2026-077/04_报告/审计报告.docx"), DOCX_GUARD,
                         "案件文书不再被 *.docx 挡住 = 豁免写宽了")
        self.assertIsNone(_ignore_rule("auditengine/package_self_containment_note.txt"),
                          "check-ignore 对无关路径也报命中 ⇒ 这台仪器是坏的，上面三条都不作数")
        lines = [ln.strip() for ln in (PKG.parent / ".gitignore").read_text(
            encoding="utf-8").splitlines()]
        self.assertEqual(lines.count(DOCX_GUARD), 1, ".gitignore 里 `*.docx` 不止一条，口径漂移了")
        self.assertEqual(lines.count(TEMPLATES_EXEMPT), 1, "反向豁免不见了或被写了多遍")
        self.assertLess(lines.index(DOCX_GUARD), lines.index(TEMPLATES_EXEMPT),
                        "反向豁免写在 `*.docx` **之前** —— last-match-wins 会让它当场失效")

    def test_the_manifest_and_the_git_index_describe_the_same_28_templates(self):
        """确认性断言（不重做 Task 1）：清单、索引、以及 28/1 的份数分配三者说的是同一批文件。

        Task 1 那条 `test_the_bundled_templates_are_tracked_in_git` 判的是**磁盘 vs 索引**；
        这里补上没被任何一方管住的第三角：**清单 vs 索引**。三份账只要有两份一致就能绿，
        而"清单登记 28 份 / 索引里 27 份"那种少一份的形状，前一条判据看不见
        （磁盘与索引仍然相等，只是清单登记的那一份从来没被 add 过）。
        """
        rows = _manifest_rows((PKG / "resources" / MANIFEST_NAME).read_text(encoding="utf-8"))
        self.assertEqual(len(rows), MANIFEST_ROW_COUNT,
                         "清单登记的行数应是 %d" % MANIFEST_ROW_COUNT)
        self.assertEqual(len([k for k in rows if k.startswith("templates/")]), TEMPLATE_COUNT,
                         "清单里的 templates/ 应是 28 份")
        self.assertEqual(sorted(k for k in rows if k.startswith("references/")),
                         ["references/类别编码.md"], "清单里的 references/ 应是 1 份（类别编码.md）")
        tracked = sorted(f for f in _git_ls_files("auditengine/resources")
                         if Path(f).name != MANIFEST_NAME)   # 清单是账本自己，不算被登记的资源
        self.assertEqual(tracked, sorted("auditengine/resources/" + k for k in rows),
                         "git 索引里的包内资源与清单登记的不是同一批")

    def test_the_prove_script_judges_the_real_tree_and_both_exit_arms(self):
        """`scripts/prove_resource_manifest.py` 不许是一段没跑过的代码：真树 0，坏输入 4。

        四条臂都在这里走一遍（0 一致 / 2 用法错 / 3 要读的东西不在 / 4 不一致），
        且 4 那条是在**临时副本**上改一个 hex 打出来的 —— 真清单一个字节都不动。
        ASCII 也钉在这里：本机控制台是 GBK 代码页，成功路径打中文文件名会直接
        UnicodeEncodeError，判据就变成 traceback。
        行数只钉在**构造上机器无关**的那条臂（`--src` 指向不存在的目录）上；默认臂只钉
        摘要行的形状，理由写在下面默认臂的注释里。
        """
        mod = _load_prove_script()

        def run(argv):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = mod.main(argv)
            return rc, buf.getvalue()

        def summary_of(out):
            """摘出行：stdout 的第一行（脚本恒先打摘要，之后才是逐条明细）。"""
            lines = out.splitlines()
            return lines[0] if lines else ""

        rc, out = run([])                          # 默认口径：真包 + 真清单
        self.assertEqual(rc, 0, out)
        # 默认臂**不判总行数**。脚本按问题逐条多打一行
        # （scripts/prove_resource_manifest.py:188-191），而"原件侧有几个问题"取决于本机
        # 技能目录里那份原件的字节与布局 —— 那是仓库外的东西：M6-B1 要改技能侧文档、
        # M6-B2 要封存技能侧 9 个脚本。把行数钉死成 1，就是让一条仓内判据为一次仓外改动
        # 而红，还伪装成"资源坏了"；这与 Task 1 否掉过的那类机器相关断言同族
        # （a741aa3 把 test_official_forms.py 的取源改指包内，治的就是这个）。
        # 实测两种机器状态：默认臂 1 行、`--src` 指到一个真实但没原件的目录（模拟布局漂移）
        # 30 行，两趟 rc 都是 0 且摘要行同形 —— 所以稳定量是那一行的**形状**，不是行数。
        # 逐字符的严格单行检查只留在下面 `--src <不存在>` 那条臂上。
        self.assertRegex(
            summary_of(out),
            (r"^manifest rows=%d pkg_mismatch=0 src_checked=(?:yes|no) src_mismatch=\d+$"
             % MANIFEST_ROW_COUNT),
            "默认臂的第一行必须是那条稳定形状的摘要计数（行首/行尾锚定：摘要缺位或换形都会红）")
        self.assertTrue(summary_of(out).isascii(),
                        "成功路径的摘要行混进了非 ASCII：%r" % summary_of(out))

        with tempfile.TemporaryDirectory() as td:
            copy = Path(td) / "resources"
            shutil.copytree(PKG / "resources", copy)
            gone = Path(td) / "no-such-src"
            rc, out = run(["--res-dir", str(copy), "--src", str(gone)])
            self.assertEqual(rc, 0, out)
            # 这条臂才是"只有一行"的合法落点：src 目录不存在 ⇒ 原件侧问题恒空
            # （脚本 :184 那个 `... if src_exists else []`），res-dir 是仓内资源的忠实副本，
            # 所以单行与整行读数都由构造保证，与本机技能目录无关。
            self.assertEqual(out.count("\n"), 1,
                             "src 目录不存在时按构造只该有一条摘要行：%r" % out)
            self.assertEqual(
                out.strip(),
                ("manifest rows=%d pkg_mismatch=0 src_checked=no src_mismatch=0"
                 % MANIFEST_ROW_COUNT),
                "原件目录不在时必须说 src_checked=no（'没法比'），不能读成'没有差异'")
            manifest = copy / MANIFEST_NAME
            text = manifest.read_text(encoding="utf-8")
            rows = _manifest_rows(text)
            sha = rows[sorted(rows)[0]][0]
            broken = text.replace(sha, sha[:-1] + ("0" if sha[-1] != "0" else "1"), 1)
            self.assertEqual(len(broken), len(text),
                             "改动换了长度 ⇒ 打的是集合那半，不是摘要那半")
            self.assertNotEqual(broken, text, "没能把副本里的一行摘要改坏，本条判据没判")
            manifest.write_text(broken, encoding="utf-8", newline="")
            rc, out = run(["--res-dir", str(copy), "--src", str(gone)])
            self.assertEqual(rc, 4, out)
            self.assertIn("pkg_mismatch=1", out)
            self.assertIn("sha_mismatch", out)
            self.assertTrue(out.isascii(), "失败路径也必须 ASCII（文件名要用转义，不许打中文）")
            rc, out = run(["--res-dir", str(Path(td) / "no-such-res-dir")])
            self.assertEqual(rc, 3, "资源根不在 ⇒ 3（没东西可判），不许回 0 当绿灯：%r" % out)
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stderr(io.StringIO()):
            mod.main(["--no-such-flag"])   # argparse 自己给 2（用法错与"没一致"必须分得开）
        self.assertEqual(cm.exception.code, 2)


class PackageSelfContainmentTest(unittest.TestCase):
    OUTSIDE_RE = re.compile(r"['\"][A-Za-z]:(?:\\\\|\\/|\\|/)(?:Users|工作|审计业务)")
    # 点名豁免，一项一处：豁免写的是"哪个文件的哪个变量"，不是"哪一类正则"。
    ABS_PATH_EXEMPT = ("auditengine/doc_contract.py", "auditengine/lib.py")

    def test_query_issue_runs_in_a_fresh_interpreter(self):
        """没有 pytest、没有别的用例先动过 sys.path —— 这是"包自己能跑"的定义。"""
        script = WITNESS % {"repo": str(PKG.parent)}
        proc = subprocess.run([str(VENV_PY), "-B", "-X", "utf8", "-c", script],
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", cwd=str(PKG.parent))
        self.assertEqual(proc.returncode, 0,
                         "独立解释器里读问题台账失败：\n" + (proc.stdout + proc.stderr)[-600:])
        self.assertIn("QUERY-OK 1", proc.stdout, proc.stdout[-300:])

    def test_package_injects_no_sys_path(self):
        found = {p.name: _sys_path_inserts(t) for p, t in _trees() if _sys_path_inserts(t)}
        self.assertEqual(found, {},
                         f"包里仍在往 sys.path 里塞东西：{found} —— "
                         "那会让包在测试时悄悄用技能目录的同名模块（M1 假绿的机制）")

    def test_package_has_no_bare_sibling_dynamic_import(self):
        names = {p.stem for p in PKG.glob("*.py")}
        found = {}
        for p, t in _trees():
            hits = _bare_dynamic_imports(t, names)
            if hits:
                found[p.name] = hits
        self.assertEqual(found, {},
                         f"包里有用裸兄弟名做的动态导入：{found} —— 包内必须用 "
                         "`from auditengine import x` 或 `import_module('auditengine.x')`")

    def test_no_absolute_path_outside_the_repo_in_engine_sources(self):
        """M6 的收口性质：引擎包不许知道任何仓库外的绝对路径。

        M1 埋的那三行（`bootstrap.py:97-99` 的 SKILL_STANDARDS_DIR、`doc_contract.py:15`
        的 SKILLS_DIR）当时是为了"逐字镜像不破"，退场点本来就写在注释里。留着它们，
        fresh clone 到没有技能目录的机器上，`engine project` 与依赖播种的用例必炸
        （KNOWN_GAPS N99 记的就是这个）。
        """
        bad = []
        for py in sorted(PKG.rglob("*.py")):
            rel = py.relative_to(PKG.parent).as_posix()
            if rel in self.ABS_PATH_EXEMPT:
                continue                      # 两项豁免按定义在仓库外：判断层靶子与业务盘默认根
            for n, line in enumerate(py.read_text(encoding="utf-8").splitlines(), 1):
                if self.OUTSIDE_RE.search(line):
                    bad.append(f"{rel}:{n}: {line.strip()[:90]}")
        self.assertEqual(bad, [], "引擎包里还有仓库外绝对路径：\n" + "\n".join(bad))

    def test_the_abs_path_hit_set_is_exactly_the_exemption(self):
        """豁免本身要被判据管：例外只允许 `ABS_PATH_EXEMPT` 点名的那几份文件，多一个都不许。

        没有这一条，`ABS_PATH_EXEMPT` 就会慢慢长出第二项、第三项 —— 而豁免名单一旦
        可以被悄悄扩大，上面那条"零命中"就什么都不是了。这里用"数命中文件"的方式钉住：
        整包里含包外绝对路径的文件必须**恰好等于**豁免集合（现两项：doc_contract.py 的
        SKILLS_DIR/审计业务根、lib.py 的 DEFAULT_ROOT），集合相等而不是"行数变少了"——
        多一项 = 又长出新依赖，少一项 = 过期豁免还挂在名单上，两种都得红。
        """
        hits = sorted(py.relative_to(PKG.parent).as_posix() for py in PKG.rglob("*.py")
                      if any(self.OUTSIDE_RE.search(ln)
                             for ln in py.read_text(encoding="utf-8").splitlines()))
        self.assertEqual(hits, list(self.ABS_PATH_EXEMPT), f"包外绝对路径的分布变了：{hits}")

    def test_the_scanner_itself_sees_a_violation(self):
        """判据的判据：先在合成行上证明正则认得出违例，再信那个"零命中"。

        本文件已经有一族 `ScannerSelfWitnessTest` 干同样的事，理由一样：
        扫描器瞎了的时候，输出与"真的干净"完全相同。
        """
        self.assertTrue(self.OUTSIDE_RE.search(chr(39) + "C:\\Users\\admin\\x" + chr(39)))
        self.assertTrue(self.OUTSIDE_RE.search(chr(34) + "D:\\\\工作\\\\audit" + chr(34)))
        # 仓库里的真实写法是双反斜杠的 raw 串（ledger R2），三种分隔符都要认。
        self.assertTrue(self.OUTSIDE_RE.search(r"r'C:\\Users\x'"))
        self.assertTrue(self.OUTSIDE_RE.search(r"r'D:\审计业务'"))
        self.assertTrue(self.OUTSIDE_RE.search('"D:/工作/audit"'))
        self.assertFalse(self.OUTSIDE_RE.search("Path(__file__).resolve().parent"))

    def test_official_templates_are_seeded_from_inside_the_package(self):
        src = sorted(bs.OFFICIAL_TEMPLATE_DIR.glob("*.docx"))
        self.assertEqual(len(src), 28, f"包内官方模板应是 28 份，实得 {len(src)}")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            seeded = bs.seed_official_templates(root)
            self.assertEqual(len(seeded), 28, seeded[:3])
            for n in seeded:
                self.assertTrue((root / "_系统" / "模板" / n).is_file(), n)
            # 反向也要证：源目录不见了**必须抛**，不许静默返回空表（N99 的原病）
            real = bs.OFFICIAL_TEMPLATE_DIR
            bs.OFFICIAL_TEMPLATE_DIR = root / "并不存在"
            try:
                with self.assertRaises(Exception):
                    bs.seed_official_templates(Path(tempfile.mkdtemp()))
            finally:
                bs.OFFICIAL_TEMPLATE_DIR = real

    def test_the_bundled_templates_are_tracked_in_git(self):
        """资源"在包里"不等于资源"在仓库里"：这条钉的是 git 索引，不是磁盘。

        `.gitignore` 的 `*.docx`（案件文书挡在库外那条，QW-1 v2 段）会把包内 28 份官方
        骨架一起挡掉 ⇒ `git add auditengine/resources` **静默暂存 0 份模板**，提交里
        一个资源都没有，而 add 的退出码是 0。00fbb6d 只是靠手动 `git add -f` 才碰对，
        那是"靠我记得"的形状，不是判据。现在 `.gitignore` 里紧跟 `*.docx` 有一条
        `!auditengine/resources/templates/*.docx` 反向豁免，本条把它变成常驻性质：
        **索引里恰好 28 份 .docx，且与盘上那份集合相等**（盘上有、索引里没有 = 又被
        忽略规则吞了；索引里有、盘上没有 = 资源被搬走而登记没跟上，两种都红）。

        命令**必须带 `-c core.quotepath=off`**：这些文件名是非 ASCII 的，默认
        `core.quotepath=true` 会把它们回显成带引号的八进制串 `"auditengine/...\\345\\256\\241...docx"`，
        行尾因此不是 `.docx` ⇒ 数出 **0**，"判据红"与"资源真的丢了"读起来一模一样；
        控制器在 00fbb6d 那一趟就差点被这个 0 骗成"提交丢了文件"。所以这里同时验 rc、
        验份数，不许靠肉眼比对转义名。
        """
        proc = subprocess.run(
            ["git", "-c", "core.quotepath=off", "ls-files", "--",
             "auditengine/resources/templates"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            cwd=str(PKG.parent))
        self.assertEqual(proc.returncode, 0,
                         "git ls-files 本身失败，本条判据没判：" + proc.stderr[-300:])
        tracked = sorted(ln for ln in proc.stdout.splitlines() if ln.strip())
        self.assertEqual([ln for ln in tracked if not ln.endswith(".docx")], [],
                         "包内模板目录里跟踪了 .docx 以外的东西：" + str(tracked))
        self.assertEqual(len(tracked), 28,
                         f"git 索引里的包内官方模板应是 28 份，实得 {len(tracked)}："
                         f"{tracked[:3]}")
        on_disk = sorted((PKG / "resources" / "templates").glob("*.docx"))
        self.assertEqual([str(p.relative_to(PKG.parent).as_posix()) for p in on_disk],
                         tracked, "盘上的包内模板与 git 跟踪的不是同一批 —— "
                                  "要么新模板没进索引（被忽略规则吞了），要么资源被搬走")


class ScannerSelfWitnessTest(unittest.TestCase):
    """上面两条的"零命中"必须先证明扫描器认得出正例，否则零只是瞎。"""

    def test_scanner_sees_sys_path_insert(self):
        self.assertEqual(_sys_path_inserts(ast.parse(
            'import sys\nsys.path.insert(0, "x")\n')), [2])
        self.assertEqual(_sys_path_inserts(ast.parse(
            'import sys\nsys.path.append("x")\n')), [2])
        # 提到但不执行的不算（散文与代码必须可区分）
        self.assertEqual(_sys_path_inserts(ast.parse(
            '"""docstring 里提到 sys.path.insert 但不执行"""\n')), [])

    def test_scanner_sees_bare_sibling_import(self):
        tree = ast.parse('import importlib\nimportlib.import_module("ledger")\n')
        self.assertEqual(_bare_dynamic_imports(tree, {"ledger", "lib"}), [(2, "ledger")])
        tree2 = ast.parse('bootstrap = __import__("bootstrap")\n')
        self.assertEqual(_bare_dynamic_imports(tree2, {"bootstrap"}), [(1, "bootstrap")])
        # 包限定名是正确写法，不该被抓
        tree3 = ast.parse('importlib.import_module("auditengine.ledger")\n')
        self.assertEqual(_bare_dynamic_imports(tree3, {"ledger"}), [])

    def test_scanners_are_not_blind_on_the_package_itself(self):
        """拿被检对象当输入再验一次：如果两个扫描器对整个包都一个都抓不到，
        要能区分"包干净"与"扫描器坏"——正例已由上一条提供。"""
        trees = _trees()
        self.assertGreaterEqual(len(trees), 10,
                                f"只解析出 {len(trees)} 个模块，扫描范围本身可疑：{PKG}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
