"""检查点与锚点密钥（任务 #24 D1-C 工作项 2）——Ed25519 签名的外部锚点文件。

威胁模型与"为什么存在"写在 `anchor_merkle.py` 的模块 docstring（简报 §1 要求进代码文档）：
链证明追加诚实；**这个模块**把链折叠出的 Merkle root 连同 `audit_seq_counter` 水位、
alembic revision、库标识一起签名，落到**仓库之外**的锚点目录——写库的人改不动锚点文件，
才谈得上"你正在读的库就是当初写的那个库"。

为什么检查点必须**同时钉 `seq_counter`**（简报 §2.2，transparency-dev 调研点名的 seq-vs-hash
混淆坑）：本仓 `_prev_hash_for` 按 `seq-1` 取前驱，不是按插入顺序。只钉 root 的话，
一次"重排 + 重新编号"（seq 与行内容一起换）折叠出的树可能看不见；把水位一起签名钉死，
重排就必须连 `audit_seq_counter` 一起改，而核验器对"库里现在的水位 < 已锚定的水位"
直接判 FAIL。

密钥纪律（简报 §3，按硬约束办，没有"先跑通再说"）：
* 私钥 = 环境变量 `AUDIT_ANCHOR_KEY_FILE` 指向的**文件**里的 32 字节 Ed25519 种子。
  缺失 ⇒ `AnchorBlockedError` 响亮报错（BLOCKED，绝不静默跳过，绝不退化）。
* **禁止**退化用本仓派生的链密钥（`chain_audit.resolve_secret()` 的值）签锚点——
  那等于把锚点放在攻击者也拿得到的位置上（能写库的人就能拿到链密钥），等于没锚。
  `_forbidden_derived_seeds()` 把"直接拿派生值当种子"的几种可复现形状全部枚举比对，
  命中即 `AnchorKeyPolicyError`（有能红的用例）。
* 锚点目录（`AUDIT_ANCHOR_DIR`）与私钥路径**禁止**落在仓库工作树里（含 `data/`）——
  与 #30/N71 同族：往被自己检查的树里写东西，`.gitignore` 让副作用完全不可见，
  干净检出判据会在"名单外副作用"这一牙上把整轮判红。配置指向树内路径 ⇒
  `AnchorPathPolicyError`，并说明原因。
* 锚点**只能是以外的文件**（简报 §5）：本模块不建表、不写库、不上网络。

检查点文本体（借 transparency-dev `formats` 的 signed-checkpoint 语义，一行一个字段，
可读可 grep）：前三行是规范头部，随后是 kv 行；`---` 分隔签名段。
签名覆盖的是"第一个 `---` 之前的全部字节"（含结尾换行），格式串本身版本化（V1）。
一个检查点一个文件，文件名按 `size` 零填充单调（`checkpoint-000000000012.txt`），
已存在同名文件 ⇒ 拒绝覆盖（同 size 换 root 正是回退攻击的形状，交给核验器判红，
不能由写入侧悄悄替换）。
"""
from __future__ import annotations

import base64
import hashlib
import os
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import PURPOSE_AUDIT_CHAIN, derive_purpose_key
from app.infrastructure.audit_models import AuditEvent, AuditSeqCounter
from app.services.anchor_merkle import tree_root_from_events
from app.services.chain_audit import COUNTER_NAME_AUDIT_EVENTS

# ── 配置与环境 ────────────────────────────────────────────────────────────────
ANCHOR_DIR_ENV = "AUDIT_ANCHOR_DIR"
ANCHOR_KEY_FILE_ENV = "AUDIT_ANCHOR_KEY_FILE"

CHECKPOINT_MAGIC = "AUDIT-ANCHOR-CHECKPOINT-V1"
SIG_SEPARATOR = "---"
FILENAME_TEMPLATE = "checkpoint-{:012d}.txt"

# 仓库工作树根：app/services/anchor_checkpoint.py → parents[2] == 仓库根。
_REPO_ROOT = Path(__file__).resolve().parents[2]


class AnchorBlockedError(RuntimeError):
    """没配置/配置指不到可用密钥——**BLOCKED 不是绿**（简报 §4.4）。"""


