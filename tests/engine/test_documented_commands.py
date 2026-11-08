# -*- coding: utf-8 -*-
r"""文档里的命令必须真能跑：技能与参考文档写给人照抄的命令行，逐条执行一遍。

为什么要有这条：本轮连着几次发现的都不是"代码错"，而是"文档说的与代码做的不一致"
（栏目名逐字相等、文件名前缀匹配、清单缺扩展名）。这类漂移单靠单元测试发现不了，
因为测试里写的是作者以为的命令，不是文档里印出来的命令。

做法：从 `audit-*/SKILL.md` 与共享层 references 里抓命令行（清单只有 `_doc_files()` 一份），
接续行 `\` 合并，代入占位符（项目号、md/docx 路径、业务根），逐条跑。两种形态各有一条正则：旧式
`python …scripts\<脚本>.py …`（`CMD_RE`）与引擎式 `python -m auditengine <子命令> …`
（`ENGINE_CMD_RE`）。M6-B1 把技能文档里的命令面全翻成引擎式之后，文档里活着的只剩后者；
`CMD_RE` 与 `.py` 那支留着，是因为退役闸还要用它证明"原件还能跑"（退场是 M6-B2 的事）。
判定不是"退出码 0"——门禁报 ERROR 时 rc=2 才是对的；判定是
"没有 traceback、没有 argparse 用法错误、stdout 全 ASCII"，
外加少数几条断言确切退出码。跑不了的（要用户手里的 xlsx 路径等）逐条列进 SKIP 理由，
测试会打印数量，避免"抓不到命令"被当成"全都通过"。
"""
import os
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = Path(__file__).resolve().parents[2]
# 技能根（M1 双路并存期间仍是 SKILL.md / references / scripts 的所在处）。
# 技能侧原式 `HERE.parent.parent` 是按自身位置反推技能根，搬进 tests/engine 后它反推的是仓库根，
# 于是 `抓命令` 恒 0 条、`ran>=15` 那条下限会红 —— 设计文档 §6 点名的就是这一行。
# M2 把 SKILL.md+references 入仓后，这行连同 CMD_RE 一起改成仓内口径。
SKILLS = Path(r"C:\Users\admin\.qoder-cn\skills")
STD = SKILLS / "audit-standards"
SCRIPTS = STD / "scripts"
sys.path.insert(0, str(HERE))

from auditengine import bootstrap as bs  # noqa: E402
from helpers import make_root, _write   # noqa: E402

CMD_RE = re.compile(r"python[^\n]*?scripts[\\/]+([a-z_]+\.py)[\"']?(.*)")
# 文档里命令行常带行尾注释（`# 看这个项目挂接了多少`），或被写成行内代码
# （`` `--docx x --md y` 抽取段落文本 ``）——照抄时会到边界为止，harness 也得在此截断，
# 否则把说明文字当参数传进去，报的是"文档格式"不是"命令跑不通"。
ARG_CUT_RE = re.compile(r"[`]|\s#\s|\s#\$")

# M2-③：新增形态 `python -m auditengine <子命令> …` 的捕获分支。
# 是**新增一条**而不是改 CMD_RE —— CMD_RE 是"旧命令还能跑"这条契约本身，改它等于
# 把旧契约悄悄替换掉；两条并存才能在同一次运行里同时守"旧脚本没坏"和"新 CLI 可用"。
ENGINE_CMD_RE = re.compile(r"python[^\n]*?-m\s+auditengine\s+([a-z][a-z_-]*)(.*)")


def _capture(line):
    """一行里两种形态各取其一；旧形态优先。

    优先顺序是有意的：某行可能同时出现两种写法（例如"从 `python scripts/x.py`
    换成 `python -m auditengine check`"这类说明句），只按旧形态跑一次即可判
    "文档里写的命令还能不能跑"，跑两遍只会把同一条缺陷数成两条。
    """
    for regex in (CMD_RE, ENGINE_CMD_RE):
        m = regex.search(line)
        if m:
            return regex, m
    return None, None


def _doc_files():
    """技能文档清单只有一份：documented_commands() 与下面的判据都用它。"""
    return list(SKILLS.glob("audit-*/SKILL.md")) + sorted((STD / "references").rglob("*.md"))


# Task 4（B1）：基准句子串 —— 12 份含引擎命令的文档里必须逐字存在的那段。
# 取子串而不是整句，因为基准句在文档里折成两行写；整句相等断言会把排版当缺陷。
ENGINE_HOME_BASE_LINE = "PYTHONPATH=<引擎仓库根>"


