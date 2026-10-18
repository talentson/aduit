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
from app.infrastructure.audit_models import AuditFinding
from app.infrastructure.models import Report, ReportTemplate
from app.services.finding_service import (
    ENVELOPE_KINDS,
    SEVERITY_HIGH,
    SEVERITY_LOW,
    SEVERITY_MEDIUM,
    SEVERITY_VALUES_BY_LEVEL,
    normalize_severity,
)

logger = get_logger("audit.report_gen")


def _severity_of(value: Any) -> str:
    """任何来源的严重度 → canonical token。**唯一**词表就是 `finding_service.SEVERITY_ALIASES`。

    批 2 G4（终审 §(B) 矛盾 1/2，项 19）：这份文书里过去有三套各自为政的判断 ——
    抬头 `sev_count` 与 `high_severity_count` 只比英文字面量 `"high"`，
    正文 `[{{severity}}]` 却把调用方/证据原文照印。于是评审量出来的那个形状：
    纸上一边列着 `[重大]` 的条目，同一页一边写着 `高风险 0 个 / high_severity_count=0`
    —— 门禁刚刚为同一条结论把人拦在门外，文书却在低估它。
    现在所有计数与打印都过这一个函数，取值集合与门禁的 `HIGH_SEVERITY_VALUES`
    由同一张表反查而来，两边不可能再各说各话（本组**不改**那张表，只消费它）。
    """
    return normalize_severity(value)


# ──────────────────────────────────────────────────────────
# 文书依据与局限（批 2 G1 / 终审 §(C) N16）
# ──────────────────────────────────────────────────────────
#
# 为什么是"渲染时拼装"而不是 `reports.assurance_json` 一列：终审评审明确警告过，
# 加列会同时打断内容逐字节断言、`byte_size` 与模板变量，却不会多买到一分真相 ——
# 这里要印出来的每一项都能从**已经查得到**的数据里算出来
# （`audit_findings` + 调用方手里那份分析结果 + 门禁自己的判定）。
#
# 一条硬规则：**不知道的字段一律印 `未知`，绝不省略整行**。省略一行在审计文书里
# 会被读成"干净"，而这正是本轮要关掉的失效模式（一份由截断阅读/未复核结论拼出来的
# 正式报告，纸面上与一份全人工确认的报告一模一样）。

_UNKNOWN = "未知"
_ASSURANCE_TITLE = "文书依据与局限（系统自动生成）"
_ASSURANCE_NOTE = (
    "> 本节由系统在生成文书时按**当时代里查得到的数据**自动拼装。"
    "出现 `未知` 表示系统确实不知道，**不表示这一项没有问题**；"
    "要把它当结论采信，请回到 `audit_findings` / `evidences` / `work_papers` 人工核对。"
)


def _fmt_tally(tally: dict[str, int]) -> str:
    """把计数字典收成 `a=2、b=1`；空字典是"没有可显示的值"= 未知，不是空白。"""
    if not tally:
        return _UNKNOWN
    return "、".join(
        f"{key}={count}"
        for key, count in sorted(tally.items(), key=lambda x: (-x[1], x[0]))
    )


def _inc(tally: dict[str, int], key: str) -> None:
    tally[key] = tally.get(key, 0) + 1


async def _query_conclusion_rows(
    session: AsyncSession | None, project_id: str | None,
) -> list[Any] | None:
    """读本项目 `audit_findings` 的判定所需列。

    返回 `None` = **查不了**（没有 session、或没有项目句柄），与返回 `[]`
    （查了，这个项目一条结论都没有）必须区分开：前者在文书里是 `未知`，
    后者才是"0 条"。把它们混成一个，就等于把"系统没看过这张表"印成"这张表是干净的"。
    """
    pid = str(project_id or "").strip()
    if session is None or not pid:
        return None
    result = await session.execute(
        select(
            AuditFinding.kind,
            AuditFinding.severity,
            AuditFinding.source,
            AuditFinding.llm_provider,
            AuditFinding.reviewed,
            AuditFinding.reviewed_by,
            AuditFinding.reviewed_at,
        ).where(AuditFinding.project_id == pid)
    )
    return list(result)


