import time
from typing import Any, Dict, List

from app.core.logger import logger
from app.engine.quality.interfaces import (
    QualityIssue, QualityReport, FixReport, QualityChecker, Fixer
)
from app.engine.quality.checkers.completeness_checker import CompletenessChecker
from app.engine.quality.checkers.accuracy_checker import AccuracyChecker
from app.engine.quality.checkers.consistency_checker import ConsistencyChecker
from app.engine.quality.checkers.timeliness_checker import TimelinessChecker
from app.engine.quality.checkers.usability_checker import UsabilityChecker
from app.engine.quality.checkers.relation_checker import RelationChecker
from app.engine.quality.fixers.completeness_fixer import CompletenessFixer
from app.engine.quality.fixers.relation_fixer import RelationFixer
from app.engine.quality.fixers.timeliness_fixer import TimelinessFixer
from app.engine.quality.fixers.dedup_fixer import DedupFixer
from app.engine.quality.report_generator import ReportGenerator


DIMENSION_WEIGHTS = {
    "completeness": 0.25,
    "accuracy": 0.25,
    "consistency": 0.15,
    "timeliness": 0.15,
    "usability": 0.10,
    "relation": 0.10,
}


class QualityEngine:
    def __init__(self, store, search=None, config=None):
        self._store = store
        self._search = search
        self._config = config
        self._auto_fix_enabled = getattr(config, "QUALITY_AUTO_FIX_ENABLED", True) if config else True

        llm_client = None

        self._checkers: List[QualityChecker] = [
            CompletenessChecker(
                getattr(config, "QUALITY_MIN_CONTENT_LENGTH", 20) if config else 20
            ),
            AccuracyChecker(llm_client=llm_client),
            ConsistencyChecker(llm_client=llm_client),
            TimelinessChecker(),
            UsabilityChecker(
                store, search,
                getattr(config, "QUALITY_DUPLICATE_SIMILARITY", 0.85) if config else 0.85
            ),
            RelationChecker(store),
        ]

        self._fixers: List[Fixer] = [
            CompletenessFixer(store),
            RelationFixer(store),
            TimelinessFixer(store),
            DedupFixer(store),
        ]

        self._report_generator = ReportGenerator()
        self._last_scan_time: float = 0

    def full_scan(self) -> QualityReport:
        logger.info("开始全量质量扫描...")
        start = time.time()
        entries = self._store.get_active_entries()
        total = len(entries)

        all_issues: List[QualityIssue] = []
        for checker in self._checkers:
            try:
                issues = checker.check(entries)
                all_issues.extend(issues)
                logger.info(f"  {checker.dimension}: {len(issues)} 个问题")
            except Exception as e:
                logger.error(f"检查器 {checker.dimension} 失败: {e}")

        problematic_ids: set = set()
        for issue in all_issues:
            problematic_ids.add(issue.entry_id)

        fix_report = FixReport()
        if self._auto_fix_enabled:
            fix_report = self.auto_fix(all_issues)

        dimension_scores = {}
        for dim in DIMENSION_WEIGHTS:
            dim_issues = sum(1 for i in all_issues if i.dimension == dim)
            dim_score = max(0.0, (total - dim_issues) / max(total, 1))
            dimension_scores[dim] = round(dim_score, 4)

        overall = sum(
            dimension_scores.get(dim, 0) * weight
            for dim, weight in DIMENSION_WEIGHTS.items()
        )

        report = QualityReport(
            scan_type="full",
            total_entries=total,
            healthy_entries=total - len(problematic_ids),
            problematic_entries=len(problematic_ids),
            overall_score=round(overall, 4),
            dimension_scores=dimension_scores,
            issues=all_issues,
            fixes={
                "auto_fixed": fix_report.fixed_count,
                "pending_review": fix_report.pending_count,
                "unfixable": fix_report.unfixable_count,
            },
        )

        self._last_scan_time = time.time()
        elapsed = time.time() - start
        logger.info(f"全量扫描完成: 得分={report.overall_score:.2f}, 耗时={elapsed:.1f}s")
        self._report_generator.save(report)
        return report

    def incremental_scan(self, entry_id: str) -> List[QualityIssue]:
        entry = self._store.get_entry(entry_id)
        if not entry:
            return []
        all_issues = []
        for checker in self._checkers:
            try:
                if hasattr(checker, 'check_single'):
                    issues = checker.check_single(entry)
                    all_issues.extend(issues)
            except Exception as e:
                logger.error(f"增量检查 {checker.dimension} 失败: {e}")

        if self._auto_fix_enabled:
            self.auto_fix(all_issues)

        return all_issues

    def auto_fix(self, issues: List[QualityIssue]) -> FixReport:
        report = FixReport()
        self._store._suspend_quality_hooks = True
        try:
            for issue in issues:
                if not issue.auto_fixable:
                    report.unfixable_count += 1
                    continue
                fixed = False
                for fixer in self._fixers:
                    try:
                        if fixer.can_fix(issue):
                            result = fixer.fix(issue)
                            if result.get("success"):
                                report.fixed_count += 1
                                report.details.append({"issue_id": issue.id, "fixer": fixer.fixer_name, "result": result})
                                fixed = True
                                break
                    except Exception as e:
                        logger.error(f"修复器 {fixer.fixer_name} 失败: {e}")
                if not fixed:
                    report.pending_count += 1
        finally:
            self._store._suspend_quality_hooks = False
        return report

    def get_health_score(self) -> Dict[str, float]:
        entries = self._store.get_active_entries()
        total = len(entries)
        if total == 0:
            return {"overall": 1.0, "completeness": 1.0, "accuracy": 1.0,
                    "consistency": 1.0, "timeliness": 1.0, "usability": 1.0, "relation": 1.0}

        all_issues = []
        for checker in self._checkers:
            try:
                all_issues.extend(checker.check(entries))
            except Exception:
                pass

        scores = {}
        for dim in DIMENSION_WEIGHTS:
            dim_issues = sum(1 for i in all_issues if i.dimension == dim)
            scores[dim] = round(max(0.0, (total - dim_issues) / total), 4)

        overall = sum(scores.get(dim, 0) * w for dim, w in DIMENSION_WEIGHTS.items())
        scores["overall"] = round(overall, 4)
        return scores