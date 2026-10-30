"""外部锚点的叶与树（任务 #24 D1-C 工作项 1）——纯函数、无 IO、无依赖新增（stdlib hashlib）。

威胁模型（简报 §1，写在这里而不是只写在注释里）：
    今天 `app/services/chain_audit.verify_chain` 能证明的是"**追加**这件事诚实"：
    每行 `audit_events` 带 HMAC 链、序号由 `audit_seq_counter` 分配。它**证明不了**
    "你正在读的这库，就是当初写的那库"——一个能写整库的人（DBA、拿到备份的人、任何有
    文件系统权限的人）可以改掉内容、**按同样的规则重算整条链**，然后 `verify_chain`
    照样返回 ok。本模块是外部锚点的地基：把全链折叠成一个 Merkle root、由**链外**的
    Ed25519 私钥签名落到锚点目录（文件，绝不写回同一个库），让"整库重写 + 重算链"
    在独立核验器（`scripts/verify_chain_anchor.py`）面前现形。
    锚点防不住的（自己声明，不含糊）：签名私钥被盗（私钥不许进仓、不许与库同机同权限）；
    第一个检查点之前的历史（窗口由检查点集合的 size 读出来）；机器上没有锚点目录
    （核验器与出检查点动作都按 BLOCKED 处理，不绿）。

为什么是 RFC-6962 风格的"借语义、不借包"（简报 §0）：Trillian/tessera/Rekor 是 Go
运行时（本机 venv-only、无 Docker）；Rekor/公共 CT 要出网（政务内网）；`merkly` 依赖
pydantic<2 且停更；`pymerkle` 是 GPL-3.0（与本仓 MIT 不兼容）。所以这里只借
transparency-dev `formats`/`witness` 的**检查点语义**，实现全部走 stdlib。

三个刻意的设计点，都有对应用例钉住（tests/test_anchor_merkle.py）：

1. **域分隔**（防 second-preimage）：叶摘要 = SHA-256(0x00 ‖ 整行规范化字节)，
   内部节点 = SHA-256(0x01 ‖ 左子 ‖ 右子)。若两边都不加前缀，攻击者可以把两个叶
   摘要的拼接 `d1‖d2` 当作**一个**伪造叶喂进树，`sha256(d1‖d2)` 与真实内部节点
   `sha256(d1‖d2)` 同值——这就是 classic second-preimage 攻击（RFC 6962 §2.1.1
   与 auditing 论文里点名的旧攻击形状）。前缀不同 ⇒ 同一个折叠永远冒充不了叶。
2. **叶输入是整行规范化字节**，字段集合与顺序 = `chain_audit._row_hash` 的 11 位契约
   **再加上已存的 `hash` 列本身**（共 12 位）。为什么必须含 `prev_hash` 与 `row_hash`：
   锚点要钉住的是"这一行的链位置与它自己的 HMAC"，重写者就算把内容改成自洽
   （重算整条链），`prev_hash`/`hash` 两列必然变、root 必然变。
   规范化直接复用 `_hash_field`/`_ts_canonical`（时间戳 tz 陷阱 R2 的同一份治本），
   两处绝不各写一份——编码漂移等于换了一次锚点历史。
3. **顺序与重复**：叶顺序 = `seq` 升序；出现重复 seq 或非升序一律抛
   `AnchorLeafOrderError`，**不静默吞**。重复的 seq 意味着这份"库"已经不是链写出的
   形状（链真值来自 `next_event_seq` 的单调分配），继续折叠只会造出一个谁也复核不了
   的 root。空树不是错误：它有定义良好的 `EMPTY_ROOT`（检查点 size=0 用于
   "锚定起点"的场合），但 1 条叶时 root 就是那一条叶摘要本身（RFC-6962 的
   MTH(d,1)=d），折叠规则覆盖奇数条（分裂点 = 小于 n 的最大 2 的幂）。

本模块**不做任何 IO、不读配置、不碰密钥**——签名与检查点文本在
`app/services/anchor_checkpoint.py`，独立核验在 `scripts/verify_chain_anchor.py`。
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from app.services.chain_audit import _hash_field

# 域分隔前缀（RFC-6962 风格；三个前缀互不相同，且都不是合法摘要的一部分）。
LEAF_PREFIX = b"\x00"
NODE_PREFIX = b"\x01"
EMPTY_PREFIX = b"\x02"

# 空树的 root 有显式定义：sha256(EMPTY_PREFIX ‖ 固定标签)。
# 为什么要有定义而不是"size=0 不存在"：检查点集合要能表达"从 0 开始锚"，
# 核验器对空库必须能算出**同一个** root 并判"相符"，而不是拿"无定义"含糊过去。
EMPTY_ROOT_LABEL = b"audit-anchor-empty-v1"
EMPTY_ROOT = hashlib.sha256(EMPTY_PREFIX + EMPTY_ROOT_LABEL).digest()

# 叶的字段契约：与 `chain_audit._row_hash` 的 11 位一一对应，末尾多一位已存 `hash`。
# 多这一位不是改 `_row_hash` 的契约（那属 N49 的重签账），锚点是**另一份**字节编码，
# 它要钉的恰恰包含"这一行的 HMAC 列是什么"——重写整链的人改得动内容，改不动已锚 root。
LEAF_FIELD_ORDER: tuple[str, ...] = (
    "seq", "ts", "action", "user_id", "username", "resource",
    "path", "method", "status_code", "payload_json", "prev_hash", "hash",
)

# 从 AuditEvent（或任何带这些属性的行对象）取字段的名字表：`hash` 在 Python 侧就叫 hash。
_ROW_ATTRS = LEAF_FIELD_ORDER


class AnchorLeafOrderError(ValueError):
    """叶顺序不成立：seq 重复或非升序。含义见模块 docstring 第 3 点。"""


def event_to_fields(event: Any) -> dict[str, Any]:
    """行对象（或已规范化的 dict）→ 叶字段的原始 dict（未规范化）。

    用 getattr 而不是 isinstance(AuditEvent)：核验器从库读的是 ORM 行，测试从纯 dict
    构造——两边过同一条规范化路径，锚点形状不允许"只有测试里才成立"的分支。
    允许 dict 还服务第二个真实用途：异步侧必须在事务还活着的时候把行**物化成 dict**
    （后续语句一旦 rollback，ORM 行的属性访问会触发 MissingGreenlet 惰性刷新——实测踩过）。
    """
    if isinstance(event, Mapping):
        return {name: event[name] for name in LEAF_FIELD_ORDER}
    return {name: getattr(event, name) for name in _ROW_ATTRS}


def canonical_leaf_body(fields: Mapping[str, Any]) -> bytes:
    """整行规范化字节：JSON 数组 + 紧凑分隔符，编码口径与 `_row_hash` 一致。

    缺字段 = KeyError 而不是按 null 补：字段集是契约，少一位就等于换了一次编码，
    静默补全会把"锚点形状漂移"读成"库被改了"。
    """
    missing = [name for name in LEAF_FIELD_ORDER if name not in fields]
    if missing:
        raise KeyError(f"叶字段缺失：{missing}（字段集合是锚点的契约，见 LEAF_FIELD_ORDER）")
    return json.dumps(
        [_hash_field(fields[name]) for name in LEAF_FIELD_ORDER],
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")


def leaf_digest_from_body(body: bytes) -> bytes:
    """叶摘要 = SHA-256(LEAF_PREFIX ‖ 整行规范化字节)。"""
    return hashlib.sha256(LEAF_PREFIX + body).digest()


def leaf_digest(fields: Mapping[str, Any]) -> bytes:
    return leaf_digest_from_body(canonical_leaf_body(fields))


def node_digest(left: bytes, right: bytes) -> bytes:
    """内部节点 = SHA-256(NODE_PREFIX ‖ 左 ‖ 右)；前缀与叶不同 ⇒ 拼接攻击不成立。"""
    if len(left) != 32 or len(right) != 32:
        raise ValueError("节点输入必须是 32 字节摘要（叶/节点混传是编码 bug，不是脏数据）")
    return hashlib.sha256(NODE_PREFIX + left + right).digest()


def merkle_root(digests: Sequence[bytes]) -> bytes:
    """RFC-6962 风格折叠：n==1 返回该叶；否则分裂点取小于 n 的最大 2 的幂。

    递归深度 ≤ log2(n)+1，对百万级事件也只是一条浅递归，不需要迭代版。
    空序列返回 EMPTY_ROOT（有定义，见模块 docstring 第 3 点的反面论证）。
    """
    if not digests:
        return EMPTY_ROOT
    for d in digests:
        if len(d) != 32:
            raise ValueError("叶摘要必须是 32 字节（SHA-256），混传 hex 字符串是编码 bug")
    n = len(digests)
    if n == 1:
        return digests[0]
    k = 1 << (n.bit_length() - 1)  # 小于 n 的最大 2 的幂（n 恰为 2 的幂时 k==n/2）
    if k == n:
        k >>= 1
    return node_digest(merkle_root(digests[:k]), merkle_root(digests[k:]))


def merkle_root_hex(digests: Sequence[bytes]) -> str:
    return merkle_root(digests).hex()


def ordered_leaf_digests(events: Iterable[Any]) -> list[bytes]:
    """行集合 → 按 seq 升序的叶摘要；重复/非升序都拒绝（AnchorLeafOrderError）。

    "重复的 seq"为什么必须显式挡（简报 §2.1）：`_prev_hash_for` 按 `seq-1` 取前驱，
    链的真值形状里不可能有重复号；一份"读起来有重复号"的库只能是被人为摆出来的，
    它的折叠没有任何可复核含义——宁可拒绝锚，不能锚一个假的"可信起点"。
    """
    rows = list(events)
    seqs = [int(r["seq"]) for r in (event_to_fields(e) for e in rows)]
    for prev_seq, cur_seq in zip(seqs, seqs[1:], strict=False):
        if cur_seq == prev_seq:
            raise AnchorLeafOrderError(f"重复的 seq={cur_seq}：链号由 next_event_seq 单调分配，库里不该出现两次")
        if cur_seq < prev_seq:
            raise AnchorLeafOrderError(f"seq 非升序：{prev_seq} 之后出现 {cur_seq}（输入必须先按 seq 升序排好）")
    return [leaf_digest(f) for f in (event_to_fields(e) for e in rows)]


def tree_root_from_events(events: Iterable[Any]) -> tuple[int, bytes]:
    """一步到底：返回 (覆盖条数, Merkle root)。锚点与核验器都走这同一个函数。"""
    digests = ordered_leaf_digests(events)
    return len(digests), merkle_root(digests)


__all__ = [
    "EMPTY_ROOT",
    "EMPTY_ROOT_LABEL",
    "LEAF_FIELD_ORDER",
    "LEAF_PREFIX",
    "NODE_PREFIX",
    "AnchorLeafOrderError",
    "canonical_leaf_body",
    "event_to_fields",
    "leaf_digest",
    "leaf_digest_from_body",
    "merkle_root",
    "merkle_root_hex",
    "node_digest",
    "ordered_leaf_digests",
    "tree_root_from_events",
]
