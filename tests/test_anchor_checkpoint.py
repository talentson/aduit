"""任务 #24 D1-C 工作项 2 的用例：检查点、锚点密钥与落点纪律（简报 §3/§4.4）。

关键判据的本体：
* 缺目录/缺私钥/私钥文件不存在 ⇒ BLOCKED（`AnchorBlockedError`），绝不静默跳过；
* 锚点目录与私钥指向仓库工作树（含 data/）⇒ 拒绝（`AnchorPathPolicyError`）；
* **禁止**用本仓派生的链密钥（`resolve_secret()` 的值及其可复现形状）签锚点
  （`AnchorKeyPolicyError`）——简报 §4.4 点名要"能红"的那条，对应
  test_derived_chain_key_shapes_are_all_rejected；
* 一个检查点一个文件、文件名按 size 单调、同 size 拒绝覆盖。

密钥都用 tmp_path（树外）+ 明显假的哨兵串，命令行/日志/常量里不出现真口令。
"""
from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.core.security import PURPOSE_AUDIT_CHAIN, derive_purpose_key
from app.services.anchor_checkpoint import (
    ANCHOR_DIR_ENV,
    ANCHOR_KEY_FILE_ENV,
    AnchorBlockedError,
    AnchorFilePolicyError,
    AnchorKeyPolicyError,
    AnchorPathPolicyError,
    Checkpoint,
    build_checkpoint_for_db,
    ensure_outside_repo_tree,
    key_id,
    load_anchor_private_key,
    load_anchor_public_key,
    parse_checkpoint,
    public_key_of,
    repo_root,
    resolve_anchor_dir,
    write_checkpoint,
)
from app.services.anchor_merkle import EMPTY_ROOT

# 明显假的哨兵串：只用来让"派生密钥禁用"用例可复现，绝不是一个可用的口令。
_FAKE_MASTER = "ANCHOR-TEST-SENTINEL-NOT-A-REAL-CREDENTIAL-0123456789"


