"""`bid_review_artifacts` 的唯一读写口（Phase 2 Task 5A）。

这个模块存在的理由只有一句话：招投标审查的五类过程产物（合规检查结果、全量审查记录、
审查报告、批量分析、上传文档元数据）过去是 `app/api/bid_review.py` 里的模块级 dict，
无上限增长、重启即丢，而其中**审查报告**那一类是**发给用户的交付物**（下载成
"审查报告.txt"）。落库之后，读写只能走
这里，别再长出第二套（`finding_service` 的教训：读侧和删侧各写一份谓词，就会出现
"返回 200 却删掉别人一整批"那种事故）。

会话用法照 `app/services/finding_service.py` 的既有形状：**只 `flush()`，不 `commit()`** ——
提交的权力属于调用方的事务边界（FastAPI 的 `Depends(get_db_transaction)`、脚本里的
`database().transaction()`）。

`kind` 是闭集（`ARTIFACT_KINDS`，五种，与历史上那五个 dict 一一对应）。写入侧不接受
名单外的值：一个拼错的 kind 会造出一行**所有读取点都永远过滤不到**的产物，那比当场失败
糟得多。读取/删除侧同样校验，免得"查不到"被读成"没有"。

`status` 同样是闭集（`ARTIFACT_STATUSES`，Phase 2 Task 5 修复轮 F-4b 收口 N70(b)），但它
**调用方可控**，所以走 `normalize_status()` 的"回落 + warning"而不是拒绝：这一列是
`String(20)`，SQLite 静默收下超长值、PostgreSQL 直接 `value too long` → 500。
"""
from __future__ import annotations

import json
import logging
from typing import Any, cast

from sqlalchemy import delete, func, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.bid_models import (
    ARTIFACT_KINDS,
    ARTIFACT_STATUSES,
    DEFAULT_STATUS,
    PROJECT_ID_MAX_LEN,
    PROJECT_NAME_MAX_LEN,
    REF_ID_MAX_LEN,
    STATUS_MAX_LEN,
    TITLE_MAX_LEN,
    BidReviewArtifact,
)

logger = logging.getLogger(__name__)

# 分页上限：产物列表是给端点用的，不是给导出用的。不设上限等于把
# "一次请求拉走整张表"留在契约里，而这张表按设计会随批次无限增长。
MAX_PAGE_SIZE = 200


def _require_kind(kind: str) -> str:
    """闭集校验。报错消息里保留 "kind" 字样，端点可以直接把它转成 400 文案。"""
    normalized = (kind or "").strip()
    if normalized not in ARTIFACT_KINDS:
        raise ValueError(
            f"未知的产物 kind：{kind!r}；只接受 {sorted(ARTIFACT_KINDS)}"
        )
    return normalized


def _normalize_ref(ref_id: str | None) -> str:
    """句柄去空白。**超长一律拒绝，不截断**：`ref_id` 就是客户端手里那个句柄，
    截断后存进库，客户端按原句柄 GET 必然 404 —— 等于把产物归档到一个谁也查不回来的键上。
    （`project_id` 只是过滤键，才可以截断，两者的处理因此不同，不是疏忽。）
    """
    normalized = (ref_id or "").strip()
    if not normalized:
        raise ValueError("ref_id 不能为空：产物必须有一个客户端可持有的句柄")
    if len(normalized) > REF_ID_MAX_LEN:
        raise ValueError(
            f"ref_id 超过列宽 {REF_ID_MAX_LEN}（实际 {len(normalized)} 字符）："
            f"{normalized[:32]}…；拒绝截断，截断后的句柄再也查不回来"
        )
    return normalized


def _clamp_text(value: str | None, limit: int, field: str) -> str:
    """过滤键与展示字段按长度截断并留痕（与 `finding_service` 对 project_id 的处理同源）。"""
    text = (value or "").strip()
    if len(text) > limit:
        logger.warning(
            "%s 超长已截断: %d -> %d 字符", field, len(text), limit
        )
        return text[:limit]
    return text


