"""Chroma 健康自检 + 自动修复 (R12)。

问题背景:
  chromadb 0.5+ 数据目录若残留旧版本数据(无 `topic` 列),会触发
  `no such column: collections.topic` 错误,导致向量库永远不可用。

策略:
  1. 启动时先检测 `chroma.sqlite3` 是否存在且 schema 完整
  2. schema 不全 → 备份原目录 + 重建 (开发模式)
  3. 检测通过 → 走正常初始化路径

约束:
  - 仅在 env=development 或 debug=True 时自动 reset (避免生产数据误删)
  - 生产模式下只警告,不删除
"""
from __future__ import annotations

import os
import re
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from app.core.logging import get_logger

logger = get_logger("audit.chroma_health")


# R1.1: 必需的 schema 列 — 兼容 chromadb 0.4 / 0.5
# chromadb 0.5+ collections 表有 `topic` 列(可选,但若存在必须能读)
# chromadb 0.4 collections 表无 `topic` 列
# 我们的检测必须兼容两者:核心列(id, name, dimension)必须有,topic 可选
_REQUIRED_COLUMNS: dict[str, tuple[str, ...]] = {
    "collections": ("id", "name", "dimension"),
}
# R1.2: chromadb 0.5+ 新增的可选列
_OPTIONAL_COLUMNS: dict[str, tuple[str, ...]] = {
    "collections": ("topic", "metadata", "dimension"),
}


def _chromadb_needs_topic() -> bool:
    """判断当前安装的 chromadb 是否要求 collections.topic 列。

    chromadb 0.4.x 的 sysdb 内部查询 collections.topic;
    chromadb 0.5.x 起在迁移 00005 中 DROP COLUMN topic。
    因此:
      - 安装 0.4.x 但库由 0.5+ 创建 → 缺 topic → 必然报错 → 需要重建
      - 安装 0.5+ → 不需要 topic
    """
    try:
        import chromadb

        ver = (chromadb.__version__ or "0").split(".")
        major, minor = int(ver[0]), int(ver[1]) if len(ver) > 1 else 0
        return (major, minor) < (0, 5)
    except Exception:
        return False  # 未知版本按宽松处理,交由必需列检查兜底



def _get_chroma_db_path(persist_dir: str | Path) -> Path:
    """根据 persist_dir 推导 chroma.sqlite3 路径。"""
    return Path(persist_dir) / "chroma.sqlite3"


def check_chroma_integrity(persist_dir: str | Path) -> tuple[bool, str]:
    """检查 chroma 数据完整性。

    Returns:
        (ok, message)
    """
    db_path = _get_chroma_db_path(persist_dir)
    if not db_path.exists():
        return True, "chroma 数据目录为空,无需修复"

    try:
        conn = sqlite3.connect(str(db_path))
        try:
            for table, required_cols in _REQUIRED_COLUMNS.items():
                # 1. 表必须存在
                cur = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
                    (table,),
                )
                if not cur.fetchone():
                    return False, f"缺少表: {table}"

                # 2. 必需的列必须存在
                # R51-R60: Defense in depth - validate table name against whitelist
                # before interpolating into PRAGMA (SQLite PRAGMA doesn't support
                # parameter binding). Table comes from hardcoded _REQUIRED_COLUMNS,
                # but we validate anyway to prevent future regressions.
                if not re.match(r"^[a-zA-Z_][a-zA-Z0-9_]*$", table):
                    return False, f"非法表名: {table}"
                cur = conn.execute(f"PRAGMA table_info({table})")
                existing_cols = {row[1] for row in cur.fetchall()}
                missing = set(required_cols) - existing_cols
                if missing:
                    return False, f"表 {table} 缺少列: {sorted(missing)}"

                # R13: 版本感知检测 — 库 schema 与安装版本错配
                # 典型场景: chroma.sqlite3 由 0.5+ 创建(无 topic 列),
                # 但当前安装 chromadb 0.4.x(内部查询 collections.topic)
                if table == "collections" and _chromadb_needs_topic():
                    if "topic" not in existing_cols:
                        return False, (
                            "schema 版本错配: chromadb 0.4.x 需要 collections.topic 列, "
                            "但库由 chromadb 0.5+ 创建(已 DROP topic), 需重建"
                        )

            return True, "chroma schema 完整"
        finally:
            conn.close()
    except Exception as e:
        return False, f"schema 检测失败: {e}"