async def compose_assurance(
    session: AsyncSession | None,
    *,
    project_id: str | None,
    item_origin: str | None = None,
    evidence_status_tally: dict[str, int] | None = None,
    workpaper_status_tally: dict[str, int] | None = None,
    analysis_provenance: dict[str, Any] | None = None,
    gate_state: str | None = None,
) -> dict[str, str]:
    """拼出一份文书的"依据与局限"字段表（每一项要么有出处、要么写 `未知`）。

    `analysis_provenance` 是**调用方手里那份分析结果**的镜像（`ai_service.analyze_document`
    的 `provenance`/`truncated`，或 G3 之后技能结果里的同名字段）；传 `None` 不等于
    "没有截断"，而是"这份文书不是从一次可追溯的分析生成的" → 逐字段 `未知`。
    """
    prov: dict[str, Any] = analysis_provenance if isinstance(analysis_provenance, dict) else {}
    assurance: dict[str, str] = {}

    assurance["正文条目来自哪里"] = str(item_origin).strip() if item_origin else _UNKNOWN

    prov_source = str(prov.get("source") or "").strip()
    assurance["本次分析结论来源(source)"] = prov_source or _UNKNOWN
    prov_provider = str(prov.get("llm_provider") or "").strip()
    assurance["服务方(llm_provider)"] = prov_provider or _UNKNOWN

    truncated = prov.get("truncated")
    if isinstance(truncated, bool):
        assurance["输入是否被截断"] = (
            "是 —— 源文本只取了前 8000 字，后面的内容没有被读过"
            if truncated else "否 —— 源文本完整读入"
        )
    else:
        assurance["输入是否被截断"] = _UNKNOWN

    rows = await _query_conclusion_rows(session, project_id)
    if rows is None:
        assurance["本项目结论行(audit_findings)"] = (
            f"{_UNKNOWN}（本次生成没有数据库句柄或没有项目归属，这张表根本没被读过）"
        )
        assurance["其中高危"] = _UNKNOWN
        assurance["其中已人工复核"] = _UNKNOWN
        assurance["复核人/复核时间"] = _UNKNOWN
        assurance["结论行来源(source)分布"] = _UNKNOWN
        assurance["结论行服务方(llm_provider)分布"] = _UNKNOWN
    else:
        conclusions = [r for r in rows if str(r.kind or "") not in ENVELOPE_KINDS]
        high = [r for r in conclusions if normalize_severity(r.severity) == SEVERITY_HIGH]
        reviewed = [r for r in conclusions if bool(r.reviewed)]
        assurance["本项目结论行(audit_findings)"] = (
            f"{len(conclusions)} 条"
            f"（另有 {len(rows) - len(conclusions)} 条运行信封行，按 Task 3 口径不是审计结论）"
        )
        assurance["其中高危"] = (
            f"{len(high)} 条" if high else "0 条（本项目没有高危结论行）"
        )
        assurance["其中已人工复核"] = (
            f"{len(reviewed)} 条已复核 / {len(conclusions) - len(reviewed)} 条未复核"
        )
        principals = sorted(
            {
                f"{str(r.reviewed_by or _UNKNOWN)}（{r.reviewed_at.isoformat() if r.reviewed_at else '时间未知'}）"
                for r in reviewed
            }
        )
        assurance["复核人/复核时间"] = "、".join(principals) if principals else (
            "没有任何已复核的结论行（reviewed_by 全为空）"
        )
        source_tally: dict[str, int] = {}
        provider_tally: dict[str, int] = {}
        for r in conclusions:
            _inc(source_tally, str(r.source or "无值"))
            _inc(provider_tally, str(r.llm_provider or "无值"))
        assurance["结论行来源(source)分布"] = _fmt_tally(source_tally) if conclusions else "无结论行"
        assurance["结论行服务方(llm_provider)分布"] = (
            _fmt_tally(provider_tally) if conclusions else "无结论行"
        )

    assurance["证据状态分布"] = (
        _fmt_tally(evidence_status_tally) if evidence_status_tally else _UNKNOWN
    )
    assurance["底稿结论状态分布"] = (
        _fmt_tally(workpaper_status_tally) if workpaper_status_tally else _UNKNOWN
    )
    assurance["报告门禁"] = str(gate_state).strip() if gate_state else (
        f"{_UNKNOWN}（本次生成没有记录门禁是否跑过）"
    )
    assurance["严重度判定口径"] = (
        "本文件所有高/中/低计数都走 app/services/finding_service.normalize_severity "
        "这一份词表（高=high/高/重大/严重），与正式报告门禁同一口径"
    )
    return assurance


