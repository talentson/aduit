"""R46-R55: 报告生成服务 - 持久化报告 + 模板 + 多格式导出 + AI摘要 (统一版)。

设计要点:
  - 报告持久化到数据库(reports / report_templates)
  - 支持 3 种格式: markdown / html / json
  - 内置 4 个模板: 标准 / 简洁 / 详细 / 摘要
  - 模板支持占位符 {{var}} 替换
  - 报告状态: draft → final → archived
  - R22 合并: 原 ReportService 的 AI 摘要 + 缓存功能整合到此
"""
from __future__ import annotations

import json
import re
import time
import uuid
from datetime import UTC, datetime
from threading import Lock
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.infrastructure.models import Report, ReportTemplate
from app.services.finding_service import normalize_severity

logger = get_logger("audit.report_gen")


# ──────────────────────────────────────────────────────────
# 模板占位符
# ──────────────────────────────────────────────────────────

_VAR_PATTERN = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z_][a-zA-Z0-9_]*)*)\s*\}\}")


def _render_template(content: str, variables: dict) -> str:
    """简单的 {{var}} 占位符替换。"""
    def _replace(m):
        path = m.group(1)
        cur: Any = variables
        for part in path.split("."):
            if isinstance(cur, dict):
                cur = cur.get(part, "")
            else:
                return m.group(0)
        return str(cur) if cur is not None else ""
    return _VAR_PATTERN.sub(_replace, content)


# ──────────────────────────────────────────────────────────
# 报告渲染器
# ──────────────────────────────────────────────────────────

def _render_markdown_report(
    title: str,
    project_name: str,
    project_id: str,
    audit_period: str | None,
    summary: str,
    issues: list[dict],
    total_amount: float,
    risk_level: str,
    workpaper_conclusion: str = "",
    generated_by: str = "",
) -> str:
    """渲染完整 Markdown 报告。"""
    sev_count = {"high": 0, "medium": 0, "low": 0}
    category_count: dict[str, int] = {}
    for iss in issues:
        sev = str(iss.get("severity", "low")).lower()
        if sev in sev_count:
            sev_count[sev] += 1
        cat = str(iss.get("category", "未分类"))
        category_count[cat] = category_count.get(cat, 0) + 1

    lines: list[str] = []
    lines.append(f"# {title}")
    lines.append("")
    lines.append(f"> 报告类型:审计报告 | 项目:{project_name} | 风险等级:{risk_level.upper()}")
    lines.append(f"> 生成时间:{datetime.now(UTC).isoformat()}")
    if generated_by:
        lines.append(f"> 编制人:{generated_by}")
    lines.append("")
    lines.append("## 一、项目概况")
    lines.append("")
    lines.append(f"- **项目名称**:{project_name}")
    lines.append(f"- **项目 ID**:`{project_id[:8]}`")
    if audit_period:
        lines.append(f"- **审计期间**:{audit_period}")
    lines.append(f"- **风险等级**:{risk_level.upper()}")
    lines.append(f"- **问题总数**:{len(issues)} 个(高风险 {sev_count['high']}、中风险 {sev_count['medium']}、低风险 {sev_count['low']})")
    lines.append(f"- **涉及总金额**:{total_amount:,.2f} 元")
    lines.append("")

    lines.append("## 二、审计摘要")
    lines.append("")
    lines.append(summary or "无")
    lines.append("")

    lines.append("## 三、问题分布")
    lines.append("")
    lines.append("### 3.1 严重度分布")
    for sev, cnt in sev_count.items():
        if cnt > 0:
            lines.append(f"- **{sev}**:{cnt} 个")
    lines.append("")
    lines.append("### 3.2 分类分布")
    for cat, cnt in sorted(category_count.items(), key=lambda x: x[1], reverse=True)[:10]:
        lines.append(f"- **{cat}**:{cnt} 个")
    lines.append("")

    lines.append("## 四、问题详情")
    lines.append("")
    if not issues:
        lines.append("未发现明显问题,建议人工复核。")
    else:
        # 按 severity 排序:high > medium > low
        sev_order = {"high": 0, "medium": 1, "low": 2}
        sorted_issues = sorted(
            issues,
            key=lambda x: (sev_order.get(str(x.get("severity", "low")).lower(), 3), -float(x.get("amount", 0) or 0)),
        )
        for i, iss in enumerate(sorted_issues, 1):
            sev = iss.get("severity", "unknown")
            t = iss.get("issue", iss.get("title", f"问题 {i}"))
            amount = iss.get("amount")
            cat = iss.get("category", "未分类")
            reg = iss.get("regulation_basis", "")
            desc = iss.get("description", "")
            evidence_id = iss.get("evidence_id", iss.get("id", ""))
            lines.append(f"### 4.{i} [{sev.upper()}] {t}")
            lines.append(f"- **问题分类**:{cat}")
            if amount is not None and amount:
                lines.append(f"- **涉及金额**:{amount:,.2f} 元")
            if reg:
                lines.append(f"- **法规依据**:{reg}")
            if desc:
                lines.append(f"- **问题描述**:{desc}")
            if evidence_id:
                lines.append(f"- **证据编号**:`{evidence_id[:8]}`")
            lines.append("")

    lines.append("## 五、审计结论")
    lines.append("")
    if workpaper_conclusion:
        lines.append(workpaper_conclusion)
    else:
        lines.append(
            f"本次审计共识别 {len(issues)} 个问题。"
            f"其中高风险 {sev_count['high']} 个,中风险 {sev_count['medium']} 个,低风险 {sev_count['low']} 个。"
            f"涉及总金额 {total_amount:,.2f} 元。"
        )
        if risk_level == "high":
            lines.append("整体风险等级为 **HIGH**,建议被审计单位高度重视,限期整改。")
        elif risk_level == "medium":
            lines.append("整体风险等级为 **MEDIUM**,建议制定整改计划,跟踪落实。")
        else:
            lines.append("整体风险等级为 **LOW**,建议持续关注并完善内部控制。")
    lines.append("")

    lines.append("## 六、整改建议")
    lines.append("")
    lines.append("1. **建立整改台账**:对识别的问题逐项建立整改台账,明确责任人和整改时限。")
    lines.append("2. **强化内部控制**:针对暴露的控制缺陷,完善相关制度和流程。")
    lines.append("3. **加强培训**:对相关人员开展合规培训,提高风险防范意识。")
    lines.append("4. **跟踪落实**:建立问题整改跟踪机制,定期报告整改进度。")
    if risk_level == "high":
        lines.append("5. **开展专项复查**:对高风险问题开展专项复查,验证整改效果。")
    lines.append("")

    lines.append("---")
    lines.append("")
    lines.append(f"*本报告由审计系统自动生成 · 报告版本 v1 · 生成时间 {datetime.now(UTC).isoformat()}*")
    return "\n".join(lines)


