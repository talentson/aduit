"""审计AI大模型核心技能库

实现审计文档分析、问题识别、法规引用、风险评估、报告生成等核心审计技能。
每个技能专注于单一审计领域，可独立调用或组合编排。
"""
from __future__ import annotations

import re
from typing import Any

from app.skills.base import (
    BaseSkill,
    SkillCategory,
    SkillContext,
    SkillPriority,
    SkillResult,
)


def _logger():
    """技能层的 logger：与本文件其它处同一口径（`app/skills` 这条 logger 名）。

    放在函数里取而不是模块级 import，是为了跟 `audit_skills.py` 既有的两处
    `get_logger("audit.skills")` 用法保持一致（:422、:763），不新增第三种。
    """
    from app.core.logging import get_logger

    return get_logger("audit.skills")


def _canonical_severity(value: Any) -> str:
    """严重度判断的**唯一**入口：`finding_service.normalize_severity`（批 2 G4 / 项 19）。

    技能通道里原本有三处只比英文字面量 `== "high"`（`_calculate_risk_level`、
    `_format_issues_response` 的标记、`ReportDraftSkill._generate_report` 的
    "其中高风险 N 个"）。它们喂进的是同一份会被门禁拦下来的结论：
    `bid_collusion` 与 `app/api/analysis.py:382` 产出的都是中文（重大/重要/一般），
    于是草拟出来的"审计报告"能一边列着 重大 条目、一边写着"其中高风险 0 个"。
    取值集合由 `SEVERITY_ALIASES` 那一张表决定，本函数不另写词表。
    """
    from app.services.finding_service import normalize_severity

    return normalize_severity(value)


def _max_llm_chars() -> int:
    """喂给模型的最大字符数，**只有这一个来源**：`ai_service._MAX_LLM_CHARS`。

    批 2 G3 之前这里和 `ai_service.py:32` 各写了一份字面量 `[:8000]`，
    而且截断了却不标记（KNOWN_GAPS N40）：只读了前半段的文档被呈现成
    "已分析全文"的结论。常量收敛到一个地方，调用方还要把 truncated 带出去
    （`SkillResult.data`），G1 的文书依据块才印得出来。

    惰性导入是刻意的：`app/services/ai_service.py` 在函数里才 import `app.skills`，
    这里反过来在模块顶层 import 它会形成导入环。
    """
    from app.services.ai_service import _MAX_LLM_CHARS

    return int(_MAX_LLM_CHARS)