def _split_forms():
    """按 `_capture` 命中的是哪个正则来分旧/新形态，不按字符串猜。"""
    old, new = [], []
    for p in _doc_files():
        text = re.sub(r"\\\n[ \t]*", " ", p.read_text(encoding="utf-8", errors="replace"))
        for n, ln in enumerate(text.splitlines(), 1):
            regex, _m = _capture(ln)
            if regex is CMD_RE:
                old.append("%s:%s: %s" % (p.relative_to(SKILLS).as_posix(), n, ln.strip()[:90]))
            elif regex is ENGINE_CMD_RE:
                new.append((p, ln.strip()))
    return old, new


def documented_commands():
    """返回 [(来源文件, 脚本名或子命令名, 参数串)]，已合并反斜杠续行并去掉行尾说明。

    第二项在旧形态下是脚本文件名（`check_project.py`），在新形态下是子命令名
    （`check`）——`_run_one` 按"是不是 .py 结尾"分流。两种形态的判据是同一条：
    **文档里写出来的命令，照抄必须能跑**。
    """
    out = []
    for p in _doc_files():
        text = p.read_text(encoding="utf-8", errors="replace")
        text = re.sub(r"\\\n\s*", " ", text)          # 续行合并
        for line in text.splitlines():
            regex, m = _capture(line)
            if not m:
                continue
            args = ARG_CUT_RE.split(m.group(2))[0].strip()
            out.append((p.name, m.group(1), args))
    return out


