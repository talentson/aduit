"""任务 #24 D1-C 工作项 1 的用例：叶与树（纯函数）。

判据纪律：每条都对应 `app/services/anchor_merkle.py` docstring 里声明的一条性质；
简报 §4 的变异跑法（读字节→改→跑→写回→比 md5）在 D1C 报告里逐条演示，
其中"删掉域分隔前缀""删掉重复 seq 检查"两个变异分别把下面的
test_domain_separation_... 与 test_duplicate_seq_... 跑红。
"""
from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.services.anchor_merkle import (
    EMPTY_ROOT,
    LEAF_FIELD_ORDER,
    AnchorLeafOrderError,
    canonical_leaf_body,
    event_to_fields,
    leaf_digest,
    leaf_digest_from_body,
    merkle_root,
    node_digest,
    ordered_leaf_digests,
    tree_root_from_events,
)


def make_event(seq: int = 1, **overrides) -> SimpleNamespace:
    """形状与 AuditEvent 一致的假行（getattr 取值，ORM 行与这里走同一条路径）。"""
    fields = {
        "seq": seq,
        "ts": datetime(2026, 10, 26, 12, 0, 0),
        "action": "login",
        "user_id": "u-1",
        "username": "auditor",
        "resource": "auth",
        "path": "/api/v1/auth/login",
        "method": "POST",
        "status_code": 200,
        "payload_json": "{}",
        "prev_hash": "" if seq == 1 else f"prev-{seq - 1}",
        "hash": f"h-{seq}",
    }
    fields.update(overrides)
    return SimpleNamespace(**fields)


def test_empty_tree_root_is_defined_constant():
    assert merkle_root([]) == EMPTY_ROOT
    # EMPTY_ROOT 本身是域分隔过的：拿裸 sha256(标签) 冒充不算。
    assert EMPTY_ROOT != hashlib.sha256(b"audit-anchor-empty-v1").digest()


def test_single_leaf_root_is_the_leaf_itself_rfc6962():
    ev = make_event()
    digests = ordered_leaf_digests([ev])
    assert len(digests) == 1
    assert merkle_root(digests) == digests[0] == leaf_digest(event_to_fields(ev))


def test_three_leaves_odd_count_fold_matches_rfc6962_split_rule():
    rows = [make_event(seq=i) for i in (1, 2, 3)]
    d = ordered_leaf_digests(rows)
    # 分裂点 = 小于 3 的最大 2 的幂 = 2：root = N(N(d0,d1), d2)
    expected = node_digest(node_digest(d[0], d[1]), d[2])
    assert merkle_root(d) == expected


def test_four_leaves_power_of_two_split():
    rows = [make_event(seq=i) for i in (1, 2, 3, 4)]
    d = ordered_leaf_digests(rows)
    expected = node_digest(
        node_digest(d[0], d[1]),
        node_digest(d[2], d[3]),
    )
    assert merkle_root(d) == expected


def test_order_swap_changes_root():
    a, b = make_event(seq=1), make_event(seq=2)
    d = ordered_leaf_digests([a, b])
    root_ab = merkle_root(d)
    # 同样两行、不同顺序（人为重排）→ 摘要不同 → root 必须不同。
    da, db = d
    assert merkle_root([db, da]) != root_ab


def test_domain_separation_blocks_second_preimage():
    """旧攻击形状：两叶拼接被当成一叶。没有前缀时 sha256(d1‖d2) 叶/节点同值。"""
    rows = [make_event(seq=1), make_event(seq=2)]
    d = ordered_leaf_digests(rows)
    glued_body = d[0] + d[1]
    # 裸 SHA-256（无域分隔的世界）：伪造叶 == 真实内部节点 —— 攻击成立的形状。
    assert hashlib.sha256(glued_body).digest() == hashlib.sha256(d[0] + d[1]).digest()
    # 本实现：叶走 0x00 前缀、节点走 0x01 前缀，同一份拼接字节永远撞不上。
    forged_leaf = leaf_digest_from_body(glued_body)
    real_node = node_digest(d[0], d[1])
    assert forged_leaf != real_node


def test_duplicate_seq_is_rejected():
    rows = [make_event(seq=1), make_event(seq=1, hash="different")]
    with pytest.raises(AnchorLeafOrderError, match="重复的 seq"):
        ordered_leaf_digests(rows)


def test_non_increasing_seq_is_rejected():
    rows = [make_event(seq=2), make_event(seq=1)]
    with pytest.raises(AnchorLeafOrderError, match="非升序"):
        ordered_leaf_digests(rows)


def test_canonical_body_covers_the_whole_row_contract():
    ev = make_event()
    body = canonical_leaf_body(event_to_fields(ev))
    parsed = json.loads(body.decode("utf-8"))
    # 12 位字段（_row_hash 的 11 位 + 已存 hash 列），顺序即契约。
    assert len(parsed) == len(LEAF_FIELD_ORDER) == 12
    assert parsed[0] == str(ev.seq)
    assert parsed[2] == ev.action
    assert parsed[8] == str(ev.status_code)
    assert parsed[10] == ev.prev_hash
    assert parsed[11] == ev.hash
    # 紧凑分隔符：字节里不该出现 `", "` 这种非紧凑写法。
    assert b", " not in body


def test_missing_field_raises_not_silently_nulls():
    ev = make_event()
    fields = event_to_fields(ev)
    del fields["status_code"]
    with pytest.raises(KeyError, match="status_code"):
        canonical_leaf_body(fields)


def test_ts_tz_aware_and_naive_digest_identically():
    """R2 的时间戳陷阱在锚点编码里同样不存在：同一瞬间，aware/naive 摘要相等。"""
    naive = make_event(ts=datetime(2026, 10, 26, 12, 0, 0))
    aware = make_event(ts=datetime(2026, 10, 26, 12, 0, 0, tzinfo=UTC))
    assert leaf_digest(event_to_fields(naive)) == leaf_digest(event_to_fields(aware))


def test_none_and_empty_string_are_distinguished_in_leaf():
    """`_hash_field` 的性质要传导到锚点：NULL 与 "" 不能同形（批 1 F2.1 同源）。"""
    a = make_event(user_id=None)
    b = make_event(user_id="")
    assert leaf_digest(event_to_fields(a)) != leaf_digest(event_to_fields(b))


def test_rewritten_row_hash_changes_the_leaf():
    """整链重算攻击的最小形状：内容改了、prev_hash 重算得出自洽，但 hash 列必变。"""
    original = make_event(seq=2, action="login", hash="a" * 64, prev_hash="p" * 64)
    rewritten = make_event(seq=2, action="logout", hash="b" * 64, prev_hash="p" * 64)
    assert leaf_digest(event_to_fields(original)) != leaf_digest(event_to_fields(rewritten))


def test_tree_root_from_events_reports_size():
    rows = [make_event(seq=i) for i in (1, 2, 3)]
    size, root = tree_root_from_events(rows)
    assert size == 3
    assert root == merkle_root(ordered_leaf_digests(rows))
    assert root != EMPTY_ROOT