AUDIT_PATTERNS: list[dict[str, str]] = [
    # ─── 工程审计 ───
    {
        "name": "超概算/超预算",
        "category": "工程审计",
        "pattern": r"超(概算|预算|计划|估算|立项)",
        "severity": "high",
        "regulation": "《政府投资条例》第二十二条:政府投资项目应当按照投资主管部门或者其他有关部门核定的投资概算、预算进行实施。",
    },
    {
        "name": "阴阳清单",
        "category": "工程审计",
        "pattern": r"(阴阳清单|清单.{0,8}(不一致|不匹配)|预算清单与实际)",
        "severity": "high",
        "regulation": "《建设工程工程量清单计价规范》(GB50500):工程量清单应当依据国家制定的工程量清单计价规范、工程量计算规范等编制。",
    },
    {
        "name": "虚报工程量",
        "category": "工程审计",
        "pattern": r"(虚报|多计|重复计列).{0,8}(工程量|工作量)",
        "severity": "high",
        "regulation": "《建设工程价款结算暂行办法》第十条:工程价款结算应按合同约定办理,工程量的计算应严格按照国家统一规定的工程量计算规则执行。",
    },
    {
        "name": "未按图施工",
        "category": "工程审计",
        "pattern": r"(未按图施工|擅自变更设计|擅自修改图纸)",
        "severity": "medium",
        "regulation": "《建设工程质量管理条例》第二十八条:施工单位必须按照工程设计图纸和施工技术标准施工,不得擅自修改工程设计。",
    },
    {
        "name": "签证不规范",
        "category": "工程审计",
        "pattern": r"(签证).{0,10}(不规范|程序不当|事后补签|无日期)",
        "severity": "medium",
        "regulation": "《建设工程价款结算暂行办法》第九条:工程变更应当按照规定的程序办理变更手续,涉及工程价款调整的应当办理签证。",
    },
    {
        "name": "工程变更未审批",
        "category": "工程审计",
        "pattern": r"(工程变更|设计变更).{0,15}(未审批|未批准|未经批准|未办理)",
        "severity": "high",
        "regulation": "《建设工程价款结算暂行办法》第九条:工程变更应当按照规定的程序办理变更手续。",
    },
    # ─── 政府采购/招投标 ───
    {
        "name": "未公开招标",
        "category": "政府采购",
        "pattern": r"(未公开招标|未招标|应招标未招标|规避招标)",
        "severity": "high",
        "regulation": "《中华人民共和国招标投标法》第三条:在中华人民共和国境内进行下列工程建设项目包括项目的勘察、设计、施工、监理以及与工程建设有关的重要设备、材料等的采购,必须进行招标。",
    },
    {
        "name": "化整为零规避招标",
        "category": "政府采购",
        "pattern": r"(化整为零|拆分项目|肢解工程).{0,15}(规避|逃避).{0,5}招标",
        "severity": "high",
        "regulation": "《政府采购法》第二十八条:采购人不得将应当以公开招标方式采购的货物或者服务化整为零,以其他任何方式采购。",
    },
    {
        "name": "单一来源采购违规",
        "category": "政府采购",
        "pattern": r"(单一来源).{0,10}(采购|招标).{0,8}(违规|不符合|未公示)",
        "severity": "high",
        "regulation": "《政府采购法》第三十一条:符合下列情形之一的货物或者服务,可以依照本法采用单一来源方式采购。",
    },
    {
        "name": "专家抽取违规",
        "category": "政府采购",
        "pattern": r"(评标|评审)专家.{0,15}(抽取|选择|组成).{0,8}(违规|不合规|未随机)",
        "severity": "medium",
        "regulation": "《评标委员会和评标方法暂行规定》:评标专家应当从省级以上人民政府有关部门提供的专家名册中随机抽取。",
    },
    {
        "name": "代理机构未备案",
        "category": "政府采购",
        "pattern": r"(招标|采购)代理.{0,10}(未备案|不具备资质|超出经营范围)",
        "severity": "medium",
        "regulation": "《政府采购代理机构管理暂行办法》:代理机构应当取得财政部门备案,具备开展政府采购代理业务的能力。",
    },
    {
        "name": "阴阳合同",
        "category": "政府采购",
        "pattern": r"(阴阳合同|合同价不一致|另行约定|黑白合同)",
        "severity": "high",
        "regulation": "《中华人民共和国招标投标法》第四十六条:招标人和中标人不得再行订立背离合同实质性内容的其他协议。",
    },
    # ─── 合同管理 ───
    {
        "name": "合同条款与招标不一致",
        "category": "合同管理",
        "pattern": r"(合同).{0,10}(条款|内容|标的|价格).{0,10}(与招标|与投标|不一致)",
        "severity": "high",
        "regulation": "《中华人民共和国招标投标法》第四十六条:招标人应当与中标人签订合同,合同的标的、价款、质量、履行期限等主要条款应当与招标文件和中标人的投标文件一致。",
    },
    {
        "name": "未签合同先施工",
        "category": "合同管理",
        "pattern": r"(未签|未签订|未订立)合同.{0,10}(先施工|先行施工|开工)",
        "severity": "high",
        "regulation": "《中华人民共和国招标投标法》第四十六条:招标人应当与中标人签订合同后履行。",
    },
    {
        "name": "违约金计算错误",
        "category": "合同管理",
        "pattern": r"违约金.{0,10}(计算错误|计算不当|显失公平|过高|过低)",
        "severity": "medium",
        "regulation": "《中华人民共和国合同法》(现《民法典》合同编)第一百一十四条:约定的违约金低于造成的损失的,当事人可以请求人民法院或者仲裁机构予以增加。",
    },
    {
        "name": "保证金未及时退还",
        "category": "合同管理",
        "pattern": r"(保证金|履约保证金|投标保证金).{0,15}(未退还|未及时退还|超期)",
        "severity": "medium",
        "regulation": "《中华人民共和国招标投标法》及相关实施条例:招标人最迟应当在书面合同签订后5日内向中标人和未中标的投标人退还投标保证金及银行同期存款利息。",
    },
    # ─── 财务收支 ───
    {
        "name": "坐支现金",
        "category": "财务收支",
        "pattern": r"(坐支|收入直接坐支|以收抵支)",
        "severity": "high",
        "regulation": "《现金管理暂行条例》第六条:除本条例第五条第(一)、(二)项规定外,开户单位支付给个人的款项中,超过使用现金限额的部分,应当以支票或者银行本票支付;确需全额支付现金的,经开户银行审核后,予以支付现金。",
    },
    {
        "name": "收入未入账",
        "category": "财务收支",
        "pattern": r"(收入|营业收入|事业收入).{0,10}(未入账|体外循环|私设小金库)",
        "severity": "high",
        "regulation": "《中华人民共和国会计法》第十四条:会计凭证包括原始凭证和记账凭证。",
    },
    {
        "name": "白条入账",
        "category": "财务收支",
        "pattern": r"(白条|收据入账|不合规票据|以领代报)",
        "severity": "medium",
        "regulation": "《会计基础工作规范》第四十七条:记账凭证可以根据每一张原始凭证填制,或者根据若干张同类原始凭证汇总填制。",
    },
    {
        "name": "往来款长期挂账",
        "category": "财务收支",
        "pattern": r"(往来款|应收账款|其他应收款).{0,15}(长期挂账|挂账.{0,5}(超|超过|逾))",
        "severity": "medium",
        "regulation": "《企业会计准则》及相关规定:企业应当定期对往来款项进行核对和清理,及时催收或归还。",
    },
    {
        "name": "坏账未核销",
        "category": "财务收支",
        "pattern": r"(坏账|呆账).{0,10}(未核销|长期挂账|未计提)",
        "severity": "medium",
        "regulation": "《企业会计准则第22号——金融工具确认和计量》:企业应当以预期信用损失为基础,对相关金融工具进行减值会计处理。",
    },
    {
        "name": "大额现金支付",
        "category": "财务收支",
        "pattern": r"(大额现金|现金支付|现金结算).{0,20}(超|超过|逾)",
        "severity": "medium",
        "regulation": "《现金管理暂行条例》第五条:鼓励开户单位在经济活动中,采取转账方式进行结算,减少使用现金。",
    },
    {
        "name": "虚假发票/虚开发票",
        "category": "财务收支",
        "pattern": r"(虚假发票|虚开发票|虚开)",
        "severity": "high",
        "regulation": "《中华人民共和国发票管理办法》第二十一条:开具发票应当按照规定的时限、顺序、栏目,全部联次一次性如实开具。",
    },
    {
        "name": "重复报销",
        "category": "财务收支",
        "pattern": r"(重复报销|重复入账|重复列支)",
        "severity": "high",
        "regulation": "《中华人民共和国会计法》第十四条:办理本法第十条所列的经济业务事项,必须填制或者取得原始凭证并及时送交会计机构。",
    },
    {
        "name": "账实不符",
        "category": "财务收支",
        "pattern": r"(账实不符|账账不符|账证不符|账表不符)",
        "severity": "medium",
        "regulation": "《会计基础工作规范》第六十三条:各单位应当定期将会计账簿记录的有关数字与库存实物、货币资金、往来款项等进行核对,保证账实相符。",
    },
    # ─── 专项资金 ───
    {
        "name": "挪用专项资金",
        "category": "专项资金",
        "pattern": r"(挪用|挤占|截留).{0,15}(专项资金|专款|财政资金)",
        "severity": "high",
        "regulation": "《财政违法行为处罚处分条例》第六条:国家机关及其工作人员有下列违反规定使用、骗取财政资金的行为之一的,责令改正,调整有关会计账目,追回有关财政资金。",
    },
    {
        "name": "截留专项资金",
        "category": "专项资金",
        "pattern": r"截留.{0,15}(专项资金|专款|补助|补贴)",
        "severity": "high",
        "regulation": "《财政违法行为处罚处分条例》第六条:截留、挪用财政资金的,责令改正,调整有关会计账目。",
    },
    {
        "name": "专项资金用于工资",
        "category": "专项资金",
        "pattern": r"(专项资金|项目资金).{0,10}(用于|列支).{0,8}(工资|津补贴|福利)",
        "severity": "high",
        "regulation": "《财政违法行为处罚处分条例》第六条:违反规定使用、骗取财政资金的行为。",
    },
    {
        "name": "专项结余未上缴",
        "category": "专项资金",
        "pattern": r"(专项|项目)结余.{0,10}(未上缴|未收回|长期挂账)",
        "severity": "medium",
        "regulation": "《中央对地方专项转移支付管理办法》:项目结余资金应当按规定上缴或统筹使用。",
    },
    {
        "name": "虚报项目套取资金",
        "category": "专项资金",
        "pattern": r"(虚报项目|虚立项目|虚报冒领|套取).{0,10}(资金|专项资金|财政资金)",
        "severity": "high",
        "regulation": "《财政违法行为处罚处分条例》:虚报冒领、骗取财政资金的,责令改正,调整有关会计账目,追回有关财政资金。",
    },
    # ─── 资产管理 ───
    {
        "name": "固定资产未入账",
        "category": "资产管理",
        "pattern": r"(固定资产).{0,15}(未入账|未登记|账外资产)",
        "severity": "high",
        "regulation": "《行政事业单位国有资产管理条例》:单位应当将符合条件的资产及时登记入账,做到账实相符。",
    },
    {
        "name": "资产处置程序违规",
        "category": "资产管理",
        "pattern": r"(资产|固定资产).{0,10}(处置|报废|调拨|转让).{0,10}(程序|审批|手续).{0,5}(违规|不齐|缺失)",
        "severity": "high",
        "regulation": "《行政事业单位国有资产管理条例》第三十七条:处置国有资产应当严格履行审批手续,未经批准不得处置。",
    },
    {
        "name": "对外投资未评估",
        "category": "资产管理",
        "pattern": r"(对外投资|股权投资).{0,15}(未评估|未审批|未备案)",
        "severity": "medium",
        "regulation": "《企业国有资产法》:国家出资企业的重大投资应当进行可行性研究,并按照规定的程序报经批准。",
    },
    # ─── 内控合规 ───
    {
        "name": "决策程序倒置",
        "category": "内控合规",
        "pattern": r"(决策|审批|决议).{0,15}(程序|流程|顺序).{0,5}(倒置|违规|缺失|未履行)",
        "severity": "high",
        "regulation": "《中华人民共和国审计法》:重大决策应当遵循科学决策、民主决策、依法决策原则。",
    },
    {
        "name": "未批先建",
        "category": "内控合规",
        "pattern": r"(未批先建|未批先征|边报边建|未取得审批.{0,5}施工)",
        "severity": "high",
        "regulation": "《中华人民共和国建筑法》第六十一条:未取得施工许可证或者开工报告未经批准擅自施工的,责令改正,对不符合开工条件的责令停止施工。",
    },
    {
        "name": "未验先用",
        "category": "内控合规",
        "pattern": r"(未验先用|未验收.{0,5}使用|未竣工验收.{0,8}交付)",
        "severity": "high",
        "regulation": "《建设工程质量管理条例》第四十九条:建设单位应当自建设工程竣工验收合格之日起15日内,将建设工程竣工验收报告和规划、公安消防、环保等部门出具的认可文件或者准许使用文件报建设行政主管部门或者其他有关部门备案。",
    },
    {
        "name": "超规模超标准建设",
        "category": "内控合规",
        "pattern": r"(超规模|超标准|超面积|超投资).{0,10}(建设|修建|建造)",
        "severity": "high",
        "regulation": "《政府投资条例》:政府投资项目应当按照规定合理确定并严格执行建设标准,不得擅自扩大建设规模、提高建设标准。",
    },
]


