"""独立核验器的判据（任务 #24 D1-C 工作项 3 的验收：四条"做不出红就别提交"都在这）。

这一层的被测对象是**纯函数**（`app/services/anchor_verify.verify`），所以每条判据都在毫秒级跑完，
不需要起库、也不需要起服务 —— 这是刻意的设计：如果核验能力只能靠真数据库驱动，
它就不会被反复证伪，最后变成"看起来很绿"的那一类装饰（本仓 D6 已经为此付过一趟 22 分钟的代价）。

签名走真 Ed25519（`cryptography`，本仓已装 44.0.3），不是 mock：
"签名对不对"这个判断只有用真密钥才成立。
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.services.anchor_checkpoint import Checkpoint, parse_checkpoint
from app.services.anchor_merkle import tree_root_from_events
from app.services.anchor_verify import verify

FIELDS = (
    "seq",
    "ts",
    "action",
    "user_id",
    "username",
    "resource",
    "path",
    "method",
    "status_code",
    "payload_json",
    "prev_hash",
    "hash",
)


def row(seq: int, **over: object) -> dict[str, object]:
    """一条完整叶行（12 位齐全）—— 少一位就会在 event_to_fields 里 KeyError，这是刻意的。"""
    base: dict[str, object] = {
        "seq": seq,
        "ts": datetime(2026, 10, 26, 12, 0, 0, tzinfo=UTC),
        "action": "login",
        "user_id": f"u{seq}",
        "username": "auditor",
        "resource": "auth",
        "path": "/api/v1/auth/login",
        "method": "POST",
        "status_code": 200,
        "payload_json": "{}",
        "prev_hash": f"prev{seq:03d}",
        "hash": f"{'a' * 63}{seq % 10}",
    }
    base.update(over)
    return base


def sign_doc(rows: list[dict[str, object]], key: Ed25519PrivateKey, *, seq_counter: int | None = None) -> str:
    size, root = tree_root_from_events(rows)
    cp = Checkpoint(
        size=size,
        root_hex=root.hex(),
        seq_counter=seq_counter if seq_counter is not None else size,
        alembic_revision="2026_10_20_audit_seq_allocation",
        generated_at="2026-10-26T12:00:00+00:00",
        db_identity="unit",
    )
    return cp.signed_document(key)


def verifier_for(key: Ed25519PrivateKey):
    pub = key.public_key()
    return lambda parsed: parsed.verify_signature(pub)


@pytest.fixture
def key() -> Ed25519PrivateKey:
    return Ed25519PrivateKey.generate()


@pytest.fixture
def rows() -> list[dict[str, object]]:
    return [row(i) for i in (1, 2, 3)]


def _verify(documents, key, *, db_rows, count=None, counter=None, revision="2026_10_20_audit_seq_allocation"):
    return verify(
        documents,
        verify_signature=verifier_for(key),
        db_event_count=count if count is not None else len(db_rows),
        db_seq_counter=counter if counter is not None else len(db_rows),
        db_alembic_revision=revision,
        leaf_rows_by_seq=db_rows,
    )


# ── 绿的样子（先证明它不是恒红，否则下面所有"能红"都毫无价值）────────────────
def test_happy_path_ok_with_no_tail(key, rows):
    v = _verify({"checkpoint-000000000003.txt": sign_doc(rows, key)}, key, db_rows=rows)
    assert v.ok and not v.blocked, v.problems
    assert v.frontier_size == 3 and v.unanchored_tail == 0


def test_unanchored_tail_is_reported_not_failed(key, rows):
    """>size 的新事件是**常态**（锚点之后还在写），不许因此判红 —— 但必须把缺口说出来。"""
    more = rows + [row(4), row(5)]
    v = _verify({"checkpoint-000000000003.txt": sign_doc(rows, key)}, key, db_rows=more)
    assert v.ok, v.problems
    assert v.unanchored_tail == 2, v.problems


# ── 判据 1：整库重写 + 重算链 ⇒ root 必须不符 ────────────────────────────────
def test_rewritten_chain_fails_even_when_self_consistent(key, rows):
    """攻击者把第 2 行的内容与 hash 列一起改掉，让 verify_chain 那边看着自洽。

    锚点抓的正是这一步：他改得动内容，改不动已经签出去的 root。
    """
    doc = sign_doc(rows, key)
    rewritten = [rows[0], row(2, action="logout", hash="b" * 64, prev_hash="p" * 64), rows[2]]
    v = _verify({"checkpoint-000000000003.txt": doc}, key, db_rows=rewritten)
    assert not v.ok
    assert any("root 与已锚定的 size=3 不符" in p for p in v.problems), v.problems


# ── 判据 2：截断 ⇒ 条数小于已锚 size ─────────────────────────────────────────
def test_truncated_tail_fails(key, rows):
    doc = sign_doc(rows, key)
    v = _verify({"checkpoint-000000000003.txt": doc}, key, db_rows=rows[:2], count=2)
    assert not v.ok
    assert any("链尾被截掉了 1 条" in p for p in v.problems), v.problems


# ── 判据 3：单调性 / 分叉 / 改名重放 ─────────────────────────────────────────
def test_same_size_different_root_is_a_fork(key, rows):
    docs = {
        "checkpoint-000000000003.txt": sign_doc(rows, key),
        # 同 size 但不同 root（另一把密钥签的，签名那条会各自报）
        "checkpoint-000000000003b.txt": sign_doc([row(1), row(2), row(3, hash="c" * 64)], key),
    }
    v = _verify(docs, key, db_rows=rows)
    assert not v.ok
    assert any("出现了 2 个不同的 root" in p for p in v.problems), v.problems


def test_filename_body_size_mismatch_is_rename_replay(key, rows):
    v = _verify({"checkpoint-000000000009.txt": sign_doc(rows, key)}, key, db_rows=rows, count=9)
    assert not v.ok
    assert any("文件名 size=9 与体内 size=3 不符" in p for p in v.problems), v.problems


def test_seq_counter_rollback_fails(key, rows):
    """只钉 root 不钉 counter 就看不见的那一步：序号被回拨。"""
    doc = sign_doc(rows, key, seq_counter=99)
    v = _verify({"checkpoint-000000000003.txt": doc}, key, db_rows=rows, counter=3)
    assert not v.ok
    assert any("audit_seq_counter 从已锚定的 99 退到 3" in p for p in v.problems), v.problems


def test_alembic_revision_mismatch_fails(key, rows):
    """revision 不是装饰品：形状换了，叶编码的含义也可能已换 ⇒ 拒绝据此判绿。"""
    doc = sign_doc(rows, key)
    v = _verify({"checkpoint-000000000003.txt": doc}, key, db_rows=rows, revision="2024_01_01_initial")
    assert not v.ok
    assert any("alembic revision 与锚点不符" in p for p in v.problems), v.problems


# ── 判据 4：空人口与错密钥 ⇒ BLOCKED / 红，绝不是绿 ──────────────────────────
def test_empty_checkpoint_population_is_blocked_not_green(key, rows):
    v = _verify({}, key, db_rows=rows)
    assert v.blocked and not v.ok
    assert any("没有锚可核" in p for p in v.problems), v.problems


def test_wrong_pubkey_fails_the_signature(key, rows):
    doc = sign_doc(rows, key)
    v = _verify({"checkpoint-000000000003.txt": doc}, Ed25519PrivateKey.generate(), db_rows=rows)
    assert not v.ok
    assert any("签名与本仓公钥不符" in p for p in v.problems), v.problems


def test_tampered_body_byte_breaks_the_signature(key, rows):
    """被签名的字节 = 第一个 `---` 之前的全部字节：改一位就验签失败（不是改字段名才红）。"""
    doc = sign_doc(rows, key)
    tampered = doc.replace("size=3", "size=4", 1)
    assert tampered != doc
    parsed = parse_checkpoint(tampered)
    assert parsed.verify_signature(key.public_key()) is False


def test_one_unparseable_checkpoint_is_not_skipped(key, rows):
    """坏文件必须响亮拦下：静默跳过会让"人口"变小而判据照样绿（本仓同一形状犯过三次）。"""
    docs = {"checkpoint-000000000003.txt": sign_doc(rows, key), "checkpoint-000000000004.txt": "not a checkpoint"}
    v = _verify(docs, key, db_rows=rows)
    assert not v.ok and not v.blocked
    assert any("解析失败" in p for p in v.problems), v.problems
