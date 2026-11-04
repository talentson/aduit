r"""在**真实业务根**上跑一次双跑（M3 的 (b) 臂），读数落到仓外文件，源根只读。

为什么这不进 `tests/engine`：那要把某一案的 CSV 拷进仓库当夹具，等于把办案内容写进
工具仓 —— 本次重构自己定的规矩就是"涉密材料不进库"（`0001_ledger.sql` 里底稿/报告的
正文也不进库，只存路径与 sha256）。所以真案这一臂是**操作者手动跑的脚本**，
常驻判据用的是按真案实测形状造的合成案（跨项目重号、空链接列、金额写文本、多版本字典）。
这个取舍登记在 `docs/KNOWN_GAPS.md` N104。

拷贝范围只有 `_系统/` 与各案目录（实测约 7 MB）；业务根整体 1.86 GB，其中
`_分析工作` 就占 1.6 GB，那些不属于台账契约。

stdout 只打 ASCII：本机控制台是 GBK 代码页，中文路径打上去会抛 UnicodeEncodeError，
使用者看到的是 traceback 而不是读数。中文细节都在 --out 指向的报告文件里。

用法：
    .venv/Scripts/python.exe -B -X utf8 scripts/prove_dual_run_on_real_root.py
    .venv/Scripts/python.exe -B -X utf8 scripts/prove_dual_run_on_real_root.py --case 2026-100
退出码 = 装置的判定：0 两臂对齐 / 1 有差 / 2 装置用不起来（根没挂载等）。
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from auditengine import dualrun, lib  # noqa: E402


def ascii_text(text) -> str:
    return str(text).encode("ascii", "backslashreplace").decode("ascii")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="dual-run over the real business root")
    parser.add_argument("--root", default=None,
                        help="business root (default: AUDIT_ROOT or the built-in one)")
    parser.add_argument("--case", default=None, help="one project code only")
    parser.add_argument("--work", default="", help="scratch dir for the two copies")
    parser.add_argument("--out", default="", help="where to copy the report (markdown)")
    parser.add_argument("--canary", default="", help=f"override {dualrun.CANARY_ENV}")
    args = parser.parse_args(argv)
    try:
        src = lib.resolve_root(args.root)
    except lib.RootMissing as exc:
        print(f"BLOCKED：业务根不可用 {ascii_text(exc)}", file=sys.stderr)
        return 2
    work = Path(args.work) if args.work else Path(tempfile.mkdtemp(prefix="dualrun_real_"))
    print(f"root={ascii_text(src.name)} work={ascii_text(work)}")
    try:
        rc, payload = dualrun.run(src, work=work, only_case=args.case,
                                  canary=args.canary or None)
    except dualrun.DualRunError as exc:
        print(f"UNUSABLE：{ascii_text(exc)}", file=sys.stderr)
        return 2
    counts = payload["counts"]
    print(f"verdict rc={rc}")
    for key in dualrun.LAYER_KEYS:
        print(f"layer {key}={counts[key]}")
    print(f"source_write={int(payload['source_write'])} compared={len(payload['compared'])} "
          f"cases={len(payload['cases'])} injected={payload['injected']}")
    stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    dst = Path(args.out) if args.out else (
        REPO / ".superpowers" / "refactor" / f"dualrun_real_{stamp}.md")
    dst.parent.mkdir(parents=True, exist_ok=True)
    header = ("<!-- prove_dual_run_on_real_root.py\n"
              f"     run_at={stamp}  rc={rc}  work={ascii_text(work)}\n"
              "     源根只读；本报告由装置写在仓外，不含办案正文，只含列名与编号 -->\n\n")
    dst.write_text(header + payload["report"] + "\n", encoding="utf-8")
    print(f"report={ascii_text(dst)}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
