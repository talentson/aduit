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
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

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
