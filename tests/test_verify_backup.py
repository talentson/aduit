#!/usr/bin/env python
"""verify_backup 的常驻用例（Phase 3 Task 6 / KNOWN_GAPS N22 的备份半句）。

为什么这些用例必须存在："有备份"此前等于"我记得拷过"。本档每一条对应一种真实的缺陷形状，
不是凑数的分支覆盖：

    (1) 清单与文件都对 → 全 PASS、exit 0（基线，证明判据不是永红）；
    (2) **改一个字节必须红**且点名那个文件 —— 备份损坏最便宜的出现方式，检测不到就是假绿灯。
        顺序是这条用例的命门：**先把三副本对齐，再只改 root 侧一个字节**。反过来（先改再拷）
        第三副本带的就是坏内容，那行 FAIL 由 NAS 侧发出、root 侧的摘要比较被整条绕过 ——
        上一轮的假绿灯正是这个形状（修复轮 1 的变异证据：把 `verify_backup.py:187` 的
        `if actual == entry.digest:` 改成 `if True:`，10/10 仍全绿）；
    (3) `SHA256SUMS.txt` 缺失是 **FAIL 不是跳过** —— 验不了的备份不是备过的备份，
        "没清单 → 静默 PASS"会把"备份只拷了文件没拷清单"这种半件事读成整件事；
    (4) 磁盘上有文件但不在清单里 → FAIL —— 防"备份只备了一半"（清单生成后又拷了东西、
        或拷漏了）；真实目录今天正是这个形状（清单只覆盖 1 个文件）；
    (5) 清单里有条目但文件不在磁盘上 → FAIL —— 防"清单是后补的/文件被删了"；
    (6) NAS 第三副本不可达 → BLOCKED 且**写明缺什么**（exit 3，不是 0 也不是 1）；
    (7) NAS 目录存在但里面的副本缺文件/内容不符 → FAIL —— "能摸到 NAS"不等于"第三副本在"；
    (8) 清单行格式（真实那份是 `<hash>  <path> (post-scrub)` + CRLF）：文本/二进制分隔符、
        尾部括注、CRLF 都要能解析 —— 解析错会把全部条目报成"文件缺失"，假红也是红；
    (9) 无法解析的清单行 → FAIL —— 半截清单比没清单更危险；
    (10) 台账完整性自检行必须存在且绿 —— 沿用 prove_pg_readiness 的声明==实发口径，
         某一项从输出上消失必须是 FAIL/BLOCKED 行，不许静默；
    (11) **清单本身是唯一差异**：三副本对齐、内容一致之后只删 `SHA256SUMS.txt` ——
         这一行必须是 FAIL 且结论 exit 1。这条专治"把 manifest_present 的 FAIL 翻成 BLOCKED
         照样全绿"：未列文件那几行本来就各自带 FAIL，所以只断 exit 码、或只断
         `"FAIL" in out`，都证不到 `manifest_present` 这一行自己的等级；
    (12) **台账的期望值必须从输入派生**（WI2 的常驻负例两条）：在"声明之后、产出之前"删掉
         一个应存在的名字，合成 BLOCKED 行必须点名它、台账自检行必须红、期望项数不许跟着
         产出缩水。期望值若从已生成的行回填，"项数不许变少"这句话就是空的；
    (13) **输出诚实性**（WI4）：表头声称"绝不打印文件内容"，那未解析清单行的 `首例：` 回显
         就不许把整行原样搬出去 —— 必须截断 + ascii 转义，并留下截断痕迹；
    (14) **退出码里有 2**（WI4）：`--root` 是 argparse 必填项，不带它跑就是 exit 2（用法错误）。
         文档里"本脚本没有 2/4 态"那句话是错的，这条用例把它钉住。

断言口径（修复轮 1 统一收紧）：凡"某一项该是什么等级"的说法，都走 `_named_line()` 取
**等级 + 检查名**的整行，并要求它**恰好出现一次**；不再用裸 `"FAIL" in out` —— 那种断言
在"另一行替它红"的时候照样绿。root 侧与 NAS 侧各守各的声明：root 侧摘要比较的红不许由
NAS 侧的行代劳；NAS 侧则显式断言它 PASS（第三副本与清单一致）或它 FAIL 且理由点名第三副本。

全部用 `tmp_path`，不碰仓库状态、不联网、不碰 `data/audit.db`，也不碰真实备份目录。
"""

from __future__ import annotations

import hashlib
import importlib.util
import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
VERIFY_SCRIPT = REPO / "scripts" / "verify_backup.py"