class DocumentedCommandsRunTest(unittest.TestCase):
    _foreign = None

    @classmethod
    def setUpClass(cls):
        holder = cls._holder = unittest.TestCase()
        cls.root, cls.proj = make_root(holder)
        foreign = tempfile.TemporaryDirectory(prefix="doccmd-foreign-cwd-")
        cls.addClassCleanup(foreign.cleanup)
        cls._foreign = foreign.name
        bs.ensure_project(cls.root, "2026-101", "某某局", "政府投资审计") \
            if False else None            # 2026-001 由 make_root 建好，命令里的号统一代入它
        cls.md = cls.proj / "02_准备" / "审计实施方案.md"
        _write(cls.md, "---\n文书类型: 审计实施方案\n成文日期: 2026-10-20\n"
                       "落款单位: 某某审计局\n---\n# 审计实施方案\n\n"
                       "## 一、审计重点\n\n覆盖 SX-001。\n")
        cls.docx = cls.md.with_suffix(".docx")
        subprocess.run([sys.executable, "-B", str(SCRIPTS / "render_docx.py"),
                        str(cls.md), "--root", str(cls.root)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")

    def _substitute(self, args):
        # 只去空白，不动引号：把首尾引号 strip 掉会让最后一个参数变成"没有闭合引号"，
        # 三条本可以照抄的命令因此被误判成文档缺陷（探针复现过）。
        a = args.strip()
        a = a.replace("D:\\审计业务", str(self.root)).replace("D:/审计业务", str(self.root))
        a = a.replace("<项目编号>", "2026-001").replace("<编号>", "2026-001")
        a = a.replace("<md 路径>", str(self.md)).replace("<docx 路径>", str(self.docx))
        a = a.replace("<阶段>", "准备").replace("<类型简称>", "投资")
        a = a.replace("<单位简称>", "某某局").replace("<审计类型>", "预算执行审计")
        a = a.replace("<提供单位>", "某某有限公司")
        a = a.replace("<编号>", "2026-001")
        a = a.replace("scripts/", str(SCRIPTS) + "/").replace("scripts\\", str(SCRIPTS) + "\\")
        return a

    def test_commands_are_found_in_bulk(self):
        cmds = documented_commands()
        self.assertGreaterEqual(len(cmds), 25,
                                "抓到的命令太少，本契约就成了空转：" + str(len(cmds)))
        self.assertGreaterEqual(len({c[1] for c in cmds}), 6, "覆盖的脚本数太少")

    def _run_one(self, script, args):
        r"""跑一条命令，返回 None（没问题）或问题描述。判定只看"是不是用法错/崩了"。

        Task 4（B1）起引擎形态那支从**仓库外的临时 cwd** 跑，并给子进程 env 加
        `PYTHONPATH=<仓库根>` —— 与技能文档里逐字写上的"引擎命令基准"句一致，
        判据不许在证明一个文档没说的东西。
        `.py`（旧形态）那支保持原样（继承 cwd/env）：**这是有意的**——文档翻转后
        只剩 test_the_detector_itself_is_not_blind 和 setUpClass 两处直接调用在用，
        退役闸要留着它证明"原件还能跑"，其退场是 Task 5 的事。
        """
        sub = self._substitute(args)
        if "<" in sub or "--xlsx" in sub or "--csv" in sub:
            return "SKIP"
        if script.endswith(".py"):
            argv = [sys.executable, "-B", str(SCRIPTS / script)]
            cwd, env = None, None
        else:
            # 新形态：`python -m auditengine <子命令> …`，子命令名原样透传。
            # 退出码不设新值 —— 旧脚本发什么，包就发什么（见 spec §6）。
            argv = [sys.executable, "-B", "-m", "auditengine", script]
            # 与文档基准句一致：仓库外 cwd + PYTHONPATH=仓库根（干净检出没做过
            # `pip install -e .` 重装的机器上，这是裸 `-m auditengine` 唯一可成立的形态）。
            cwd, env = self._foreign, dict(os.environ, PYTHONPATH=str(REPO_ROOT))
        if "--root" not in sub:
            argv += ["--root", str(self.root)]
        # 文档里的 `--set 问题标题="超标准接待，无国内公务函"` 带引号与空格，
        # 按空白切会把一个值切成三个参数；必须按 shell 的引号规则切。
        try:
            argv += shlex.split(sub)
        except ValueError:
            return "文档里的命令引号不成对，照抄会被截断：%s" % ascii(sub[:120])
        try:
            r = subprocess.run(argv, capture_output=True, text=True, timeout=120,
                               cwd=cwd, env=env,
                               encoding="utf-8", errors="replace")
        except Exception as exc:                       # noqa  跑不起来就是缺陷
            return "启动失败 %s" % ascii(str(exc))[:90]
        err = (r.stderr or "") + (r.stdout or "")
        if "Traceback" in err:
            return "traceback %s" % ascii(err[-220:])
        # argparse 用法错的退出码是 2，而门禁"有 ERROR"的退出码也是 2：只看数字分不开，
        # 必须看它自己打的 usage:/error: 两行，否则文档里写错的参数会被当成"检查未通过"放过。
        if "usage:" in err and "error:" in err:
            return "参数用错 %s" % ascii(err[-220:])
        # 5 = 目标 docx 比 md 新，渲染器按手改保护拒绝覆盖——本套件里同一个 md 会被
        # 先渲染一次再作为文档命令重跑，撞上 5 正是那条保护在起作用，不能算命令跑不通。
        if r.returncode not in (0, 1, 2, 3, 4, 5):
            return "退出码 %d %s" % (r.returncode, ascii(err[-160:]))
        if r.stdout and not r.stdout.isascii():
            return "stdout 非 ASCII（GBK 控制台上会成乱码）: %s" % ascii(r.stdout[:90])
        return None

    def test_every_runnable_documented_command_executes(self):
        bad, ran, skipped = [], 0, []
        for src, script, args in documented_commands():
            verdict = self._run_one(script, args)
            if verdict == "SKIP":
                skipped.append("%s:%s" % (src, script))
                continue
            ran += 1
            if verdict:
                bad.append("%s %s %s → %s" % (src, script, ascii(args[:60]), verdict))
        # 跑不动的一律算缺陷；跳过的只允许"要用户手里的文件路径"这一类，
        # 数量必须看得见，否则"抓不到命令"会被当成"全都通过"。
        sys.stderr.write("\n[documented-commands] 执行 %d 条，跳过 %d 条：%s\n"
                         % (ran, len(skipped), sorted(set(skipped))))
        self.assertGreaterEqual(ran, 15,
                                "实际跑起来的太少（%d），本契约等于空转；跳过：%s"
                                % (ran, sorted(set(skipped))))
        self.assertEqual(bad, [], "这些文档里的命令跑不通：\n" + "\n".join(bad))

    def test_the_detector_itself_is_not_blind(self):
        """自检：喂一条明知用错的参数，检测器必须报"参数用错"。

        上一条测试全绿有两种可能——命令真的能跑，或检测器根本不看。这条把后者排除。
        """
        self.assertIn("参数用错",
                      self._run_one("check_project.py",
                                    "--project 2026-001 --not-a-real-flag") or "")
        self.assertEqual("SKIP", self._run_one("dictionary.py",
                                               "import --xlsx <你的表> --sheet S"))

    def test_engine_form_dispatch_is_not_dead(self):
        """新分支必须真的在执行包，而不是"正则匹配上了"。

        喂一条只有 argparse 才会报的错误参数：抓不到「参数用错」就说明
        `-m auditengine <子命令>` 那一支根本没被执行（cwd 不对、包名写错、
        子命令名没透传都可能造成这种静默失效），那么两条 pattern 并存就只是装饰。
        """
        verdict = self._run_one("check", "--project 2026-001 --not-a-real-flag")
        self.assertIn("参数用错", verdict or "",
                      "引擎形态那一支没真的执行 argparse ⇒ 分发是死代码：" + str(verdict))
        # 合法参数下必须判「没问题」：rc=2 在门禁语境里是正确答案，不是失败
        self.assertIsNone(self._run_one("check", "--all"),
                          "合法的新形态命令被判成缺陷")

    def test_the_two_capture_patterns_do_not_overlap(self):
        """各抓各的，且同一行只数一条。

        重复计数会让 31 条虚报成 62 条，`captured>=25` 这道下限当场就失去意义。
        """
        r_old, m_old = _capture(r'python "C:\x\scripts\check_project.py" --all')
        self.assertIs(r_old, CMD_RE, "旧形态没被 CMD_RE 抓到")
        self.assertEqual(m_old.group(1), "check_project.py")

        r_new, m_new = _capture(r'python -m auditengine check --all')
        self.assertIs(r_new, ENGINE_CMD_RE, "新形态没被 ENGINE_CMD_RE 抓到")
        self.assertEqual(m_new.group(1), "check", "子命令名没进第二个捕获组")

        r_both, m_both = _capture(
            r'从 python scripts/check_project.py 换成 python -m auditengine check')
        self.assertIs(r_both, CMD_RE, "两种写法同行时旧形态必须优先，否则同一行数两遍")
        self.assertEqual(m_both.group(1), "check_project.py")

        self.assertEqual(_capture(r'这行没有命令，只提了 auditengine 这个词')[0], None,
                         "不含 `python` 的散文行也被抓 ⇒ 契约会被凭空灌数")


class DocumentedCommandSurfaceTest(unittest.TestCase):
    def _need_skills(self):
        if not SKILLS.is_dir():
            self.fail("这台机器没有技能目录 %s：下面两条只能由维护者在有目录的机器上跑"
                      "（CI 由 test_engine_module_resolves_from_foreign_cwd 与 "
                      "test_every_retired_script_name_has_an_engine_subcommand 代证）" % SKILLS)

    def test_no_live_old_form_command_left_in_skill_docs(self):
        self._need_skills()
        old, _new = _split_forms()
        self.assertEqual(old, [], "还有旧形态命令在文档里活着：\n" + "\n".join(old))

    def test_every_file_with_engine_command_states_the_base(self):
        self._need_skills()
        _old, new = _split_forms()
        self.assertTrue(new, "文档里一条引擎命令都没有，本条就成了空断言")
        silent = sorted({p.relative_to(SKILLS).as_posix() for p, _l in new
                         if ENGINE_HOME_BASE_LINE not in p.read_text(encoding="utf-8", errors="replace")})
        self.assertEqual(silent, [], "这些文件印了引擎命令却没写命令基准：%s" % silent)

    def test_engine_module_resolves_from_foreign_cwd(self):
        """只读仓库、CI 里能跑：文档声明的前提（PYTHONPATH=仓库根）在仓库外也确实够用。

        反向不判 —— 一台真做过 `pip install -e .` 的机器在仓库外不设 PYTHONPATH 也能跑，
        那是环境的加强，不是缺陷（已实测本机现状：editable finder 的 MAPPING 只有 app，
        见 KNOWN_GAPS N110）。把"必须失败"写成断言，就是在把过期状态当契约。
        """
        env = dict(os.environ, PYTHONPATH=str(REPO_ROOT))
        with tempfile.TemporaryDirectory(prefix="doccmd-resolve-") as outside:
            r = subprocess.run([sys.executable, "-B", "-m", "auditengine", "--help"],
                               capture_output=True, text=True, cwd=outside, env=env,
                               encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stderr[-200:])
        self.assertNotIn("No module named", r.stderr + r.stdout)

    def test_every_retired_script_name_has_an_engine_subcommand(self):
        """旧命令面的脚本名都要有引擎入口；唯一的例外必须点名。"""
        from auditengine import __main__ as entry, doc_contract as dc
        origins = {o for _n, _m, _f, _t, o in entry.SUBCOMMANDS if not o.startswith("(")}
        # 实测读数（2026-11-06）：dc.SCRIPTS 9 个，SUBCOMMANDS 里带来源脚本的 8 个，
        # 差的正好是 audit_lib.py —— 它是内部库，按设计不进命令面（spec §4）。
        # 写成"等于这个集合"而不是"为空"：将来谁给它加了子命令，这条会红着提醒改这里。
        self.assertEqual({s for s in dc.SCRIPTS if s not in origins}, {"audit_lib.py"},
                         "旧脚本名与引擎入口的对不上，且和登记的例外不一致")


if __name__ == "__main__":
    unittest.main(verbosity=2)
