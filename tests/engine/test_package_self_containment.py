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

三条判据 + 三条自检：每条"零命中"都必须先证明扫描器认得出正例，否则零只是瞎。
"""
import ast
import re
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