def _render_html_report(md_content: str, title: str) -> str:
    """简单的 Markdown → HTML 渲染(基础转换,无外部依赖)。"""
    # 基础转换:h1-h3,粗体,列表,代码块,换行
    html_lines: list[str] = []
    html_lines.append("<!DOCTYPE html>")
    html_lines.append('<html lang="zh-CN">')
    html_lines.append("<head>")
    html_lines.append('  <meta charset="utf-8">')
    html_lines.append(f"  <title>{title}</title>")
    html_lines.append("  <style>")
    html_lines.append("    body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; "
                     "max-width: 900px; margin: 2em auto; padding: 0 1em; line-height: 1.7; color: #333; }")
    html_lines.append("    h1 { border-bottom: 2px solid #1f6feb; padding-bottom: 0.3em; color: #1f6feb; }")
    html_lines.append("    h2 { color: #1f6feb; border-bottom: 1px solid #ddd; padding-bottom: 0.2em; margin-top: 2em; }")
    html_lines.append("    h3 { color: #333; margin-top: 1.5em; }")
    html_lines.append("    blockquote { background: #f6f8fa; border-left: 4px solid #1f6feb; padding: 0.5em 1em; margin: 1em 0; }")
    html_lines.append("    code { background: #f6f8fa; padding: 0.2em 0.4em; border-radius: 3px; font-family: monospace; }")
    html_lines.append("    hr { border: none; border-top: 1px solid #ddd; margin: 2em 0; }")
    html_lines.append("    .high { color: #d73a49; font-weight: bold; }")
    html_lines.append("  </style>")
    html_lines.append("</head>")
    html_lines.append("<body>")

    in_code = False
    in_list = False
    for line in md_content.split("\n"):
        if line.startswith("```"):
            if in_code:
                html_lines.append("</code></pre>")
            else:
                html_lines.append("<pre><code>")
            in_code = not in_code
            continue
        if in_code:
            html_lines.append(line.replace("<", "&lt;").replace(">", "&gt;"))
            continue
        if line.startswith("# "):
            if in_list:
                html_lines.append("</ul>")
                in_list = False
            html_lines.append(f"<h1>{line[2:]}</h1>")
        elif line.startswith("## "):
            if in_list:
                html_lines.append("</ul>")
                in_list = False
            html_lines.append(f"<h2>{line[3:]}</h2>")
        elif line.startswith("### "):
            if in_list:
                html_lines.append("</ul>")
                in_list = False
            html_lines.append(f"<h3>{line[4:]}</h3>")
        elif line.startswith("> "):
            if in_list:
                html_lines.append("</ul>")
                in_list = False
            html_lines.append(f"<blockquote>{line[2:]}</blockquote>")
        elif line.startswith("- "):
            if not in_list:
                html_lines.append("<ul>")
                in_list = True
            html_lines.append(f"<li>{line[2:]}</li>")
        elif line.startswith("---"):
            if in_list:
                html_lines.append("</ul>")
                in_list = False
            html_lines.append("<hr>")
        elif line.strip() == "":
            if in_list:
                html_lines.append("</ul>")
                in_list = False
        else:
            if in_list:
                html_lines.append("</ul>")
                in_list = False
            # 简单行内转换:**bold** + `code`
            escaped = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
            escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
            html_lines.append(f"<p>{escaped}</p>")
    if in_list:
        html_lines.append("</ul>")
    if in_code:
        html_lines.append("</code></pre>")

    html_lines.append("</body></html>")
    return "\n".join(html_lines)