def normalize_status(value: str | None) -> str:
    """`status` 过词表（Phase 2 Task 5 修复轮 F-4b，闭合 N70(b)）。

    这一列是**调用方可控**的（`/reports`、`/records`、`/full-review/records` 都把 body 里的
    `status` 直接喂进来）。词表外或超长的值一律回落到 `DEFAULT_STATUS` 并 `logger.warning`
    点名原值 —— 味药与 `finding_service.normalize_severity()` 同一份：**授权挡"谁能写"，
    词表挡"写成什么"**；SQLite 会静默存下 200 字符，PostgreSQL 抛 `value too long` → 500，
    而截断会让列与 payload 说两种话还不发一言。

    列与 payload 因此**允许**不一致（payload 里仍是调用方那句话），但这份不一致必须留痕。
    词表见 `app/infrastructure/bid_models.ARTIFACT_STATUSES`（闭集，取值 = 端点今天实际写入的并集）。
    """
    text = (value or "").strip()
    if text in ARTIFACT_STATUSES:
        return text
    logger.warning(
        "bid_review_artifacts.status 词表外已回落为 %s: 原值=%r（长度 %d，列宽 %d；词表=%s）",
        DEFAULT_STATUS,
        text[:80],
        len(text),
        STATUS_MAX_LEN,
        sorted(ARTIFACT_STATUSES),
    )
    return DEFAULT_STATUS


def _dumps(payload: dict[str, Any]) -> str:
    """产物原样存 JSON 文本。`default=str` 兜住无法序列化的对象（日期、Decimal、自定义类），
    形状与 `finding_service._dumps` 一致 —— 两处若各写一套，同一份 payload 会在两张表里
    序列化出不同结果。
    """
    return json.dumps(payload or {}, ensure_ascii=False, default=str)


def payload_of(row: BidReviewArtifact) -> dict[str, Any]:
    """把一行还原成历史上的响应形状。

    原则：payload 原样存、原样还。`id` 与 `created_at` 只在 payload **自己没有**的时候才补：
    `cc-…`/`fr-…`/`rpt-…` 这类记录自己的 payload 里就带 `id`，那才是客户端拿去 GET/DELETE 的
    句柄，覆盖成 36 位行主键会让响应里再没有一个值能查回这一行（Phase 1
    `finding_service.legacy_payload` 的裁定，同源同判）。5B 要证明"下载内容与修复前字节一致"，
    靠的就是这里不做任何键位改写。
    """
    raw = row.payload_json or "{}"
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as e:
        logger.warning(
            "bid_review_artifacts.payload_json 解析失败，按空产物处理: id=%s kind=%s ref_id=%s err=%s",
            row.id,
            row.kind,
            row.ref_id,
            e,
        )
        parsed = {}
    if not isinstance(parsed, dict):
        logger.warning(
            "bid_review_artifacts.payload_json 不是对象，按空产物处理: id=%s kind=%s ref_id=%s type=%s",
            row.id,
            row.kind,
            row.ref_id,
            type(parsed).__name__,
        )
        parsed = {}
    payload = dict(parsed)
    payload.setdefault("id", row.ref_id)
    payload.setdefault("created_at", row.created_at.isoformat())
    return payload


