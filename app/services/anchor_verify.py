"""独立核验器纯函数层（任务 #24 D1-C 工作项 3）。

为什么这层**不碰数据库、不碰磁盘**：核验器要能在毫秒级被证明"能红"。
IO 留给 `scripts/verify_chain_anchor.py`，这里只吃已经读好的数据
（检查点文本、按 seq 升序的叶、库内事件条数、`audit_seq_counter` 的值、alembic revision）。

它证明的与 `verify_chain` 不同（口径写死在这里，防止以后混用）：
    `verify_chain`  ⇒ "追加诚实"，需要 HMAC 密钥，因此必须信任被审的那台机器；
    本模块        ⇒ "没被整体重写"，只需要锚点**公钥**，第三方拿着签名文件就能复核。

三条纪律（都有对应用例，见 tests/test_anchor_verify.py）：
  1. **root 只能来自签名文件**：本模块从不接受"库里算出来的 root 应当是多少"这种输入 ——
     那等于让被验对象自己交出期望值（循环验证）。
  2. **空人口不是绿**：锚点目录不存在 / 一个检查点也没有 ⇒ `AnchorVerifyBlockedError`，
     不是 `ok=True`（D6 判据已经抓过两次"收集数被搞没了照样绿"）。
  3. **单调性**：给定检查点集合里 size 必须严格递增；**同 size 不同 root** 也必须红 ——
     "只信最新那一个"正是 witness 设计存在的全部理由（回退/重放用同一个 size 冒充）。
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any

from app.services.anchor_checkpoint import ParsedCheckpoint
from app.services.anchor_merkle import tree_root_from_events

_SIZE_FROM_NAME = re.compile(r"^checkpoint-(\d{12})\.txt$")


class AnchorVerifyBlockedError(RuntimeError):
    """没法核验（缺目录 / 零检查点 / 缺公钥 / 签名密钥不认识）。BLOCKED ≠ 通过。"""


class AnchorVerifyFailedError(RuntimeError):
    """核验判定为**红**：签名不符、root 不符、size 与库不符、单调性破了。"""


@dataclass(frozen=True)
class CheckpointRecord:
    """一个检查点文件 + 它的核验结果（签名对不对，在这里就定下来）。"""

    name: str
    parsed: ParsedCheckpoint
    signature_ok: bool

    @property
    def size(self) -> int:
        return self.parsed.size

    @property
    def root_hex(self) -> str:
        return self.parsed.root_hex


def size_from_filename(name: str) -> int | None:
    """从 `checkpoint-000000000123.txt` 取 size；名字不合模板返回 None（不猜）。"""
    m = _SIZE_FROM_NAME.match(name)
    return int(m.group(1)) if m else None


def load_records(
    documents: dict[str, str],
    verify_signature: Any,
) -> list[CheckpointRecord]:
    """把 `{文件名: 文本}` 解析成记录；每个文件都要过解析 + 验签。

    `verify_signature(parsed) -> bool` 由调用方给（它才拿着公钥），这样这层不需要密码学依赖。
    解析失败**直接抛**：一个坏检查点不许被静默跳过（那会让"人口"变小而判据照样绿）。
    """
    if not documents:
        raise AnchorVerifyBlockedError(
            "没有任何检查点文件可核 —— 这不是『链是干净的』，这是『没有锚可核』。"
        )
    records: list[CheckpointRecord] = []
    for name in sorted(documents):
        parsed = parse_or_raise(name, documents[name])
        records.append(CheckpointRecord(name=name, parsed=parsed, signature_ok=verify_signature(parsed)))
    return records


def parse_or_raise(name: str, document: str) -> ParsedCheckpoint:
    from app.services.anchor_checkpoint import parse_checkpoint

    try:
        return parse_checkpoint(document)
    except Exception as exc:  # noqa: BLE001 - 换成"哪个文件坏了"的可读成因
        raise AnchorVerifyFailedError(f"检查点文件 {name} 解析失败：{exc}") from exc


@dataclass
class Verdict:
    ok: bool
    blocked: bool = False
    frontier_size: int | None = None
    db_event_count: int | None = None
    unanchored_tail: int = 0
    problems: list[str] = field(default_factory=list)

    def add(self, problem: str) -> None:
        self.problems.append(problem)
        self.ok = False

    @property
    def fully_anchored(self) -> bool:
        """前沿是否已经把库里的每一行都盖住（只看覆盖，不看判定红不红）。

        这条是复审 R2 逼出来的：`check_against_db` 只对**前沿那一段前缀**重算 root，
        链尾从来没被核过。以前 CLI 只看 `verdict.ok`，于是"删掉最新一个检查点 + 改写链尾"
        这种**不需要私钥**的手法能拿到一行「相符」和 rc=0。
        """
        return self.frontier_size is not None and self.unanchored_tail == 0


STATUS_BLOCKED = "blocked"
STATUS_FAIL = "fail"
STATUS_OK = "ok"


def tail_verdict(verdict: Verdict, *, max_unanchored_tail: int | None = None) -> tuple[str, str]:
    """把判定映射成 `(状态, 结论行)`。纯函数 —— CLI 只管 IO，判决逻辑不许散在脚本里。

    状态是 `"ok" | "fail" | "blocked"`，退出码由调用方决定（脚本那边有 `EXIT_*` 常量）。
    关键约束：**`ok` 不再等于「相符」**。链尾未锚定时结论行必须自己说清楚看不见什么，
    因为那段时间里的行既没进任何 root，也没被任何签名文件覆盖。
    `max_unanchored_tail` 是给运维的策略闸：越过它就判 `fail`（默认 None = 不设限，
    不改变现有部署的退出码）。
    """
    if verdict.blocked:
        return STATUS_BLOCKED, "BLOCKED —— 没有锚可核（不是绿）"
    if not verdict.ok:
        return STATUS_FAIL, "红 —— 库与已锚签名不符（见上面的问题行）"
    tail = verdict.unanchored_tail
    if tail > 0:
        if max_unanchored_tail is not None and tail > max_unanchored_tail:
            return (
                STATUS_FAIL,
                f"红 —— 链尾 {tail} 条未锚定，超过策略上限 {max_unanchored_tail} 条"
                "（这段时间的改写没有任何签名文件能证明它没发生）",
            )
        return (
            STATUS_OK,
            f"前缀相符 —— 已锚定的 root/size/counter/revision 与当前库逐条对得上；"
            f"但链尾 {tail} 条尚未锚定，那一段时间的篡改本工具看不见",
        )
    return STATUS_OK, "相符 —— 已锚定的 root/size/counter/revision 与当前库逐条对得上，链尾已全部锚定"


def custody_note(anchor_dir: str, database_url: str) -> str | None:
    """说清"带外"到底做到了哪一步 —— 复审 R2 的第③条。不改判定、不改退出码，只多说一句。

    代码能强制的只有"锚点不许落在仓库工作树里"（`anchor_checkpoint.ensure_outside_repo_tree`），
    而威胁模型写的是"任何有文件系统权限的人"（`anchor_merkle.py` 顶部）。
    这两者之间有一道**在这台机器上补不上**的缝：锚目录与库同主机同凭据域时，
    能写库的人也能写锚点，还能把最新那个检查点删掉 —— 本工具看不出来。
    所以这里不装作"已经防住"，而是把观察到的事实报出来，让运维自己确认有没有第二份拷贝。

    返回 None 表示"看不出问题"（不同卷）；纯字符串/路径算术，不碰网络也不碰磁盘。
    """
    url = (database_url or "").strip()
    anchor_abs = os.path.abspath(anchor_dir) if anchor_dir else ""
    marker = ":///"
    if url.lower().startswith("sqlite") and marker in url:
        db_path = url.split(marker, 1)[1].split("?")[0]
        if not db_path:
            return (
                "无法从连接串里认出库的位置 —— 带外托管是否成立无从判断，"
                "请人工确认检查点有第二份异地拷贝"
            )
        db_abs = os.path.abspath(db_path)
        db_drive = os.path.normcase(os.path.splitdrive(db_abs)[0])
        anchor_drive = os.path.normcase(os.path.splitdrive(anchor_abs)[0]) if anchor_abs else ""
        if db_drive and db_drive == anchor_drive:
            return (
                f"锚点目录与库在**同一卷**（{db_drive}）：能写整库的人大概率也能写这里，"
                "删掉最新那个检查点这一步本工具看不见。带外的真正要求是不同主机或不同凭据域，"
                "外加检查点的第二份异地拷贝 —— 请确认，别把这条当已解决。"
            )
        return None
    if url:
        return (
            "连接串不是 SQLite 文件路径，判断不了锚点与库是否同域（要看数据库主机）——"
            "请确认检查点有第二份异地拷贝，且签名私钥不在库所在主机上"
        )
    return "DATABASE_URL 是空的 —— 连库在哪都不知道，带外托管更无从谈起"


def check_signatures(records: list[CheckpointRecord], verdict: Verdict) -> None:
    for rec in records:
        if not rec.signature_ok:
            verdict.add(f"{rec.name}: 签名与本仓公钥不符（kid={rec.parsed.key_id}）—— 文件被换过或密钥不对")


def check_monotonicity(records: list[CheckpointRecord], verdict: Verdict) -> None:
    """size 严格递增，且同 size 只能有一个 root。

    比的是**按 size 排序后**的序列：文件名里的 size 与 body 里的 size 也必须一致，
    否则"改名重放"就能绕过单调性检查。
    """
    by_size: dict[int, set[str]] = {}
    for rec in sorted(records, key=lambda r: r.size):
        m = size_from_filename(rec.name)
        if m is None:
            verdict.add(f"{rec.name}: 文件名不是 checkpoint-<12位>.txt 模板，拒绝把它算进锚点集合")
        elif m != rec.size:
            verdict.add(f"{rec.name}: 文件名 size={m} 与体内 size={rec.size} 不符（改名重放的形状）")
        by_size.setdefault(rec.size, set()).add(rec.root_hex)
    for size, roots in sorted(by_size.items()):
        if len(roots) > 1:
            verdict.add(
                f"同一个 size={size} 出现了 {len(roots)} 个不同的 root（{sorted(roots)[:2]}…）—— "
                "锚点历史被分叉了：要么有人重写后另签了一份，要么两份来自不同的库"
            )
    sizes = sorted(by_size)
    if len(sizes) != len(records):
        # 同 size 多份已经逐条报过，这里只补"集合本身不完整"的事实
        verdict.add(f"检查点集合有 {len(records)} 个文件但只有 {len(sizes)} 个不同 size —— 见上面的分叉项")


def check_against_db(
    records: list[CheckpointRecord],
    verdict: Verdict,
    *,
    db_event_count: int,
    db_seq_counter: int,
    db_alembic_revision: str,
    leaf_rows_by_seq: list[dict[str, Any]],
) -> None:
    """把最大 size 的那个检查点当"锚点前沿"，与库逐条对。

    比较对象只有三件：条数、`audit_seq_counter` 的值、用**库里现在的行**重算出的 root。
    期望值全部来自签名文件（纪律 1）。
    """
    frontier = max((r for r in records if r.signature_ok), key=lambda r: r.size, default=None)
    if frontier is None:
        verdict.add("没有一个检查点验签通过 —— 无法确定锚点前沿")
        return
    verdict.frontier_size = frontier.size
    verdict.db_event_count = db_event_count

    if db_event_count < frontier.size:
        verdict.add(
            f"库里只有 {db_event_count} 条事件，但已锚定到 size={frontier.size} —— "
            f"链尾被截掉了 {frontier.size - db_event_count} 条（重算链也造不出已签的 root）"
        )
        return

    verdict.unanchored_tail = db_event_count - frontier.size
    prefix = leaf_rows_by_seq[: frontier.size]
    if len(prefix) != frontier.size:
        verdict.add(f"取前缀失败：要 {frontier.size} 行，实际给了 {len(prefix)} 行（顺序或人口不成立）")
        return
    recomputed_size, recomputed_root = tree_root_from_events(prefix)
    if recomputed_size != frontier.size:
        verdict.add(f"重算覆盖数={recomputed_size} 与已锚 size={frontier.size} 不符（前缀取错了）")
        return
    recomputed = recomputed_root.hex()
    if recomputed != frontier.root_hex:
        verdict.add(
            f"root 与已锚定的 size={frontier.size} 不符：签名文件写的是 {frontier.root_hex[:16]}…，"
            f"用库里现在的行重算得到 {recomputed[:16]}… —— 这正是 verify_chain 看不见的那一种篡改"
            "（整库重写 + 重算链在链内部是自洽的，但它改不动已经签出去的 root）"
        )

    if db_seq_counter < frontier.parsed.seq_counter:
        verdict.add(
            f"audit_seq_counter 从已锚定的 {frontier.parsed.seq_counter} 退到 {db_seq_counter} —— "
            "序号被回拨（只钉 root 不钉 counter 就看不见这一步）"
        )
    if db_alembic_revision != frontier.parsed.alembic_revision:
        verdict.add(
            f"alembic revision 与锚点不符：已锚定 {frontier.parsed.alembic_revision}，"
            f"当前库是 {db_alembic_revision} —— 形状换了，叶编码的含义也可能已换，拒绝据此判绿"
        )


def verify(
    documents: dict[str, str],
    *,
    verify_signature: Any,
    db_event_count: int,
    db_seq_counter: int,
    db_alembic_revision: str,
    leaf_rows_by_seq: list[dict[str, Any]],
) -> Verdict:
    """一站式：解析 → 验签 → 单调性 → 与库对。返回判定，不抛（BLOCKED/红都走 Verdict）。"""
    verdict = Verdict(ok=True)
    try:
        records = load_records(documents, verify_signature)
    except AnchorVerifyBlockedError as exc:
        verdict.blocked = True
        verdict.ok = False
        verdict.add(str(exc))
        return verdict
    except AnchorVerifyFailedError as exc:
        verdict.ok = False
        verdict.add(str(exc))
        return verdict
    check_signatures(records, verdict)
    check_monotonicity(records, verdict)
    check_against_db(
        records,
        verdict,
        db_event_count=db_event_count,
        db_seq_counter=db_seq_counter,
        db_alembic_revision=db_alembic_revision,
        leaf_rows_by_seq=leaf_rows_by_seq,
    )
    return verdict
