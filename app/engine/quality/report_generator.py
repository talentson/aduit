import json
from datetime import datetime
from pathlib import Path
from typing import Optional

from app.core.logger import logger
from app.engine.quality.interfaces import QualityReport


class ReportGenerator:
    def __init__(self, output_dir: Path = Path("app/data/quality_reports")):
        self._output_dir = output_dir
        self._output_dir.mkdir(parents=True, exist_ok=True)

    def save(self, report: QualityReport) -> Path:
        json_path = self._output_dir / f"{report.report_id}.json"
        data = {
            "report_id": report.report_id,
            "generated_at": report.generated_at,
            "scan_type": report.scan_type,
            "summary": {
                "total_entries": report.total_entries,
                "healthy_entries": report.healthy_entries,
                "problematic_entries": report.problematic_entries,
                "overall_score": report.overall_score,
                "dimension_scores": report.dimension_scores,
            },
            "issues": [
                {
                    "id": i.id,
                    "dimension": i.dimension,
                    "severity": i.severity,
                    "entry_id": i.entry_id,
                    "field": i.field,
                    "description": i.description,
                    "suggestion": i.suggestion,
                    "auto_fixable": i.auto_fixable,
                }
                for i in report.issues
            ],
            "fixes": report.fixes,
        }
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info(f"质量报告已保存: {json_path}")

        md_path = self._output_dir / f"{report.report_id}.md"
        self._save_markdown(report, md_path)
        return json_path

    def _save_markdown(self, report: QualityReport, path: Path) -> None:
        critical = [i for i in report.issues if i.severity == "critical"]
        high = [i for i in report.issues if i.severity == "high"]
        medium = [i for i in report.issues if i.severity == "medium"]
        low = [i for i in report.issues if i.severity == "low"]

        pct = 0.0
        if report.total_entries > 0:
            pct = report.healthy_entries / report.total_entries * 100

        lines = [
            f"# 知识库数据质量报告",
            f"",
            f"**报告ID**: {report.report_id} | **扫描时间**: {report.generated_at} | **类型**: {report.scan_type}",
            f"",
            f"## 总览",
            f"",
            f"| 指标 | 值 |",
            f"|------|----|",
            f"| 总条目数 | {report.total_entries} |",
            f"| 健康条目 | {report.healthy_entries} ({pct:.1f}%) |",
            f"| 问题条目 | {report.problematic_entries} |",
            f"| **综合得分** | **{report.overall_score*100:.0f}/100** |",
            f"",
            f"## 六维评分",
            f"",
            f"| 维度 | 得分 | 状态 |",
            f"|------|------|------|",
        ]
        for dim, score in report.dimension_scores.items():
            status = "✅" if score >= 0.9 else ("⚠️" if score >= 0.7 else "🔴")
            lines.append(f"| {dim} | {score*100:.0f} | {status} |")

        lines.extend([
            f"",
            f"## 问题统计",
            f"",
            f"| 严重度 | 数量 |",
            f"|--------|------|",
            f"| 🔴 Critical | {len(critical)} |",
            f"| 🟠 High | {len(high)} |",
            f"| 🟡 Medium | {len(medium)} |",
            f"| 🟢 Low | {len(low)} |",
            f"",
            f"## 修复记录",
            f"",
            f"- 自动修复: {report.fixes.get('auto_fixed', 0)} 项",
            f"- 待确认: {report.fixes.get('pending_review', 0)} 项",
            f"- 无法修复: {report.fixes.get('unfixable', 0)} 项",
        ])

        if critical:
            lines.append(f"")
            lines.append(f"## 🔴 严重问题 ({len(critical)})")
            for i in critical:
                lines.append(f"- **条目 {i.entry_id}**: {i.description} (字段: {i.field})")

        if high:
            lines.append(f"")
            lines.append(f"## 🟠 高优先级问题 ({len(high)})")
            for i in high[:20]:
                lines.append(f"- **条目 {i.entry_id}**: {i.description}")

        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        logger.info(f"Markdown报告已保存: {path}")

    def load_latest(self) -> Optional[QualityReport]:
        json_files = sorted(self._output_dir.glob("*.json"), reverse=True)
        if not json_files:
            return None
        with open(json_files[0], "r", encoding="utf-8") as f:
            data = json.load(f)
        report = QualityReport()
        report.report_id = data.get("report_id", "")
        report.generated_at = data.get("generated_at", "")
        report.scan_type = data.get("scan_type", "full")
        summary = data.get("summary", {})
        report.total_entries = summary.get("total_entries", 0)
        report.healthy_entries = summary.get("healthy_entries", 0)
        report.problematic_entries = summary.get("problematic_entries", 0)
        report.overall_score = summary.get("overall_score", 0.0)
        report.dimension_scores = summary.get("dimension_scores", {})
        report.fixes = data.get("fixes", {})
        return report