def reset_chroma(persist_dir: str | Path, backup: bool = True) -> bool:
    """清空 chroma 持久化目录 (开发模式专用)。

    Args:
        persist_dir: 持久化目录
        backup: 是否备份原目录到 .bak-<timestamp>

    Returns:
        True 表示重置成功
    """
    persist = Path(persist_dir)
    if not persist.exists():
        logger.info("chroma 目录不存在,无需重置: %s", persist)
        return True

    if backup:
        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_path = persist.parent / f"{persist.name}.bak-{ts}"
        try:
            shutil.move(str(persist), str(backup_path))
            logger.warning("[WARN] 已备份 chroma 目录: %s -> %s", persist, backup_path)
        except Exception as e:
            logger.error("备份 chroma 目录失败: %s", e)
            return False
    else:
        try:
            shutil.rmtree(persist, ignore_errors=True)
            logger.warning("[WARN] 已清空 chroma 目录: %s", persist)
        except Exception as e:
            logger.error("清空 chroma 目录失败: %s", e)
            return False

    # 重建空目录
    persist.mkdir(parents=True, exist_ok=True)
    return True


def auto_repair_if_needed(persist_dir: str | Path, *, env: str, debug: bool) -> bool:
    """根据环境变量自动决定是否修复 chroma。

    策略 (R1.3 增强):
      - 默认: production 且非 debug → 仅警告,不删除 (避免数据丢失)
      - development/test/dev 或 debug=True → 自动 reset + 重建
      - CHROMA_FORCE_REPAIR=true 环境变量 → 强制覆盖,任何模式都修复
      - CHROMA_NO_REPAIR=true → 强制不修复 (即使 dev/debug)
    """
    # R1.3: 环境变量强制覆盖
    force = False
    no_repair = False
    try:
        from app.core.config import get_settings
        s = get_settings()
        force = bool(s.chroma_force_repair)
        no_repair = bool(s.chroma_no_repair)
    except Exception:
        # 回退到环境变量(早期启动 / 失败兜底)
        force = os.environ.get("CHROMA_FORCE_REPAIR", "").lower() in ("1", "true", "yes")
        no_repair = os.environ.get("CHROMA_NO_REPAIR", "").lower() in ("1", "true", "yes")

    if no_repair and not force:
        logger.info("[LOCK] CHROMA_NO_REPAIR=true,跳过修复检查")
        return True

    ok, msg = check_chroma_integrity(persist_dir)
    if ok:
        logger.info("[OK] chroma 完整性自检通过: %s", msg)
        return True

    logger.warning("[WARN] chroma 完整性异常: %s | dir=%s", msg, persist_dir)

    is_dev = env in ("development", "test", "dev") or debug or force

    if not is_dev:
        logger.error(
            "[ERROR] 生产环境 chroma schema 不全 — 拒绝自动修复以避免数据丢失"
            " | 请手动备份并重建: rm -rf %s"
            " | 或设置 CHROMA_FORCE_REPAIR=true 强制修复",
            persist_dir,
        )
        return False

    # 开发模式 或 强制修复: 备份 + 重建
    logger.info(
        "[FIX] 触发 chroma 自动修复 (env=%s, debug=%s, force=%s)",
        env, debug, force,
    )
    return reset_chroma(persist_dir, backup=True)


__all__ = [
    "check_chroma_integrity",
    "reset_chroma",
    "auto_repair_if_needed",
]