def _render_json_report(
    title: str,
    project_name: str,
    project_id: str,
    audit_period: str | None,
    summary: str,
    issues: list[dict],
    total_amount: float,
    risk_level: str,
    workpaper_conclusion: str,
) -> str:
    obj = {
        "title": title,
        "project_id": project_id,
        "project_name": project_name,
        "audit_period": audit_period,
        "summary": summary,
        "risk_level": risk_level,
        "total_amount": total_amount,
        "issues_count": len(issues),
        "issues": issues,
        "conclusion": workpaper_conclusion,
        "generated_at": datetime.now(UTC).isoformat(),
    }
    return json.dumps(obj, ensure_ascii=False, indent=2)


# ──────────────────────────────────────────────────────────
# 内置模板
# ──────────────────────────────────────────────────────────

BUILTIN_TEMPLATES: list[dict] = [
    {
        "name": "标准审计报告",
        "description": "标准格式审计报告,包含项目概况、问题、结论、建议",
        "format": "markdown",
        "variables": ["title", "project_name", "summary", "issues", "total_amount", "risk_level", "conclusion"],
        "is_builtin": True,
        "content": (
            "# {{title}}\n\n"
            "**项目名称**:{{project_name}}\n\n"
            "**风险等级**:{{risk_level}}\n\n"
            "## 审计摘要\n\n{{summary}}\n\n"
            "## 问题列表(共 {{issues|length}} 个)\n\n"
            "{% for iss in issues %}\n"
            "- **[{{iss.severity}}]** {{iss.issue}} — {{iss.amount}} 元\n"
            "{% endfor %}\n\n"
            "## 审计结论\n\n{{conclusion}}\n\n"
            "**涉及总金额**:{{total_amount}} 元\n"
        ),
    },
    {
        "name": "简洁审计报告",
        "description": "简洁版本,只包含核心结论",
        "format": "markdown",
        "variables": ["title", "summary", "risk_level", "issues_count", "total_amount"],
        "is_builtin": True,
        "content": (
            "# {{title}}\n\n"
            "> {{summary}}\n\n"
            "- **风险等级**:{{risk_level}}\n"
            "- **问题总数**:{{issues_count}}\n"
            "- **涉及金额**:{{total_amount}} 元\n"
        ),
    },
    {
        "name": "详细审计报告",
        "description": "详细版本,问题按类别分组,附法规依据",
        "format": "markdown",
        "variables": ["title", "project_name", "summary", "issues", "total_amount", "risk_level", "conclusion"],
        "is_builtin": True,
        "content": (
            "# {{title}}\n\n"
            "## 一、项目信息\n\n"
            "- 项目:{{project_name}}\n"
            "- 风险等级:{{risk_level}}\n\n"
            "## 二、详细问题\n\n"
            "{% for iss in issues %}\n"
            "### {{loop.index}}. [{{iss.severity}}] {{iss.issue}}\n\n"
            "- **金额**:{{iss.amount}} 元\n"
            "- **法规**:{{iss.regulation_basis}}\n"
            "- **描述**:{{iss.description}}\n\n"
            "{% endfor %}\n\n"
            "## 三、总结\n\n{{summary}}\n\n"
            "## 四、结论与建议\n\n{{conclusion}}\n"
        ),
    },
    {
        "name": "摘要审计报告",
        "description": "执行摘要版本,适合高层阅读",
        "format": "markdown",
        "variables": ["title", "summary", "issues_count", "risk_level", "total_amount"],
        "is_builtin": True,
        "content": (
            "# {{title}} - 摘要\n\n"
            "## 核心发现\n\n"
            "{{summary}}\n\n"
            "## 关键指标\n\n"
            "- 问题总数:**{{issues_count}}**\n"
            "- 涉及总金额:**{{total_amount}}** 元\n"
            "- 风险等级:**{{risk_level}}**\n"
        ),
    },
]


