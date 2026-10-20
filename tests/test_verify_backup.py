#!/usr/bin/env python
"""verify_backup 的常驻用例（Phase 3 Task 6 / KNOWN_GAPS N22 的备份半句）。

为什么这些用例必须存在："有备份"此前等于"我记得拷过"。本档每一条对应一种真实的缺陷形状，
不是凑数的分支覆盖：

    (1) 清单与文件都对 → 全 PASS、exit 0（基线，证明判据不是永红）；
    (2) **改一个字节必须红**且点名那个文件 —— 备份损坏最便宜的出现方式，检测不到就是假绿灯；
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
         某一项从输出上消失必须是 FAIL/BLOCKED 行，不许静默。

全部用 `tmp_path`，不碰仓库状态、不联网、不碰 `data/audit.db`，也不碰真实备份目录。
"""

from __future__ import annotations

import hashlib
import importlib.util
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
    assert "nas_third_copy" in out


def test_flipped_byte_must_fail_and_name_the_file(runner, tmp_path: Path) -> None:
    """改一个字节必须红，且点名是哪个文件 —— 这是本判据存在的第一理由。"""
    root = tmp_path / "backup"
    files = {"a.txt": b"alpha", "sub/b.bin": b"beta"}
    _make_backup(root, files)
    (root / "sub" / "b.bin").write_bytes(b"betA")  # 一字之差
    nas = tmp_path / "nas-copy"
    _mirror(root, nas, list(files))  # 第三副本仍按原内容（对齐清单）

    code, out = runner(root, nas)
    assert code == 1, out
    assert "FAIL" in out
    assert "sub/b.bin" in out  # 点名
    assert "结论" in out


def test_missing_manifest_is_fail_not_skip(runner, tmp_path: Path) -> None:
    """缺 SHA256SUMS.txt 必须 FAIL（不是跳过、不是 BLOCKED）：验不了的备份不是备份。"""
    root = tmp_path / "backup"
    _make_backup(root, {"a.txt": b"alpha"}, listed=[])
    (root / "SHA256SUMS.txt").unlink(missing_ok=True)
    assert not (root / "SHA256SUMS.txt").exists()
    (root / "a.txt").write_bytes(b"alpha")  # 重建文件本身

    code, out = runner(root)
    assert code == 1, out
    assert "FAIL" in out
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
    assert "FAIL" in out
    assert "half-copied.txt" in out


def test_manifest_entry_with_missing_file_is_fail(runner, tmp_path: Path) -> None:
    """清单有条目但磁盘上没有 → FAIL：清单不能比实物乐观。"""
    root = tmp_path / "backup"
    files = {"a.txt": b"alpha"}
    _make_backup(root, files)
    (root / "a.txt").unlink()

    code, out = runner(root)
    assert code == 1, out
    assert "FAIL" in out
    assert "a.txt" in out


def test_nas_unreachable_is_blocked_with_prerequisite(runner, tmp_path: Path) -> None:
    """NAS 不可达 → BLOCKED + 点名缺什么（挂载命令占位），exit 3，不许冒充绿灯。"""
    root = tmp_path / "backup"
    _make_backup(root, {"a.txt": b"alpha"})
    missing_mount = tmp_path / "not-mounted-Z"  # 不存在的路径模拟未挂载

    code, out = runner(root, missing_mount)
    assert code == 3, out
    assert not any(line.startswith("FAIL") for line in out.splitlines()), out
    assert "BLOCKED" in out
    assert "nas_third_copy" in out
    assert "net use" in out  # 缺的前置：挂载命令占位
    assert "/user:<账号>" in out  # 占位形式，不含任何真实口令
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
    assert "FAIL" in out
    assert "nas_third_copy" in out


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


def test_unparseable_manifest_line_is_fail(runner, tmp_path: Path) -> None:
    """半截/坏行的清单比没清单更危险：出现无法解析的行必须 FAIL。"""
    root = tmp_path / "backup"
    files = {"a.txt": b"alpha"}
    _make_backup(root, files)
    with (root / "SHA256SUMS.txt").open("a", encoding="utf-8") as fh:
        fh.write("not-a-hash  a.txt\n")

    code, out = runner(root)
    assert code == 1, out
    assert "FAIL" in out
    assert "manifest_parse" in out