@pytest.fixture(scope="module")
def vb():
    """按文件路径加载被测脚本（scripts/ 不是包）。

    必须先登记进 sys.modules 再 exec —— 与 test_scripts_importable._load_script 同一个坑：
    `@dataclass(frozen=True)` 的注解解析要 sys.modules[cls.__module__]，不登记会在
    exec_module 里抛无关的 AttributeError（本机实测踩过）。
    """
    spec = importlib.util.spec_from_file_location("verify_backup_under_test", VERIFY_SCRIPT)
    assert spec is not None and spec.loader is not None, f"加载不到 {VERIFY_SCRIPT}"
    module = importlib.util.module_from_spec(spec)
    sys.modules["verify_backup_under_test"] = module
    try:
        spec.loader.exec_module(module)
    finally:
        sys.modules.pop("verify_backup_under_test", None)
    return module


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _make_backup(
    root: Path,
    files: dict[str, bytes],
    *,
    listed: list[str] | None = None,
    sep: str = "  ",
    note: str = "",
) -> None:
    """在 tmp_path 里搭一个备份目录；listed=None 表示全部进清单。"""
    names = list(files) if listed is None else listed
    lines = []
    for name in names:
        lines.append(f"{_sha(files[name])}{sep}{name} ({note})" if note else f"{_sha(files[name])}{sep}{name}")
    for name, payload in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    if lines:
        (root / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _mirror(root: Path, dst: Path, names: list[str]) -> None:
    for name in names:
        src = root / name
        out = dst / name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(src.read_bytes())


def _make_dir_link(new: Path, target: Path) -> None:
    """造一个**真**的目录链接：Windows 用 junction（`_winapi.CreateJunction` 不需要管理员/开发者模式），
    POSIX 用 symlink。两条路都是真 reparse point，不是手工模拟 —— 链接越界那条判据不许用
    `pytest.skip` 兜底，所以这里按平台选"这台机器建得出来的那种真链接"。
    """
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(target), str(new))
    else:
        os.symlink(str(target), str(new), target_is_directory=True)


def _named_line(out: str, status: str, name: str) -> str:
    """取 `等级 + 检查名` 的整行，并要求它恰好出现一次 —— 具名行断言的最小工具。

    为什么不用 `"FAIL" in out`：输出里任何一行红都能满足它，于是"这一行本该 FAIL 却被
    翻成 BLOCKED/PASS"这类变异照样绿（修复轮 1 的两处假绿灯都是这么漏掉的）。前缀按
    脚本的 `f"{status:<8}{name} —— "` 逐字对齐：等级左对齐 8 列，随后是 `检查名 —— `。
    """
    prefix = f"{status:<8}{name} —— "
    hits = [line for line in out.splitlines() if line.startswith(prefix)]
    assert len(hits) == 1, f"期望恰好一行 {prefix.strip()}，实得 {len(hits)} 行\n--- 输出 ---\n{out}"
    return hits[0]


class _Runner:
    """把 (main + capsys) 包成一次调用，测试读退出码与全文。"""

    def __init__(self, vb, capsys) -> None:
        self.vb = vb
        self.capsys = capsys

    def __call__(self, root: Path, nas_dir: Path | None = None) -> tuple[int, str]:
        argv = ["--root", str(root)]
        if nas_dir is not None:
            argv += ["--nas-dir", str(nas_dir)]
        code = self.vb.main(argv)
        return code, self.capsys.readouterr().out


@pytest.fixture
def runner(vb, capsys):
    return _Runner(vb, capsys)


def test_valid_manifest_all_pass(runner, tmp_path: Path) -> None:
    """基线：清单、文件、第三副本都对 → exit 0，且台账自检行必须在场。"""
    root = tmp_path / "backup"
    files = {"a.txt": b"alpha", "sub/b.bin": b"beta"}
    _make_backup(root, files)
    nas = tmp_path / "nas-copy"
    _mirror(root, nas, list(files))

    code, out = runner(root, nas)
    assert code == 0, out
    assert "小计" in out
    assert "结论" in out
    assert "check_ledger_complete" in out
    # 具名 PASS：这条基线是"判据不是永红"的证据，也是上面两条红用例的对照面
    _named_line(out, "PASS", "sha256:a.txt")
    _named_line(out, "PASS", "sha256:sub/b.bin")
    _named_line(out, "PASS", "nas_third_copy")
    assert not any(line.startswith(("FAIL", "BLOCKED")) for line in out.splitlines()), out


