# -*- coding: utf-8 -*-
"""测试套件自身的体检：同名测试方法会被 Python 静默覆盖，一条都不会跑。

本仓库已经吃过两次这个亏（一次继承重复导致计数虚高，一次同名 def 让新改的
断言根本没生效）。所以这条检查不是洁癖，是防止"测试通过"变成假证据。
"""
import ast
import sys
import unittest
from collections import Counter
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
SK = TESTS_DIR.parent
from auditengine import gates as cp  # noqa: E402


def _stage_literals(node) -> set:
    """收集给定 AST 子树里 run_stage_gates(root, code, "<字面量>") 的 stage 实参。"""
    tree = node
    out = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        name = getattr(f, "attr", None) or getattr(f, "id", None)
        if name != "run_stage_gates" or len(node.args) < 3:
            continue
        third = node.args[2]
        if isinstance(third, ast.Constant) and isinstance(third.value, str):
            out.add(third.value)
    return out


class SuiteHygieneTest(unittest.TestCase):
    def test_no_duplicate_test_method_names(self):
        dupes = []
        for path in sorted(TESTS_DIR.glob("test_*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for cls in [n for n in tree.body if isinstance(n, ast.ClassDef)]:
                names = [n.name for n in cls.body
                         if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
                for name, count in Counter(names).items():
                    if count > 1:
                        dupes.append(f"{path.name}::{cls.name}.{name} ×{count}")
        self.assertEqual(dupes, [], "同名测试方法只保留最后一个定义，前面的会被静默丢弃")

    def test_every_test_file_defines_at_least_one_test(self):
        empty = []
        for path in sorted(TESTS_DIR.glob("test_*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            has = any(isinstance(n, ast.ClassDef) and
                      any(isinstance(m, ast.FunctionDef) and m.name.startswith("test")
                          for m in n.body) for n in tree.body)
            has = has or any(isinstance(n, ast.FunctionDef) and n.name.startswith("test")
                             for n in tree.body)
            if not has:
                empty.append(path.name)
        self.assertEqual(empty, [], "空测试文件会让 discover 通过但什么都没验证")


    def test_main_guard_is_not_above_a_test_class(self):
        """`if __name__ == "__main__"` 之后不得再定义测试类。

        discover 会跑（导入时类已注册），单跑该文件却会整批跳过——同一份代码两种
        结果，"我跑了这个文件"就成了假证据。约定是这条语句永远收尾。
        """
        offenders = []
        for path in sorted(TESTS_DIR.glob("test_*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            main_line = None
            for n in tree.body:
                if isinstance(n, ast.If) and "__name__" in ast.dump(n.test) \
                        and "__main__" in ast.dump(n.test):
                    main_line = n.lineno
            if main_line is None:
                continue
            late = [f"{path.name}:{c.lineno}::{c.name}" for c in tree.body
                    if isinstance(c, ast.ClassDef) and c.lineno > main_line]
            offenders += late
        self.assertEqual(offenders, [],
                         "放在 __main__ 之后的测试类：单跑文件时一条都不执行 " + str(offenders))

    def test_acceptance_walk_covers_every_gated_stage(self):
        """规格 §8.1 要"六个阶段门禁各触发一次"，这句一直没人校验过。

        原先 test_01 只走了准备/实施/报告/整改四段，处理与归档两条分支的代码
        在验收里从没被执行过——门禁分支写了却没人跑，和写了却算错一样危险。
        这里按实现里的 STAGE_GATED 动态比对：以后新增阶段却忘了在走查里触发，
        这条会红，而不是多出一个静默的分支。
        """
        tree = ast.parse((TESTS_DIR / "test_acceptance.py").read_text(encoding="utf-8"),
                         filename="test_acceptance.py")
        walk = next((n for n in ast.walk(tree)
                     if isinstance(n, ast.FunctionDef)
                     and n.name == "test_01_full_lifecycle_walk"), None)
        self.assertIsNotNone(walk, "test_01_full_lifecycle_walk 不见了，本检查已失去对象")
        covered = _stage_literals(walk)
        self.assertTrue(covered, "走查里一个 run_stage_gates 的字面阶段都没抓到，"
                                 "量法失效（改成变量传参就要同步这条）")
        missing = sorted(set(cp.STAGE_GATED) - covered)
        self.assertEqual(missing, [],
                         "阶段门禁分支存在却未被端到端走查触发：" + "|".join(missing))
        bogus = sorted(covered - set(cp.STAGE_GATED))
        self.assertEqual(bogus, [], "走查了没有门禁的阶段：" + "|".join(bogus))


if __name__ == "__main__":
    unittest.main(verbosity=2)
