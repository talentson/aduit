"""同步任务 API — 真实数据采集同步。

将审计数据从本地源目录(结构化文件: Excel/CSV/JSON/XML/数据库/SQL dump 等)
真实导入到 UniversalDataCollector 分析库,并记录任务状态与真实统计。
支持任务持久化(JSON 文件)、分页列表、统计、取消/重试/删除、模板下载。

此前该模块为 stub(返回 200 + 空数据),本实现消除"假成功/空转"风险。
"""
from __future__ import annotations

import asyncio
import csv
import io
import json
import os
import threading
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Body, Depends, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.api.deps import get_current_user
from app.api.response import api_success
from app.core.logging import get_logger
from app.core.permissions import Action, Resource, require_action
from app.services.path_guards import resolve_sync_source

logger = get_logger("audit.api.sync_tasks")

router = APIRouter()

# ───────────────────────── 持久化层 ─────────────────────────
# 本地单机部署: 用 JSON 文件持久化同步任务,免数据库迁移,符合本地落地场景。
# 路径结构: 项目根/app/api/sync_tasks.py -> parents[2] 即项目根(含 app/、data/、audit_data/)
_ROOT = Path(__file__).resolve().parents[2]
_SYNC_DIR = _ROOT / "data"
_SYNC_DIR.mkdir(parents=True, exist_ok=True)
_SYNC_FILE = _SYNC_DIR / "sync_tasks.json"
_STORE_LOCK = threading.Lock()
_STOP_FLAGS: dict[str, bool] = {}  # task_id -> 是否已请求取消

# 支持导入的格式
_STRUCTURED_EXTS = {
    ".xlsx", ".xls", ".csv", ".tsv", ".json", ".xml",
    ".db", ".sqlite", ".sqlite3", ".db3", ".sql", ".mdb", ".accdb",
}
_DOC_EXTS = {".pdf", ".docx", ".doc", ".pptx", ".ppt", ".txt", ".md", ".rtf", ".html", ".htm"}
_ALL_EXTS = _STRUCTURED_EXTS | _DOC_EXTS | {".zip", ".rar", ".7z", ".tar", ".gz", ".log", ".eml", ".msg"}


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _load_store() -> list[dict]:
    if _SYNC_FILE.exists():
        try:
            return json.loads(_SYNC_FILE.read_text(encoding="utf-8"))
        except Exception as e:  # pragma: no cover - 损坏文件兜底
            logger.warning("同步任务存储读取失败, 重置为空: %s", e)
            return []
    return []


def _save_store(tasks: list[dict]) -> None:
    _SYNC_FILE.write_text(json.dumps(tasks, ensure_ascii=False, indent=2), encoding="utf-8")


def _update_task(task_id: str, patch: dict) -> None:
    with _STORE_LOCK:
        tasks = _load_store()
        for t in tasks:
            if t["id"] == task_id:
                t.update(patch)
                t["updated_at"] = _now()
                break
        _save_store(tasks)


def default_sync_source() -> Path:
    """返回默认同步源目录(按存在性探测)。"""
    for cand in (_ROOT / "audit_data", _ROOT / "data" / "audit_data", _ROOT / "资源收集"):
        if cand.exists():
            return cand
    return _ROOT / "audit_data"


def _collect_files(source_dir: Path, data_type: str) -> list[Path]:
    if data_type == "all":
        exts = _ALL_EXTS
    elif data_type == "document":
        exts = _DOC_EXTS
    else:  # structured / auto
        exts = _STRUCTURED_EXTS
    files: list[Path] = []
    for root, _dirs, names in os.walk(source_dir):
        for n in names:
            p = Path(root) / n
            if p.suffix.lower() in exts:
                files.append(p)
    return files


def run_sync_import(task_id: str, source_dir: Path, data_type: str) -> dict:
    """在线程中真实执行导入, 边走边更新持久化任务。返回汇总。

    注意: 必须在线程内新建 UniversalDataCollector 实例, 因为底层 sqlite3
    连接默认 check_same_thread=True, 不能跨线程复用主线程单例的连接。
    """
    from app.services.data_collector import UniversalDataCollector

    dc = UniversalDataCollector()
    files = _collect_files(source_dir, data_type)
    total = len(files)
    imported_tables = 0
    imported_rows = 0
    errors: list[dict] = []
    processed = 0
    for i, fp in enumerate(files):
        if _STOP_FLAGS.get(task_id):
            logger.info("同步任务 %s 已请求取消, 提前结束 (已处理 %d/%d)", task_id, processed, total)
            break
        try:
            r = dc.import_file(fp)
            imported_tables += len(r.get("tables", []))
            imported_rows += r.get("total_rows", 0)
            if r.get("status") == "failed":
                errors.append({"file": str(fp), "error": r.get("error", "导入失败")})
        except Exception as e:  # pragma: no cover - 防御性
            errors.append({"file": str(fp), "error": str(e)})
        processed = i + 1
        progress = int(processed / total * 100) if total else 100
        _update_task(task_id, {
            "progress": progress,
            "status": "running",
            "imported_tables": imported_tables,
            "record_count": imported_rows,
            "file_count": total,
            "errors": errors,
        })
    dc.close()

    final_status = "cancelled" if _STOP_FLAGS.get(task_id) else (
        "failed" if (errors and imported_tables == 0) else "completed"
    )
    patch = {
        "status": final_status,
        "imported_tables": imported_tables,
        "record_count": imported_rows,
        "file_count": total,
        "errors": errors,
        "finished_at": _now(),
        "source_dir": str(source_dir),
    }
    # 取消时保留中途进度; 完成/失败/空目录置 100
    if total == 0 or final_status != "cancelled":
        patch["progress"] = 100
    _update_task(task_id, patch)
    _STOP_FLAGS.pop(task_id, None)
    return {
        "file_count": total,
        "imported_tables": imported_tables,
        "record_count": imported_rows,
        "errors": errors,
        "status": final_status,
    }