def test_flipped_byte_must_fail_and_name_the_file(runner, tmp_path: Path) -> None:
    """改一个字节必须红，且点名是哪个文件 —— 这是本判据存在的第一理由。

    顺序要紧：**先对齐三副本，再只改 root 侧一个字节**。（上一轮是反的：先改字节再 mirror，
    于是第三副本带上坏内容，`FAIL sub/b.bin` 由 NAS 侧发出，root 侧 `:187` 的摘要比较
    根本没被这条用例走到 —— 把它改成 `if True:` 后 10/10 仍全绿。）
    """
    root = tmp_path / "backup"
    files = {"a.txt": b"alpha", "sub/b.bin": b"beta"}
    _make_backup(root, files)
    nas = tmp_path / "nas-copy"
    _mirror(root, nas, list(files))  # 先对齐三副本（此刻 root 仍是清单上的原内容）
    (root / "sub" / "b.bin").write_bytes(b"betA")  # 再只改 root 侧一个字节

    code, out = runner(root, nas)
    assert code == 1, out
    # root 侧摘要比较：必须自己这行红，并点名是哪个文件
    line = _named_line(out, "FAIL", "sha256:sub/b.bin")
    assert "sub/b.bin" in line and "内容不符" in line, out
    assert "哪怕只差一个字节" in line, out
    # 同一份清单里没被改的那一项必须仍是 PASS —— 否则"永红"也能满足上面的断言
    _named_line(out, "PASS", "sha256:a.txt")
    # NAS 侧各守各的声明：第三副本与清单一致，所以它这里必须是 PASS（不许由它替 root 侧红）
    nas_line = _named_line(out, "PASS", "nas_third_copy")
    assert "第三副本成立" in nas_line, out
    assert "结论" in out


def test_missing_manifest_is_the_only_difference_is_a_named_fail(runner, tmp_path: Path) -> None:
    """三副本先对齐（基线 exit 0），然后**只删清单** —— 清单本身是唯一差异。

    `manifest_present` 这一行必须是 FAIL（不是 BLOCKED、不是静默消失）且结论 exit 1。
    把 FAIL 翻成 BLOCKED 的变异一定会红在这一行上：未列文件那几行虽然也红、exit 也仍是 1，
    但这一行的等级被 `_named_line` 钉死，翻级就命中 0 行。
    """
    root = tmp_path / "backup"
    files = {"a.txt": b"alpha", "sub/b.bin": b"beta"}
    _make_backup(root, files)
    nas = tmp_path / "nas-copy"
    _mirror(root, nas, list(files))

    code, out = runner(root, nas)  # 唯一差异之前：一切一致，必须绿
    assert code == 0, out

    (root / "SHA256SUMS.txt").unlink()  # ← 这就是"唯一差异"
    assert not (root / "SHA256SUMS.txt").exists()

    code, out = runner(root, nas)
    assert code == 1, out
    _named_line(out, "FAIL", "manifest_present")
    # 清单没了 → 两个文件都成了未列文件，各自点名（"备份只备了一半"的另一个方向）
    _named_line(out, "FAIL", "unlisted:a.txt")
    _named_line(out, "FAIL", "unlisted:sub/b.bin")
    # 无从解析的一行也在场，且这一行不许被读成"0 行 = 没问题"
    _named_line(out, "FAIL", "manifest_parse")
    assert "验不了的备份不是备过的备份" in out, out


def test_missing_manifest_is_fail_not_skip(runner, tmp_path: Path) -> None:
    """缺 SHA256SUMS.txt 必须 FAIL（不是跳过、不是 BLOCKED）：验不了的备份不是备份。"""
    root = tmp_path / "backup"
    _make_backup(root, {"a.txt": b"alpha"}, listed=[])
    (root / "SHA256SUMS.txt").unlink(missing_ok=True)
    assert not (root / "SHA256SUMS.txt").exists()
    (root / "a.txt").write_bytes(b"alpha")  # 重建文件本身

    code, out = runner(root)
    assert code == 1, out
    _named_line(out, "FAIL", "manifest_present")
    assert "SHA256SUMS" in out


def test_unlisted_file_on_disk_is_fail(runner, tmp_path: Path) -> None:
    """磁盘上有、清单里没有 → FAIL：防"备份只备了一半"。"""
    root = tmp_path / "backup"
    files = {"a.txt": b"alpha"}
    _make_backup(root, files)
    (root / "half-copied.txt").write_bytes(b"I am not in the manifest")
    nas = tmp_path / "nas-copy"
    _mirror(root, nas, list(files))

    code, out = runner(root, nas)
    assert code == 1, out
    line = _named_line(out, "FAIL", "unlisted:half-copied.txt")
    assert "不在清单" in line, out
    # 已入清单的那一项仍按内容判定，不许被未列文件那一行掩盖
    _named_line(out, "PASS", "sha256:a.txt")