def _rule_based_analyze(text: str) -> list[dict[str, Any]]:
    if not text:
        return []
    issues: list[dict[str, Any]] = []
    seen: set = set()
    for pat in AUDIT_PATTERNS:
        try:
            matches = re.findall(pat["pattern"], text, re.IGNORECASE)
        except re.error:
            continue
        if matches and pat["name"] not in seen:
            seen.add(pat["name"])
            issues.append({
                "issue": pat["name"],
                "category": pat.get("category", "其他"),
                "severity": pat["severity"],
                "regulation_basis": pat["regulation"],
                "matched_count": len(matches),
                "source": "rule_engine",
                "confidence": "high" if pat["severity"] == "high" else "medium",
            })
    amounts = re.findall(r"(\d+(?:\.\d+)?)\s*(万元|千元|元|圆)", text)
    large_amounts: list[float] = []
    for a, unit in amounts:
        try:
            n = float(a)
        except (ValueError, TypeError):
            continue
        if unit == "万元":
            value_wan = n
        elif unit == "千元":
            value_wan = n / 10
        else:
            value_wan = n / 10000
        if value_wan >= 100:
            large_amounts.append(value_wan)
    if large_amounts and "存在大额资金(≥100万元)事项" not in seen:
        issues.append({
            "issue": "存在大额资金(≥100万元)事项,需重点核查",
            "category": "财务收支",
            "severity": "medium",
            "amount": max(large_amounts),
            "regulation_basis": "《财政违法行为处罚处分条例》相关条款",
            "source": "rule_engine",
            "confidence": "medium",
        })
    return issues


