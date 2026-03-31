import os
import json
from typing import List, Optional, Callable, Dict, Any
from datetime import datetime
from jinja2 import Template
from ..models import (
    ReviewReport, ComplianceReviewReport, CollusionDetectionReport,
    RiskLevel, ComplianceLevel, ComplianceCheckResult,
    BidPairAnalysis, DetectionEvidence, EvidenceLevel, RequirementCategory
)


class ReportGenerator:
    def generate_compliance_report(
        self,
        report: ComplianceReviewReport,
        output_path: str,
        format: str = "markdown"
    ) -> str:
        if format == "markdown":
            return self._generate_markdown_compliance_report(report, output_path)
        elif format == "html":
            return self._generate_html_compliance_report(report, output_path)
        elif format == "json":
            return self._generate_json_compliance_report(report, output_path)
        else:
            raise ValueError(f"Unsupported format: {format}")

    def generate_collusion_report(
        self,
        report: CollusionDetectionReport,
        output_path: str,
        format: str = "markdown"
    ) -> str:
        if format == "markdown":
            return self._generate_markdown_collusion_report(report, output_path)
        elif format == "html":
            return self._generate_html_collusion_report(report, output_path)
        elif format == "json":
            return self._generate_json_collusion_report(report, output_path)
        else:
            raise ValueError(f"Unsupported format: {format}")

    def generate_combined_report(
        self,
        review_report: ReviewReport,
        output_path: str,
        format: str = "markdown"
    ) -> str:
        if format == "markdown":
            return self._generate_markdown_combined_report(review_report, output_path)
        elif format == "json":
            return self._generate_json_combined_report(review_report, output_path)
        else:
            raise ValueError(f"Unsupported format: {format}")

    def _generate_json_compliance_report(
        self,
        report: ComplianceReviewReport,
        output_path: str
    ) -> str:
        json_data = self._compliance_report_to_dict(report)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(json_data, f, ensure_ascii=False, indent=2)
        return output_path

    def _generate_json_collusion_report(
        self,
        report: CollusionDetectionReport,
        output_path: str
    ) -> str:
        json_data = self._collusion_report_to_dict(report)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(json_data, f, ensure_ascii=False, indent=2)
        return output_path

    def _generate_json_combined_report(
        self,
        review_report: ReviewReport,
        output_path: str
    ) -> str:
        json_data = {
            "overall_risk_level": review_report.overall_risk_level.value,
            "summary": review_report.summary,
            "recommendations": review_report.recommendations,
            "compliance_report": None,
            "collusion_report": None
        }
        if review_report.compliance_report:
            json_data["compliance_report"] = self._compliance_report_to_dict(review_report.compliance_report)
        if review_report.collusion_report:
            json_data["collusion_report"] = self._collusion_report_to_dict(review_report.collusion_report)

        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(json_data, f, ensure_ascii=False, indent=2)
        return output_path

    def _compliance_report_to_dict(self, report: ComplianceReviewReport) -> Dict[str, Any]:
        return {
            "tender_file": report.tender_file,
            "bid_file": report.bid_file,
            "review_timestamp": (report.review_timestamp or datetime.now()).isoformat(),
            "total_requirements": report.total_requirements,
            "compliance_stats": {k.value: v for k, v in report.compliance_stats.items()},
            "critical_violations_count": len(report.critical_violations),
            "results": [
                {
                    "requirement": {
                        "id": r.requirement.id,
                        "category": r.requirement.category.value,
                        "text": r.requirement.text,
                        "is_critical": r.requirement.is_critical
                    },
                    "compliance_level": r.compliance_level.value,
                    "similarity_score": r.response.similarity_score if r.response else None,
                    "ai_opinion": r.ai_opinion,
                    "evidence_refs": r.evidence_refs
                }
                for r in report.results
            ]
        }

    def _collusion_report_to_dict(self, report: CollusionDetectionReport) -> Dict[str, Any]:
        return {
            "bid_files": report.bid_files,
            "analysis_timestamp": (report.analysis_timestamp or datetime.now()).isoformat(),
            "total_pairs": report.total_pairs,
            "risk_distribution": {k.value: v for k, v in report.risk_distribution.items()},
            "pair_analyses": [
                {
                    "bid_pair": list(analysis.bid_pair),
                    "risk_level": analysis.risk_level.value,
                    "risk_score": analysis.risk_score,
                    "evidence_count": analysis.evidence_count,
                    "evidences": [
                        {
                            "dimension": e.dimension.value,
                            "level": e.level.value,
                            "description": e.description,
                            "evidence_text": e.evidence_text,
                            "source_pages": e.source_pages,
                            "similarity_score": e.similarity_score
                        }
                        for e in analysis.evidences
                    ],
                    "summary": analysis.summary
                }
                for analysis in report.pair_analyses
            ]
        }

    def _generate_markdown_compliance_report(
        self,
        report: ComplianceReviewReport,
        output_path: str
    ) -> str:
        md_content = self._build_compliance_markdown(report)

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(md_content)

        return output_path

    def _build_compliance_markdown(self, report: ComplianceReviewReport) -> str:
        timestamp = report.review_timestamp or datetime.now()

        lines = [
            "# 投标符合性审查报告",
            "",
            f"**招标文件**: {report.tender_file}",
            f"**投标文件**: {report.bid_file}",
            f"**审查时间**: {timestamp.strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "---",
            "",
            "## 审查概览",
            "",
            f"**总要求项数**: {report.total_requirements}",
            "",
            "### 符合程度分布",
            "",
            "| 符合程度 | 数量 | 占比 |",
            "|---------|------|------|",
        ]

        for level, count in report.compliance_stats.items():
            if count > 0:
                percentage = (count / report.total_requirements * 100) if report.total_requirements > 0 else 0
                lines.append(f"| {level.value} | {count} | {percentage:.1f}% |")

        lines.extend([
            "",
            "### 风险指标",
            "",
        ])

        if report.critical_violations:
            lines.append(f"⚠️ **发现 {len(report.critical_violations)} 项否决性条款不符合！**")
            lines.append("")
        else:
            lines.append("✅ **所有否决性条款均符合要求**")
            lines.append("")

        lines.extend([
            "## 详细审查结果",
            "",
            "### 按分类查看",
            "",
        ])

        categorized = self._categorize_results(report.results)

        for category, results in categorized.items():
            lines.append(f"#### {category.value}")
            lines.append("")

            for result in results:
                status_icon = self._get_compliance_icon(result.compliance_level)
                lines.append(f"##### {status_icon} {result.requirement.text[:80]}{'...' if len(result.requirement.text) > 80 else ''}")
                lines.append("")
                lines.append(f"- **分类**: {result.requirement.category.value}")
                lines.append(f"- **符合程度**: {result.compliance_level.value}")

                if result.requirement.is_critical:
                    lines.append(f"- **否决性条款**: 🔴 是")

                if result.response:
                    lines.append(f"- **相似度**: {result.response.similarity_score:.2%}")
                    lines.append(f"- **证据页码**: {', '.join(result.evidence_refs) if result.evidence_refs else 'N/A'}")

                lines.append("")
                lines.append(f"> **AI审查意见**: {result.ai_opinion}")
                lines.append("")

        return "\n".join(lines)

    def _categorize_results(self, results: List[ComplianceCheckResult]) -> dict:
        categorized = {}
        for result in results:
            cat = result.requirement.category
            if cat not in categorized:
                categorized[cat] = []
            categorized[cat].append(result)
        return categorized

    def _get_compliance_icon(self, level: ComplianceLevel) -> str:
        icons = {
            ComplianceLevel.FULL: "✅",
            ComplianceLevel.PARTIAL: "⚠️",
            ComplianceLevel.NON_COMPLIANT: "❌",
            ComplianceLevel.NOT_FOUND: "❓",
            ComplianceLevel.NOT_APPLICABLE: "➖"
        }
        return icons.get(level, "❓")

    def _generate_html_compliance_report(
        self,
        report: ComplianceReviewReport,
        output_path: str
    ) -> str:
        template_str = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>投标符合性审查报告</title>
    <style>
        body { font-family: "Microsoft YaHei", Arial, sans-serif; max-width: 1200px; margin: 0 auto; padding: 20px; }
        h1 { color: #2c3e50; border-bottom: 3px solid #3498db; padding-bottom: 10px; }
        h2 { color: #34495e; margin-top: 30px; }
        .summary { background: #f8f9fa; padding: 20px; border-radius: 8px; margin: 20px 0; }
        table { width: 100%; border-collapse: collapse; margin: 20px 0; }
        th, td { border: 1px solid #ddd; padding: 12px; text-align: left; }
        th { background-color: #3498db; color: white; }
        .result-item { background: #fff; border-left: 4px solid #3498db; padding: 15px; margin: 15px 0; }
        .full { border-left-color: #27ae60; }
        .partial { border-left-color: #f39c12; }
        .non-compliant { border-left-color: #e74c3c; }
        .critical { background: #ffeaea; }
        blockquote { background: #f0f0f0; padding: 10px; border-radius: 4px; margin: 10px 0; }
    </style>
</head>
<body>
    <h1>📋 投标符合性审查报告</h1>
    <div class="summary">
        <p><strong>招标文件:</strong> {{ tender_file }}</p>
        <p><strong>投标文件:</strong> {{ bid_file }}</p>
        <p><strong>审查时间:</strong> {{ timestamp }}</p>
        <p><strong>总要求项数:</strong> {{ total_requirements }}</p>
    </div>

    <h2>📊 符合程度分布</h2>
    <table>
        <tr><th>符合程度</th><th>数量</th><th>占比</th></tr>
        {% for level, count in stats.items() %}
        <tr><td>{{ level }}</td><td>{{ count }}</td><td>{{ (count / total_requirements * 100)|round(1) }}%</td></tr>
        {% endfor %}
    </table>

    <h2>⚠️ 风险提示</h2>
    {% if critical_violations %}
    <p style="color: #e74c3c; font-weight: bold;">发现 {{ critical_violations|length }} 项否决性条款不符合！</p>
    {% else %}
    <p style="color: #27ae60;">✅ 所有否决性条款均符合要求</p>
    {% endif %}

    <h2>📋 详细审查结果</h2>
    {% for result in results %}
    <div class="result-item {% if result.requirement.is_critical %}critical{% endif %} {{ result.compliance_level.name|lower }}">
        <h3>{{ result.requirement.text[:80] }}{% if result.requirement.text|length > 80 %}...{% endif %}</h3>
        <p><strong>分类:</strong> {{ result.requirement.category.value }} | <strong>符合程度:</strong> {{ result.compliance_level.value }}</p>
        {% if result.requirement.is_critical %}<p>🔴 否决性条款</p>{% endif %}
        {% if result.response %}<p><strong>相似度:</strong> {{ (result.response.similarity_score * 100)|round(2) }}%</p>{% endif %}
        <blockquote>{{ result.ai_opinion }}</blockquote>
    </div>
    {% endfor %}
</body>
</html>
"""
        template = Template(template_str)
        html_content = template.render(
            tender_file=report.tender_file,
            bid_file=report.bid_file,
            timestamp=(report.review_timestamp or datetime.now()).strftime('%Y-%m-%d %H:%M:%S'),
            total_requirements=report.total_requirements,
            stats=report.compliance_stats,
            critical_violations=report.critical_violations,
            results=report.results
        )

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html_content)

        return output_path

    def _generate_markdown_collusion_report(
        self,
        report: CollusionDetectionReport,
        output_path: str
    ) -> str:
        md_content = self._build_collusion_markdown(report)

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(md_content)

        return output_path

    def _build_collusion_markdown(self, report: CollusionDetectionReport) -> str:
        timestamp = report.analysis_timestamp or datetime.now()

        lines = [
            "# 串通投标检测报告",
            "",
            f"**分析时间**: {timestamp.strftime('%Y-%m-%d %H:%M:%S')}",
            f"**分析的投标文件数**: {len(report.bid_files)}",
            f"**分析投标对数**: {report.total_pairs}",
            "",
            "---",
            "",
            "## 风险分布概览",
            "",
            "| 风险等级 | 投标对数 |",
            "|---------|--------|",
        ]

        risk_colors = {
            RiskLevel.HIGH: "🔴",
            RiskLevel.MEDIUM: "🟡",
            RiskLevel.LOW: "🟢"
        }

        total_with_risk = sum(report.risk_distribution.values())

        for level, count in report.risk_distribution.items():
            if count > 0:
                lines.append(f"| {risk_colors.get(level, '')} {level.value} | {count} |")

        lines.extend([
            "",
            "## 详细分析结果",
            "",
        ])

        for pair_analysis in report.pair_analyses:
            lines.append(self._build_pair_analysis_section(pair_analysis))

        lines.extend([
            "",
            "---",
            "",
            "## 八维度分析体系说明",
            "",
            "### 一级证据（直接证据）",
            "| 维度 | 说明 | 可信度 |",
            "|------|------|--------|",
            "| 人员信息重叠 | 相同项目经理、相同联系电话、关联银行账户 | 高 |",
            "| 企业实质关联 | 关联企业、同一控制人 | 高 |",
            "",
            "### 二级证据（间接证据）",
            "| 维度 | 说明 | 可信度 |",
            "|------|------|--------|",
            "| 技术方案雷同 | 大段相似、相同分包商 | 中 |",
            "| 报价异常关联 | 固定比例、规律性报价 | 中 |",
            "| 资质业绩重叠 | 使用相同业绩 | 中 |",
            "",
            "### 三级线索（辅助线索）",
            "| 维度 | 说明 | 可信度 |",
            "|------|------|--------|",
            "| 文档格式一致 | 目录结构完全一致 | 低 |",
            "| 异常表述雷同 | 相同错别字、相同表述 | 低 |",
            "| 文档元数据关联 | PDF创建工具相同 | 低 |",
            "",
            "---",
            "",
            "## 风险等级判定标准",
            "",
            "| 等级 | 判定条件 | 建议操作 |",
            "|------|---------|---------|",
            "| 🔴 高风险 | 存在一级证据 | 建议立案调查 |",
            "| 🟡 中风险 | 存在多项二级证据 | 建议人工复核 |",
            "| 🟢 低风险 | 仅存在三级线索 | 可作为参考 |",
        ])

        return "\n".join(lines)

    def _build_pair_analysis_section(self, analysis: BidPairAnalysis) -> str:
        lines = [
            f"### {analysis.bid_pair[0]} vs {analysis.bid_pair[1]}",
            "",
            f"**风险等级**: {self._get_risk_icon(analysis.risk_level)} {analysis.risk_level.value}",
            f"**风险评分**: {analysis.risk_score:.2%}",
            "",
            "#### 证据统计",
            "",
            "| 证据等级 | 数量 |",
            "|---------|------|",
            f"| {EvidenceLevel.DIRECT.value} | {sum(1 for e in analysis.evidences if e.level == EvidenceLevel.DIRECT)} |",
            f"| {EvidenceLevel.INDIRECT.value} | {sum(1 for e in analysis.evidences if e.level == EvidenceLevel.INDIRECT)} |",
            f"| {EvidenceLevel.AUXILIARY.value} | {sum(1 for e in analysis.evidences if e.level == EvidenceLevel.AUXILIARY)} |",
            "",
        ]

        if analysis.evidences:
            lines.append("#### 证据详情")
            lines.append("")

            for evidence in analysis.evidences:
                lines.append(f"**[{evidence.level.value}]** {evidence.dimension.value}")
                lines.append("")
                lines.append(f"- {evidence.description}")
                lines.append("")
                lines.append(f"> {evidence.evidence_text[:200]}{'...' if len(evidence.evidence_text) > 200 else ''}")
                lines.append("")
                if evidence.source_pages:
                    lines.append(f"*来源页码: {', '.join(map(str, evidence.source_pages))}*")
                lines.append("")

        return "\n".join(lines)

    def _get_risk_icon(self, level: RiskLevel) -> str:
        icons = {
            RiskLevel.HIGH: "🔴",
            RiskLevel.MEDIUM: "🟡",
            RiskLevel.LOW: "🟢",
            RiskLevel.NONE: "⚪"
        }
        return icons.get(level, "⚪")

    def _generate_html_collusion_report(
        self,
        report: CollusionDetectionReport,
        output_path: str
    ) -> str:
        template_str = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>串通投标检测报告</title>
    <style>
        body { font-family: "Microsoft YaHei", Arial, sans-serif; max-width: 1200px; margin: 0 auto; padding: 20px; }
        h1 { color: #2c3e50; border-bottom: 3px solid #e74c3c; padding-bottom: 10px; }
        .summary { background: #f8f9fa; padding: 20px; border-radius: 8px; margin: 20px 0; }
        table { width: 100%; border-collapse: collapse; margin: 20px 0; }
        th, td { border: 1px solid #ddd; padding: 12px; text-align: left; }
        .evidence { background: #fff; border-left: 4px solid #3498db; padding: 15px; margin: 15px 0; }
        .direct { border-left-color: #e74c3c; }
        .indirect { border-left-color: #f39c12; }
        .auxiliary { border-left-color: #95a5a6; }
        blockquote { background: #f0f0f0; padding: 10px; border-radius: 4px; margin: 10px 0; }
        .high-risk { color: #e74c3c; font-weight: bold; }
        .medium-risk { color: #f39c12; font-weight: bold; }
        .low-risk { color: #27ae60; }
    </style>
</head>
<body>
    <h1>🔍 串通投标检测报告</h1>
    <div class="summary">
        <p><strong>分析时间:</strong> {{ timestamp }}</p>
        <p><strong>分析的投标文件数:</strong> {{ bid_count }}</p>
        <p><strong>分析投标对数:</strong> {{ total_pairs }}</p>
    </div>

    <h2>📊 风险分布</h2>
    <table>
        <tr><th>风险等级</th><th>投标对数</th></tr>
        {% for level, count in risk_dist.items() %}
        <tr><td>{{ level }}</td><td>{{ count }}</td></tr>
        {% endfor %}
    </table>

    <h2>🔎 详细分析</h2>
    {% for analysis in pair_analyses %}
    <div class="evidence">
        <h3>{{ analysis.bid_pair[0] }} vs {{ analysis.bid_pair[1] }}</h3>
        <p><strong>风险等级:</strong> <span class="{{ analysis.risk_level.name|lower }}-risk">{{ analysis.risk_level.value }}</span></p>
        <p><strong>风险评分:</strong> {{ (analysis.risk_score * 100)|round(2) }}%</p>
        <p><strong>证据数量:</strong> 直接{{ analysis.evidences|selectattr('level.value', 'equalto', '一级证据')|list|length }} / 间接{{ analysis.evidences|selectattr('level.value', 'equalto', '二级证据')|list|length }} / 辅助{{ analysis.evidences|selectattr('level.value', 'equalto', '三级线索')|list|length }}</p>
    </div>
    {% endfor %}
</body>
</html>
"""
        template = Template(template_str)
        html_content = template.render(
            timestamp=report.analysis_timestamp.strftime('%Y-%m-%d %H:%M:%S'),
            bid_count=len(report.bid_files),
            total_pairs=report.total_pairs,
            risk_dist=report.risk_distribution,
            pair_analyses=report.pair_analyses
        )

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html_content)

        return output_path

    def _generate_markdown_combined_report(
        self,
        review_report: ReviewReport,
        output_path: str
    ) -> str:
        lines = [
            "# 招投标文件综合审查报告",
            "",
            f"**生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            "---",
            "",
            "## 总体风险评估",
            "",
            f"**综合风险等级**: {self._get_risk_icon(review_report.overall_risk_level)} {review_report.overall_risk_level.value}",
            "",
        ]

        if review_report.compliance_report:
            lines.extend([
                "## 符合性审查摘要",
                "",
                f"- 招标文件: {review_report.compliance_report.tender_file}",
                f"- 投标文件: {review_report.compliance_report.bid_file}",
                f"- 总要求项数: {review_report.compliance_report.total_requirements}",
                f"- 否决性条款违规: {len(review_report.compliance_report.critical_violations)} 项",
                "",
            ])

        if review_report.collusion_report:
            lines.extend([
                "## 串标检测摘要",
                "",
                f"- 分析投标对数: {review_report.collusion_report.total_pairs}",
                f"- 高风险对数: {review_report.collusion_report.risk_distribution.get(RiskLevel.HIGH, 0)}",
                f"- 中风险对数: {review_report.collusion_report.risk_distribution.get(RiskLevel.MEDIUM, 0)}",
                f"- 低风险对数: {review_report.collusion_report.risk_distribution.get(RiskLevel.LOW, 0)}",
                "",
            ])

        lines.extend([
            "## 审查结论",
            "",
            review_report.summary,
            "",
            "## 建议措施",
            "",
        ])

        for idx, rec in enumerate(review_report.recommendations, 1):
            lines.append(f"{idx}. {rec}")

        lines.extend([
            "",
            "---",
            "",
            "## 完整报告",
            "",
            "如需查看完整的符合性审查报告或串标检测报告，请参考相应章节。",
        ])

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("\n".join(lines))

        return output_path