def test_manifest_entry_with_missing_file_is_fail(runner, tmp_path: Path) -> None:
    """清单有条目但磁盘上没有 → FAIL：清单不能比实物乐观。"""
    root = tmp_path / "backup"
    files = {"a.txt": b"alpha"}
    _make_backup(root, files)
    (root / "a.txt").unlink()

    code, out = runner(root)
    assert code == 1, out
    line = _named_line(out, "FAIL", "sha256:a.txt")
    assert "磁盘上没有对应文件" in line, out


def test_nas_unreachable_is_blocked_with_prerequisite(runner, tmp_path: Path) -> None:
    """NAS 不可达 → BLOCKED + 点名缺什么（挂载命令占位），exit 3，不许冒充绿灯。"""
    root = tmp_path / "backup"
    _make_backup(root, {"a.txt": b"alpha"})
    missing_mount = tmp_path / "not-mounted-Z"  # 不存在的路径模拟未挂载

    code, out = runner(root, missing_mount)
    assert code == 3, out
    assert not any(line.startswith("FAIL") for line in out.splitlines()), out
    line = _named_line(out, "BLOCKED", "nas_third_copy")
    assert "net use" in line  # 缺的前置：挂载命令占位
    assert "/user:<账号>" in line  # 占位形式，不含任何真实口令
    assert "结论" in out


def test_nas_reachable_but_copy_incomplete_is_fail(runner, tmp_path: Path) -> None:
    """NAS 目录在、第三副本缺文件/内容不符 → FAIL："能摸到挂载点"不等于"副本在"。"""
    root = tmp_path / "backup"
    files = {"a.txt": b"alpha", "b.txt": b"bravo"}
    _make_backup(root, files)
    nas = tmp_path / "nas-copy"
    _mirror(root, nas, ["a.txt"])  # 拷了一半

    code, out = runner(root, nas)
    assert code == 1, out
    # 具名行 + 理由必须点名第三副本本身；root 侧这两项仍各自 PASS（不许由 root 侧替它红）
    line = _named_line(out, "FAIL", "nas_third_copy")
    assert "第三副本" in line and "缺失" in line, out
    _named_line(out, "PASS", "sha256:a.txt")
    _named_line(out, "PASS", "sha256:b.txt")


def test_manifest_format_variants_parse(vb) -> None:
    """行格式按真实备份那份来：文本双空格、尾部 (注)、二进制 *、CRLF 都要能解析。"""
    digest_a = "ab" * 32
    digest_b = "cd" * 32
    text = (
        f"{digest_a}  all-refs-final.bundle (post-scrub)\r\n"
        f"{digest_b} *raw/data.bin\n"
    )
    entries = vb.parse_manifest(text)
    paths = [e.path for e in entries]
    notes = [e.note for e in entries]
    assert paths == ["all-refs-final.bundle", "raw/data.bin"]
    assert notes == ["post-scrub", ""]
    digests = [e.digest for e in entries]
    assert digests == [digest_a, digest_b]


def test_end_to_end_with_crlf_note_manifest(runner, tmp_path: Path) -> None:
    """真实格式（双空格+括注+CRLF）端到端也得绿，而不是把每条都报成"文件缺失"。"""
    root = tmp_path / "backup"
    root.mkdir(parents=True)
    files = {"bundle.tar": b"payload"}
    lines = [f"{_sha(files['bundle.tar'])}  bundle.tar (post-scrub)"]
    for name, payload in files.items():
        (root / name).write_bytes(payload)
    (root / "SHA256SUMS.txt").write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    nas = tmp_path / "nas-copy"
    _mirror(root, nas, list(files))

    code, out = runner(root, nas)
    assert code == 0, out
    _named_line(out, "PASS", "sha256:bundle.tar")  # 真实格式（括注 + CRLF）逐项钉住，不许是"永红抵消"


def test_unparseable_manifest_line_is_fail(runner, tmp_path: Path) -> None:
    """半截/坏行的清单比没清单更危险：出现无法解析的行必须 FAIL。"""
    root = tmp_path / "backup"
    files = {"a.txt": b"alpha"}
    _make_backup(root, files)
    with (root / "SHA256SUMS.txt").open("a", encoding="utf-8") as fh:
        fh.write("not-a-hash  a.txt\n")

    code, out = runner(root)
    assert code == 1, out
    _named_line(out, "FAIL", "manifest_parse")