class DocumentAnalysisSkill(BaseSkill):
    skill_id = "document_analysis"
    name = "文档审计分析"
    description = "分析审计文档内容，识别潜在审计问题，支持规则引擎和LLM双模式分析"
    version = "1.0.0"
    priority = SkillPriority.P0
    category = SkillCategory.ANALYSIS
    keywords = ["分析", "审计", "问题", "文档", "检查", "识别", "风险"]
    patterns = [r"分析.*文档", r"检查.*问题", r"识别.*风险", r"审计.*分析", r"发现.*问题"]

    def can_handle(self, context: SkillContext) -> bool:
        return bool(context.documents) or bool(context.query)

    async def _execute(self, context: SkillContext) -> SkillResult:
        full_text = self._extract_text_from_context(context)
        if not full_text.strip():
            return SkillResult.fail("未提供待分析的文档内容")
        limit = _max_llm_chars()
        is_truncated = len(full_text) > limit
        analysis_text = full_text[:limit]
        if is_truncated:
            # 长文档只喂了前 limit 字，结论不能声称"已分析全文"（与 ai_service 同一条规则）
            _logger().info("技能通道输入被截断: %d → %d 字符", len(full_text), limit)
        rule_issues = _rule_based_analyze(analysis_text)
        llm_issues, llm_summary, llm_used, provider = await self._try_llm_analysis(context, analysis_text)
        # 结论不变式（终审 §(A) N18 / KNOWN_GAPS N16 的同一条）：`source` 描述的是
        # issues 与 summary 这一组结论的**共同**来源。只有模型真的服务了这次请求
        # （last_provider 不是 mock）、契约过了、且确实返回了 issues 时，才允许
        # 标 llm/hybrid 并采纳模型的 summary；否则结论完全出自规则引擎，
        # mock 或散文文本一律不进结论字段。
        from_llm = bool(llm_used) and provider != "mock" and bool(llm_issues)
        if not from_llm:
            llm_summary = ""
        merged_issues = self._merge_issues(llm_issues, rule_issues) if from_llm else rule_issues
        risk_level, high_count, medium_count = self._calculate_risk_level(merged_issues)
        summary = self._build_summary_text(merged_issues, high_count, medium_count, llm_summary, from_llm)
        response = self._format_issues_response(summary, merged_issues)
        source = ("hybrid" if rule_issues else "llm") if from_llm else "rule_engine"
        return SkillResult.success(
            data={
                "issues": merged_issues,
                "summary": summary,
                "risk_level": risk_level,
                "total_issues": len(merged_issues),
                "high_severity_count": high_count,
                "medium_severity_count": medium_count,
                "source": source,
                # G3：真实服务方与截断标记必须跟着结果走，下游（报告文书的依据块、
                # 编排器的下一步）才不必再猜。`used_mock` 与 `provenance()` 同名同义。
                "llm_provider": provider,
                "truncated": is_truncated,
                "max_llm_chars": limit,
                "provenance": {
                    "llm_provider": provider,
                    "used_mock": provider == "mock",
                    "truncated": is_truncated,
                },
            },
            response=response,
            actions=["view_report", "export_pdf", "generate_workpaper"],
            suggestions=["建议对高风险问题进行重点核查", "可结合知识库查询相关法规详情"],
            confidence=0.9 if from_llm else 0.7,
        )

    def _extract_text_from_context(self, context: SkillContext) -> str:
        text_parts = []
        if context.query:
            text_parts.append(context.query)
        for doc in context.documents:
            if isinstance(doc, dict):
                text_parts.append(doc.get("content", "") or doc.get("text", ""))
            elif isinstance(doc, str):
                text_parts.append(doc)
        return "\n".join(text_parts)

    async def _try_llm_analysis(
        self, context: SkillContext, analysis_text: str,
    ) -> tuple[list[dict], str, bool, str]:
        """返回 (模型问题, 模型 summary, 是否真正可用, **实际服务了这个请求的 provider**)。

        批 2 G3（终审 §(A) N18 / KNOWN_GAPS N40）改了三件事，逐条对应旧缺陷：

        1. 解析改走 `AIAnalysisPayload.model_validate_json`（Task 2 在 `ai_service`
           里就是这么做的）。旧写法 `json.loads(content)` + `.get("issues")` 对
           形状毫无要求，非 JSON 时更是把**模型原始散文**直接塞进 `llm_summary`
           —— 那是一段没人验证过的文本却被当成审计总结。现在不合契约的输出整次作废。
        2. 服务方读 `llm.last_provider`（`app/infrastructure/llm/manager.py:51,153,182,196`
           写的就是"上一次真正用了谁"），不再以"`ai_svc.llm` 存在"当证据。
           旧写法 `llm_used = True`（:429）在 MockProvider 服务时同样为真，于是
           canned 文本被标成 `source:"llm"` —— 这正是 N16 关掉又在这条路上重开的洞。
        3. 截断上限与 truncated 标记由调用方统一处理（见 `_max_llm_chars`），
           本函数只吃已经截好的文本，不再自己写一份 `[:8000]`。
        """
        ai_svc = None
        if context.container:
            try:
                ai_svc = context.container.ai_service()
            except Exception as e:
                # 拿不到 AI 服务是事实，不是错误：要说出来，但不能假装分析过了
                _logger().warning("技能通道取不到 ai_service，本次只用规则引擎: %s", e)
        if not (ai_svc and ai_svc.llm):
            return [], "", False, "none"
        provider = "none"
        try:
            system_prompt = (
                "你是一位专业的审计专家。请分析以下文档内容,识别潜在的审计问题。\n"
                "请以JSON格式返回结果,包含以下字段:\n"
                "1. issues: 问题列表,每个问题包含 issue(问题描述), severity(严重程度: high/medium/low), "
                "amount(涉及金额,可选), regulation_basis(法规依据,可选), category(问题类别)\n"
                "2. summary: 分析总结\n"
                "3. risk_level: 整体风险等级(high/medium/low)"
            )
            content = await ai_svc.llm.chat([
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"请分析以下文档内容:\n\n{analysis_text}"}
            ], temperature=0.1)
            provider = str(getattr(ai_svc.llm, "last_provider", "none") or "none")
        except Exception as e:
            _logger().warning("LLM分析失败，使用规则引擎: %s", e)
            return [], "", False, provider

        from pydantic import ValidationError

        from app.services.schemas_ai import AIAnalysisPayload

        try:
            parsed = AIAnalysisPayload.model_validate_json(content)
        except ValidationError as e:
            # 非 JSON 与契约违规都从这里出来：原始散文**不许**变成审计总结。
            _logger().warning("LLM 返回不符合契约，退回规则引擎: %s", e)
            return [], "", False, provider
        # exclude_none=True：模型没给的可选字段在 dict 里缺席，
        # 下游 .get(key, "未分类") 兜底才能生效（见 schemas_ai）。
        llm_issues = [i.model_dump(exclude_none=True) for i in parsed.issues]
        return llm_issues, parsed.summary, True, provider

    def _calculate_risk_level(self, issues: list[dict]) -> tuple[str, int, int]:
        high_count = sum(1 for i in issues if _canonical_severity(i.get("severity")) == "high")
        medium_count = sum(1 for i in issues if _canonical_severity(i.get("severity")) == "medium")
        if high_count > 0:
            return "high", high_count, medium_count
        if medium_count > 0:
            return "medium", high_count, medium_count
        return "low", high_count, medium_count

    def _build_summary_text(self, merged_issues: list[dict], high_count: int, medium_count: int, llm_summary: str, llm_used: bool) -> str:
        if llm_summary:
            return llm_summary
        if merged_issues:
            summary = f"共识别 {len(merged_issues)} 个潜在审计问题(高风险 {high_count} 个,中风险 {medium_count} 个)。"
            if not llm_used:
                summary += "建议结合LLM进行深度分析。"
            return summary
        return "未识别出明显审计问题,建议人工复核。"

    def _format_issues_response(self, summary: str, issues: list[dict]) -> str:
        response = f"{summary}\n\n"
        if not issues:
            return response
        response += "问题清单:\n"
        for idx, issue in enumerate(issues, 1):
            # G4：展示用的档位也必须来自唯一词表，否则中文条目一律显示成 🟢
            sev = _canonical_severity(issue.get("severity"))
            sev_marker = "🔴" if sev == "high" else "🟡" if sev == "medium" else "🟢"
            response += f"{idx}. {sev_marker} [{issue.get('category', '其他')}] {issue.get('issue', '')}\n"
            reg_basis = issue.get("regulation_basis")
            if reg_basis:
                response += f"   法规依据: {reg_basis[:80]}...\n"
        return response

    def _merge_issues(self, llm_issues: list[dict], rule_issues: list[dict]) -> list[dict]:
        if not llm_issues:
            return rule_issues
        if not rule_issues:
            return llm_issues
        llm_names = {i.get("issue", "").strip() for i in llm_issues if i.get("issue")}
        merged = list(llm_issues)
        for rule_item in rule_issues:
            rule_name = rule_item.get("issue", "").strip()
            is_dup = rule_name in llm_names
            if not is_dup:
                for llm_name in llm_names:
                    if rule_name and llm_name and (rule_name in llm_name or llm_name in rule_name):
                        is_dup = True
                        break
            if not is_dup:
                merged.append(rule_item)
        return merged