class SyncTaskCreate(BaseModel):
    name: str | None = None
    type: str = "manual"
    source_dir: str | None = None
    data_type: str = "structured"


@router.get("/tasks")
async def list_sync_tasks(
    request: Request,
    type: str | None = Query(default=None, description="按类型过滤: import/export/manual"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: dict = Depends(get_current_user),
):
    """列出同步任务(真实持久化数据, 分页)。"""
    with _STORE_LOCK:
        tasks = _load_store()
    if type:
        tasks = [t for t in tasks if t.get("type") == type]
    tasks_sorted = sorted(tasks, key=lambda x: x.get("created_at", ""), reverse=True)
    total = len(tasks_sorted)
    start = (page - 1) * page_size
    items = tasks_sorted[start:start + page_size]
    return api_success(data={"items": items, "total": total, "page": page, "page_size": page_size})


@router.post("/tasks")
async def create_sync_task(
    request: Request,
    body: SyncTaskCreate = Body(default_factory=SyncTaskCreate),
    user: dict = Depends(require_action(Resource.SYSTEM, Action.EXECUTE)),
):
    """创建并真实执行同步任务(扫描源目录, 调用采集引擎导入, 记录真实统计)。

    `source_dir` 必须通过 `resolve_sync_source` 白名单校验
    (`app/services/path_guards.allowed_sync_roots()`);任意路径
    (`C:\\`、`/etc`、`../../..`)一律 400 拒绝。同时本端点已升为
    `require_action(SYSTEM, EXECUTE)`(admin/superadmin)。
    """
    source = body.source_dir or str(default_sync_source())
    source_path = resolve_sync_source(source)
    task_id = f"sync-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    task = {
        "id": task_id,
        "name": body.name or f"同步-{source_path.name}",
        "type": body.type,
        "status": "running",
        "progress": 0,
        "record_count": 0,
        "imported_tables": 0,
        "file_count": 0,
        "source_dir": source,
        "data_type": body.data_type,
        "created_at": _now(),
        "updated_at": _now(),
        "created_by": user.get("id"),
        "errors": [],
    }
    with _STORE_LOCK:
        tasks = _load_store()
        tasks.append(task)
        _save_store(tasks)
    # 真实执行(在线程内, 不阻塞事件循环)
    summary = await asyncio.to_thread(run_sync_import, task_id, source_path, body.data_type)
    with _STORE_LOCK:
        tasks = _load_store()
        t = next((x for x in tasks if x["id"] == task_id), task)
    logger.info("同步任务完成: %s 导入 %d 表/%d 行, 状态=%s", task_id, summary["imported_tables"], summary["record_count"], summary["status"])
    return api_success(data=t)


@router.get("/tasks/{task_id}")
async def get_sync_task(task_id: str, user: dict = Depends(get_current_user)):
    """获取单个同步任务详情(真实数据)。"""
    with _STORE_LOCK:
        tasks = _load_store()
    t = next((x for x in tasks if x["id"] == task_id), None)
    if t is None:
        from fastapi import HTTPException
        raise HTTPException(404, f"同步任务不存在: {task_id}")
    return api_success(data=t)


@router.put("/tasks/{task_id}")
async def update_sync_task(
    request: Request,
    task_id: str,
    body: dict = Body(default_factory=dict),
    user: dict = Depends(get_current_user),
):
    """更新同步任务元数据(如重命名)。"""
    with _STORE_LOCK:
        tasks = _load_store()
        t = next((x for x in tasks if x["id"] == task_id), None)
        if t is None:
            from fastapi import HTTPException
            raise HTTPException(404, f"同步任务不存在: {task_id}")
        allowed = {"name", "note", "type"}
        patch = {k: v for k, v in body.items() if k in allowed}
        t.update(patch)
        t["updated_at"] = _now()
        _save_store(tasks)
    return api_success(data=t)


@router.delete("/tasks/{task_id}")
async def delete_sync_task(
    request: Request,
    task_id: str,
    user: dict = Depends(get_current_user),
):
    """删除同步任务记录。"""
    with _STORE_LOCK:
        tasks = _load_store()
        new_tasks = [t for t in tasks if t["id"] != task_id]
        if len(new_tasks) == len(tasks):
            from fastapi import HTTPException
            raise HTTPException(404, f"同步任务不存在: {task_id}")
        _save_store(new_tasks)
    _STOP_FLAGS.pop(task_id, None)
    return api_success(data={"id": task_id, "deleted": True})