def test_unparsed_line_echo_is_truncated_and_escaped(runner, tmp_path: Path) -> None:
    """表头说"绝不打印文件内容"，那 `首例：` 就不许把清单行**原样**吐出去：截断 + ascii 转义。"""
    root = tmp_path / "backup"
    root.mkdir(parents=True)
    long_line = "✳" * 300 + "  某个中文文件名.txt"
    (root / "SHA256SUMS.txt").write_text(long_line + "\n", encoding="utf-8")

    code, out = runner(root)
    assert code == 1, out
    line = _named_line(out, "FAIL", "manifest_parse")
    assert "✳" not in line and "某个中文文件名" not in line, line  # 原始字符一个都不外泄
    assert line.count("\\u2733") == 80, line  # 只回显前 SAMPLE_MAX_CHARS=80 个，且是 ascii 转义
    assert line.endswith("…"), line  # 截断痕迹如实标出来，不假装这是整行
    assert len(line) < 560, line  # 行长有上限：旧写法 {bad[0]!r} 会跟着清单行长度无界增长


def test_missing_root_argument_is_exit_two():
    """用法错误就是 exit 2（argparse `--root` required）—— 文档里"本脚本没有 2 态"那句是错的。"""
    spec = importlib.util.spec_from_file_location("verify_backup_exit_probe", VERIFY_SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["verify_backup_exit_probe"] = module
    try:
        spec.loader.exec_module(module)
        try:
            module.main([])  # 不带 --root
        except SystemExit as exc:
            assert exc.code == 2, f"期望 argparse 的用法错误 2，实得 {exc.code}"
        else:
            pytest.fail("不带 --root 竟然没退 —— argparse 的 2 态被吞了")
    finally:
        sys.modules.pop("verify_backup_exit_probe", None)


def test_zero_line_manifest_fails_on_a_named_row(runner, tmp_path: Path) -> None:
    """空清单（0 行）不许被读成"没问题"：具名 FAIL 行 `manifest_empty` 必须在场。

    先认一条实测前提：空清单**今天不是整体绿灯** —— 只含 0 字节清单的档原先是
    `PASS=4 FAIL=0 BLOCKED=1 / exit 3`，带一个未列文件时是 `PASS=4 FAIL=1 BLOCKED=1 / exit 1`。
    真问题是 root 侧 `manifest_parse` 对 0 行报 PASS（那句话本身没错：0 行确实"全部可解析"），
    而没有任何一行说明"这份清单一个文件都没覆盖"。所以判据打在这条**具名行**上，
    顺便把两个档的小计与 exit 码钉死（exit 3 → exit 1）。
    """
    root = tmp_path / "backup"
    root.mkdir(parents=True)
    (root / "SHA256SUMS.txt").write_text("", encoding="utf-8")

    code, out = runner(root, tmp_path / "nas-missing")
    line = _named_line(out, "FAIL", "manifest_empty")
    assert "零覆盖" in line and "条目数 0" in line, out
    assert "清单可解析，但里面 0 行" in line, out
    _named_line(out, "PASS", "manifest_parse")  # 那句话仍然真：不是把解析判红，是补零覆盖这一行
    assert "小计: PASS=4 FAIL=1 BLOCKED=1" in out, out
    assert code == 1, out  # 原先这一档是 exit 3（BLOCKED），现在 FAIL 抢在前

    # 同一个空清单、磁盘上多一个未列文件：两条 FAIL 各自点名，小计如实变
    (root / "payload.bin").write_bytes(b"not covered by anything")
    code, out = runner(root, tmp_path / "nas-missing")
    _named_line(out, "FAIL", "manifest_empty")
    _named_line(out, "FAIL", "unlisted:payload.bin")
    assert "小计: PASS=4 FAIL=2 BLOCKED=1" in out, out
    assert code == 1, out


def test_nonzero_manifest_passes_the_empty_check(runner, tmp_path: Path) -> None:
    """判据不是永红：清单真覆盖了条目时，`manifest_empty` 那一行必须 PASS。"""
    root = tmp_path / "backup"
    _make_backup(root, {"a.txt": b"alpha"})
    nas = tmp_path / "nas-copy"
    _mirror(root, nas, ["a.txt"])

    code, out = runner(root, nas)
    assert code == 0, out
    _named_line(out, "PASS", "manifest_empty")


def test_covered_comparison_uses_normcase(vb) -> None:
    """大小写这条判据做成"纯路径比较可测"的函数（不是靠真文件系统的脾气）。

    Windows（本平台）`os.path.normcase` 折叠大小写 → 清单写 `sub/b.bin`、磁盘 `Sub/B.BIN`
    是同一个文件，不许冒出一条假 `unlisted`；POSIX 上 normcase 是恒等映射 → 大小写不同
    确实是两个文件，同一条判据在两边都不撒谎。这里按平台取 `folds` 真值断言，
    **没有用 pytest.skip 兜底**。
    """
    folds = os.path.normcase("A") == "a"
    assert vb._is_covered("Sub/B.BIN", {"sub/b.bin"}) is folds
    assert vb._is_covered("sub/b.bin", {"sub/b.bin"}) is True
    assert vb._is_covered("SUB/B.BIN", {"sub/b.bin"}) is folds
    assert vb._is_covered("other.txt", {"sub/b.bin"}) is False


def test_case_differing_name_does_not_fabricate_an_unlisted_row(runner, vb, tmp_path: Path) -> None:
    """端到端那一半：清单写 `a.txt`、磁盘上是 `A.TXT` —— 台账两边算得必须一致，
    而且**展示仍用原名**（绝不印 normcase 后的小写）。"""
    root = tmp_path / "backup"
    root.mkdir(parents=True)
    payload = b"alpha"
    (root / "A.TXT").write_bytes(payload)
    (root / "SHA256SUMS.txt").write_text(f"{_sha(payload)}  a.txt\n", encoding="utf-8")
    nas = tmp_path / "nas-copy"
    nas.mkdir()
    (nas / "A.TXT").write_bytes(payload)

    code, out = runner(root, nas)
    _named_line(out, "PASS", vb.LEDGER_CHECK_NAME)  # 产出 == 期望：两处用的是同一套 normcase 比较
    unlisted = [ln for ln in out.splitlines() if ln.startswith("FAIL    unlisted:")]
    for ln in unlisted:
        assert "A.TXT" in ln, ln  # 真有的未列行也只印原名
    if os.path.normcase("A") == "a":  # 本机（Windows）：这就是同一个文件，一条都不许多
        assert not unlisted, out
        assert code == 0, out


def test_note_ambiguity_is_named_and_ledger_stays_consistent(runner, vb, tmp_path: Path) -> None:
    """复审 M-2 的回归钉：磁盘上同时有 `a.txt` 与 `a.txt (post-scrub)` 时，
    实发侧与期望侧必须用**同一个**覆盖定义，且那份没被哈希过的字节必须**点名判 FAIL**（不是被当成已覆盖）。

    修之前这里是两头谎：台账报一次根本不存在的"未登记 1 项"（因为期望侧按清单输入算覆盖、
    实发侧按"实际哈希到了哪个文件"算），而那多出来的一份字节反倒悄悄过了未列检查。
    """
    root = tmp_path / "backup"
    root.mkdir(parents=True)
    payload = b"alpha"
    (root / "a.txt").write_bytes(payload)
    (root / "a.txt (post-scrub)").write_bytes(b"these-bytes-were-never-hashed")
    (root / "SHA256SUMS.txt").write_text(f"{_sha(payload)}  a.txt (post-scrub)\n", encoding="utf-8")

    code, out = runner(root, tmp_path / "nas-missing")
    _named_line(out, "PASS", "sha256:a.txt")  # 校验的是主名那份，逐字节一致
    line = _named_line(out, "FAIL", f"{vb.NOTE_AMBIGUITY_PREFIX}a.txt")
    assert "一份字节都没验过" in line, line
    _named_line(out, "PASS", vb.LEDGER_CHECK_NAME)  # 期望==实发：不再谎报"未登记"
    assert "未登记" not in out, out
    assert [ln for ln in out.splitlines() if ln.startswith("FAIL    unlisted:")] == [], out
    assert code == 1, out


def test_within_is_a_pure_path_containment_check(vb, tmp_path: Path) -> None:
    """链接越界的判据先做成可单测的小函数：resolve 后仍在 base 之内才算在内。"""
    base = tmp_path / "backup"
    assert vb._within(base, base) is True
    assert vb._within(base, base / "a.txt") is True
    assert vb._within(base, base / "sub" / "b.bin") is True
    assert vb._within(base, tmp_path / "outside" / "secret.txt") is False
    assert vb._within(base, tmp_path.parent) is False


def test_directory_link_escaping_root_is_named_and_not_hashed(runner, vb, tmp_path: Path) -> None:
    """真链接集成测：备份目录里放一个指向外部的目录链接 → 具名 FAIL 点名原路径与解析后路径。

    评审实测的形状是"目录 junction 会被穿读"：`rglob` 走进链接、脚本就去哈希仓外的字节。
    现在既不静默跳过，也不去哈希 —— 出一条 `outside_root:<相对路径>` FAIL。
    """
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "not-in-backup.txt").write_bytes(b"outside payload")
    root = tmp_path / "backup"
    root.mkdir()
    _make_backup(root, {"a.txt": b"alpha"})
    _make_dir_link(root / "escape", outside)
    nas = tmp_path / "nas-copy"
    _mirror(root, nas, ["a.txt"])

    code, out = runner(root, nas)
    assert code == 1, out
    line = _named_line(out, "FAIL", "outside_root:escape/not-in-backup.txt")
    assert "落在 root 之外" in line, out
    shown = os.path.normcase(str((root / "escape" / "not-in-backup.txt").resolve()))
    assert shown in os.path.normcase(line), line  # 解析后的真路径被点名
    assert "unlisted:escape/" not in out, out  # 不许被读成"只是个未列文件"
    _named_line(out, "PASS", vb.LEDGER_CHECK_NAME)  # 期望集合也走同一套包含性判定