# ──────────────────────────────────────────────────────────
# R22: TTL 缓存 (合并自 ReportService)
# ──────────────────────────────────────────────────────────

class _TTLCache:
    """带 TTL 的内存缓存,过期自动淘汰。"""

    def __init__(self, max_size: int = 128, default_ttl: int = 300) -> None:
        self._store: dict[str, tuple[float, Any]] = {}
        self._max_size = max_size
        self._default_ttl = default_ttl
        self._lock = Lock()

    def get(self, key: str) -> Any | None:
        with self._lock:
            entry = self._store.get(key)
            if not entry:
                return None
            expiry, value = entry
            if time.time() > expiry:
                self._store.pop(key, None)
                return None
            return value

    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        with self._lock:
            if len(self._store) >= self._max_size:
                self._store.pop(next(iter(self._store)))
            expiry = time.time() + (ttl or self._default_ttl)
            self._store[key] = (expiry, value)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()

    def stats(self) -> dict:
        with self._lock:
            return {"size": len(self._store), "max_size": self._max_size}


# ──────────────────────────────────────────────────────────
# 报告生成服务
# ──────────────────────────────────────────────────────────

class ReportGenerationService:
    """R46-R55 + R22: 统一报告生成服务 (持久化 + 模板 + 多格式 + AI摘要 + 缓存)。"""

    def __init__(self, ai_service=None):
        self._ai = ai_service
        self._cache = _TTLCache(max_size=256, default_ttl=300)

    # ─── R22: AI 摘要 (合并自 ReportService) ───

    async def _ai_summary(
        self, project_name: str, findings: list[dict], total_amount: float,
    ) -> str:
        """AI 摘要 (带确定性降级)。"""
        fallback = (
            f"本次审计共发现 {len(findings)} 项问题,"
            f"涉及总金额 {total_amount:,.2f} 元。"
            f"建议根据审计发现制定整改措施并跟踪落实。"
        )
        if not self._ai:
            return fallback
        try:
            lines = "\n".join(
                f"- {f.get('issue', f.get('title', ''))}"
                for f in findings[:20]
            )
            prompt = (
                "你是一位审计专家。请根据以下审计发现生成一份简洁的审计总结(200 字以内)。\n"
                f"项目名称:{project_name}\n"
                f"发现问题数量:{len(findings)}\n"
                f"涉及总金额:{total_amount:,.2f} 元\n"
                f"主要发现:\n{lines}\n"
                "请总结关键风险点和整改建议。"
            )
            content = await self._ai.chat(
                [{"role": "user", "content": prompt}], temperature=0.3,
            )
            return content.strip() or fallback
        except Exception:
            logger.exception("AI summary generation failed")
            return fallback

    def invalidate_cache(self, project_id: str) -> None:
        """失效指定项目的报告缓存。"""
        cache_key = f"report:{project_id}"
        with self._cache._lock:
            self._cache._store.pop(cache_key, None)

    def cache_stats(self) -> dict:
        return self._cache.stats()

    async def ensure_builtin_templates(self, session: AsyncSession) -> int:
        """确保内置模板存在(返回新增数量)。"""
        added = 0
        for tpl in BUILTIN_TEMPLATES:
            existing = (await session.execute(
                select(ReportTemplate).where(ReportTemplate.name == tpl["name"])
            )).scalar_one_or_none()
            if not existing:
                rt = ReportTemplate(
                    id=str(uuid.uuid4()),
                    name=tpl["name"],
                    description=tpl["description"],
                    format=tpl["format"],
                    content=tpl["content"],
                    variables=json.dumps(tpl["variables"], ensure_ascii=False),
                    is_builtin=tpl["is_builtin"],
                )
                session.add(rt)
                added += 1
        # R56 修复: 不在 service 内 commit(避免和外层 get_db_transaction 冲突),
        # 改用 flush 让外层事务统一提交
        if added:
            await session.flush()
        return added

    async def list_templates(self, session: AsyncSession) -> list[ReportTemplate]:
        result = await session.execute(
            select(ReportTemplate).order_by(ReportTemplate.is_builtin.desc(), ReportTemplate.name.asc())
        )
        return list(result.scalars().all())

    async def get_template(self, session: AsyncSession, template_id: str) -> ReportTemplate | None:
        result = await session.execute(
            select(ReportTemplate).where(ReportTemplate.id == str(template_id))
        )
        return result.scalar_one_or_none()

    async def generate_report(
        self,
        session: AsyncSession,
        project_id: str,
        project_name: str,
        issues: list[dict],
        total_amount: float = 0.0,
        risk_level: str = "low",
        summary: str = "",
        workpaper_conclusion: str = "",
        audit_period: str | None = None,
        template_id: str | None = None,
        format: str = "markdown",
        title: str | None = None,
        generated_by: str | None = None,
    ) -> Report:
        """生成并持久化报告。"""
        issues_count = len(issues)
        high_count = sum(1 for i in issues if str(i.get("severity", "")).lower() == "high")
        medium_count = sum(1 for i in issues if str(i.get("severity", "")).lower() == "medium")
        report_title = title or f"{project_name} 审计报告"

        # 如果指定了模板,用模板渲染;否则用内置 Markdown 模板
        content = ""
        if template_id:
            tpl = await self.get_template(session, template_id)
            if tpl:
                variables = {
                    "title": report_title,
                    "project_name": project_name,
                    "summary": summary,
                    "issues": issues,
                    "issues_count": issues_count,
                    "total_amount": f"{total_amount:,.2f}",
                    "risk_level": risk_level,
                    "conclusion": workpaper_conclusion or summary,
                    "audit_period": audit_period or "",
                }
                content = _render_template(tpl.content, variables)
        if not content:
            content = _render_markdown_report(
                title=report_title,
                project_name=project_name,
                project_id=project_id,
                audit_period=audit_period,
                summary=summary,
                issues=issues,
                total_amount=total_amount,
                risk_level=risk_level,
                workpaper_conclusion=workpaper_conclusion,
                generated_by=generated_by or "",
            )

        # 格式转换
        if format == "html":
            content = _render_html_report(content, report_title)
        elif format == "json":
            content = _render_json_report(
                title=report_title,
                project_name=project_name,
                project_id=project_id,
                audit_period=audit_period,
                summary=summary,
                issues=issues,
                total_amount=total_amount,
                risk_level=risk_level,
                workpaper_conclusion=workpaper_conclusion,
            )

        report = Report(
            id=str(uuid.uuid4()),
            project_id=project_id,
            title=report_title,
            summary=summary,
            risk_level=risk_level,
            format=format,
            content=content,
            byte_size=len(content.encode("utf-8")),
            issues_count=issues_count,
            high_severity_count=high_count,
            medium_severity_count=medium_count,
            total_amount=total_amount,
            status="draft",
            generated_by=generated_by,
        )
        session.add(report)
        # R56 修复: 不在 service 内 commit(避免和外层 get_db_transaction 冲突),
        # 改用 flush 让外层事务统一提交;refresh 也用 flush 替代
        await session.flush()
        return report

    async def generate_from_project(
        self,
        session: AsyncSession,
        project_id: str,
        project_name: str,
        evidences: list[dict],
        workpapers: list[dict] | None = None,
        format: str = "markdown",
        template_id: str | None = None,
        generated_by: str | None = None,
    ) -> Report:
        """从项目自动生成报告(汇总 evidence + workpaper)。"""
        issues = []
        total_amount = 0.0
        for ev in evidences:
            issues.append({
                "issue": ev.get("issue", ""),
                # 严重度必须读严重度字段。这里过去只读 `status`，于是
                # `severity="重大"` 的证据在正式文书里被印成 `[LOW]`、
                # `high_severity_count=0` —— 一份低估风险的审计文书
                # （Phase 1 Task 5 修复轮 2，评审 FIX2-7）。
                # 归一化一律走 finding_service.normalize_severity（唯一词表），
                # 只有证据确实没给 severity 时才退回按 status 推断。
                "severity": (
                    normalize_severity(ev.get("severity"))
                    if str(ev.get("severity") or "").strip()
                    else _severity_from_status(ev.get("status", ""))
                ),
                "amount": ev.get("amount", 0) or 0,
                "regulation_basis": ev.get("regulation_basis", ""),
                "category": _category_from_issue(ev.get("issue", "")),
                "description": "",
                "evidence_id": ev.get("id", ""),
            })
            total_amount += float(ev.get("amount", 0) or 0)

        # 风险等级
        high_count = sum(1 for i in issues if i.get("severity") == "high")
        risk_level = "high" if high_count > 0 or total_amount > 1_000_000 else (
            "medium" if total_amount > 100_000 or len(issues) > 5 else "low"
        )

        # 摘要
        summary = (
            f"本次审计共发现 {len(issues)} 项问题,涉及总金额 {total_amount:,.2f} 元。"
            f"其中高风险 {high_count} 项。"
        )

        # workpaper 结论
        wp_conclusion = ""
        if workpapers:
            wp_conclusion = "\n\n".join(
                wp.get("conclusion", "") for wp in workpapers if wp.get("conclusion")
            )

        return await self.generate_report(
            session,
            project_id=project_id,
            project_name=project_name,
            issues=issues,
            total_amount=total_amount,
            risk_level=risk_level,
            summary=summary,
            workpaper_conclusion=wp_conclusion,
            format=format,
            template_id=template_id,
            generated_by=generated_by,
        )

    async def list_reports(
        self,
        session: AsyncSession,
        project_id: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Report], int]:
        from sqlalchemy import func
        q = select(Report)
        count_q = select(func.count(Report.id))
        if project_id:
            q = q.where(Report.project_id == str(project_id))
            count_q = count_q.where(Report.project_id == str(project_id))
        total = (await session.execute(count_q)).scalar_one()
        result = await session.execute(
            q.order_by(Report.created_at.desc()).limit(limit).offset(offset)
        )
        return list(result.scalars().all()), total

    async def get_report(self, session: AsyncSession, report_id: str) -> Report | None:
        result = await session.execute(
            select(Report).where(Report.id == str(report_id))
        )
        return result.scalar_one_or_none()

    async def finalize_report(
        self, session: AsyncSession, report_id: str,
    ) -> Report | None:
        report = await self.get_report(session, report_id)
        if not report:
            return None
        report.status = "final"
        report.version += 1
        await session.flush()
        return report

    async def archive_report(
        self, session: AsyncSession, report_id: str,
    ) -> Report | None:
        report = await self.get_report(session, report_id)
        if not report:
            return None
        report.status = "archived"
        report.version += 1
        await session.flush()
        return report

    async def delete_report(
        self, session: AsyncSession, report_id: str,
    ) -> bool:
        report = await self.get_report(session, report_id)
        if not report:
            return False
        await session.delete(report)
        await session.flush()
        return True


def _severity_from_status(status: str) -> str:
    """从 evidence status 推断 severity。"""
    s = (status or "").lower()
    if "high" in s or "重大" in s:
        return "high"
    if "medium" in s or "重要" in s or "priority" in s:
        return "medium"
    return "low"


def _category_from_issue(issue: str) -> str:
    """从问题文本粗略推断分类。"""
    issue = (issue or "").lower()
    if any(k in issue for k in ["工程", "建设", "项目", "施工"]):
        return "工程审计"
    if any(k in issue for k in ["采购", "招标", "投标"]):
        return "政府采购"
    if any(k in issue for k in ["合同"]):
        return "合同管理"
    if any(k in issue for k in ["财务", "现金", "账", "票据", "发票", "报销"]):
        return "财务收支"
    if any(k in issue for k in ["资产", "固定", "存货"]):
        return "资产管理"
    if any(k in issue for k in ["内控", "控制", "决策"]):
        return "内控合规"
    if any(k in issue for k in ["专项", "资金", "补贴"]):
        return "专项资金"
    return "其他"
