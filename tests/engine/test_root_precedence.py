# -*- coding: utf-8 -*-
"""业务根解析的优先级（重构 M2-①）。

收敛前的现场是两套口径并存：standards 用 `--root` + `DEFAULT_ROOT` 常量，
`audit-drawing-review` 的三个脚本读 `os.environ.get("AUDIT_ROOT")`
（`clause_index.py:9` / `std_ocr.py:15` / `table_recover.py:9`）。
同一台机器上"根在哪"可以有不同答案，而写错边的产物会静静落在另一个盘里——
门禁看不到它，因为门禁看的是它自己那套口径下的根。

这里钉的是唯一口径：**命令行 `--root` > 环境变量 `AUDIT_ROOT` > `DEFAULT_ROOT`**，
且 `RootMissing` 仍然响亮（rc=3），绝不静默改往别处写
（`audit-projects/SKILL.md` 对退出码 3 的约定就是"停手，先确认业务盘挂载"）。
"""
import ast
import os
import tempfile
import unittest
from pathlib import Path

from auditengine import lib

LOG_SUB = Path("_系统") / "日志"


class RootPrecedenceTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.a = self._mkroot("a")
        self.b = self._mkroot("b")
        self._orig_default = lib.DEFAULT_ROOT
        self._orig_env = os.environ.pop("AUDIT_ROOT", None)
        self.addCleanup(self._restore)

    def _mkroot(self, name):
        """业务根必须有 `_系统/日志`，否则 report_error 会按设计落进临时兜底目录。

        少了这一层，"没指根时落 default"那条断言会因为前提不成立而假失败
        （我第一次手工探针就栽在这里，是探针错，不是代码错）。
        """
        p = self.base / name
        (p / LOG_SUB).mkdir(parents=True)
        return p

    def _restore(self):
        os.environ.pop("AUDIT_ROOT", None)
        if self._orig_env is not None:
            os.environ["AUDIT_ROOT"] = self._orig_env
        lib.DEFAULT_ROOT = self._orig_default

    def test_constant_used_when_nothing_overrides(self):
        lib.DEFAULT_ROOT = str(self.a)
        self.assertEqual(lib.resolve_root(), self.a)
        self.assertEqual(lib.default_root(), self.a)

    def test_env_beats_constant_but_loses_to_cli(self):
        lib.DEFAULT_ROOT = str(self.a)
        os.environ["AUDIT_ROOT"] = str(self.b)
        self.assertEqual(lib.resolve_root(), self.b, "AUDIT_ROOT 没盖过 DEFAULT_ROOT")
        self.assertEqual(lib.resolve_root(str(self.a)), self.a, "--root 没盖过环境变量")

    def test_missing_root_raises_rather_than_falling_back(self):
        """根不存在 ⇒ RootMissing。静默改往别处写会把涉密材料落到错的盘。"""
        lib.DEFAULT_ROOT = str(self.base / "gone")
        with self.assertRaises(lib.RootMissing):
            lib.resolve_root()
        with self.assertRaises(lib.RootMissing):
            lib.resolve_root(str(self.base / "gone"))

    def test_env_pointing_at_missing_dir_raises_too(self):
        lib.DEFAULT_ROOT = str(self.a)
        os.environ["AUDIT_ROOT"] = str(self.base / "gone")
        with self.assertRaises(lib.RootMissing):
            lib.resolve_root()

    def test_diagnosis_without_cli_root_lands_in_default_root(self):
        """没指根 ⇒ 诊断落 default_root；给了不存在的 `--root` ⇒ 绝不落 default（N102 同源）。"""
        lib.DEFAULT_ROOT = str(self.a)
        before = {p.name for p in (self.a / LOG_SUB).glob("error_*.txt")}
        path = lib.report_error(ValueError("没有 cli_root 的诊断"), None)
        after = {p.name for p in (self.a / LOG_SUB).glob("error_*.txt")}
        self.assertEqual(len(after - before), 1, f"诊断没落进 default root：{path}")
        self.assertTrue(str(path).startswith(str(self.a)), str(path))

        gone = self.base / "nope"
        path2 = lib.report_error(ValueError("cli_root 不存在的诊断"), str(gone))
        after2 = {p.name for p in (self.a / LOG_SUB).glob("error_*.txt")}
        self.assertEqual(after2, after,
                         f"给了不存在的 --root 却写进了业务根：{path2}")
        self.assertNotIn(str(self.a), str(path2))


