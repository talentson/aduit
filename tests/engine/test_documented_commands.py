# -*- coding: utf-8 -*-
r"""文档里的命令必须真能跑：技能与参考文档写给人照抄的命令行，逐条执行一遍。

为什么要有这条：本轮连着几次发现的都不是"代码错"，而是"文档说的与代码做的不一致"
（栏目名逐字相等、文件名前缀匹配、清单缺扩展名）。这类漂移单靠单元测试发现不了，
因为测试里写的是作者以为的命令，不是文档里印出来的命令。

做法：从 7 个 SKILL.md 与共享层 references 里抓 `python …scripts\<脚本>.py …` 的行，
接续行 `\` 合并，代入占位符（项目号、md/docx 路径、业务根），逐条跑。
判定不是"退出码 0"——门禁报 ERROR 时 rc=2 才是对的；判定是
"没有 traceback、没有 argparse 用法错误、stdout 全 ASCII"，
外加少数几条断言确切退出码。跑不了的（要用户手里的 xlsx 路径等）逐条列进 SKIP 理由，
测试会打印数量，避免"抓不到命令"被当成"全都通过"。
"""
import re
import shlex
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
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


def documented_commands():
    """返回 [(来源文件, 脚本名, 参数串)]，已合并反斜杠续行并去掉行尾说明。"""
    out = []
    files = list(SKILLS.glob("audit-*/SKILL.md"))
    files += sorted((STD / "references").rglob("*.md"))
    for p in files:
        text = p.read_text(encoding="utf-8", errors="replace")
        text = re.sub(r"\\\n\s*", " ", text)          # 续行合并
        for line in text.splitlines():
            m = CMD_RE.search(line)
            if not m:
                continue
            args = ARG_CUT_RE.split(m.group(2))[0].strip()
            out.append((p.name, m.group(1), args))
    return out


class DocumentedCommandsRunTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        holder = cls._holder = unittest.TestCase()
        cls.root, cls.proj = make_root(holder)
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
        """跑一条命令，返回 None（没问题）或问题描述。判定只看"是不是用法错/崩了"。"""
        sub = self._substitute(args)
        if "<" in sub or "--xlsx" in sub or "--csv" in sub:
            return "SKIP"
        argv = [sys.executable, "-B", str(SCRIPTS / script)]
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