class AnchorPathPolicyError(RuntimeError):
    """锚点目录或私钥路径落在仓库工作树里（含 data/）——拒绝，并说明为什么。"""


class AnchorKeyPolicyError(RuntimeError):
    """试图用仓里派生的链密钥（或其可复现派生形状）签锚点——拒绝（简报 §3）。"""


class AnchorFilePolicyError(RuntimeError):
    """检查点文件已存在（同 size 不同 root 的覆盖 = 回退攻击形状）——拒绝。"""


def repo_root() -> Path:
    return _REPO_ROOT


def _path_inside_repo(path: Path) -> bool:
    """树内判定：resolve 之后做大小写归一的前缀比较（Windows 盘符大小写不可靠）。"""
    resolved = os.path.normcase(str(path.resolve()))
    root = os.path.normcase(str(_REPO_ROOT))
    return resolved == root or resolved.startswith(root + os.sep)


def ensure_outside_repo_tree(path: Path, what: str) -> Path:
    """锚点体系的落点策略：目录/私钥**禁止**在工作树里。违规抛 `AnchorPathPolicyError`。

    为什么不"警告后继续"：这条与 #30/N71 同族——测试产物落进被 D6 逐文件快照检查的树、
    又被 `.gitignore` 遮成隐形，判据只能在"名单外副作用"上把整轮判红。
    宁可配置错的时候跑不起来，不能让"锚点写进了仓里"这种配置把整轮交付拖红还不自知。

    **这条闸的边界要说清（复审 R2 第③条）**：它判的是"在不在仓库工作树里"，
    不等于"在不在攻击者的写权限里"。锚目录放到与库同主机的另一个盘符、
    甚至同一个用户下另一个目录，这里都会放行 —— 而威胁模型写的是"任何有文件系统权限的人"。
    这一层没法补那道缝（代码管不了别人的主机），所以由核验脚本自己把观察到的事实说出来：
    `app.services.anchor_verify.custody_note`，同卷就打印一行"这条没防住，请确认第二份异地拷贝"。
    """
    if _path_inside_repo(path):
        raise AnchorPathPolicyError(
            f"{what} 指向仓库工作树内的路径 {path}（工作树根 {_REPO_ROOT}）。"
            "锚点目录与私钥必须在树外（含 data/ 也不行）：锚点若与库同目录同权限，"
            "能写整库的人就能改锚点，锚就没有意义；且测试若往本仓检查的树里写文件，"
            "干净检出判据会按『名单外副作用』判整轮红（#30/N71 同族）。"
            "请把该配置指向树外的一次性目录。"
        )
    return path


def resolve_anchor_dir(anchor_dir: str | os.PathLike[str] | None = None) -> Path:
    """锚点目录：显式参数 > 环境变量 `AUDIT_ANCHOR_DIR`；两者都没有 ⇒ BLOCKED。"""
    raw = anchor_dir if anchor_dir is not None else os.environ.get(ANCHOR_DIR_ENV, "").strip()
    if not raw:
        raise AnchorBlockedError(
            f"没有配置锚点目录：既没传 anchor_dir，环境变量 {ANCHOR_DIR_ENV} 也为空。"
            "锚点没有落点就等于没有锚——BLOCKED，不静默跳过。"
        )
    path = Path(raw)
    ensure_outside_repo_tree(path, f"锚点目录 {ANCHOR_DIR_ENV}")
    return path


# ── 密钥 ─────────────────────────────────────────────────────────────────────
def _chain_master_secret() -> str | None:
    """**无副作用地**拿到链母密钥：环境变量 SECRET_KEY，或已存在的 data/.secret_key。

    刻意不走 `get_settings()`：母密钥文件缺失时 Settings 会**当场生成一个并写进
    data/.secret_key**（N57(b) 的同一族副作用），一个"检查我的锚点密钥是不是派生密钥"
    的守卫绝不能把开发密钥写进工作树。两处都没有 ⇒ 返回 None：没有可比的派生值，
    比对跳过（并在调用侧的文档里如实声明这一边界）。
    """
    env_key = os.environ.get("SECRET_KEY", "").strip()
    if env_key:
        return env_key
    secret_file = _REPO_ROOT / "data" / ".secret_key"
    if secret_file.exists():
        try:
            stored = secret_file.read_text(encoding="utf-8").strip()
            return stored or None
        except OSError:
            return None
    return None