@router.get("/import-tasks")
async def list_import_tasks(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: dict = Depends(get_current_user),
):
    """列出导入类同步任务(真实数据, 分页)。"""
    with _STORE_LOCK:
        tasks = _load_store()
    imports = [t for t in tasks if t.get("type") in (None, "", "manual", "import", "auto")]
    imports = sorted(imports, key=lambda x: x.get("created_at", ""), reverse=True)
    total = len(imports)
    start = (page - 1) * page_size
    return api_success(data={"items": imports[start:start + page_size], "total": total, "page": page, "page_size": page_size})


@router.get("/export-tasks")
async def list_export_tasks(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: dict = Depends(get_current_user),
):
    """列出可导出数据表(真实取自采集引擎已导入的表)。"""
    from app.services.data_collector import get_data_collector
    dc = get_data_collector()
    tables = dc.list_tables()
    total = len(tables)
    start = (page - 1) * page_size
    return api_success(data={"items": tables[start:start + page_size], "total": total, "page": page, "page_size": page_size})


@router.get("/stats")
async def get_sync_stats(request: Request, user: dict = Depends(get_current_user)):
    """获取同步统计(真实聚合自持久化任务)。"""
    with _STORE_LOCK:
        tasks = _load_store()
    total = len(tasks)
    completed = sum(1 for t in tasks if t.get("status") == "completed")
    failed = sum(1 for t in tasks if t.get("status") == "failed")
    cancelled = sum(1 for t in tasks if t.get("status") == "cancelled")
    pending = sum(1 for t in tasks if t.get("status") in ("pending", "running"))
    today = datetime.now(UTC).date().isoformat()
    today_imports = sum(t.get("record_count", 0) for t in tasks if t.get("created_at", "").startswith(today))
    success_rate = round(completed / total, 4) if total else 0.0
    return api_success(data={
        "total": total,
        "completed": completed,
        "failed": failed,
        "cancelled": cancelled,
        "pending": pending,
        "success_rate": success_rate,
        "today_imports": today_imports,
        "today_exports": 0,
    })


@router.post("/tasks/{task_id}/cancel")
async def cancel_sync_task(
    request: Request,
    task_id: str,
    user: dict = Depends(get_current_user),
):
    """取消正在运行的同步任务。"""
    with _STORE_LOCK:
        tasks = _load_store()
        t = next((x for x in tasks if x["id"] == task_id), None)
        if t is None:
            from fastapi import HTTPException
            raise HTTPException(404, f"同步任务不存在: {task_id}")
        if t.get("status") not in ("running", "pending"):
            return api_success(data={"id": task_id, "status": t.get("status"), "note": "任务已结束, 无需取消"})
    _STOP_FLAGS[task_id] = True
    _update_task(task_id, {"status": "cancelled"})
    return api_success(data={"id": task_id, "status": "cancelled"})


@router.post("/tasks/{task_id}/retry")
async def retry_sync_task(
    request: Request,
    task_id: str,
    user: dict = Depends(require_action(Resource.SYSTEM, Action.EXECUTE)),
):
    """重试同步任务(基于原任务记录的源目录重新导入)。

    即便 task 是历史写入(可能早于白名单校验引入),重试前仍要再过
    `resolve_sync_source`,避免"已存的恶意 source_dir 永远可重放"。
    """
    with _STORE_LOCK:
        tasks = _load_store()
        t = next((x for x in tasks if x["id"] == task_id), None)
        if t is None:
            from fastapi import HTTPException
            raise HTTPException(404, f"同步任务不存在: {task_id}")
    source = t.get("source_dir") or str(default_sync_source())
    source_path = resolve_sync_source(source)
    data_type = t.get("data_type", "structured")
    _update_task(task_id, {"status": "running", "progress": 0, "record_count": 0, "imported_tables": 0, "errors": []})
    await asyncio.to_thread(run_sync_import, task_id, source_path, data_type)
    with _STORE_LOCK:
        tasks = _load_store()
        t = next((x for x in tasks if x["id"] == task_id), t)
    return api_success(data=t)


@router.get("/template")
async def download_template(request: Request, user: dict = Depends(get_current_user)):
    """下载同步任务模板(真实可用的 CSV 模板, 含字段说明)。"""
    fieldnames = ["name", "type", "source_dir", "data_type", "description"]
    rows = [
        fieldnames,
        ["示例-财政数据同步", "manual", "./audit_data", "structured", "从 audit_data 目录导入结构化审计数据"],
        ["示例-全量文档", "manual", "./资源收集", "document", "仅导入文档类(PDF/Word/图片等)做索引"],
        ["示例-全格式", "auto", "./data", "all", "扫描并导入所有支持格式"],
    ]
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerows(rows)
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="sync_template.csv"'},
    )