class SingleDefinitionPointTest(unittest.TestCase):
    """口径必须只有一个读点——散落的环境变量读法正是收敛前的病。

    用 ast 只认**代码**：上一版我按"文件里出现这个字符串"来数，结果把我自己
    docstring 里引用的旧代码也算成读点，两条断言假红。散文里的名字不是读点，
    判据要能区分"提到"与"执行"。
    """

    @staticmethod
    def _audit_root_reads(tree):
        """`os.environ.get("AUDIT_ROOT")` 与 `os.environ["AUDIT_ROOT"]` 两种真读法。"""
        found = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                    and node.func.attr == "get" \
                    and isinstance(node.func.value, ast.Attribute) \
                    and node.func.value.attr == "environ":
                if any(isinstance(a, ast.Constant) and a.value == "AUDIT_ROOT"
                       for a in node.args):
                    found.append(node.lineno)
            elif isinstance(node, ast.Subscript) \
                    and isinstance(node.value, ast.Attribute) \
                    and node.value.attr == "environ":
                sl = node.slice
                if isinstance(sl, ast.Constant) and sl.value == "AUDIT_ROOT":
                    found.append(node.lineno)
        return found

    @staticmethod
    def _module_level_defaults(tree):
        return [n.lineno for n in tree.body
                if isinstance(n, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "DEFAULT_ROOT"
                        for t in n.targets)]

    def test_the_detector_itself_is_not_blind(self):
        """先证明检测器认得出真读点，否则上面两条的"零"可能只是它什么都看不见。

        假读点（散文里提到）与真读点（代码里执行）必须被区分开——这正是上一版
        字符串匹配犯的错，它把自己的 docstring 算成了读点。
        """
        src = ('''
import os
# 注释里写 AUDIT_ROOT 不算
"""docstring 里 os.environ.get("AUDIT_ROOT") 也不算"""
X = "AUDIT_ROOT"
def f():
    return os.environ.get("AUDIT_ROOT")
def g():
    return os.environ["AUDIT_ROOT"]
''')
        tree = ast.parse(src)
        self.assertEqual(len(self._audit_root_reads(tree)), 2, self._audit_root_reads(tree))
        decl = ast.parse('''DEFAULT_ROOT = r"D:\\x"

def h():
    DEFAULT_ROOT = 1
''')
        self.assertEqual(self._module_level_defaults(decl), [1],
                         "模块级赋值与函数内赋值必须分开数，否则函数里的同名变量会被算成第二处真相")
        mention_only = ast.parse('''"提到 DEFAULT_ROOT = 某处"
''')
        self.assertEqual(self._module_level_defaults(mention_only), [],
                         "字符串里出现的赋值形状不该被当成声明")

    def test_audit_root_is_read_only_in_lib(self):
        pkg = Path(lib.__file__).resolve().parent
        hits = {}
        for p in sorted(pkg.glob("*.py")):
            lines = self._audit_root_reads(ast.parse(p.read_text(encoding="utf-8")))
            if lines:
                hits[p.name] = lines
        self.assertEqual(list(hits), ["lib.py"],
                         f"AUDIT_ROOT 的真读点出现在 {hits}，应只在 lib.default_root() 里；"
                         "M6 接 drawing 侧三个脚本进来时也不许新增读点")

    def test_default_root_is_declared_once(self):
        pkg = Path(lib.__file__).resolve().parent
        hits = {}
        for p in sorted(pkg.glob("*.py")):
            lines = self._module_level_defaults(ast.parse(p.read_text(encoding="utf-8")))
            if lines:
                hits[p.name] = lines
        self.assertEqual(hits, {"lib.py": hits.get("lib.py", [])},
                         f"DEFAULT_ROOT 在 {hits} 各有一份模块级赋值 ⇒ 两处可以指向不同盘")
        self.assertEqual(sum(len(v) for v in hits.values()), 1,
                         f"连 lib.py 内部都赋值了多次：{hits}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
