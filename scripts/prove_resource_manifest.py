#!/usr/bin/env python
r"""资源完整性核验：把 `auditengine/resources/MANIFEST.md` 逐文件对着磁盘重算 sha256 比一遍
（重构 M6-A2）。

为什么要有这个脚本：M6-A1（00fbb6d）把 28 份官方骨架与 `类别编码.md` 逐字节 `cp` 进了包里，
而当时唯一常驻的判据只数**份数**（`tests/engine/test_package_self_containment.py`）。
份数抓不到两件各有半数概率发生的事：清单漏登记一份（集合漂了），或某份后来被一次覆盖改过
字节（摘要漂了）。本脚本把 `MANIFEST.md` 从"一份说明"变成"一条可重跑的判据"：操作者一条命令
就能回答"包内这 29 份还是清单说的那 29 份吗"，红的时候点名到清单行号。

判什么、不判什么：
  * **包内侧** `pkg_mismatch` —— 清单登记的相对路径集合 vs 磁盘实际集合，以及逐条 sha256
    对包内实际字节重算。这一半进退出码：非 0 ⇒ exit 4。
  * **原件侧** `src_mismatch` —— 技能目录 `audit-standards/` 里那份原件（M6-B2 才封存，现在还在）
    与包内那份**是否仍逐字节相同**。这一半**不进退出码**，只打计数：原件是判断层文档的出处，
    它哪天被搬走或改动，不该让"包内资源对不对"这个问题变成红灯；但它必须在输出里有一个读数,
    否则"两边还相同吗"永远没人问。
  * 技能目录不在 ⇒ `src_checked=no`。**"没法比"永远不许被读成"没有差异"**（N99 那一族的病）。

两处与简报假设不同、按**文件实际形状**写的地方（改解析器，不改清单）：
  1. `MANIFEST.md` 的表体是 4 列管道表 `| 相对路径 | sha256 | 包内字节 | 来源字节 |`，不是
     `<sha256> TAB <路径>`。按后者解析会得到**空表**：`rows=0` 与"清单全对"读起来一样绿。
  2. 原件路径不是一对一：清单里 `references/类别编码.md` 的原件在
     `<src>/references/data-requests/类别编码.md`（见清单抬头第 3 行），`templates/` 那 28 份在
     `<src>/templates/`。所以取原件走 `_source_twin()`，而不是 `src / Path(rel).name` —— 后者
     一个原件都找不到，于是 `src_mismatch=0` 的含义从"相同"悄悄变成"没比"。

stdout 只打 ASCII：本机控制台是 GBK 代码页，成功路径打中文文件名会直接 UnicodeEncodeError。
文件名一律经 `_a()` 转成 `\uXXXX` 可逆转义后再打，所以失败路径同样能点名到文件而不破 ASCII。

退出码（与 `auditengine` 各脚本同一套口径，见 `tests/engine/test_exit_codes.py`）：
    0 = 包内侧一致（清单与磁盘的集合与摘要两半都对上）
    2 = argparse 用法错（由 argparse 自己给）
    3 = 要读的东西不在：`--res-dir` 不是目录，或目录下没有 `MANIFEST.md`（没东西可判 ≠ 绿灯）
    4 = 不一致：清单与磁盘对不上（含"表里一行都没解析出来"—— 那是不一致，不是空真）

    MSYS_NO_PATHCONV=1 .venv/Scripts/python.exe -B -X utf8 scripts/prove_resource_manifest.py
    .venv/Scripts/python.exe -B -X utf8 scripts/prove_resource_manifest.py --src "<audit-standards 目录>"
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from auditengine import RESOURCES_DIR  # noqa: E402  包内资源根：唯一的口径出处，脚本不自己算
from auditengine.doc_contract import STANDARDS  # noqa: E402  判断层原件（包外绝对路径的点名例外之一）

MANIFEST_NAME = "MANIFEST.md"
SHA_LEN = 64
_HEX = set("0123456789abcdefABCDEF")

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_MISSING = 3
EXIT_MISMATCH = 4


def _a(text: str) -> str:
    """把任何字符串折成可逆的纯 ASCII（中文文件名 → \\uXXXX），这样 stdout 永远不会因代码页炸。"""
    return str(text).encode("unicode_escape").decode("ascii")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_manifest_lines(text: str) -> list[tuple[int, str, str]]:
    """表体 → [(清单行号, 相对路径, sha256)]；表头/分隔行/散文行一律不 admitting。

    认行的规矩：管道表、恰好 4 个单元、第 2 个单元是 64 位十六进制。**长度差一个字符或混进
    非 hex 字符就整行作废**（那正是"登记过但登记错了"的形状，不能让它算登记）。
    路径里的反斜杠统一成 `/`，大小写摘要统一成小写 —— 清单是 Task 1 用现算值写的正典形状。
    """
    rows: list[tuple[int, str, str]] = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) != 4:
            continue
        rel, sha = cells[0], cells[1]
        if len(sha) != SHA_LEN or any(c not in _HEX for c in sha):
            continue
        if not rel:
            continue
        rows.append((n, rel.replace("\\", "/"), sha.lower()))
    return rows


def on_disk_files(res_dir: Path) -> list[str]:
    """包内实际文件（相对路径，`/` 分隔），清单自己不算资源。"""
    return sorted(str(p.relative_to(res_dir)).replace("\\", "/")
                  for p in res_dir.rglob("*") if p.is_file() and p.name != MANIFEST_NAME)


def check_package_side(res_dir: Path, rows: list[tuple[int, str, str]]) -> list[str]:
    """清单 vs 磁盘：集合（只在清单 / 只在磁盘 / 重复登记）与摘要（sha256）两半。

    返回问题文案列表；空列表 = 一致。文案里的文件名已 ASCII 转义，可以直接上 stdout。
    """
    problems: list[str] = []
    seen: dict[str, int] = {}
    for line_no, rel, sha in rows:
        if rel in seen:
            problems.append(f"duplicate_row file={_a(rel)} lines={seen[rel]},{line_no}")
            continue
        seen[rel] = line_no
        target = res_dir / rel
        if not target.is_file():
            problems.append(f"listed_not_on_disk line={line_no} file={_a(rel)}")
            continue
        actual = _sha(target)
        if actual != sha:
            problems.append(f"sha_mismatch line={line_no} file={_a(rel)} "
                            f"manifest={sha} actual={actual}")
    disk = on_disk_files(res_dir)
    for rel in disk:
        if rel not in seen:
            problems.append(f"on_disk_not_listed file={_a(rel)}")
    return problems


def source_twin(src_root: Path, rel: str) -> Path:
    """包内相对路径 → 技能目录里那份原件的路径（清单抬头的映射，不是一对一）。"""
    name = Path(rel).name
    if rel.startswith("templates/"):
        return src_root / "templates" / name
    if rel.startswith("references/"):
        return src_root / "references" / "data-requests" / name
    return src_root / name


def check_source_side(src_root: Path, rows: list[tuple[int, str, str]], res_dir: Path) -> list[str]:
    """原件侧：两边字节是否**仍然**相同。找不到原件本身也算一条（"没比成"不许读成"相同"）。"""
    out: list[str] = []
    for line_no, rel, _sha in rows:
        twin = source_twin(src_root, rel)
        packed = res_dir / rel
        if not twin.is_file():
            out.append(f"src_twin_missing line={line_no} file={_a(rel)}")
        elif not packed.is_file():
            out.append(f"src_skipped_no_package_copy line={line_no} file={_a(rel)}")
        elif twin.read_bytes() != packed.read_bytes():
            out.append(f"src_byte_drift line={line_no} file={_a(rel)}")
    return out


def _parse(argv):
    p = argparse.ArgumentParser(
        prog="prove_resource_manifest.py",
        description="逐文件核验 auditengine/resources/ 与其 MANIFEST.md（M6-A2）",
    )
    p.add_argument("--res-dir", type=Path, default=RESOURCES_DIR,
                   help="包内资源根（默认 auditengine.RESOURCES_DIR，不在脚本里另算一遍包路径）")
    p.add_argument("--src", type=Path, default=STANDARDS,
                   help="判断层原件目录（默认 doc_contract.STANDARDS，即技能侧 audit-standards/）；"
                        "没有这个目录时只报包内侧并打 src_checked=no")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = _parse(argv)
    res: Path = args.res_dir
    manifest = res / MANIFEST_NAME
    if not res.is_dir():
        print("resource_dir_present=0")
        print(f"ERROR res_dir={_a(res)}")
        return EXIT_MISSING
    if not manifest.is_file():
        print("manifest_present=0")
        print(f"ERROR manifest={_a(manifest)}")
        return EXIT_MISSING

    rows = parse_manifest_lines(manifest.read_text(encoding="utf-8"))
    pkg_problems = check_package_side(res, rows) if rows else ["manifest_table_unreadable rows=0"]
    src_exists = args.src.is_dir()
    src_problems = check_source_side(args.src, rows, res) if src_exists else []

    print(f"manifest rows={len(rows)} pkg_mismatch={len(pkg_problems)} "
          f"src_checked={'yes' if src_exists else 'no'} src_mismatch={len(src_problems)}")
    for line in pkg_problems:
        print("PKG " + line)
    for line in src_problems:
        print("SRC " + line)
    return EXIT_OK if not pkg_problems else EXIT_MISMATCH


if __name__ == "__main__":
    sys.exit(main())
