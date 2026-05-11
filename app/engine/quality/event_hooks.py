from typing import Any, Dict

from app.core.logger import logger


class QualityEventHook:
    def __init__(self, quality_engine=None):
        self._engine = quality_engine

    def after_add(self, entry_id: str, data: Dict[str, Any]) -> None:
        if not self._engine:
            return
        try:
            issues = self._engine.incremental_scan(entry_id)
            if issues:
                logger.info(f"新增条目 {entry_id}: 检测到 {len(issues)} 个质量问题，已自动修复")
        except Exception as e:
            logger.error(f"after_add 质量检查失败: {e}")

    def after_update(self, entry_id: str, data: Dict[str, Any]) -> None:
        if not self._engine:
            return
        try:
            issues = self._engine.incremental_scan(entry_id)
            if issues:
                logger.info(f"更新条目 {entry_id}: 检测到 {len(issues)} 个质量问题")
        except Exception as e:
            logger.error(f"after_update 质量检查失败: {e}")

    def after_delete(self, entry_id: str) -> None:
        if not self._engine:
            return
        try:
            entries = self._engine._store.get_active_entries()
            for checker in self._engine._checkers:
                if checker.dimension == "relation":
                    issues = checker.check(entries)
                    if issues:
                        logger.info(f"删除条目 {entry_id}: 检测到 {len(issues)} 个关系问题，已自动修复")
                        self._engine.auto_fix(issues)
        except Exception as e:
            logger.error(f"after_delete 质量检查失败: {e}")