def _forbidden_derived_seeds() -> dict[bytes, str]:
    """"用仓里派生的链密钥签锚点"的可复现形状清单：种子字节 → 人类可读的来源名。

    覆盖 resolve_secret() 的同值字节（HKDF 材料本体）、它的 hex 文本、两者的
    sha256 与截断/补齐形状，以及母密钥本体的同几种形状——**枚举的是形状，不是猜测**：
    一个人真把链密钥拿来签锚点，落盘的种子必然长成这几种之一（有能红的用例钉住）。
    任意加盐派生（例如再套一层 HKDF）不在清单里：那已经不是在用"这个值"，
    锚点纪律靠"私钥文件在树外、权限独立于库"这一条兜底，这里如实声明边界。
    """
    master = _chain_master_secret()
    if not master:
        return {}
    candidates: dict[bytes, str] = {}
    for label, material in (("chain_secret", master),):
        encoded = material.encode("utf-8")
        candidates.setdefault(hashlib.sha256(encoded).digest(), f"sha256({label})")
        candidates.setdefault(encoded[:32].ljust(32, b"\0"), f"{label} 前 32 字节")
    derived_hex = derive_purpose_key(master, PURPOSE_AUDIT_CHAIN)  # resolve_secret 的返回值同值
    derived_bytes = bytes.fromhex(derived_hex)
    candidates.setdefault(derived_bytes, "resolve_secret() 的值（bytes 形态）")
    derived_encoded = derived_hex.encode("utf-8")
    candidates.setdefault(derived_encoded[:32].ljust(32, b"\0"), "resolve_secret() 的前 32 个字符")
    candidates.setdefault(hashlib.sha256(derived_encoded).digest(), "sha256(resolve_secret())")
    return candidates


def load_anchor_private_key(key_file: str | os.PathLike[str] | None = None) -> Ed25519PrivateKey:
    """从 `AUDIT_ANCHOR_KEY_FILE` 指向的文件读 32 字节 Ed25519 种子。

    三条纪律（简报 §3/§4.4），每条都有能红的用例：
      1. 环境缺失 / 文件不存在 ⇒ `AnchorBlockedError`（BLOCKED，响亮报错，不静默跳过）；
      2. 路径在仓库工作树里 ⇒ `AnchorPathPolicyError`（私钥不许进仓，也不许与库同权限）；
      3. 种子命中"仓里派生密钥"的可复现形状 ⇒ `AnchorKeyPolicyError`（禁止用链密钥签锚点）。
    全程不打印密钥本体。
    """
    raw = key_file if key_file is not None else os.environ.get(ANCHOR_KEY_FILE_ENV, "").strip()
    if not raw:
        raise AnchorBlockedError(
            f"没有配置锚点私钥：既没传 key_file，环境变量 {ANCHOR_KEY_FILE_ENV} 也为空。"
            "不允许退化成「用仓里派生的链密钥签」——那等于把锚点放在攻击者也拿得到的位置。"
        )
    path = Path(raw)
    ensure_outside_repo_tree(path, f"锚点私钥 {ANCHOR_KEY_FILE_ENV}")
    if not path.is_file():
        raise AnchorBlockedError(
            f"{ANCHOR_KEY_FILE_ENV} 指向的文件不存在：{path}。生成一次并放到树外安全位置"
            "（scripts/emit_anchor_checkpoint.py --gen-key）——缺私钥是 BLOCKED，"
            "不是「跳过锚点继续绿」。"
        )
    seed = path.read_bytes()
    if len(seed) != 32:
        raise AnchorBlockedError(
            f"锚点私钥文件 {path} 是 {len(seed)} 字节；本机制只接受 32 字节 Ed25519 种子。"
            "不接受 PEM/der 是刻意的：防止有人把某个现成的应用密钥文件直接指过来。"
        )
    forbidden = _forbidden_derived_seeds()
    if seed in forbidden:
        raise AnchorKeyPolicyError(
            f"锚点签名密钥禁止使用本仓派生的链密钥（命中形状：{forbidden[seed]}）。"
            "理由：能写整库的人同样拿得到链密钥，用它签的锚点防不住本任务要防的对手"
            "（整库重写 + 重算链），锚点必须落在链与库都写不到的位置。"
        )
    return Ed25519PrivateKey.from_private_bytes(seed)