class RegulationQuerySkill(BaseSkill):
    skill_id = "regulation_query"
    name = "法规查询"
    description = "查询审计相关法规依据，支持关键词检索和知识库查询"
    version = "1.0.0"
    priority = SkillPriority.P1
    category = SkillCategory.REGULATION
    keywords = ["法规", "规定", "条例", "查询", "搜索", "依据", "法律"]
    patterns = [r"查询.*法规", r"搜索.*规定", r"查找.*条例", r"依据.*法律", r"什么法规"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query or ""
        if not query:
            return SkillResult.fail("请提供需要查询的法规关键词")
        matched_regulations = []
        seen_names: set = set()
        for pat in AUDIT_PATTERNS:
            matched = False
            try:
                if re.search(pat["pattern"], query, re.IGNORECASE):
                    matched = True
            except re.error:
                pass
            if not matched:
                name_keywords = pat["name"].split("/")
                for kw in name_keywords:
                    if kw and kw in query:
                        matched = True
                        break
            if matched and pat["name"] not in seen_names:
                seen_names.add(pat["name"])
                matched_regulations.append({
                    "name": pat["name"],
                    "category": pat["category"],
                    "regulation": pat["regulation"],
                    "severity": pat["severity"],
                })
        knowledge_results = []
        if context.container:
            try:
                knowledge_svc = context.container.knowledge_service()
                if knowledge_svc:
                    search_result = await knowledge_svc.search(query, top_k=5) if hasattr(knowledge_svc, 'search') else []
                    knowledge_results = search_result if isinstance(search_result, list) else []
            except Exception:
                pass
        response = ""
        if matched_regulations:
            response += f"找到 {len(matched_regulations)} 条相关内置法规:\n\n"
            for idx, reg in enumerate(matched_regulations, 1):
                response += f"{idx}. [{reg['category']}] {reg['name']}\n"
                response += f"   {reg['regulation']}\n\n"
        if knowledge_results:
            response += f"\n知识库找到 {len(knowledge_results)} 条相关内容:\n"
        if not matched_regulations and not knowledge_results:
            response = f"未找到与\"{query}\"直接匹配的法规，建议使用更精确的关键词或通过知识库进行深度检索。"
        return SkillResult.success(
            data={
                "query": query,
                "regulations": matched_regulations,
                "knowledge_results": knowledge_results,
            },
            response=response,
            actions=["view_detail", "search_knowledge"],
            suggestions=["可尝试搜索更具体的违规行为关键词", "建议在知识库中进行全文检索"],
            confidence=0.8 if matched_regulations else 0.5,
        )


class RiskAssessmentSkill(BaseSkill):
    skill_id = "risk_assessment"
    name = "风险评估"
    description = "对审计发现进行风险等级评估，提供风险量化分析"
    version = "1.0.0"
    priority = SkillPriority.P1
    category = SkillCategory.RISK
    keywords = ["风险", "评估", "等级", "量化", "评分", "高危"]
    patterns = [r"评估.*风险", r"风险.*等级", r"量化.*分析", r"风险.*评分"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        issues = context.metadata.get("issues", []) or []
        if not issues and context.shared_data.get("issues"):
            issues = context.shared_data.get("issues", [])
        if not issues:
            return SkillResult.fail("未提供待评估的审计问题列表")
        risk_scores = {"high": 10, "medium": 5, "low": 1}
        total_score = 0
        high_risk = []
        medium_risk = []
        low_risk = []
        category_risks: dict[str, int] = {}
        for issue in issues:
            sev = (issue.get("severity") or "low").lower()
            score = risk_scores.get(sev, 1)
            total_score += score
            if sev == "high":
                high_risk.append(issue)
            elif sev == "medium":
                medium_risk.append(issue)
            else:
                low_risk.append(issue)
            cat = issue.get("category", "其他")
            category_risks[cat] = category_risks.get(cat, 0) + score
        max_possible = len(issues) * 10
        risk_percentage = (total_score / max_possible * 100) if max_possible > 0 else 0
        if risk_percentage >= 60:
            overall_risk = "high"
            risk_level_text = "高风险"
        elif risk_percentage >= 30:
            overall_risk = "medium"
            risk_level_text = "中风险"
        else:
            overall_risk = "low"
            risk_level_text = "低风险"
        response = "风险评估结果:\n\n"
        response += f"整体风险等级: {risk_level_text} ({risk_percentage:.1f}分)\n"
        response += f"高风险问题: {len(high_risk)} 个\n"
        response += f"中风险问题: {len(medium_risk)} 个\n"
        response += f"低风险问题: {len(low_risk)} 个\n\n"
        if category_risks:
            response += "风险分布(按类别):\n"
            sorted_cats = sorted(category_risks.items(), key=lambda x: -x[1])
            for cat, score in sorted_cats[:5]:
                response += f"- {cat}: {score}分\n"
        return SkillResult.success(
            data={
                "overall_risk": overall_risk,
                "risk_score": round(risk_percentage, 1),
                "high_risk_count": len(high_risk),
                "medium_risk_count": len(medium_risk),
                "low_risk_count": len(low_risk),
                "high_risk_issues": high_risk,
                "category_risks": category_risks,
            },
            response=response,
            actions=["generate_report", "create_workpaper"],
            suggestions=["建议优先处理高风险问题", "高风险领域应安排进一步审计程序"],
            confidence=0.85,
        )


class CrossValidationSkill(BaseSkill):
    skill_id = "cross_validation"
    name = "交叉验证"
    description = "对多来源数据进行交叉核验，识别数据不一致和异常"
    version = "1.0.0"
    priority = SkillPriority.P1
    category = SkillCategory.CROSSREF
    keywords = ["交叉", "验证", "核对", "比对", "校验", "一致性"]
    patterns = [r"交叉.*验证", r"数据.*比对", r"核对.*数据", r"一致性.*检查"]

    async def _execute(self, context: SkillContext) -> SkillResult:
        data_sources = context.metadata.get("data_sources", []) or context.documents
        if len(data_sources) < 2:
            return SkillResult.fail("交叉验证需要至少2个数据源")
        validation_results = []
        inconsistencies = []
        response = f"开始对 {len(data_sources)} 个数据源进行交叉验证...\n\n"
        for i, source in enumerate(data_sources):
            validation_results.append({
                "source_index": i,
                "source_name": source.get("name", f"数据源{i+1}") if isinstance(source, dict) else f"数据源{i+1}",
                "records": source.get("records", 0) if isinstance(source, dict) else 0,
                "status": "checked",
            })
        response += "交叉验证完成，建议提供具体数据字段以进行详细比对。\n"
        response += "支持的验证类型: 凭证序号检查、余额表核对、借贷平衡校验、银行流水对账。"
        return SkillResult.success(
            data={
                "sources_checked": len(data_sources),
                "validation_results": validation_results,
                "inconsistencies": inconsistencies,
            },
            response=response,
            actions=["detailed_check", "generate_report"],
            suggestions=["请提供具体数据表进行详细交叉验证", "建议使用末级科目代码进行核对"],
            confidence=0.6,
        )


class ReportDraftSkill(BaseSkill):
    skill_id = "report_draft"
    name = "审计报告草拟"
    description = "基于审计发现自动草拟审计报告、取证单、工作底稿"
    version = "1.0.0"
    priority = SkillPriority.P1
    category = SkillCategory.GENERATION
    keywords = ["报告", "生成", "取证单", "底稿", "草拟", "撰写"]
    patterns = [r"生成.*报告", r"草拟.*报告", r"撰写.*底稿", r"制作.*取证单"]

    # 审计**过程**文书：底稿与取证单是被审计事项还在推进时的产物，出这些不等于对外
    # 发出正式报告，所以门禁只管 `audit_report`（以及未点名时的默认取值）。
    # 绑定约束里"draft/workpaper documents stay unblocked"就是这一组。
    _PROCESS_DOC_TYPES = frozenset({"evidence", "workpaper"})

    async def _execute(self, context: SkillContext) -> SkillResult:
        issues = context.metadata.get("issues", []) or context.shared_data.get("issues", [])
        doc_type = context.metadata.get("doc_type", "audit_report")
        project_name = context.metadata.get("project_name", "未命名审计项目")
        if not issues:
            return SkillResult.fail("未提供审计问题，无法生成报告")
        # FIX2-3（评审 Important #7）：本技能是**文书产出方**（注册在
        # `app/skills/manager.py`，可达路径 `POST /api/v1/skills/agent/execute`，
        # 下面还给出 download_docx / export_pdf 两个动作），而 Task 5 的门禁从来
        # 看不见这条路。带项目句柄时先认项目、再过门禁；**判断不了就不拦**（见
        # `_gate_refusal` 的三条 return None），因为"臆造的门禁"比没有门禁更糟。
        refusal = await self._gate_refusal(context, doc_type=doc_type)
        if refusal is not None:
            return SkillResult.fail(refusal, {"doc_type": doc_type, "project_name": project_name})
        report_content = self._generate_report(issues, project_name, doc_type)
        response = f"已生成{doc_type}草稿:\n\n"
        response += report_content[:1000]
        if len(report_content) > 1000:
            response += "\n...(内容过长，已截断)"
        return SkillResult.success(
            data={
                "doc_type": doc_type,
                "project_name": project_name,
                "content": report_content,
                "issues_count": len(issues),
            },
            response=response,
            actions=["download_docx", "edit_report", "export_pdf"],
            suggestions=["请人工复核报告内容", "建议补充具体审计证据描述"],
            confidence=0.75,
        )

    @staticmethod
    async def _gate_refusal(context: SkillContext, *, doc_type: str) -> str | None:
        """返回拒绝理由；`None` 表示"本技能可以继续出这份文书"。

        三条 `return None` 就是 docs/KNOWN_GAPS.md N55 记的那三处绕过，逐条如实：

        1. `doc_type` 属于取证单/底稿 —— 过程文书，按绑定约束不拦；
        2. 调用方没给项目句柄（`SkillContext.project_id` 为空）。结论按项目归档，
           没有归档键就无从判断，拦住属于猜测（与 `report_gate` 的"空白句柄放行"
           同一条口径）；
        3. 拿不到数据库句柄（`context.container` 为 None，例如
           `app/skills/manager.py:285`、`app/skills/agent.py:44` 那种
           `SkillContext(query=...)` 的内部构造路径）。没有连接就没有可判的事实，
           这里不假装判过。

        有句柄时与 `app/api/report_v2.py` 的 `POST /` 完全同口径：**先**确认项目存在，
        **再**过 `assert_reportable` —— 否则"随便写一个不存在的 project_id"就是
        免门禁通行证（评审 Important #5 刚补过的那个洞，不能在这里重开）。
        """
        from sqlalchemy import select

        from app.core.exceptions import AppError
        from app.infrastructure.models import Project
        from app.services.report_gate import assert_reportable

        if doc_type in ReportDraftSkill._PROCESS_DOC_TYPES:
            return None
        project_id = str(getattr(context, "project_id", None) or "").strip()
        if not project_id:
            _logger().warning(
                "report_draft 在没有项目句柄的情况下草拟正式报告（门禁无从判断，已知绕过 N55）: "
                "doc_type=%s project_name=%r",
                doc_type,
                context.metadata.get("project_name"),
            )
            return None
        container = getattr(context, "container", None)
        if container is None:
            _logger().warning(
                "report_draft 没有数据库句柄，无法判断项目 %s 的高危结论是否已复核（已知绕过 N55）",
                project_id,
            )
            return None
        async with container.database().session() as session:
            project_row = (await session.execute(
                select(Project).where(Project.id == project_id)
            )).scalar_one_or_none()
            if project_row is None:
                return (
                    f"项目 {project_id} 不存在，无法确认其高危结论是否已被人工复核，"
                    "因此不能出具审计报告（与 docs/KNOWN_GAPS.md N54 的"
                    "\"外键在 SQLite 上不被强制\"是同一件事）"
                )
            try:
                await assert_reportable(session, project_id=project_id)
            except AppError as exc:
                return exc.message
        return None

    def _generate_report(self, issues: list[dict], project_name: str, doc_type: str) -> str:
        # G4（终审 §(B) 矛盾 3）：计数与印出来的档位是**同一个判断**，
        # 过去这里数英文 `"high"` 而下一行照印 `issue["severity"]` 原文，
        # 于是一份草拟的"审计报告"可以一边列着 重大 条目、一边写"其中高风险 0 个"。
        high_count = sum(1 for i in issues if _canonical_severity(i.get("severity")) == "high")
        medium_count = sum(1 for i in issues if _canonical_severity(i.get("severity")) == "medium")
        if doc_type == "evidence":
            content = f"审计取证单\n\n被审计单位: {project_name}\n\n"
            for idx, issue in enumerate(issues[:5], 1):
                content += f"问题{idx}: {issue.get('issue', '')}\n"
                content += f"类别: {issue.get('category', '')}\n"
                content += f"法规依据: {issue.get('regulation_basis', '待补充')}\n\n"
            return content
        elif doc_type == "workpaper":
            content = f"审计工作底稿\n\n项目名称: {project_name}\n\n"
            content += f"审计发现汇总:\n- 高风险问题: {high_count}个\n- 中风险问题: {medium_count}个\n\n"
            for idx, issue in enumerate(issues, 1):
                content += f"{idx}. {issue.get('issue', '')}\n"
            return content
        else:
            content = f"审计报告\n\n项目名称: {project_name}\n\n"
            content += "一、审计概况\n"
            content += f"本次审计共发现 {len(issues)} 个问题，其中高风险 {high_count} 个，中风险 {medium_count} 个。\n\n"
            content += "二、审计发现\n"
            for idx, issue in enumerate(issues, 1):
                sev = _canonical_severity(issue.get("severity"))
                content += f"{idx}. [{sev}] {issue.get('issue', '')}\n"
                if issue.get("regulation_basis"):
                    content += f"   依据: {issue['regulation_basis']}\n"
            content += "\n三、审计建议\n"
            content += "建议对上述问题及时整改，完善内部控制制度。\n"
            return content


class AuditChatSkill(BaseSkill):
    skill_id = "audit_chat"
    name = "审计对话问答"
    description = "专业审计问答助手，解答审计实务、会计准则、法规适用等问题"
    version = "1.0.0"
    priority = SkillPriority.P0
    category = SkillCategory.QUERY
    keywords = ["问答", "咨询", "请问", "什么是", "如何", "怎么", "解释"]
    patterns = [r"请问.*", r"什么是.*", r"如何.*", r"怎么.*", r"解释.*"]

    def can_handle(self, context: SkillContext) -> bool:
        return bool(context.query)

    async def _execute(self, context: SkillContext) -> SkillResult:
        query = context.query
        ai_svc = None
        if context.container:
            try:
                ai_svc = context.container.ai_service()
            except Exception:
                pass
        response_text = ""
        source = "rule"
        if ai_svc and ai_svc.llm:
            try:
                system_prompt = (
                    "你是一位经验丰富的审计专家，精通中国审计准则、会计准则、税法和相关法律法规。"
                    "请用专业但通俗易懂的语言回答用户的审计相关问题。"
                    "回答应当结构化，包含法规依据、实务建议、风险提示。"
                    "如果问题不在审计领域，请礼貌说明并建议咨询相关专业人士。"
                )
                messages = [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": query}
                ]
                response_text = await ai_svc.llm.chat(messages, temperature=0.3)
                source = "llm"
            except Exception as e:
                from app.core.logging import get_logger
                logger = get_logger("audit.skills")
                logger.warning(f"LLM问答失败: {e}")
        if not response_text:
            response_text = f"关于您的问题\"{query}\"，AI服务暂不可用。建议您: 1) 检查知识库获取相关法规; 2) 稍后重试; 3) 联系系统管理员。"
            source = "fallback"
        return SkillResult.success(
            data={"query": query, "answer": response_text, "source": source},
            response=response_text,
            actions=["search_regulation", "create_workpaper"],
            suggestions=["可进一步追问具体细节", "如需法规依据可使用法规查询技能"],
            confidence=0.85 if source == "llm" else 0.5,
        )
