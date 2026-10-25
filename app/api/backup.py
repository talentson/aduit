"""MT-3: 备份管理 API。

端点:
  - GET    /list    - 列出所有备份
  - POST   /create  - 创建备份(SQLite 或 PostgreSQL)
  - POST   /restore - 从备份恢复
  - DELETE /{backup_id} - 删除指定备份
  - GET    /status  - 备份系统状态

重要: 涉及同步I/O（文件复制、压缩、磁盘操作）的端点使用普通 def 而非 async def，
让 FastAPI 自动将它们调度到线程池执行，避免阻塞事件循环和 TestClient 死锁问题。
"""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.api.response import api_success
from app.core.backup_manager import BackupManager
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from app.core.permissions import Action, Resource, require_action

logger = get_logger("audit.backup_api")
router = APIRouter(dependencies=[Depends(get_current_user)])


class BackupCreateRequest(BaseModel):
    db_type: Literal["sqlite", "postgres"] = Field(default="sqlite", description="数据库类型")
    source_path: str = Field(default="", description="SQLite 源数据库路径(postgres 时忽略)")
    connection_string: str = Field(default="", description="PostgreSQL 连接字符串(sqlite 时忽略)")
    compress: bool = Field(default=True, description="是否压缩")


class BackupRestoreRequest(BaseModel):
    backup_id: str = Field(description="备份文件名")
    target_path: str = Field(default="", description="恢复目标路径(为空则使用当前数据库路径)")


_backup_manager: BackupManager | None = None


def _get_backup_manager() -> BackupManager:
    global _backup_manager
    if _backup_manager is None:
        # 落点从配置取（#30）：这里原来是裸 `BackupManager()`，默认 `./data/backups`，
        # 于是每一次"列出备份 / 创建备份"的测试都往仓库里落文件，而 .gitignore 让这件事
        # 完全不可见（D6 判据的逐文件快照第一次把它读出来：一次全量跑 = 1 个 .gz + 4 个 .meta.json）。
        _backup_manager = BackupManager(get_settings().backup_dir)
    return _backup_manager


@router.get("/list", summary="MT-3 列出所有备份")
def list_backups(request: Request):
    mgr = _get_backup_manager()
    backups = mgr.list_backups()
    logger.info("列出备份, 共 %d 个", len(backups))
    return api_success(data={"backups": backups, "total": len(backups)})


@router.post("/create", summary="MT-3 创建备份")
def create_backup(request: Request, body: BackupCreateRequest):
    """创建数据库备份。使用普通 def 让 FastAPI 在线程池中执行同步 I/O。"""
    mgr = _get_backup_manager()
    try:
        if body.db_type == "sqlite":
            source = body.source_path
            if not source:
                settings = get_settings()
                db_url = getattr(settings, "database_url", "")
                if db_url.startswith("sqlite"):
                    source = db_url.replace("sqlite+aiosqlite:///", "").replace("sqlite:///", "")
                if not source:
                    raise HTTPException(400, "SQLite 备份需要指定 source_path")
            result = mgr.backup_sqlite(source, compress=body.compress)
            data = {
                "backup_path": result.backup_path,
                "size_bytes": result.size_bytes,
                "sha256": result.sha256,
                "duration_sec": round(result.duration_sec, 3),
                "compressed": result.compressed,
                "db_type": "sqlite",
            }
        else:
            if not body.connection_string:
                settings = get_settings()
                db_url = getattr(settings, "database_url", "")
                if "postgres" in db_url:
                    body.connection_string = db_url
                else:
                    raise HTTPException(400, "PostgreSQL 备份需要指定 connection_string")
            result = mgr.backup_postgres(body.connection_string, compress=body.compress)
            data = {
                "status": result.get("status"),
                "output": result.get("output", ""),
                "size_bytes": result.get("size_bytes", 0),
                "duration_sec": round(result.get("elapsed_sec", 0), 3),
                "db_type": "postgres",
            }
            if result.get("status") == "error":
                raise HTTPException(500, f"PostgreSQL 备份失败: {result.get('error', '')}")

        logger.info("备份创建成功: %s", data.get("backup_path") or data.get("output"))
        return api_success(data=data, message="备份创建成功")
    except HTTPException:
        raise
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except AppError:
        raise
    except Exception as e:
        logger.error("备份创建失败: %s", e)
        raise HTTPException(500, f"备份创建失败: {e}")


@router.post("/restore", summary="MT-3 恢复备份")
def restore_backup(request: Request, body: BackupRestoreRequest, user: dict = Depends(require_action(Resource.SYSTEM, Action.UPDATE))):
    """从备份文件恢复数据库。使用普通 def 让 FastAPI 在线程池中执行同步 I/O。

    需要 admin：恢复会整体覆盖业务库，任何登录用户可执行等于拥有销毁权限。
    """
    mgr = _get_backup_manager()
    backup_path = str(mgr.backup_dir / body.backup_id)
    if not Path(backup_path).exists():
        raise HTTPException(404, f"备份文件不存在: {body.backup_id}")

    target = body.target_path
    if not target:
        settings = get_settings()
        db_url = getattr(settings, "database_url", "")
        if db_url.startswith("sqlite"):
            target = db_url.replace("sqlite+aiosqlite:///", "").replace("sqlite:///", "")
        if not target:
            raise HTTPException(400, "需要指定 target_path")

    try:
        result = mgr.restore_sqlite(backup_path, target)
        logger.info("备份恢复成功: %s -> %s", backup_path, target)
        return api_success(data=result, message="恢复成功")
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except AppError:
        raise
    except Exception as e:
        logger.error("备份恢复失败: %s", e)
        raise HTTPException(500, f"恢复失败: {e}")


@router.get("/status", summary="MT-3 备份系统状态")
def backup_status(request: Request):
    mgr = _get_backup_manager()
    backups = mgr.list_backups()
    total_size = sum(b.get("size_mb", 0) for b in backups)

    try:
        disk = shutil.disk_usage(str(mgr.backup_dir))
        free_gb = round(disk.free / (1024 ** 3), 2)
        total_gb = round(disk.total / (1024 ** 3), 2)
    except Exception:
        free_gb = -1
        total_gb = -1

    data = {
        "backup_dir": str(mgr.backup_dir),
        "backup_count": len(backups),
        "total_size_mb": round(total_size, 2),
        "max_keep": mgr.max_keep,
        "disk_free_gb": free_gb,
        "disk_total_gb": total_gb,
    }
    return api_success(data=data)


@router.delete("/{backup_id}", summary="MT-3 删除备份")
def delete_backup(request: Request, backup_id: str, user: dict = Depends(require_action(Resource.SYSTEM, Action.UPDATE))):
    mgr = _get_backup_manager()
    backup_path = mgr.backup_dir / backup_id
    if not backup_path.exists():
        raise HTTPException(404, f"备份文件不存在: {backup_id}")

    try:
        backup_path.unlink()
        meta_file = mgr.backup_dir / f"{backup_id}.meta.json"
        if meta_file.exists():
            meta_file.unlink()
        logger.info("备份已删除: %s", backup_id)
        return api_success(data={"deleted": backup_id}, message="备份已删除")
    except AppError:
        raise
    except Exception as e:
        logger.error("删除备份失败: %s", e)
        raise HTTPException(500, f"删除失败: {e}")


__all__ = ["router"]