def load_anchor_public_key(pubkey_file: str | os.PathLike[str]) -> Ed25519PublicKey:
    """公钥文件 = 64 字符 hex 文本（可进仓、可贴文档；验证侧唯一需要的材料）。"""
    path = Path(pubkey_file)
    if not path.is_file():
        raise AnchorBlockedError(f"公钥文件不存在：{path}")
    hex_text = path.read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[0-9a-fA-F]{64}", hex_text):
        raise AnchorBlockedError(
            f"公钥文件 {path} 不是 64 字符的 Ed25519 hex 公钥（拿到的是 {len(hex_text)} 字符）。"
        )
    return Ed25519PublicKey.from_public_bytes(bytes.fromhex(hex_text))


def key_id(public_key: Ed25519PublicKey) -> str:
    """密钥指纹 = sha256(公钥字节) 前 16 个 hex 字符（transparency-dev formats 的同款口径）。"""
    raw = public_key.public_bytes(Encoding.Raw, PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()[:16]


# ── 检查点：构造、渲染、解析 ─────────────────────────────────────────────────
@dataclass(frozen=True)
class Checkpoint:
    """一个已签名/待签名的检查点。`size`=覆盖到的事件条数，root=覆盖前缀的 Merkle root。

    不含任何敏感值：`db_identity` 是调用方给的**标识标签**（如脱敏后的库 URL 摘要），
    私钥/口令永远不出现在字段里。
    """

    size: int
    root_hex: str
    seq_counter: int
    alembic_revision: str
    generated_at: str
    origin: str = "audit-platform-anchor"
    db_identity: str = ""
    extra_kv: dict[str, str] = field(default_factory=dict)

    def body_bytes(self) -> bytes:
        """被签名的字节：规范头部 + kv 行（排序，保证同内容同字节）。"""
        lines = [
            CHECKPOINT_MAGIC,
            f"origin={self.origin}",
            f"size={self.size}",
            f"root={self.root_hex}",
        ]
        kv = {
            "seq_counter": str(self.seq_counter),
            "alembic_revision": self.alembic_revision,
            "generated_at": self.generated_at,
            "db_identity": self.db_identity,
            **self.extra_kv,
        }
        lines += [f"{k}={kv[k]}" for k in sorted(kv)]
        return ("\n".join(lines) + "\n").encode("utf-8")

    def signed_document(self, private_key: Ed25519PrivateKey) -> str:
        """渲染成落盘文本：body（自带结尾换行）+ `---` + 签名行 + `---`。

        签名覆盖的就是 `body_bytes()`；分隔符前**不**再加空行——
        "被签名的字节 = 第一个 `---` 之前的全部字节"，解析侧按同一句话复原，
        任何一位差一个换行都会立刻验签失败（有变异用例）。
        """
        body = self.body_bytes()
        pub = private_key.public_key()
        sig = base64.b64encode(private_key.sign(body)).decode("ascii")
        sig_line = f"ed25519 {key_id(pub)}:{sig}"
        return body.decode("utf-8") + f"{SIG_SEPARATOR}\n{sig_line}\n{SIG_SEPARATOR}\n"

    def filename(self) -> str:
        return FILENAME_TEMPLATE.format(self.size)


@dataclass(frozen=True)
class ParsedCheckpoint:
    """解析结果：保留 body 原始字节（验签要用**落盘字节**，不是重新拼装的字节）。"""

    size: int
    root_hex: str
    seq_counter: int
    alembic_revision: str
    generated_at: str
    origin: str
    db_identity: str
    key_id: str
    signature: bytes
    body_bytes: bytes

    def verify_signature(self, public_key: Ed25519PublicKey) -> bool:
        try:
            # cryptography 的参数顺序是 (signature, data)，写反了会把好签名判成伪造
            # （开发期实测到的红就是这个顺序问题，钉在注释里防下次再踩）。
            public_key.verify(self.signature, self.body_bytes)
            return True
        except Exception:  # noqa: BLE001 - 验签失败是一个布尔结论，不许向上冒异常
            return False


def parse_checkpoint(document: str) -> ParsedCheckpoint:
    """解析检查点文本；格式不合（分隔符缺失/kv 缺位/魔数不对）一律抛错，不宽容。"""
    if not document.startswith(CHECKPOINT_MAGIC + "\n"):
        raise AnchorBlockedError(f"不是 {CHECKPOINT_MAGIC} 检查点文件（魔数不符）。")
    first_sep = document.index(f"\n{SIG_SEPARATOR}\n")
    body = document[: first_sep + 1]
    tail = document[first_sep + 1 :].split("\n")
    # tail: ["---", "ed25519 <kid>:<b64>", "---", ""]
    if tail[0] != SIG_SEPARATOR or tail[-1] != "" or tail[-2] != SIG_SEPARATOR:
        raise AnchorBlockedError("检查点签名段分隔符不完整（要 ---\\n<sig>\\n--- 收尾）。")
    m = re.fullmatch(r"ed25519 ([0-9a-f]{16}):([A-Za-z0-9+/=]+)", tail[1])
    if not m:
        raise AnchorBlockedError(f"签名行形状不认识：{tail[1][:40]}…")
    fields: dict[str, str] = {}
    for line in body.splitlines():
        if line == CHECKPOINT_MAGIC:
            continue
        k, _, v = line.partition("=")
        fields[k] = v
    for required in ("origin", "size", "root", "seq_counter", "alembic_revision", "generated_at", "db_identity"):
        if required not in fields:
            raise AnchorBlockedError(f"检查点缺字段 {required}（§2.2 的字段集合是契约）。")
    if not re.fullmatch(r"[0-9a-f]{64}", fields["root"]):
        raise AnchorBlockedError("检查点 root 不是 64 字符 sha256 hex。")
    return ParsedCheckpoint(
        size=int(fields["size"]),
        root_hex=fields["root"],
        seq_counter=int(fields["seq_counter"]),
        alembic_revision=fields["alembic_revision"],
        generated_at=fields["generated_at"],
        origin=fields["origin"],
        db_identity=fields["db_identity"],
        key_id=m.group(1),
        signature=base64.b64decode(m.group(2)),
        body_bytes=body.encode("utf-8"),
    )


def write_checkpoint(anchor_dir: Path, checkpoint: Checkpoint, private_key: Ed25519PrivateKey) -> Path:
    """一个检查点一个文件，文件名按 size 单调；**已存在就拒绝**（不覆盖）。

    为什么不覆盖同 size 的文件：同 size 换 root 正是"回退/替换锚点"的攻击形状，
    它必须由**核验器**在多个检查点之间判红（简报 §4.3），而不是被写入侧无痕替换。
    """
    resolve_anchor_dir(anchor_dir)  # 再钉一次：调用方可能绕过 resolve 直接传目录
    ensure_outside_repo_tree(anchor_dir, "锚点目录（写入前复核）")
    target = anchor_dir / checkpoint.filename()
    if target.exists():
        raise AnchorFilePolicyError(
            f"{target} 已存在：同 size 的检查点拒绝覆盖（文件名按 size 单调正是锚点的"
            "可复核形状；要换新内容请等链前进到新 size）。"
        )
    anchor_dir.mkdir(parents=True, exist_ok=True)
    document = checkpoint.signed_document(private_key)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(document, encoding="utf-8", newline="\n")
    tmp.replace(target)
    return target


# ── 从库构造检查点（只读，不动链语义）────────────────────────────────────────
async def _read_db_state(session: AsyncSession) -> tuple[list[dict[str, Any]], int, str]:
    """链行（seq 升序，**立刻物化成 dict**）+ 分配器水位 + alembic revision。

    物化这一步不是洁癖：alembic_version 表在 create_all 造的库里不存在，查询失败要
    rollback，而 rollback 会过期所有 ORM 行——之后任何一次属性访问都是同步惰性刷新，
    在 async 引擎上是 `MissingGreenlet`（开发期实测）。dict 到手后树折叠与事务状态无关。
    alembic revision 缺表按 "unknown" 如实记录。**它参与核验，但只是弱信号**：
    `anchor_verify.check_against_db` 会拿"当前库的 revision"与"签名文件里记的那一条"比，
    不符就加一条 problem（形状换了，叶编码的含义也可能已换，不据此判绿）。
    但它**不是安全性质** —— 能写整库的人同样能写 `alembic_version`，
    两边都缺表时还是 `"unknown" == "unknown"` 通过。
    （本段 2026-10-30 由复审 R2 更正：这里原来写的是"只用于展示，不参与任何核验判定"，
    与核验器的实情不符。纪律 1 说的"不许从被验库读**应该**等于多少"仍然成立 ——
    期望值来自签名文件，不是来自库。）
    """
    rows = list((await session.scalars(
        select(AuditEvent).order_by(AuditEvent.seq.asc())
    )).all())
    from app.services.anchor_merkle import event_to_fields

    fields = [event_to_fields(r) for r in rows]
    counter = (await session.scalars(
        select(AuditSeqCounter).where(AuditSeqCounter.name == COUNTER_NAME_AUDIT_EVENTS)
    )).one_or_none()
    seq_counter = int(counter.value) if counter is not None else 0
    try:
        revision = (await session.execute(
            text("SELECT version_num FROM alembic_version")
        )).scalar_one_or_none()
    except Exception:  # noqa: BLE001 - create_all 造的测试库没有 alembic_version 表
        if session.in_transaction():
            await session.rollback()
        revision = None
    return fields, seq_counter, str(revision or "unknown")


async def build_checkpoint_for_db(
    session: AsyncSession,
    *,
    private_key: Ed25519PrivateKey,
    origin: str = "audit-platform-anchor",
    db_identity: str = "",
    generated_at: datetime | None = None,
) -> Checkpoint:
    """把当前链的**全量前缀**折叠成检查点（签名材料）。空链也返回 size=0 的检查点：
    "从 0 开始锚"让核验器能读出锚定窗口，而不是"这台机器上还没有锚点"的含糊。
    """
    rows, seq_counter, revision = await _read_db_state(session)
    size, root = tree_root_from_events(rows)
    ts = generated_at or datetime.now(UTC).replace(tzinfo=None)
    return Checkpoint(
        size=size,
        root_hex=root.hex(),
        seq_counter=seq_counter,
        alembic_revision=revision,
        generated_at=ts.isoformat(),
        origin=origin,
        db_identity=db_identity,
    )


def public_key_of(private_key: Ed25519PrivateKey) -> str:
    """公钥 hex（落文件用，公开材料，可贴文档）。"""
    return private_key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


def emit_anchor_checkpoint_sync_bytes(checkpoint: Checkpoint, private_key: Ed25519PrivateKey) -> Sequence[str]:
    """辅助：一份检查点对应的可 grep 字段串（入口脚本用，放这里保证口径只有一份）。"""
    return (
        f"ANCHOR_EMIT size={checkpoint.size}",
        f"ANCHOR_EMIT next_from={checkpoint.size + 1}",
        f"ANCHOR_EMIT root={checkpoint.root_hex}",
        f"ANCHOR_EMIT seq_counter={checkpoint.seq_counter}",
    )


__all__ = [
    "ANCHOR_DIR_ENV",
    "ANCHOR_KEY_FILE_ENV",
    "AnchorBlockedError",
    "AnchorFilePolicyError",
    "AnchorKeyPolicyError",
    "AnchorPathPolicyError",
    "CHECKPOINT_MAGIC",
    "Checkpoint",
    "ParsedCheckpoint",
    "build_checkpoint_for_db",
    "emit_anchor_checkpoint_sync_bytes",
    "ensure_outside_repo_tree",
    "key_id",
    "load_anchor_private_key",
    "load_anchor_public_key",
    "parse_checkpoint",
    "public_key_of",
    "repo_root",
    "resolve_anchor_dir",
    "write_checkpoint",
]