def test_listed_entry_behind_a_link_is_not_hashed_outside_root(runner, tmp_path: Path) -> None:
    """清单点名的条目如果落在链接里（root 之外）：这一行 FAIL 并点名，绝不哈希仓外字节。"""
    outside = tmp_path / "outside"
    outside.mkdir()
    payload = b"outside payload"
    (outside / "listed.bin").write_bytes(payload)
    root = tmp_path / "backup"
    root.mkdir()
    (root / "SHA256SUMS.txt").write_text(f"{_sha(payload)}  link/listed.bin\n", encoding="utf-8")
    _make_dir_link(root / "link", outside)

    code, out = runner(root, tmp_path / "nas-missing")
    line = _named_line(out, "FAIL", "sha256:link/listed.bin")
    assert "落在 root 之外" in line and "link/listed.bin" in line, out
    assert code == 1, out


def test_root_inside_the_repo_prints_a_warning(runner, tmp_path: Path) -> None:
    """`--root` 落在本仓工作区内 → 打一行警告（备份档应当在工作区之外）。"""
    code, out = runner(REPO / "scripts")
    warns = [ln for ln in out.splitlines() if ln.startswith("# 警告")]
    assert len(warns) == 1, out
    assert "工作区之外" in warns[0] and "--root ." in warns[0], warns[0]
    assert "验的是工作树" in warns[0], warns[0]
    assert code == 1, out  # 警告不改结论位：这里本来就该红（scripts/ 里没有清单）

    root = tmp_path / "backup"
    _make_backup(root, {"a.txt": b"alpha"})
    _, out = runner(root, tmp_path / "nas-copy")
    assert not any(ln.startswith("# 警告") for ln in out.splitlines()), out