async def save_artifact(
    session: AsyncSession,
    *,
    kind: str,
    ref_id: str,
    title: str,
    payload: dict[str, Any],
    project_id: str | None = None,
    project_name: str = "",
    status: str = DEFAULT_STATUS,
    user_id: str | None = None,
) -> str:
    """写入一类产物，同一 `kind + ref_id` 重复写＝更新，返回那一行的主键。

    "重新生成一份报告"是正常路径而不是异常：句柄不变、内容换掉，客户端下次按同一个
    `rpt-…` 取回的就是新版。因此这里走 upsert 而不是插入后撞 `ix_artifacts_kind_ref`。
    payload **整体替换**，不与旧值浅合并 —— 浅合并会把上一版的键留在响应里，
    读的人分不清哪一条是这一次分析给出的。

    **并发同句柄的形状**（Phase 2 Task 5 修复轮 F-4a，评审 Important #4）：句柄是**秒级时间戳**
    （`cd-/fr-/rec-/rpt-` 都取 `%Y%m%d%H%M%S`），所以同一秒两次 `/compliance/check` 或
    `/reports` 会算出同一个 `ref_id`。顺序执行走上面的 upsert；并发执行时两个事务都 SELECT 到
    None，后 flush 的那个撞唯一索引 —— 旧形状在这里直接抛 `IntegrityError` → 500
    （改前 dict 时代是静默覆盖）。现在把 INSERT 包在 SAVEPOINT 里：撞了就**按更新分支重做一次**
    并 `logger.warning` 留痕，调用方的事务不被带走（不 `rollback()` 整个事务，那会把同事务里
    别的写一起丢掉）。**没有**给句柄加随机后缀：那动对外形状，需要单独裁定。
    """
    normalized_kind = _require_kind(kind)
    normalized_ref = _normalize_ref(ref_id)
    normalized_title = (title or "").strip()
    if not normalized_title:
        raise ValueError("title 不能为空：产物在列表里必须能被认出来")
    normalized_status = normalize_status(status)

    row = await session.scalar(
        select(BidReviewArtifact).where(
            BidReviewArtifact.kind == normalized_kind,
            BidReviewArtifact.ref_id == normalized_ref,
        )
    )
    clamped_project_id = _clamp_text(project_id, PROJECT_ID_MAX_LEN, "project_id") or None
    clamped_project_name = _clamp_text(project_name, PROJECT_NAME_MAX_LEN, "project_name")
    clamped_title = _clamp_text(normalized_title, TITLE_MAX_LEN, "title")

    if row is None:
        row = BidReviewArtifact(
            kind=normalized_kind,
            ref_id=normalized_ref,
            project_id=clamped_project_id,
            project_name=clamped_project_name,
            title=clamped_title,
            status=normalized_status,
            payload_json=_dumps(payload),
            created_by=user_id,
        )
        try:
            # SAVEPOINT 必须**先开再 add**：`begin_nested()` 默认 autoflush，把 add 放在外面
            # 会让这条 INSERT 落在外层事务里（实测：撞索引后整个 session 不可用，
            # `Can't operate on closed transaction inside context manager`），
            # 那就等于把调用方的事务一起带走。撞索引只退这一条写。
            async with session.begin_nested():
                session.add(row)
                await session.flush()
        except IntegrityError:
            logger.warning(
                "并发同句柄，已按更新处理: kind=%s ref_id=%s project_id=%s"
                "（另一个事务在本事务那次 SELECT 之后提交了同一句柄；改前这里 500）",
                normalized_kind,
                normalized_ref,
                clamped_project_id,
            )
            # 写侧看见的就是最新已提交的那一行，所以这一步不依赖本事务的读快照。
            result = cast(
                "CursorResult[Any]",
                await session.execute(
                    update(BidReviewArtifact)
                    .where(
                        BidReviewArtifact.kind == normalized_kind,
                        BidReviewArtifact.ref_id == normalized_ref,
                    )
                    .values(
                        project_id=clamped_project_id,
                        project_name=clamped_project_name,
                        title=clamped_title,
                        status=normalized_status,
                        payload_json=_dumps(payload),
                    )
                ),
            )
            existing = await session.scalar(
                select(BidReviewArtifact).where(
                    BidReviewArtifact.kind == normalized_kind,
                    BidReviewArtifact.ref_id == normalized_ref,
                )
            )
            if int(result.rowcount or 0) == 0 or existing is None:
                # 撞了索引却又没有可更新的行 —— 那不是并发同句柄，原样抛出去，别假装处理过。
                raise
            # `created_by` 留给最初那次写入（与下面的更新分支同一口径）：谁生成的与谁撞车的
            # 是两件事，这里没有第二列可记。
            return existing.id
    else:
        row.project_id = clamped_project_id
        row.project_name = clamped_project_name
        row.title = clamped_title
        row.status = normalized_status
        row.payload_json = _dumps(payload)
        # 重写不新建行，`created_by` 留给最初那次写入 —— 谁生成的与谁重写的，
        # 在审计里是两件事，这里没有第二列可记，所以至少不改写已有归属。
        logger.info(
            "产物按同一句柄重写（upsert 更新分支）: kind=%s ref_id=%s project_id=%s",
            normalized_kind,
            normalized_ref,
            clamped_project_id,
        )

    await session.flush()
    return row.id