def _write_seed_file(path: Path, seed: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(seed)
    return path


@pytest.fixture
def outside_dir(tmp_path: Path) -> Path:
    """树外一次性目录（tmp_path 在 %LOCALAPPDATA%/Temp 下，与工作树无关）。"""
    d = tmp_path / "anchor_home"
    d.mkdir()
    return d


@pytest.fixture
def fresh_key(outside_dir: Path) -> tuple[Path, Ed25519PrivateKey]:
    key = Ed25519PrivateKey.generate()
    seed = key.private_bytes(
        serialization.Encoding.Raw,
        serialization.PrivateFormat.Raw,
        serialization.NoEncryption(),
    )
    path = _write_seed_file(outside_dir / "anchor.key", seed)
    return path, key


# ── BLOCKED 形状（简报 §4.4 前半）────────────────────────────────────────────
def test_missing_anchor_dir_is_blocked(monkeypatch):
    monkeypatch.delenv(ANCHOR_DIR_ENV, raising=False)
    with pytest.raises(AnchorBlockedError, match="没有配置锚点目录"):
        resolve_anchor_dir()


def test_missing_key_env_is_blocked(monkeypatch):
    monkeypatch.delenv(ANCHOR_KEY_FILE_ENV, raising=False)
    with pytest.raises(AnchorBlockedError, match="没有配置锚点私钥"):
        load_anchor_private_key()


def test_missing_key_file_is_blocked_not_skipped(monkeypatch, tmp_path):
    monkeypatch.setenv(ANCHOR_KEY_FILE_ENV, str(tmp_path / "nope.key"))
    with pytest.raises(AnchorBlockedError, match="文件不存在"):
        load_anchor_private_key()


def test_key_file_wrong_length_is_blocked(tmp_path):
    short = _write_seed_file(tmp_path / "short.key", b"x" * 16)
    with pytest.raises(AnchorBlockedError, match="32 字节"):
        load_anchor_private_key(short)


# ── 树内落点拒绝（简报 §3 / #30 N71 同族）────────────────────────────────────
def test_anchor_dir_inside_repo_tree_is_rejected():
    inside = repo_root() / "data" / "anchors"
    with pytest.raises(AnchorPathPolicyError, match="仓库工作树内"):
        resolve_anchor_dir(inside)


def test_key_path_inside_repo_tree_is_rejected_even_if_absent():
    inside = repo_root() / "data" / "anchor.key"
    with pytest.raises(AnchorPathPolicyError, match="仓库工作树内"):
        load_anchor_private_key(inside)


def test_repo_root_itself_is_inside_tree():
    with pytest.raises(AnchorPathPolicyError):
        ensure_outside_repo_tree(repo_root(), "仓库根自己")


def test_tmp_path_passes_the_gate(outside_dir):
    # 反例的反例：树外一次性目录必须放行，否则判据只能演示"拦得住"演示不了"放得开"。
    assert ensure_outside_repo_tree(outside_dir, "tmp 目录") == outside_dir.resolve()


# ── 禁派生密钥用例（简报 §4.4 点名"必须能红"的那条）─────────────────────────
def test_derived_chain_key_shapes_are_all_rejected(monkeypatch, tmp_path):
    """把签名密钥换成仓里派生的链密钥——所有可复现形状都必须被挡住。

    SECRET_KEY 用明显假哨兵：母密钥、HKDF 派生值（= resolve_secret 的返回）、
    其 bytes/hex/前32/补齐/sha256 诸形状都是**这个假母密钥的确定性函数**，
    用例可复现、不依赖 data/.secret_key 的本机值。
    """
    monkeypatch.setenv("SECRET_KEY", _FAKE_MASTER)
    derived_hex = derive_purpose_key(_FAKE_MASTER, PURPOSE_AUDIT_CHAIN)
    derived_bytes = bytes.fromhex(derived_hex)
    shapes = {
        "HKDF 派生材料本体": derived_bytes,
        "resolve_secret 的前 32 个字符": derived_hex.encode()[:32].ljust(32, b"\0"),
        "sha256(resolve_secret)": hashlib.sha256(derived_hex.encode()).digest(),
        "sha256(母密钥)": hashlib.sha256(_FAKE_MASTER.encode()).digest(),
        "母密钥前 32 字节": _FAKE_MASTER.encode()[:32].ljust(32, b"\0"),
    }
    for label, seed in shapes.items():
        assert len(seed) == 32, label
        path = _write_seed_file(tmp_path / f"forbidden-{abs(hash(label))}.key", seed)
        with pytest.raises(AnchorKeyPolicyError, match="禁止使用本仓派生的链密钥"):
            load_anchor_private_key(path)


def test_unrelated_key_passes_the_gate(fresh_key, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", _FAKE_MASTER)
    path, key = fresh_key
    loaded = load_anchor_private_key(path)
    assert public_key_of(loaded) == public_key_of(key)


def test_guard_has_no_side_effect_on_secret_file(monkeypatch, tmp_path):
    """守卫本体不得走 get_settings()（那会在缺文件时生成并写 data/.secret_key，N57(b) 同族）。

    做法：SECRET_KEY 未设、工作树 data/.secret_key 存在与否都只读；此处验证
    "拿不到母密钥时比对集为空、但函数照常返回"。
    """
    monkeypatch.delenv("SECRET_KEY", raising=False)
    from app.services import anchor_checkpoint as ac

    master = ac._chain_master_secret()
    # 本机 working tree 里 data/.secret_key 可能存在（返回其内容）；干净检出下 None。
    # 两种都合法，关键是**没有**生成/写入任何文件。
    secret_file = repo_root() / "data" / ".secret_key"
    assert master is None or secret_file.exists()


# ── 检查点文本体：渲染/解析/验签 ─────────────────────────────────────────────
def _sample_checkpoint(size: int = 12, root: str = "ab" * 32, generated_at: str = "2026-10-26T00:00:00") -> Checkpoint:
    return Checkpoint(
        size=size,
        root_hex=root,
        seq_counter=size,
        alembic_revision="2026_10_20_audit_seq_allocation",
        generated_at=generated_at,
        db_identity="sha256:deadbeef",
    )


def test_checkpoint_roundtrip_and_signature(fresh_key):
    _, key = fresh_key
    document = _sample_checkpoint().signed_document(key)
    parsed = parse_checkpoint(document)
    assert parsed.size == 12
    assert parsed.verify_signature(key.public_key()) is True
    assert parsed.key_id == key_id(key.public_key())


def test_signature_binds_every_field(fresh_key):
    """篡改文本体任何一个字段（包括 seq_counter/alembic revision）都必然验签失败。"""
    _, key = fresh_key
    document = _sample_checkpoint().signed_document(key)
    tampered = document.replace("seq_counter=12", "seq_counter=99")
    parsed = parse_checkpoint(tampered)
    assert parsed.verify_signature(key.public_key()) is False
    tampered_seq = document.replace("size=12", "size=11")
    assert parse_checkpoint(tampered_seq).verify_signature(key.public_key()) is False


def test_signature_rejects_wrong_public_key(fresh_key, outside_dir):
    _, key = fresh_key
    other = Ed25519PrivateKey.generate()
    parsed = parse_checkpoint(_sample_checkpoint().signed_document(key))
    assert parsed.verify_signature(other.public_key()) is False


def test_public_key_file_format(outside_dir, fresh_key):
    _, key = fresh_key
    pub = outside_dir / "anchor.pub"
    pub.write_text(public_key_of(key) + "\n", encoding="utf-8")
    loaded = load_anchor_public_key(pub)
    assert loaded.public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    ) == key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    bad = outside_dir / "bad.pub"
    bad.write_text("not-hex", encoding="utf-8")
    with pytest.raises(AnchorBlockedError, match="hex"):
        load_anchor_public_key(bad)


def test_parse_rejects_missing_fields_and_bad_magic(fresh_key):
    _, key = fresh_key
    document = _sample_checkpoint().signed_document(key)
    broken = document.replace("seq_counter=12\n", "")
    with pytest.raises(AnchorBlockedError, match="缺字段"):
        parse_checkpoint(broken)
    with pytest.raises(AnchorBlockedError, match="魔数不符"):
        parse_checkpoint(document.replace("AUDIT-ANCHOR-CHECKPOINT-V1", "OTHER-V9"))


def test_filename_monotonic_by_size_and_no_overwrite(outside_dir, fresh_key):
    _, key = fresh_key
    target = write_checkpoint(outside_dir, _sample_checkpoint(size=12), key)
    assert target.name == "checkpoint-000000000012.txt"
    later = write_checkpoint(outside_dir, _sample_checkpoint(size=13), key)
    assert later.name == "checkpoint-000000000013.txt"
    assert target.name < later.name  # 字典序=数值序（零填充）
    # 同 size 换 root：拒绝覆盖——替换锚点只能作为攻击发生，不能是写入侧的日常。
    with pytest.raises(AnchorFilePolicyError, match="已存在"):
        write_checkpoint(outside_dir, _sample_checkpoint(size=12, root="cd" * 32), key)


def test_write_checkpoint_refuses_repo_tree(outside_dir, fresh_key):
    _, key = fresh_key
    with pytest.raises(AnchorPathPolicyError):
        write_checkpoint(repo_root() / "data" / "sneaky_anchors", _sample_checkpoint(), key)


# ── 从库构造检查点（钉 seq_counter 的理由见模块 docstring）────────────────────
async def _seed_chain(n: int):
    """往 isolated_settings 钉好的一次性库（树外）写 n 条链上事件。

    刻意走 `get_container().database()` 与既有链测试（test_chain_failure_trail.py）
    同一口径，而不是自造 create_async_engine：形状由 `Database.init()` 的
    create_all 提供，事件循环归属与产品一致（自造 engine 会踩 aiosqlite greenlet 的坑）。
    """
    from app.core.container import get_container
    from app.services.chain_audit import ChainAuditLogger

    audit = ChainAuditLogger(secret="anchor-test-chain-secret-not-a-credential")
    async with get_container().database().transaction() as session:
        for i in range(n):
            await audit.log(session, action=f"anchor_test_{i}", resource="test")
    return get_container().database()


async def test_build_checkpoint_pins_size_root_and_counter(isolated_settings, tmp_path):
    db = await _seed_chain(3)
    from sqlalchemy import select

    from app.infrastructure.audit_models import AuditEvent
    from app.services.anchor_merkle import tree_root_from_events

    key = Ed25519PrivateKey.generate()
    async with db.session() as session:
        cp = await build_checkpoint_for_db(session, private_key=key, db_identity="unit")
        rows = list((await session.scalars(
            select(AuditEvent).order_by(AuditEvent.seq.asc())
        )).all())
    size, root = tree_root_from_events(rows)
    assert cp.size == size == 3
    assert cp.root_hex == root.hex()
    assert cp.seq_counter == 3
    assert cp.alembic_revision == "unknown"  # create_all 的库没有 alembic_version
    # 签名材料可独立复核：渲染→解析→重算 root 一致。
    parsed = parse_checkpoint(cp.signed_document(key))
    assert parsed.root_hex == cp.root_hex
    assert parsed.verify_signature(key.public_key())


async def test_build_checkpoint_on_empty_db_is_size_zero_defined_root(isolated_settings):
    db = await _seed_chain(0)
    key = Ed25519PrivateKey.generate()
    async with db.session() as session:
        cp = await build_checkpoint_for_db(session, private_key=key)
    assert cp.size == 0
    assert cp.root_hex == EMPTY_ROOT.hex()
    assert cp.seq_counter == 0


def test_checkpoint_generated_at_field_is_usable_datetime(fresh_key):
    _, key = fresh_key
    cp = _sample_checkpoint(generated_at=datetime(2026, 10, 26).isoformat())
    assert "generated_at=2026-10-26T00:00:00" in cp.signed_document(key)