def test_default_nas_dir_degenerates_instead_of_guessing(vb, tmp_path: Path, monkeypatch) -> None:
    """`--nas-dir` 缺省推定：推不出备份集名就返回 None（判 BLOCKED），别编一个 `Z:/`。"""
    repo = vb._repo_dir()
    assert vb._default_nas_dir(Path("."), repo) is None  # root.name 为空
    assert vb._default_nas_dir(repo, repo) is None  # root 就是仓库根
    monkeypatch.chdir(tmp_path)
    assert vb._default_nas_dir(Path.cwd(), repo) is None  # root 就是当前目录
    assert vb._default_nas_dir(tmp_path / "audit-2026-10-21", repo) == Path("Z:/audit-2026-10-21")


def test_degenerate_nas_default_is_blocked_and_names_the_prerequisite(runner, tmp_path: Path, monkeypatch) -> None:
    """端到端那一半：`--root .` 时不产出看似合理的第三副本目录名，而是 BLOCKED 说清必须显式传。"""
    root = tmp_path / "backup"
    _make_backup(root, {"a.txt": b"alpha"})
    monkeypatch.chdir(root)

    code, out = runner(Path("."))
    line = _named_line(out, "BLOCKED", "nas_third_copy")
    assert "无从推定" in line and "--nas-dir" in line, out
    assert "显式传" in line, out
    assert "nas=未指定" in out, out  # 表头也不替它编一个目录名
    assert "Z:/backup" not in out, out  # 退化出来的那个"看似合理"的目录名绝不出现
    # 这一档 root 侧全绿、只缺第三副本 → 结论位是 BLOCKED（3），不是 FAIL 也不是绿灯
    assert code == 3, out