def render_assurance_section(assurance: dict[str, str]) -> str:
    """把字段表渲染成文书末尾的那一节（Markdown）。

    这一节必须进**文书正文**而不是只进 API 字段：审计师手里那份纸/导出的 docx
    才是会被归档的东西，屏幕上的 JSON 字段没人打印。
    """
    lines: list[str] = [f"## {_ASSURANCE_TITLE}", "", _ASSURANCE_NOTE, ""]
    for key, value in assurance.items():
        lines.append(f"- **{key}**：{value}")
    return "\n".join(lines)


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
    assurance_section: str = "",
) -> str:
    """渲染完整 Markdown 报告。"""
    sev_count = {"high": 0, "medium": 0, "low": 0}
    category_count: dict[str, int] = {}
    for iss in issues:
        # G4：计数一律过唯一词表。旧写法 `str(sev).lower() in sev_count` 只认
        # 英文三个 token，于是 `[重大]` 的条目在这里既不 high 也不 medium，
        # 抬头的"高风险 0 个"就是这么来的。
        sev = _severity_of(iss.get("severity"))
        sev_count[sev] = sev_count.get(sev, 0) + 1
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
        # 按 severity 排序:high > medium > low（排序键同样走唯一词表，G4）
        sev_order = {"high": 0, "medium": 1, "low": 2}
        sorted_issues = sorted(
            issues,
            key=lambda x: (sev_order.get(_severity_of(x.get("severity")), 3), -float(x.get("amount", 0) or 0)),
        )
        for i, iss in enumerate(sorted_issues, 1):
            # G4：印出来的就是判定用的那个 canonical token。过去这里印原文
            # （`iss.get("severity","unknown")`）而计数比的是英文，同一页两处
            # 可以对同一条结论说两种话。
            sev = _severity_of(iss.get("severity"))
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

    # G1：依据与局限这一节**必须**出现在纸上（放在页脚之前），
    # 空字符串只会在调用方明确不要这一节时出现，本服务默认一定会给。
    if assurance_section:
        lines.append(assurance_section)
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
    assurance: dict[str, str] | None = None,
) -> str:
    obj: dict[str, Any] = {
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
    # json 格式没有"末尾那一节"可以印，但同样必须带着这份依据走：
    # 字段表 + 渲染好的文本都放进去，拿文件的人不必相信屏幕上的东西。
    obj["assurance"] = dict(assurance) if assurance else {
        "依据与局限": f"{_UNKNOWN}（本次生成没有拼装这一节，不代表这一节干净）"
    }
    obj["assurance_block"] = render_assurance_section(obj["assurance"])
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
        analysis_provenance: dict[str, Any] | None = None,
        gate_state: str | None = None,
        item_origin: str | None = None,
        evidence_status_tally: dict[str, int] | None = None,
        workpaper_status_tally: dict[str, int] | None = None,
    ) -> Report:
        """生成并持久化报告。

        批 2 G1：末尾一定会带上"文书依据与局限"那一节（Markdown/HTML 走正文，
        JSON 走 `assurance` + `assurance_block`）。三个新参数都是**可选**的，
        不给就等于"系统不知道"，纸面上印 `未知`，不会省略整行。
        """
        issues_count = len(issues)
        # G4：这两个计数是**要落进 `reports.high_severity_count` 并被 API 原样吐出去的**
        # 数字（终审 §(B) 矛盾 1 的另一半）。旧写法只比英文 `"high"`/`"medium"`，
        # 于是同一条 重大 结论：门禁按 `HIGH_SEVERITY_VALUES` 拦人，这里数成 0。
        high_count = sum(1 for i in issues if _severity_of(i.get("severity")) == SEVERITY_HIGH)
        medium_count = sum(1 for i in issues if _severity_of(i.get("severity")) == SEVERITY_MEDIUM)
        report_title = title or f"{project_name} 审计报告"

        assurance = await compose_assurance(
            session,
            project_id=project_id,
            item_origin=item_origin,
            evidence_status_tally=evidence_status_tally,
            workpaper_status_tally=workpaper_status_tally,
            analysis_provenance=analysis_provenance,
            gate_state=gate_state,
        )
        assurance_section = render_assurance_section(assurance)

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
                assurance_section=assurance_section,
            )
        else:
            # 自定义模板里没有 `assurance` 变量，所以这一节只能**追加在模板之外**：
            # 换一列 `reports.assurance_json` 或改所有内置模板都不是这里的必要代价，
            # 而"每一份生成的文书都自带依据"才是（终审 §(C) 对加列的警告）。
            content = f"{content}\n\n{assurance_section}\n"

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
                assurance=assurance,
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
        analysis_provenance: dict[str, Any] | None = None,
        gate_state: str | None = None,
    ) -> Report:
        """从项目自动生成报告(汇总 evidence + workpaper)。"""
        issues = []
        total_amount = 0.0
        evidence_status_tally: dict[str, int] = {}
        for ev in evidences:
            _inc(evidence_status_tally, str(ev.get("status") or "无状态"))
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
        high_count = sum(1 for i in issues if _severity_of(i.get("severity")) == SEVERITY_HIGH)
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
        workpaper_status_tally: dict[str, int] = {}
        for wp in (workpapers or []):
            _inc(workpaper_status_tally, str(wp.get("status") or "未提供状态"))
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
            analysis_provenance=analysis_provenance,
            gate_state=gate_state,
            item_origin=(
                "本项目 `evidences` 表的全部行（汇总时**没有**按 status 过滤，"
                "未确认的行也会印进正文）+ `work_papers` 的结论字段；"
                "一行 `audit_findings` 都不会被印出来（docs/KNOWN_GAPS.md N52）"
            ),
            evidence_status_tally=evidence_status_tally,
            workpaper_status_tally=workpaper_status_tally,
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
    """**只在证据自己没给 severity 时**用 status 兜一次（终审 §(B) 矛盾 2 的剩余半边）。

    它存在的唯一理由：`evidences.severity` 可以为空（`app/api/analysis.py` 之外
    还有手工录入的证据），此时 `generate_from_project` 总得印一个级别出来；
    FIX2-7 已经把"有 severity 就必须用 severity"这条接上了，留下的就是这一支。

    为什么它仍然危险（并且这一条必须写在纸上而不是藏在代码里）：真实 status 取值是
    `draft/pending/confirmed`（`app/api/audit.py:1075-1106`），它们**不是**严重度，
    所以按 status 推断出来的级别是"猜的"，永远不可能推出 high
    —— 换句话说这一支只会把没标注的证据印成 `[LOW]`，属于系统性低估。
    Phase 2 的正解是要求录入 severity，或让文书把"未标注"印出来；本轮先把
    **猜的依据**收进唯一词表：判断用的取值集合直接取
    `finding_service.SEVERITY_VALUES_BY_LEVEL`（由 `SEVERITY_ALIASES` 反查），
    不再在这里另写一份 `high|重大|priority|medium|重要` 的字面量清单。

    与旧行为唯一可见的差别：`priority` 这种不在词表里的 status 词，
    旧代码在这里判成 medium，现在按"词表外=没给"落 `low`（保守方向不变，
    但不再靠一个仓库里没人认识的词造级别）。`"critical"` 同理。

    循环顺序是 **high 先于 medium**：`"较高"` 同时含高危别名 `高` 与
    中危别名 `较大`，宁可把它数成高危（逼人去看一眼），不可数成中危放过去。
    """
    raw = str(status or "").strip().lower()
    if not raw:
        return SEVERITY_LOW
    for level in (SEVERITY_HIGH, SEVERITY_MEDIUM):
        if any(token.lower() in raw for token in SEVERITY_VALUES_BY_LEVEL[level]):
            return level
    return SEVERITY_LOW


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
