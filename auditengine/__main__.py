# -*- coding: utf-8 -*-
"""python -m auditengine —— M1 只做转发，不引入任何新口径。

契约（设计文档 §6 / M1 brief）：子命令名 → 对应模块的 main(argv)，argv 原样透传。
本文件不加参数、不重排参数、不新增退出码、不改任何退出码：每个子命令的退出码
完全由它转发的那个模块的 main() 决定（实测集：project/check/ledger/dict/basis/
extract 沿用原脚本各自的 0/1/3/4，render 另有 5，doc-contract 另有 0/2/3）。

`doc-contract` 对应原 check_skill_docs.py，它的 main() 本来就不接 argv
（技能侧同形），所以这里对它调用无参 main()。

用法错误（没有子命令、或子命令不认识）返回 2，与 argparse 自己的用法错误同码：
原脚本 `python scripts/x.py --badflag` 也是 2，这里不算新增码。

`--help` 的输出刻意全 ASCII：本机控制台是 GBK 代码页，往控制台直接打中文曾把
"一句话说清"变成 UnicodeEncodeError（basis/extract 里那些 _ascii() 的存在理由）。
"""
import sys

from auditengine import (basis, bootstrap, chain, csvstore, dualrun, dictionary,
                         doc_contract, extract, gates, ledger, render)

# 子命令名 -> (模块名, 转发目标, 是否接 argv, 来源脚本)
SUBCOMMANDS = [
    ("check", "gates", gates.main, True, "check_project.py"),
    ("ledger", "ledger", ledger.main, True, "ledger.py"),
    ("dict", "dictionary", dictionary.main, True, "dictionary.py"),
    ("basis", "basis", basis.main, True, "find_basis.py"),
    ("render", "render", render.main, True, "render_docx.py"),
    ("extract", "extract", extract.main, True, "read_docx.py"),
    ("project", "bootstrap", bootstrap.main, True, "bootstrap.py"),
    ("doc-contract", "doc_contract", doc_contract.main, False, "check_skill_docs.py"),
    # 后三条没有"来源脚本"：它们是 M4 新增的能力（库的生命周期与 CSV 往返），
    # 旧路没有对应命令，因此不存在"沿用旧退出码"的约束——这里用引擎自己的 {0,3,4}，
    # 与 check/ledger 实测集同码同义（0 成功、3 业务根缺失、4 被拒绝）。
    ("migrate", "csvstore", csvstore.main_migrate, True, "(new in M4)"),
    ("import-csv", "csvstore", csvstore.main_import, True, "(new in M4)"),
    ("export", "csvstore", csvstore.main_export, True, "(new in M4)"),
    ("dual-run", "dualrun", dualrun.main, True, "(new in M3)"),
    ("events", "chain", chain.main, True, "(new in M4)"),
]

_FORWARDS = {name: (fn, takes_argv) for name, _mod, fn, takes_argv, _o in SUBCOMMANDS}


def _usage(stream) -> None:
    write = stream.write
    write("usage: python -m auditengine <subcommand> [args ...]\n\n")
    write("subcommands (argv passed through untouched; exit code is the "
          "forwarded module's own):\n")
    for name, mod, _fn, _takes, origin in SUBCOMMANDS:
        src = origin if origin.startswith("(") else "was scripts/" + origin
        write("  %-13s auditengine.%s   (%s)\n" % (name, mod, src))
    write("\n`python -m auditengine check --root R --project P` runs the same main()\n"
          "as `python scripts/check_project.py --root R --project P`.\n")


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in ("-h", "--help"):
        _usage(sys.stdout)
        return 0
    if not args or args[0] not in _FORWARDS:
        _usage(sys.stderr)
        if args:
            sys.stderr.write("error: unknown subcommand %s\n" % ascii(args[0]))
        return 2
    fn, takes_argv = _FORWARDS[args[0]]
    rest = args[1:]
    return fn(rest) if takes_argv else fn()


if __name__ == "__main__":
    sys.exit(main())