def test_dropped_row_must_be_named_by_synthesized_blocked(runner, vb, tmp_path: Path, monkeypatch) -> None:
    """常驻负例（WI2）：**声明之后、产出之前**删掉一个应存在的名字，必须被合成行点名。

    构造：清单里那一行还在、磁盘上那个文件也还在，只把 `_check_entries` 换成"少产出
    `sha256:sub/b.bin` 这一行"的假实现。期望集若仍从**已生成的行**回填，这一删就自洽得看不出来
    —— 上一轮实测的正是这个病：只含一个未列文件的档报 `声明 5 项`、只含 0 字节清单的档报
    `声明 4 项`，两次都刚好等于"实际产出行数 − 自检行自身"。**数字自洽本身就是问题的证据**，
    所以能证它的只有这条"删名字"的负例（光比数字证不出来）。
    """
    root = tmp_path / "backup"
    files = {"a.txt": b"alpha", "sub/b.bin": b"beta"}
    _make_backup(root, files)
    nas = tmp_path / "nas-copy"
    _mirror(root, nas, list(files))

    real = vb._check_entries

    def drop_one(r: Path, entries):  # 只少产出这一行，其余照旧
        rows = real(r, entries)
        return [c for c in rows if c.name != "sha256:sub/b.bin"]

    monkeypatch.setattr(vb, "_check_entries", drop_one)

    code, out = runner(root, nas)
    # 1) 被删的那个名字必须由合成的 BLOCKED 行点名，绝不静默失踪
    line = _named_line(out, "BLOCKED", "sha256:sub/b.bin")
    assert "本轮没跑到" in line, out
    # 2) 台账自检自己必须红，并把"期望/没跑到"两个数写出来
    ledger = _named_line(out, "FAIL", vb.LEDGER_CHECK_NAME)
    assert "期望 7 项" in ledger, out  # 静态 4 + 清单条目 2 + 未列 0 + 第三副本 1
    assert "没跑到 1 项" in ledger and "sha256:sub/b.bin" in ledger, out
    assert "从输入派生" in ledger, out
    # 3) 结论不许是绿灯：少产出一行本身就是 FAIL
    assert code == 1, out


def test_expectation_counts_survive_a_shrunk_output(runner, vb, tmp_path: Path, monkeypatch) -> None:
    """常驻负例的第二半：期望值不跟着产出缩水（少产出一行时"项数不许变少"仍然成立）。"""
    root = tmp_path / "backup"
    files = {"a.txt": b"alpha", "b.txt": b"bravo", "c.txt": b"charlie"}
    _make_backup(root, files)

    real = vb._check_entries

    def keep_first_only(r: Path, entries):
        rows = real(r, entries)
        return rows[:1]  # 只少产出两行（覆盖集由清单输入派生，与这里无关，所以不受影响）

    monkeypatch.setattr(vb, "_check_entries", keep_first_only)

    code, out = runner(root)
    ledger = _named_line(out, "FAIL", vb.LEDGER_CHECK_NAME)
    # 期望仍是 4(静态) + 3(清单条目) + 0(未列) + 1(第三副本) = 8，绝不因只产出 1 行而报"期望 4 项"
    assert "期望 8 项" in ledger, out
    assert "没跑到 2 项" in ledger, out
    assert code == 1, out


def test_in_repo_warning_prints_before_any_hashing(
    vb, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """警告必须**先于收集**打出来（终审 M5）。

    `--root .` / `--root <仓根>` 要哈希整棵工作树，本机实测 6 分钟以上零输出 —— 而最该早点看见的
    恰是"你指错了目录"那一句。旧写法把它放在 `_collect()` 之后，等于把警告埋在没人读的地方。
    """
    seen: dict[str, bool] = {}

    def fake_collect(root: Path, nas_dir: object) -> tuple[list, tuple]:
        out = capsys.readouterr().out
        seen["warning_first"] = "警告" in out and "root=" in out
        return [], ()

    monkeypatch.setattr(vb, "_collect", fake_collect)
    scripts_dir = Path(str(vb.__file__)).parent  # 一定落在仓内，而且很小
    code = vb.main(["--root", str(scripts_dir), "--nas-dir", str(tmp_path / "no-nas")])
    assert seen.get("warning_first") is True, "表头/警告没有在收集之前打出来（M5 回来了）"
    assert code in (0, 1, 3), code