async def get_artifact(
    session: AsyncSession, *, kind: str, ref_id: str
) -> BidReviewArtifact | None:
    """按 `kind + ref_id` 取一行。空句柄回 None，不退化成"这个 kind 的任意一行"。"""
    normalized_kind = _require_kind(kind)
    try:
        normalized_ref = _normalize_ref(ref_id)
    except ValueError:
        logger.warning("get_artifact 收到空 ref_id，按未命中处理: kind=%s", normalized_kind)
        return None
    return await session.scalar(
        select(BidReviewArtifact).where(
            BidReviewArtifact.kind == normalized_kind,
            BidReviewArtifact.ref_id == normalized_ref,
        )
    )


async def list_artifacts(
    session: AsyncSession,
    *,
    kind: str,
    project_id: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[BidReviewArtifact], int]:
    """分页列出某一类（可选按项目过滤），返回 `(本页行, 全量条数)`。

    `total` 单独用 `func.count()` 查，**绝不等于本页长度**（Phase 1 终审 T4-8 的教训：
    那种写法会把"我只拿到最近一页"说成"一共就这么些"，而它正好长在审阅者翻页的那条端点上）。
    列表与 count 共用同一份谓词，否则过滤条件下的 total 会是全表的数。

    排序 `created_at DESC, ref_id ASC`：时间戳在同一批写入里会撞成同一个值，
    没有第二个确定的 tiebreak 就会出现两页重叠/漏条目。
    """
    normalized_kind = _require_kind(kind)
    predicates = [BidReviewArtifact.kind == normalized_kind]
    clamped_project_id = _clamp_text(project_id, PROJECT_ID_MAX_LEN, "project_id")
    if clamped_project_id:
        predicates.append(BidReviewArtifact.project_id == clamped_project_id)

    total = await session.scalar(
        select(func.count()).select_from(BidReviewArtifact).where(*predicates)
    )

    size = max(1, min(int(page_size or 1), MAX_PAGE_SIZE))
    current_page = max(1, int(page or 1))
    rows = list(
        (
            await session.scalars(
                select(BidReviewArtifact)
                .where(*predicates)
                .order_by(BidReviewArtifact.created_at.desc(), BidReviewArtifact.ref_id.asc())
                .offset((current_page - 1) * size)
                .limit(size)
            )
        ).all()
    )
    return rows, int(total or 0)


async def delete_artifact(session: AsyncSession, *, kind: str, ref_id: str) -> int:
    """按 `kind + ref_id` 精确删除，返回真正删掉的条数（0 或 1）。

    空/纯空白句柄**返回 0 而不是执行删除**：少了这道判断，`ref_id=""` 就会退化成
    "把这个 kind 全清"，与 `finding_service.delete_findings_by_ref()` 当初补的洞同源。
    端点要靠这个返回值区分"删掉了"和"本来就没有"，所以这里不能只回布尔或抛异常。
    """
    normalized_kind = _require_kind(kind)
    try:
        normalized_ref = _normalize_ref(ref_id)
    except ValueError:
        logger.warning(
            "delete_artifact 收到空 ref_id，拒绝执行删除（避免退化成整类清空）: kind=%s",
            normalized_kind,
        )
        return 0

    result = cast(
        "CursorResult[Any]",
        await session.execute(
            delete(BidReviewArtifact).where(
                BidReviewArtifact.kind == normalized_kind,
                BidReviewArtifact.ref_id == normalized_ref,
            )
        ),
    )
    await session.flush()
    # 有些驱动不支持 rowcount（未知时给 -1）；SQLite 不受影响，但计数不能变成负数
    return max(0, int(result.rowcount or 0))
