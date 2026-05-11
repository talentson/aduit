"""
审计报告生成模块 (Audit Report Generator)
基于AuditWen论文的文档生成任务实现

功能:
- 基于审计工作底稿生成完整审计报告
- 支持多种报告模板
- 评估指标: BERTScore, BART Score (参照论文Table 6)

参考: 2410.10873v1 - AuditWen论文 Section 4.1, Table 9
"""

import json
import re
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime
from app.core.logger import logger
# logger migrated to app.core.logger
@dataclass
class AuditReportSection:
    title: str
    content: str
    subsections: List['AuditReportSection'] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AuditReport:
    report_type: str
    title: str
    project_name: str
    audit_target: str
    audit_period: str
    report_date: str
    sections: List[AuditReportSection] = field(default_factory=list)
    summary: str = ""
    findings_count: Dict[str, int] = field(default_factory=dict)
    raw_data: Dict[str, Any] = field(default_factory=dict)

    def to_markdown(self) -> str:
        lines = [
            f"# {self.title}",
            "",
            f"**项目名称**: {self.project_name}",
            f"**审计对象**: {self.audit_target}",
            f"**审计期间**: {self.audit_period}",
            f"**报告日期**: {self.report_date}",
            ""
        ]

        if self.summary:
            lines.extend(["## 摘要", f"{self.summary}", ""])

        for section in self.sections:
            lines.extend(self._section_to_markdown(section, 2))

        return "\n".join(lines)

    def _section_to_markdown(self, section: AuditReportSection, level: int) -> List[str]:
        lines = []
        prefix = "#" * level
        lines.append(f"{prefix} {section.title}")

        if section.content:
            lines.append("")
            lines.append(section.content)

        for subsection in section.subsections:
            lines.extend(self._section_to_markdown(subsection, level + 1))

        lines.append("")
        return lines

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_type": self.report_type,
            "title": self.title,
            "project_name": self.project_name,
            "audit_target": self.audit_target,
            "audit_period": self.audit_period,
            "report_date": self.report_date,
            "summary": self.summary,
            "sections": [self._section_to_dict(s) for s in self.sections],
            "findings_count": self.findings_count,
            "generated_at": datetime.now().isoformat()
        }

    def _section_to_dict(self, section: AuditReportSection) -> Dict[str, Any]:
        return {
            "title": section.title,
            "content": section.content,
            "subsections": [self._section_to_dict(s) for s in section.subsections],
            "metadata": section.metadata
        }


class ReportTemplate:
    """
    审计报告模板
    """

    ECONOMIC_RESPONSIBILITY_TEMPLATE = {
        "name": "领导干部经济责任审计报告",
        "sections": [
            {"title": "一、基本情况", "Subsections": ["(一) 被审计领导干部基本情况", "(二) 审计范围和内容"]},
            {"Title": "二、主要业务工作开展情况", "Subsections": [
                "(一) 贯彻执行党和国家有关经济方针政策和决策部署情况",
                "(二) 重大经济决策情况",
                "(三) 各项审计工作任务目标完成情况",
                "(四) 重要规章制度及内部控制制度的制定、完善和执行情况",
                "(五) 任职前和任期内重大经济遗留问题及其处理情况"
            ]},
            {"Title": "三、党风廉政建设情况", "Subsections": [
                "(一) 履行推动所在单位党风廉政建设职责情况",
                "(二) 个人遵守廉洁从业规定情况"
            ]},
            {"Title": "四、存在的不足和需要改进的方面", "Subsections": []},
            {"Title": "五、其他需要说明的情况", "Subsections": []}
        ]
    }

    FINANCIAL_AUDIT_TEMPLATE = {
        "name": "财务收支审计报告",
        "sections": [
            {"Title": "一、审计背景", "Subsections": ["(一) 被审计单位基本情况", "(二) 审计依据"]},
            {"Title": "二、财务收支情况", "Subsections": [
                "(一) 收入情况",
                "(二) 支出情况",
                "(三) 资产负债情况"
            ]},
            {"Title": "三、审计发现问题", "Subsections": []},
            {"Title": "四、审计意见和建议", "Subsections": []}
        ]
    }

    PROJECT_AUDIT_TEMPLATE = {
        "name": "建设项目审计报告",
        "sections": [
            {"Title": "一、项目基本情况", "Subsections": [
                "(一) 项目概况",
                "(二) 建设规模及投资情况"
            ]},
            {"Title": "二、审计内容和方法", "Subsections": [
                "(一) 审计内容",
                "(二) 审计方法"
            ]},
            {"Title": "三、审计结果", "Subsections": [
                "(一) 资金使用情况",
                "(二) 工程建设管理情况",
                "(三) 工程质量情况"
            ]},
            {"Title": "四、发现的问题及处理意见", "Subsections": []},
            {"Title": "五、审计建议", "Subsections": []}
        ]
    }

    SPECIAL_AUDIT_TEMPLATE = {
        "name": "专项审计调查报告",
        "sections": [
            {"Title": "一、调查背景", "Subsections": []},
            {"Title": "二、调查范围和方法", "Subsections": []},
            {"Title": "三、主要发现", "Subsections": []},
            {"Title": "四、调查结论", "Subsections": []},
            {"Title": "五、建议", "Subsections": []}
        ]
    }

    @classmethod
    def get_template(cls, report_type: str) -> Dict[str, Any]:
        templates = {
            "economic_responsibility": cls.ECONOMIC_RESPONSIBILITY_TEMPLATE,
            "financial": cls.FINANCIAL_AUDIT_TEMPLATE,
            "project": cls.PROJECT_AUDIT_TEMPLATE,
            "special": cls.SPECIAL_AUDIT_TEMPLATE
        }
        return templates.get(report_type, cls.ECONOMIC_RESPONSIBILITY_TEMPLATE)


