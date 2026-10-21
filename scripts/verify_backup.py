#!/usr/bin/env python
"""一条命令把"有备份"从"我记得拷过"变成机器可校验（Phase 3 Task 6 / KNOWN_GAPS N22）.

为什么存在：备份口径（工作树 → C: → NAS 第三副本）定了，但没有任何东西能回答
"C:/Users/admin/backups/audit-2026-10-17/ 里的字节还是当时的字节吗"。本脚本对一份
备份目录逐档校验 `SHA256SUMS.txt`，并把 NAS 第三副本如实报成 PASS/FAIL/BLOCKED。

清单行格式**按真实备份里那份来定**（写本脚本前实测 `head -3` 的结论，不是猜的）：

    4194fe19…f53bc75  all-refs-final.bundle (post-scrub)<CRLF>

即 `<sha256><两个空格><相对路径><可选的 " (括注)">`，行尾 CRLF，路径相对清单所在根目录。
解析规则：接受文本模式（双空格）与二进制模式（`<hash> *<path>`）两种分隔符；尾部
` (…)` 拆成括注字段；CRLF/LF 都吃。若拆分后路径在磁盘上不存在而"路径 (括注)"全名存在，
回退用全名 —— 防把真实文件名里的括号误当括注后假红。

判据（每条都在 tests/test_verify_backup.py 里有对应用例）：
    * 缺 `SHA256SUMS.txt` 是 **FAIL，不是跳过** —— 验不了的备份不是备过的备份；
    * 清单**零覆盖**（0 条目）也是 FAIL，单独立一行 `manifest_empty` —— `manifest_parse` 那句
      "0 行全部可解析"对空清单同样成立，光看它会把它读成没问题；
    * 磁盘上有、清单里没有 → FAIL（"备份只备了一半"的形状，真实目录今天正是如此：
      一份 12 项的目录清单只有 1 行）；覆盖与否**用 `os.path.normcase` 比较、展示仍用原名**
      —— Windows 上大小写不同是同一个文件，不许凭空多一条假 `unlisted`；
    * 遍历/哈希的每个目标先 `resolve()` 做包含性检查：目录 junction 或符号链接把备份档
      接到仓外时，产出一条 `outside_root:<相对路径>` FAIL 并点名原路径与解析后路径，
      **既不静默跳过、也不去哈希 root 外的字节**；
    * 清单里有、磁盘上没有 → FAIL；逐字节不符 → FAIL 并点名文件；
    * NAS 第三副本目录不存在 → **BLOCKED 并写明缺什么**（挂载命令只写占位形式，
      口令绝不进输出、绝不进仓库）；可达则对清单逐项重算哈希，缺文件/不符 → FAIL；
      `--nas-dir` 没给且由 `--root` 推不出备份集名（`.`/仓根/当前目录 → 名字为空）时
      **不编一个看似合理的目录名**，判 BLOCKED 并说明必须显式传；
    * `--root` 落在本仓工作区内时额外打一行警告（备份档应当在工作区之外）；
    * 台账自检：**期望**的名字集合从输入派生（静态项 + 清单条目 + 磁盘未列文件 + 第三副本），
      不是从已生成的行回填 —— 回填版里"少产出一行"会连期望一起变小，"项数不许变少"就成空话。
      某一项从账上消失 = 合成 BLOCKED 行 + 自检行 FAIL，绝不静默 —— 沿用
      `scripts/prove_pg_readiness.py` 的 check_ledger_complete 模式（只借形状，不 import、不改那个文件）。

安全边界：本脚本**只读**。绝不写目标目录、绝不打印任何文件内容（`pre-scrub-dotenv`、
`pre-scrub-secret_key` 这类文件只按哈希校验、按名字出现）。哈希流式分块（4 MiB），
633 MB 的 bundle 也不整读进内存。NAS 可达性只按 `Path.exists()` 判定 —— 本机
`net use` 输出是 GBK 会乱码，**绝不**按它的中文文本判定。

退出码（**只在结论态 `0/1/3` 上**与 prove_pg_readiness / ci_local 同口径；把差异一起写清：
`2 = 用法错误` 不是本脚本独有的 —— 2026-10-21 实测五个脚本（prove_pg_readiness /
prove_migration_paths / ci_local / check_hooks / verify_backup）带 `--bogus-flag` **一律 exit 2**，
那是 argparse 自己退的；本脚本 `--root` 是 `required=True`，不带它就是这一档。
本脚本**没有 4**，但"4 是 verify_audit_chain 独有"也别这么读：prove_pg_readiness 与
prove_migration_paths 各有一个结论态 `4`（环境不满足 / 连库地址都没给出），
verify_audit_chain 的 `2/3` 又与本脚本数字相同而含义不同 —— 四态对照表见 docs/OPERATIONS.md §8.4）：

    0 = 全部 PASS（含台账自检）
    1 = 至少一项 FAIL —— 备份完整性不成立，不得宣称"已备份"
    2 = 用法错误（缺 --root / 未知选项，argparse 自己退的，与校验结论无关）
    3 = 没有 FAIL 但有 BLOCKED（今天 NAS 未挂载就是这一态）—— 这不是绿灯

重要限定：**PASS 证明的是"这份快照的内容与清单一致"，不是"存在新鲜的备份"。**
清单本身是哪天生成的、快照之后又发生了什么，本脚本不回答（台账里写明为 KNOWN_GAPS）。

    .venv/Scripts/python.exe -X utf8 scripts/verify_backup.py \
        --root /c/Users/admin/backups/audit-2026-10-17 [--nas-dir Z:/audit-2026-10-17]
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

EXIT_ALL_PASS = 0
EXIT_FAIL = 1
EXIT_BLOCKED = 3

MANIFEST_NAME = "SHA256SUMS.txt"
CHUNK_BYTES = 4 * 1024 * 1024
SAMPLE_MAX_CHARS = 80

LEDGER_CHECK_NAME = "check_ledger_complete(项数不许变少)"
MANIFEST_EMPTY_CHECK_NAME = "manifest_empty"
OUTSIDE_CHECK_PREFIX = "outside_root:"
NOTE_AMBIGUITY_PREFIX = "note_ambiguity:"
PRE_CHECKS = ("root_dir_exists", "manifest_present", "manifest_parse", MANIFEST_EMPTY_CHECK_NAME)
NAS_CHECK_NAME = "nas_third_copy"

_BINARY_RE = re.compile(r"^([0-9a-fA-F]{64}) \*(.+)$")
_TEXT_RE = re.compile(r"^([0-9a-fA-F]{64})  (.+)$")
_NOTE_RE = re.compile(r"^(.*?)\s+\(([^()]*)\)$")


@dataclass(frozen=True)
class ManifestEntry:
    """一行清单：hexdigest（小写）、相对路径（posix 分隔符）、尾部括注（可为空）。"""

    digest: str
    path: str
    note: str


@dataclass(frozen=True)
class Check:
    name: str
    status: str  # "PASS" | "FAIL" | "BLOCKED"
    message: str


def parse_manifest(text: str) -> list[ManifestEntry]:
    """把 `SHA256SUMS.txt` 的文本解析成条目；无法解析的行直接跳过（由 manifest_parse 判红）。

    支持：文本模式 `<hash>  <path>`、二进制模式 `<hash> *<path>`、尾部 ` (括注)`、
    CRLF/LF、Windows 反斜杠路径（归一为 posix）。
    """
    entries: list[ManifestEntry] = []
    for raw in text.splitlines():
        line = raw.strip("\r\n").rstrip()
        if not line.strip():
            continue
        digest: str | None = None
        rest: str | None = None
        binary = _BINARY_RE.match(line)
        if binary:
            digest, rest = binary.group(1), binary.group(2)
        else:
            textm = _TEXT_RE.match(line)
            if textm:
                digest, rest = textm.group(1), textm.group(2)
        if digest is None or rest is None:
            continue
        note = ""
        note_match = _NOTE_RE.match(rest)
        if note_match:
            rest, note = note_match.group(1), note_match.group(2)
        entries.append(ManifestEntry(digest.lower(), rest.replace("\\", "/"), note))
    return entries


def unparsed_lines(text: str) -> list[str]:
    """返回无法按两种模式解析的非空行 —— 半截清单比没清单更危险，必须显式判红。"""
    bad: list[str] = []
    for raw in text.splitlines():
        line = raw.strip("\r\n").rstrip()
        if not line.strip():
            continue
        if not (_BINARY_RE.match(line) or _TEXT_RE.match(line)):
            bad.append(line)
    return bad


def sha256_of(path: Path) -> str:
    """流式哈希，分块 4 MiB；633 MB 的 bundle 也不整读进内存。"""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(CHUNK_BYTES), b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_rel(entry_path: str) -> str | None:
    """清单路径必须留在 root 内：拒绝绝对路径、盘符与 `..` 逃逸。返回 posix 相对路径或 None。"""
    if entry_path.startswith("/") or re.match(r"^[A-Za-z]:", entry_path):
        return None
    pure = PurePosixPath(entry_path)
    if pure.is_absolute() or ".." in pure.parts:
        return None
    return pure.as_posix()


def _unique_name(base: str, counts: dict[str, int]) -> str:
    n = counts.get(base, 0)
    counts[base] = n + 1
    return base if n == 0 else f"{base}#{n}"


def _is_covered(rel: str, covered: set[str]) -> bool:
    """清单侧覆盖判定：**比较用 os.path.normcase，展示仍用原名**。

    Windows 上清单写 `sub/b.bin`、磁盘上是 `Sub/B.BIN` 时那是同一个文件；不折叠大小写就会
    凭空多出一条假 `unlisted`（评审实测的账）。POSIX 上 normcase 是恒等映射，大小写不同
    确实是两个文件 —— 同一条判据在两边都不撒谎。
    """
    return os.path.normcase(rel) in {os.path.normcase(c) for c in covered}


def _within(base: Path, target: Path) -> bool:
    """`target` 解析（跟随 reparse point / 符号链接）后是否仍落在 `base` 之内。纯路径比较，可单测。"""
    try:
        b = os.path.normcase(str(base.resolve()))
        t = os.path.normcase(str(target.resolve()))
    except OSError:
        return False
    return t == b or t.startswith(b + os.sep)


def _repo_dir() -> Path:
    """本仓根（脚本自己的上两级）。给"备份档应当在工作区之外"那条警告与 NAS 默认名退化用。"""
    return Path(__file__).resolve().parents[1]


def _walk_classified(root: Path, covered: set[str]) -> list[tuple[str, str]]:
    """磁盘遍历的分类结果 `[(kind, rel)]`，kind ∈ {"outside", "unlisted"}。

    清单已覆盖的、以及清单文件本身不出现。`outside` = 解析后跑到 root 之外（目录 junction /
    符号链接被穿读）—— 绝不静默跳过，也不去哈希 root 外的东西。
    """
    out: list[tuple[str, str]] = []
    for rel in _walk_rel_files(root):
        if rel == MANIFEST_NAME:
            continue
        if not _within(root, root / rel):
            out.append(("outside", rel))
        elif not _is_covered(rel, covered):
            out.append(("unlisted", rel))
    return out


def _sample_line(line: str) -> str:
    """未解析清单行的回显口径：**先截断，再 `ascii()`**。

    表头声称"只读校验，绝不打印文件内容"，而旧写法 `{bad[0]!r}` 会把清单行**原样**吐出去
    （行里可能带非 ASCII 文件名，长度也无上限）。截到 SAMPLE_MAX_CHARS 再 ascii 转义，
    既不假装"不打印"，也不把整行内容搬运进日志。
    """
    head = line[:SAMPLE_MAX_CHARS]
    return f"{ascii(head)}" + ("…" if len(line) > SAMPLE_MAX_CHARS else "")


def _check_entries(root: Path, entries: list[ManifestEntry]) -> list[Check]:
    """逐条对清单条目重算哈希。

    "清单覆盖了哪些相对路径"**不在这里算**：它只由清单输入决定（`_entries_covered_rels`），
    由调用方同时喂给期望侧与实发侧。这里曾返回过一个"实际匹配到磁盘文件才算覆盖"的集合，
    与期望侧的输入派生定义不同，于是磁盘上同时躺着一个 `x` 和一个 `x (note)` 时，实发侧多产出
    一行 `unlisted:x (note)` 而期望侧没有这个名字 —— 台账自检就谎报一次"未登记 1 项"（复审 M-2）。
    """
    checks: list[Check] = []
    counts: dict[str, int] = {}
    for entry in entries:
        rel = _safe_rel(entry.path)
        name = _unique_name(f"sha256:{entry.path}", counts)
        if rel is None:
            checks.append(
                Check(name, "FAIL", "清单路径越界（绝对路径/盘符/..）—— 拒绝校验，防清单把 root 外的文件冒充成备份")
            )
            continue
        target = root / rel
        if not target.is_file() and entry.note:
            fallback = root / f"{rel} ({entry.note})"
            if fallback.is_file():
                target = fallback
        if not target.is_file():
            checks.append(
                Check(name, "FAIL", f"清单有此条目、磁盘上没有对应文件：{rel} —— 清单比实物乐观，按未备份对待")
            )
            continue
        if not _within(root, target):
            checks.append(
                Check(
                    name,
                    "FAIL",
                    f"{rel} 解析后落在 root 之外：{target} → {target.resolve()} —— "
                    "链接/reparse point 越界，绝不哈希工作目录外的东西（备份档里不该有指向仓外的口子）",
                )
            )
            continue
        try:
            actual = sha256_of(target)
        except OSError as exc:
            checks.append(
                Check(name, "FAIL", f"{rel} 读不了，无法校验（按未备份对待）：{type(exc).__name__}: {exc.strerror or exc}")
            )
            continue
        if actual == entry.digest:
            size = target.stat().st_size
            checks.append(
                Check(name, "PASS", f"{rel} 逐字节一致（sha256={actual[:16]}…，{size:,} 字节，流式分块校验）")
            )
        else:
            checks.append(
                Check(name, "FAIL", f"{rel} 内容不符：期望 {entry.digest}，实算 {actual} —— 哪怕只差一个字节也是这条")
            )
    return checks


def _walk_rel_files(root: Path) -> list[str]:
    """root 下全部文件的相对路径（posix 分隔、排序）。

    未列文件判定与台账期望值**各走一次、不共享结果**：一共享就等于把"已产出"重新灌回"期望"，
    那条"项数不许变少"当场失效（这正是修复轮 1 要治的病）。
    """
    return [p.relative_to(root).as_posix() for p in sorted(root.rglob("*")) if p.is_file()]


def _entries_covered_rels(entries: list[ManifestEntry]) -> set[str]:
    """清单侧"应当覆盖磁盘上哪些相对路径"，纯由输入派生（含 note 回退的全名候选）。"""
    covered: set[str] = set()
    for entry in entries:
        rel = _safe_rel(entry.path)
        if rel is None:
            continue
        covered.add(rel)
        if entry.note:
            covered.add(f"{rel} ({entry.note})")
    return covered


def _expected_names(root: Path, entries: list[ManifestEntry]) -> tuple[str, ...]:
    """台账的**期望**名字集合：静态项 + 清单条目项 + 磁盘未列项 + 第三副本项，全部从输入派生。

    为什么不从已生成的行回填：回填版里"少产出一行"会连期望一起变小，于是"项数不许变少"这句话
    在这份脚本里比在 `ci_local.py` / `prove_migration_paths.py` 里弱 —— 实测只含一个未列文件的档
    报 `声明 5 项`、只含 0 字节清单的档报 `声明 4 项`，两次都刚好等于"产出行数 − 自检行自身"；
    **数字自洽本身就是问题的证据**，能证它的只有 `tests/test_verify_backup.py` 里那两条"声明之后、
    产出之前删名字"的常驻负例。
    不抽共享 `_ledger.py`（评审同判）：`scripts/` 不是包、`tests/test_scripts_importable.py` 按文件
    路径加载，抽公共模块要塞 `sys.path` 垫片反而破坏那条契约 —— 所以这里是第三份拷贝，但修它的派生方式。
    """
    expected: list[str] = list(PRE_CHECKS)
    counts: dict[str, int] = {}
    for entry in entries:
        expected.append(_unique_name(f"sha256:{entry.path}", counts))
    if root.is_dir():
        counts = {}
        for kind, rel in _walk_classified(root, _entries_covered_rels(entries)):
            base = f"{OUTSIDE_CHECK_PREFIX}{rel}" if kind == "outside" else f"unlisted:{rel}"
            expected.append(_unique_name(base, counts))
        counts = {}
        for rel, _note in _note_ambiguities(root, entries):
            expected.append(_unique_name(f"{NOTE_AMBIGUITY_PREFIX}{rel}", counts))
    expected.append(NAS_CHECK_NAME)
    return tuple(expected)


def _check_unlisted(root: Path, covered: set[str]) -> list[Check]:
    """磁盘上有、清单里没有的文件逐个 FAIL；解析后越界的另判一条 —— 两种都不许静默。"""
    checks: list[Check] = []
    counts: dict[str, int] = {}
    for kind, rel in _walk_classified(root, covered):
        if kind == "outside":
            checks.append(
                Check(
                    _unique_name(f"{OUTSIDE_CHECK_PREFIX}{rel}", counts),
                    "FAIL",
                    f"{rel} 解析后落在 root 之外：{root / rel} → {(root / rel).resolve()} —— "
                    "目录 junction / 符号链接被穿读，这里只验工作区之内的字节，越界的按未备份对待并点名",
                )
            )
            continue
        checks.append(
            Check(
                _unique_name(f"unlisted:{rel}", counts),
                "FAIL",
                f"{rel} 在磁盘但不在清单 —— 内容未经任何校验（清单覆盖 {len(covered)} 项，"
                "不含这一项 —— 备份只备了一半的形状）",
            )
        )
    return checks


def _note_ambiguities(root: Path, entries: list[ManifestEntry]) -> list[tuple[str, str]]:
    """带括注的清单条目里，`x` 与 `x (note)` **在磁盘上同时存在**的那些 `(相对路径, 括注)`（排序去重）。

    期望侧与实发侧**共用这一个函数**：上一轮实发侧用"实际哈希到了哪个文件"、期望侧用"清单声明了
    哪些名字"，两套定义让磁盘上多出一个括注名时报出一次假的"未登记 1 项"（复审 M-2）。
    统一成输入派生之后，多出来的那份字节也不再被当成"已覆盖"，而是显式判 FAIL（下面那条）。
    """
    if not root.is_dir():
        return []
    found: set[tuple[str, str]] = set()
    for entry in entries:
        if not entry.note:
            continue
        rel = _safe_rel(entry.path)
        if rel is None:
            continue
        if (root / rel).is_file() and (root / f"{rel} ({entry.note})").is_file():
            found.add((rel, entry.note))
    return sorted(found)


def _check_note_ambiguity(root: Path, entries: list[ManifestEntry]) -> list[Check]:
    """括注名撞车必须点名：两份字节里只有一份真被哈希校验过，另一份一字节都没验。"""
    checks: list[Check] = []
    counts: dict[str, int] = {}
    for rel, note in _note_ambiguities(root, entries):
        checks.append(
            Check(
                _unique_name(f"{NOTE_AMBIGUITY_PREFIX}{rel}", counts),
                "FAIL",
                f"{rel} 与 `{rel} ({note})` 在磁盘上同时存在 —— 校验走的是前者，"
                "后者一份字节都没验过（清单的括注名与实际文件撞名，两份都在就有一份是悬空的），按未备份对待",
            )
        )
    return checks


def _check_nas(nas_dir: Path | None, entries: list[ManifestEntry], manifest_usable: bool, root: Path) -> Check:
    """第三副本：路径推不出来就 BLOCKED（别编一个看似合理的目录名），不可达 BLOCKED 并点名缺什么，
    可达则对清单逐项重算哈希 —— 但只哈希 `nas_dir` 之内的字节。
    """
    if nas_dir is None:
        return Check(
            NAS_CHECK_NAME,
            "BLOCKED",
            f"第三副本路径无从推定：--root 解析后的目录名为空（root={root}，通常是 `.`/盘符根/仓库根这类路径），"
            "默认的 Z:/<备份集名> 会退化成 Z:/ —— 那不是第三副本的名字。"
            "缺的前置：显式传 --nas-dir <NAS 上这一档的目录>（本轮不猜路径，也不编一个）",
        )
    try:
        exists = nas_dir.exists()
    except OSError as exc:  # 盘符不存在一类的-winerror 也会被 Path.exists 吞成 False，这里兜住真异常
        return Check(NAS_CHECK_NAME, "BLOCKED", f"探测 {nas_dir} 本身出错（{exc}）—— 按不可达处理")
    if not exists:
        hint_target = f"Z:/{root.name}" if root.name else "<NAS 上这一档的目录>"
        mount_hint = (
            f"缺的前置：NAS 未挂载（判定只按路径存在性，不按 `net use` 的 GBK 文本）。"
            f"挂载命令（占位，口令绝不入库/入输出）：net use Z: \\\\NAS-HOST\\audit-backup "
            f"/user:<账号> <口令：当场输入，不落任何文件>；挂好后加 --nas-dir {hint_target} 重跑"
        )
        return Check(NAS_CHECK_NAME, "BLOCKED", f"第三副本目录不存在：{nas_dir} —— {mount_hint}")
    if not nas_dir.is_dir():
        return Check(NAS_CHECK_NAME, "FAIL", f"{nas_dir} 存在但不是目录 —— 第三副本不成立")
    if not manifest_usable or not entries:
        return Check(
            NAS_CHECK_NAME,
            "BLOCKED",
            f"NAS 路径 {nas_dir} 可达，但清单不可用（0 条目可比）—— 第三副本无从比对，先修 root 侧",
        )
    missing: list[str] = []
    mismatched: list[str] = []
    unreadable: list[str] = []
    outside: list[str] = []
    for entry in entries:
        rel = _safe_rel(entry.path)
        if rel is None:
            missing.append(entry.path)
            continue
        target = nas_dir / rel
        if not target.is_file() and entry.note and (nas_dir / f"{rel} ({entry.note})").is_file():
            target = nas_dir / f"{rel} ({entry.note})"
        if not target.is_file():
            missing.append(rel)
            continue
        if not _within(nas_dir, target):
            outside.append(f"{rel}→{target.resolve()}")
            continue
        try:
            actual = sha256_of(target)
        except OSError:
            unreadable.append(rel)
            continue
        if actual != entry.digest:
            mismatched.append(rel)
    if not missing and not mismatched and not unreadable and not outside:
        return Check(
            NAS_CHECK_NAME,
            "PASS",
            f"{len(entries)} 项在 {nas_dir} 逐一存在且哈希一致（第三副本成立）",
        )
    parts = []
    for label, items in (
        ("缺失", missing),
        ("不符", mismatched),
        ("读不了", unreadable),
        ("解析后越出 nas_dir", outside),
    ):
        if items:
            shown = "、".join(items[:5]) + ("…" if len(items) > 5 else "")
            parts.append(f"{label} {len(items)} 项（{shown}）")
    return Check(
        NAS_CHECK_NAME,
        "FAIL",
        f"NAS 可达但第三副本不完整/损坏：{'；'.join(parts)} —— "
        "「能摸到挂载点」不等于「副本在」，只有逐字节一致才许说已备份",
    )


def _collect(root: Path, nas_dir: Path | None) -> tuple[list[Check], tuple[str, ...]]:
    """跑全部校验，并返回**从输入派生**的期望名字集合（供台账自证核对）。"""
    checks: list[Check] = []
    entries: list[ManifestEntry] = []

    if not root.is_dir():
        checks.append(Check("root_dir_exists", "FAIL", f"--root 不是可读目录：{root}"))
        checks.append(Check("manifest_present", "FAIL", f"root 都不存在，谈不上 {MANIFEST_NAME}"))
        checks.append(Check("manifest_parse", "FAIL", "清单无从解析（root 不存在）"))
        checks.append(
            Check(MANIFEST_EMPTY_CHECK_NAME, "FAIL", "root 都不存在，谈不上任何覆盖（条目数 0）—— 零覆盖不是没问题")
        )
        checks.append(_check_nas(nas_dir, [], False, root))
        return checks, _expected_names(root, entries)
    checks.append(Check("root_dir_exists", "PASS", f"{root}"))

    manifest_path = root / MANIFEST_NAME
    raw_text = ""
    manifest_read_ok = False
    if manifest_path.is_file():
        try:
            raw_text = manifest_path.read_text(encoding="utf-8", errors="replace")
            manifest_read_ok = True
            checks.append(Check("manifest_present", "PASS", f"清单在位：{manifest_path}"))
        except OSError as exc:
            checks.append(Check("manifest_present", "FAIL", f"{MANIFEST_NAME} 读不了：{type(exc).__name__}: {exc.strerror or exc}"))
    else:
        checks.append(
            Check("manifest_present", "FAIL",
                  f"{MANIFEST_NAME} 不存在 —— 缺清单判 FAIL 而不是跳过：验不了的备份不是备过的备份")
        )

    if manifest_read_ok:
        bad = unparsed_lines(raw_text)
        entries = parse_manifest(raw_text)
        if bad:
            checks.append(
                Check("manifest_parse", "FAIL",
                      f"{len(bad)} 行无法解析（半截清单比没清单更危险），"
                      f"首例（截到 {SAMPLE_MAX_CHARS} 字符并 ascii 转义，不整行外搬）：{_sample_line(bad[0])}")
            )
        else:
            checks.append(Check("manifest_parse", "PASS", f"{len(entries)} 行全部可解析（文本/二进制/括注/CRLF 口径见脚本头）"))
    else:
        bad = []
        checks.append(Check("manifest_parse", "FAIL", "清单缺失或读不了，无从解析"))

    # 零覆盖单独立一行判红：manifest_parse 那句"N 行全部可解析"对 0 行也成立，
    # 光看它会把"这份清单一个文件都没覆盖"读成没问题（评审实测的假绿）。
    if entries:
        checks.append(
            Check(MANIFEST_EMPTY_CHECK_NAME, "PASS", f"清单覆盖 {len(entries)} 项（非零覆盖）")
        )
    else:
        cause = "清单行全部解析失败" if bad else ("清单可解析，但里面 0 行" if manifest_read_ok else "清单缺失/读不了")
        checks.append(
            Check(
                MANIFEST_EMPTY_CHECK_NAME,
                "FAIL",
                f"{cause} —— 条目数 0，这份清单一个文件都没覆盖：零覆盖不许被读成没问题，"
                "目录里的字节没有任何一项经过机器校验（与缺清单同档，判 FAIL）",
            )
        )

    # 期望集合在这里才算得出：它只依赖 entries（清单输入）+ 磁盘遍历，与下面产出哪些行无关。
    expected = _expected_names(root, entries)

    entry_checks = _check_entries(root, entries)
    checks.extend(entry_checks)
    checks.extend(_check_unlisted(root, _entries_covered_rels(entries)))
    checks.extend(_check_note_ambiguity(root, entries))
    checks.append(_check_nas(nas_dir, entries, manifest_read_ok, root))
    return checks, expected


def _assemble_ledger(
    checks: list[Check], expected: tuple[str, ...]
) -> tuple[list[Check], list[str], list[str], list[str]]:
    """期望==实发的核对：没跑到的显式补 BLOCKED 行，重复/未登记留在输出里判红。

    沿用 prove_pg_readiness 的 check_ledger_complete 模式（只借形状不 import），但期望集合
    由调用方**从输入派生**（见 `_expected_names`），不从已生成的行回填 —— 否则"少产出一行"
    会连期望一起变小，这句话就空的。某一项从账上**消失**必须成为一条 BLOCKED 行 +
    自检行 FAIL，绝不许用沉默代替。
    """
    first: dict[str, Check] = {}
    repeated: list[Check] = []
    for item in checks:
        if item.name in first:
            repeated.append(item)
        else:
            first[item.name] = item
    missing = [n for n in expected if n != LEDGER_CHECK_NAME and n not in first]
    extra = sorted(n for n in first if n not in expected)
    for name in missing:
        first[name] = Check(
            name,
            "BLOCKED",
            "本轮没跑到：所在检查组在它之前就被打断（这种项以前会直接从清单上消失、"
            f"小计跟着变少）。现在显式铺成 BLOCKED，真因见同组 FAIL 项与 {LEDGER_CHECK_NAME}。",
        )
    ordered = [first[n] for n in expected if n != LEDGER_CHECK_NAME and n in first]
    return (
        ordered + [first[n] for n in extra] + repeated,
        missing,
        sorted({c.name for c in repeated}),
        extra,
    )


def _default_nas_dir(root: Path, repo_dir: Path) -> Path | None:
    """不给 `--nas-dir` 时由 root 推占位第三副本目录；推不出合理名字就返回 None（判 BLOCKED，别编一个）。

    `root.name` 为空（`.`、`..`、盘符根）或 root 就是仓库根/当前目录时，`Z:/<备份集名>` 会退化成
    `Z:/` 这种谁都不是的名字 —— 那不等于第三副本的路径，宁可 BLOCKED 并说清"必须显式传"。
    """
    name = root.name
    if not name:
        return None
    try:
        resolved = root.resolve()
        cwd = Path.cwd()
    except OSError:
        return None
    if resolved == repo_dir or resolved == cwd:
        return None
    return Path(f"Z:/{name}")


def _exit_code(counts: dict[str, int]) -> int:
    if counts["FAIL"] > 0:
        return EXIT_FAIL
    if counts["BLOCKED"] > 0:
        return EXIT_BLOCKED
    return EXIT_ALL_PASS


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="verify_backup.py",
        description="对一份备份目录逐档校验 SHA256SUMS.txt，并如实报告 NAS 第三副本（只读）",
    )
    parser.add_argument("--root", required=True, type=Path, help="备份目录（本脚本对其只读）")
    parser.add_argument(
        "--nas-dir",
        type=Path,
        default=None,
        help=(
            f"NAS 上第三副本所在目录；缺省探测占位挂载点 Z:/<备份集名>"
            f"（root 名退化成空 / root 就是仓根或当前目录时不猜路径，{NAS_CHECK_NAME} 判 BLOCKED 并写明必须显式传）"
        ),
    )
    args = parser.parse_args(argv)
    root: Path = args.root
    repo = _repo_dir()
    nas_dir: Path | None = args.nas_dir if args.nas_dir is not None else _default_nas_dir(root, repo)

    nas_shown = nas_dir if nas_dir is not None else "未指定（root 名推不出备份集名，见 nas_third_copy 行）"
    print(f"# verify_backup（只读校验，绝不打印文件内容） root={root} nas={nas_shown}")
    if _within(repo, root):
        print(
            f"# 警告: --root 落在本仓工作区内（{root} → {root.resolve()}，仓根 {repo}）—— "
            "备份档应当在工作区之外；--root . / --root <仓根> 验的是工作树，不是备份"
        )
    # 上面两行必须**先打**（终审 M5）：`--root .` 要哈希整棵工作树，本机实测 6 分钟以上零输出，
    # 而最该早点看见的恰是"你指错了目录"这一句。收集之后再念警告，等于把警告埋在无人读的地方。
    checks, expected = _collect(root, nas_dir)
    full, missing, duplicated, extra = _assemble_ledger(checks, expected)
    ledger_ok = not missing and not duplicated and not extra
    # 期望值的四个组成也来自输入派生的那份集合，逐组说清楚，别只报一个自洽的总数
    n_static = sum(1 for n in expected if n in PRE_CHECKS)
    n_entries = sum(1 for n in expected if n.startswith("sha256:"))
    n_unlisted = sum(1 for n in expected if n.startswith("unlisted:"))
    n_nas = sum(1 for n in expected if n == NAS_CHECK_NAME)
    derivation = (
        f"期望 {len(expected)} 项（静态 {n_static} + 清单条目 {n_entries} + 磁盘未列 {n_unlisted} "
        f"+ 第三副本 {n_nas}，全部从输入派生，不含本行自检自身）；实发 {len(checks)} 项"
    )
    ledger_detail = (
        f"{derivation}，逐条出现且各出现一次。"
        if ledger_ok
        else f"{derivation}：没跑到 {len(missing)} 项 {missing or ''}；"
        f"重复 {len(duplicated)} 项 {duplicated or ''}；未登记 {len(extra)} 项 {extra or ''}"
    )
    full.append(Check(LEDGER_CHECK_NAME, "PASS" if ledger_ok else "FAIL", ledger_detail))

    counts = {"PASS": 0, "FAIL": 0, "BLOCKED": 0}
    for item in full:
        counts[item.status] += 1
        print(f"{item.status:<8}{item.name} —— {item.message}")

    print(f"\n小计: PASS={counts['PASS']} FAIL={counts['FAIL']} BLOCKED={counts['BLOCKED']}")
    code = _exit_code(counts)
    if code == EXIT_FAIL:
        print("结论: 有 FAIL —— 备份完整性不成立，禁止把这套东西说成「已备份」。逐条见上。")
    elif code == EXIT_BLOCKED:
        print("结论: 没有 FAIL，但有 BLOCKED —— 缺的前置已逐条写明（NAS 挂载），这不是绿灯。")
    else:
        print(
            "结论: 全部 PASS —— 清单与磁盘/第三副本逐字节一致。"
            "注意：这证明的是**本快照的内容完整性**，不证明存在新鲜备份；快照之后发生的事本脚本不回答。"
        )
    return code


if __name__ == "__main__":
    sys.exit(main())