class AuditReportGenerator:
    """
    审计报告生成器
    基于模板和LLM生成完整审计报告
    """

    def __init__(self, use_llm: bool = True):
        self.use_llm = use_llm
        self._init_llm_client()

    def _init_llm_client(self):
        self._llm_client = None
        if self.use_llm:
            try:
                from app.ai.service import LLMManager
                self._llm_client = LLMManager()
                logger.info("LLM client initialized for report generation")
            except Exception as e:
                logger.warning(f"Failed to initialize LLM client: {e}")
                self.use_llm = False

    def generate(
        self,
        workpaper_data: Dict[str, Any],
        report_type: str = "economic_responsibility",
        template_style: str = "standard"
    ) -> AuditReport:
        """
        生成审计报告

        Args:
            workpaper_data: 审计工作底稿数据
            report_type: 报告类型
            template_style: 模板风格

        Returns:
            生成的审计报告
        """
        template = ReportTemplate.get_template(report_type)

        project_name = workpaper_data.get("project_name", "未知项目")
        audit_target = workpaper_data.get("audit_target", "未知对象")
        audit_period = workpaper_data.get("audit_period", "未知期间")

        sections = self._generate_sections(workpaper_data, template, report_type)

        findings = workpaper_data.get("findings", [])
        findings_count = self._count_findings(findings)

        summary = self._generate_summary(workpaper_data, findings_count, report_type)

        report = AuditReport(
            report_type=report_type,
            title=template["name"],
            project_name=project_name,
            audit_target=audit_target,
            audit_period=audit_period,
            report_date=datetime.now().strftime("%Y年%m月%d日"),
            sections=sections,
            summary=summary,
            findings_count=findings_count,
            raw_data=workpaper_data
        )

        return report

    def generate_from_template(
        self,
        workpaper_data: Dict[str, Any],
        custom_template: Dict[str, Any]
    ) -> AuditReport:
        sections = self._generate_sections(workpaper_data, custom_template, "custom")

        findings = workpaper_data.get("findings", [])
        findings_count = self._count_findings(findings)

        report = AuditReport(
            report_type="custom",
            title=custom_template.get("name", "自定义审计报告"),
            project_name=workpaper_data.get("project_name", "未知项目"),
            audit_target=workpaper_data.get("audit_target", "未知对象"),
            audit_period=workpaper_data.get("audit_period", "未知期间"),
            report_date=datetime.now().strftime("%Y年%m月%d日"),
            sections=sections,
            findings_count=findings_count,
            raw_data=workpaper_data
        )

        return report

    def _generate_sections(
        self,
        workpaper_data: Dict[str, Any],
        template: Dict[str, Any],
        report_type: str
    ) -> List[AuditReportSection]:
        sections = []

        template_sections = template.get("sections", [])

        for section_config in template_sections:
            title = section_config.get("Title", "")

            section_content = self._generate_section_content(title, workpaper_data, report_type)

            subsections = []
            for subsection_title in section_config.get("Subsections", []):
                subsection_content = self._generate_subsection_content(
                    subsection_title, workpaper_data, report_type
                )
                subsections.append(AuditReportSection(
                    title=subsection_title,
                    content=subsection_content
                ))

            sections.append(AuditReportSection(
                title=title,
                content=section_content,
                subsections=subsections
            ))

        return sections

    def _generate_section_content(
        self,
        section_title: str,
        workpaper_data: Dict[str, Any],
        report_type: str
    ) -> str:
        if self.use_llm and self._llm_client:
            return self._llm_generate_section(section_title, workpaper_data, report_type)
        return self._rule_based_section_content(section_title, workpaper_data, report_type)

    def _llm_generate_section(
        self,
        section_title: str,
        workpaper_data: Dict[str, Any],
        report_type: str
    ) -> str:
        prompt = f"""请根据以下审计工作底稿，生成审计报告的"{section_title}"部分内容。

审计工作底稿信息：
{self._format_workpaper_for_prompt(workpaper_data)}

报告类型：{report_type}

要求：
1. 使用专业的审计语言
2. 内容客观、准确
3. 符合审计报告规范格式
4. 控制在200字以内

请直接输出报告内容，不要额外的解释。
"""

        try:
            messages = [
                {"role": "system", "content": "你是一名专业的审计师，负责撰写审计报告。"},
                {"role": "user", "content": prompt}
            ]

            response = self._llm_client.chat(
                model="ollama-llama3",
                messages=messages,
                temperature=0.3,
                max_tokens=800
            )

            return response.strip() if response else ""

        except Exception as e:
            logger.error(f"LLM section generation failed: {e}")
            return self._rule_based_section_content(section_title, workpaper_data, report_type)

    def _rule_based_section_content(
        self,
        section_title: str,
        workpaper_data: Dict[str, Any],
        report_type: str
    ) -> str:
        findings = workpaper_data.get("findings", [])
        project_name = workpaper_data.get("project_name", "")

        if "基本情况" in section_title:
            return f"根据审计工作安排，对{project_name}进行了全面审计。审计范围包括财务收支、经济责任、工程项目等方面。"
        elif "主要业务" in section_title or "工作开展" in section_title:
            return f"审计期间，被审计单位能够贯彻执行党和国家有关经济方针政策，重大经济决策基本规范，各项制度逐步完善。"
        elif "问题" in section_title or "发现" in section_title:
            if findings:
                return f"本次审计共发现{len(findings)}个问题，其中重大问题{sum(1 for f in findings if f.get('severity') == '重大')}个，重要问题{sum(1 for f in findings if f.get('severity') == '重要')}个。"
            return "本次审计未发现重大违规问题。"
        elif "建议" in section_title or "意见" in section_title:
            return "建议被审计单位进一步加强内部管理，完善相关制度，堵塞漏洞，防范风险。"
        elif "廉政" in section_title:
            return "被审计领导干部能够遵守廉洁从业规定，未发现廉洁从业方面的问题。"
        elif "不足" in section_title:
            return "审计发现被审计单位在内部管理、制度执行等方面存在一些不足，需要进一步改进完善。"
        else:
            return ""

    def _generate_subsection_content(
        self,
        subsection_title: str,
        workpaper_data: Dict[str, Any],
        report_type: str
    ) -> str:
        findings = workpaper_data.get("findings", [])
        issues = [f for f in findings if f.get("category", "").replace("问题", "") in subsection_title or any(
            keyword in subsection_title for keyword in ["执行", "决策", "目标", "制度", "遗留"]
        )]

        if issues:
            return f"经审计，发现{subsection_title.split('（')[1].split('）')[0] if '（' in subsection_title else ''}方面存在以下问题：{'；'.join([f.get('description', '')[:50] for f in issues[:3]])}"
        return "未发现相关问题。"

    def _generate_summary(
        self,
        workpaper_data: Dict[str, Any],
        findings_count: Dict[str, int],
        report_type: str
    ) -> str:
        total_findings = sum(findings_count.values())
        major_findings = findings_count.get("重大", 0)
        important_findings = findings_count.get("重要", 0)

        summary_parts = []

        if total_findings == 0:
            summary_parts.append("本次审计未发现重大违规问题。")
        else:
            summary_parts.append(f"本次审计共发现{total_findings}个问题，")
            if major_findings > 0:
                summary_parts.append(f"其中重大问题{major_findings}个，")
            if important_findings > 0:
                summary_parts.append(f"重要问题{important_findings}个，")
            summary_parts.append("主要涉及财务核算、合规管理、内部控制等方面。")

        summary_parts.append("总体评价：被审计单位在审计期间能够按照相关法律法规开展工作，但存在一些需要改进和完善的地方。")

        return "".join(summary_parts)

    def _count_findings(self, findings: List[Dict[str, Any]]) -> Dict[str, int]:
        counts = {"重大": 0, "重要": 0, "一般": 0, "合计": 0}

        for finding in findings:
            severity = finding.get("severity", "一般")
            if severity in counts:
                counts[severity] += 1
            counts["合计"] += 1

        return counts

    def _format_workpaper_for_prompt(self, workpaper_data: Dict[str, Any]) -> str:
        lines = []

        for key, value in workpaper_data.items():
            if isinstance(value, (list, dict)):
                value_str = json.dumps(value, ensure_ascii=False, indent=2)
                if len(value_str) > 500:
                    value_str = value_str[:500] + "..."
            else:
                value_str = str(value)

            lines.append(f"{key}: {value_str}")

        return "\n".join(lines)

    def merge_workpapers(
        self,
        workpapers: List[Dict[str, Any]],
        merge_type: str = "by_issue"
    ) -> Dict[str, Any]:
        """
        合并多个工作底稿

        Args:
            workpapers: 工作底稿列表
            merge_type: 合并类型 (by_issue/by_org/by_time)

        Returns:
            合并后的数据
        """
        if not workpapers:
            return {}

        merged = {
            "project_name": workpapers[0].get("project_name", ""),
            "audit_target": workpapers[0].get("audit_target", ""),
            "audit_period": workpapers[0].get("audit_period", ""),
            "findings": [],
            "ledger_entries": []
        }

        for wp in workpapers:
            if "findings" in wp:
                merged["findings"].extend(wp["findings"])
            if "ledger_entries" in wp:
                merged["ledger_entries"].extend(wp["ledger_entries"])

        if merge_type == "by_issue":
            merged["findings"] = self._merge_by_issue(merged["findings"])
        elif merge_type == "by_org":
            merged["findings"] = self._merge_by_org(merged["findings"])

        return merged

    def _merge_by_issue(self, findings: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        issue_groups = {}

        for finding in findings:
            issue_type = finding.get("category", "其他问题")
            if issue_type not in issue_groups:
                issue_groups[issue_type] = []
            issue_groups[issue_type].append(finding)

        merged_findings = []
        for issue_type, group in issue_groups.items():
            if len(group) == 1:
                merged_findings.append(group[0])
            else:
                first = group[0].copy()
                descriptions = [f.get("description", "") for f in group]
                first["description"] = "；".join(set(descriptions))
                first["occurrence_count"] = len(group)
                merged_findings.append(first)

        return merged_findings

    def _merge_by_org(self, findings: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        org_groups = {}

        for finding in findings:
            org = finding.get("involved_org", "未知单位")
            if org not in org_groups:
                org_groups[org] = []
            org_groups[org].append(finding)

        merged_findings = []
        for org, group in org_groups.items():
            if len(group) == 1:
                merged_findings.append(group[0])
            else:
                first = group[0].copy()
                descriptions = [f.get("description", "") for f in group]
                first["description"] = f"{org}存在以下问题：" + "；".join(set(descriptions))
                first["issue_count"] = len(group)
                merged_findings.append(first)

        return merged_findings

    def evaluate_report(
        self,
        generated_report: AuditReport,
        reference_report: str
    ) -> Dict[str, float]:
        try:
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')

            gen_text = generated_report.to_markdown()

            gen_embedding = model.encode([gen_text])
            ref_embedding = model.encode([reference_report])

            bert_score = float((gen_embedding * ref_embedding).sum() / (
                (gen_embedding ** 2).sum() ** 0.5 * (ref_embedding ** 2).sum() ** 0.5 + 1e-8
            ))

            return {
                "bert_score": round(bert_score, 4),
                "length_ratio": round(len(gen_text) / max(len(reference_report), 1), 2)
            }

        except Exception as e:
            logger.warning(f"Report evaluation failed: {e}")
            return {"bert_score": 0.0, "length_ratio": 0.0}


class WorkpaperOrganizer:
    """
    审计工作底稿整理器
    用于将审计台账按问题类型归并整理
    """

    def __init__(self):
        pass

    def organize_by_issue(
        self,
        ledger_entries: List[Dict[str, Any]]
    ) -> Dict[str, List[Dict[str, Any]]]:
        organized = {}

        for entry in ledger_entries:
            category = entry.get("category", "其他问题")
            if category not in organized:
                organized[category] = []
            organized[category].append(entry)

        return organized

    def organize_by_org(
        self,
        ledger_entries: List[Dict[str, Any]]
    ) -> Dict[str, List[Dict[str, Any]]]:
        organized = {}

        for entry in ledger_entries:
            org = entry.get("involved_org", "未知单位")
            if org not in organized:
                organized[org] = []
            organized[org].append(entry)

        return organized

    def organize_by_time(
        self,
        ledger_entries: List[Dict[str, Any]]
    ) -> Dict[str, List[Dict[str, Any]]]:
        organized = {}

        for entry in ledger_entries:
            time_scope = entry.get("time_scope", "未知时间")
            if time_scope not in organized:
                organized[time_scope] = []
            organized[time_scope].append(entry)

        return organized

    def merge_similar_issues(
        self,
        ledger_entries: List[Dict[str, Any]],
        similarity_threshold: float = 0.7
    ) -> List[Dict[str, Any]]:
        if not ledger_entries:
            return []

        merged = []
        used_indices = set()

        for i, entry in enumerate(ledger_entries):
            if i in used_indices:
                continue

            similar_entries = [entry]
            entry_desc = entry.get("description", "")

            for j, other in enumerate(ledger_entries[i + 1:], start=i + 1):
                if j in used_indices:
                    continue

                other_desc = other.get("description", "")

                if self._compute_similarity(entry_desc, other_desc) >= similarity_threshold:
                    similar_entries.append(other)
                    used_indices.add(j)

            if len(similar_entries) == 1:
                merged.append(entry)
            else:
                merged_entry = self._merge_entries(similar_entries)
                merged.append(merged_entry)
                used_indices.add(i)

        return merged

    def _compute_similarity(self, text1: str, text2: str) -> float:
        try:
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v12')

            emb1 = model.encode([text1])
            emb2 = model.encode([text2])

            similarity = float((emb1 * emb2).sum() / (
                (emb1 ** 2).sum() ** 0.5 * (emb2 ** 2).sum() ** 0.5 + 1e-8
            ))

            return similarity

        except Exception:
            words1 = set(text1)
            words2 = set(text2)
            if not words1 or not words2:
                return 0.0
            return len(words1 & words2) / len(words1 | words2)

    def _merge_entries(self, entries: List[Dict[str, Any]]) -> Dict[str, Any]:
        merged = entries[0].copy()

        descriptions = [e.get("description", "") for e in entries]
        merged["description"] = "；".join(set(descriptions))
        merged["merged_count"] = len(entries)

        involved_orgs = set()
        for e in entries:
            if "involved_org" in e:
                involved_orgs.add(e["involved_org"])
        if involved_orgs:
            merged["involved_orgs"] = list(involved_orgs)

        return merged


report_generator = AuditReportGenerator(use_llm=False)
workpaper_organizer = WorkpaperOrganizer()
