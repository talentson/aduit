"""AI Service - facade for LLM interactions with RAG support and rule-based fallback.

设计要点:
  - 规则引擎覆盖 7 大审计领域 30+ 模式
  - LLM 失败时透明降级到规则引擎
  - analyze_document 返回结构稳定,字段可量化
  - 模式严重度三档: high / medium / low

重构要点:
  - analyze_document 中 LLM 返回解析失败时,使用规则引擎结果而非空结果
  - 合并逻辑改为:LLM 结果 + 规则引擎结果去重合并
  - 移除 ensure_ready() 方法,改为在 __init__ 中直接注入依赖
  - 保留 llm property 懒加载(向后兼容)
"""
from __future__ import annotations

import asyncio
import re
import time
from typing import Any

from pydantic import ValidationError

from app.core.logging import get_logger
from app.services.schemas_ai import AIAnalysisPayload

logger = get_logger("audit.ai")


# 单次喂给 LLM 的最大字符数。超过即截断,且必须在结果里显式标记 truncated ——
# 只读了前半段的文档不能被呈现成"已分析全文"的审计结论。
_MAX_LLM_CHARS = 8000


# ─── 规则引擎:常见审计问题关键词模式 ───
# 模式按 7 大审计领域组织,每条含 name/category/pattern/severity/regulation
_AUDIT_PATTERNS: list[dict[str, str]] = [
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
    {
        "name": "工程变更未审批",
        "category": "工程审计",
        "pattern": r"(工程变更|设计变更).{0,15}(未审批|未批准|未经批准|未办理)",
        "severity": "high",
        "regulation": "《建设工程价款结算暂行办法》第九条:工程变更应当按照规定的程序办理变更手续。",
    },
]


def _rule_based_analyze(text: str) -> list[dict]:
    """基于规则引擎的审计问题识别(fallback)。"""
    if not text:
        return []

    issues: list[dict] = []
    seen: set[str] = set()  # 去重:同一 name 只计一次

    for pat in _AUDIT_PATTERNS:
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

    # 检查大额数字(>= 100万元)
    # 捕获数值与单位,统一换算为万元后判断,避免 元/千元/万元 混淆
    amounts = re.findall(r"(\d+(?:\.\d+)?)\s*(万元|千元|元|圆)", text)
    large_amounts: list[float] = []
    for a, unit in amounts:
        try:
            n = float(a)
        except (ValueError, TypeError):
            continue
        # 统一换算为万元: 万元=*1, 千元=/10, 元/圆=/10000
        if unit == "万元":
            value_wan = n
        elif unit == "千元":
            value_wan = n / 10
        else:  # 元 / 圆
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


def _merge_issues(llm_issues: list[dict], rule_issues: list[dict]) -> list[dict]:
    """合并 LLM 和规则引擎的结果,按 issue 名称去重。

    合并策略:
      - LLM 结果优先(保留 LLM 的详细描述和置信度)
      - 规则引擎结果补充 LLM 未覆盖的问题
      - 去重依据:issue 字段(问题描述)的文本相似性
    """
    if not llm_issues:
        return rule_issues
    if not rule_issues:
        return llm_issues

    # 收集 LLM 已覆盖的 issue 名称(用于去重)
    llm_issue_names: set[str] = set()
    for item in llm_issues:
        name = item.get("issue", "").strip()
        if name:
            llm_issue_names.add(name)

    # 合并:LLM 结果 + 规则引擎中未被 LLM 覆盖的结果
    merged = list(llm_issues)
    for rule_item in rule_issues:
        rule_name = rule_item.get("issue", "").strip()
        # 简单去重:完全匹配或 LLM issue 包含规则引擎 issue 的关键词
        is_duplicate = False
        if rule_name in llm_issue_names:
            is_duplicate = True
        else:
            # 模糊匹配:检查 LLM 的 issue 是否已覆盖规则引擎的 issue
            for llm_name in llm_issue_names:
                # 双向包含检查
                if rule_name and llm_name and (
                    rule_name in llm_name or llm_name in rule_name
                ):
                    is_duplicate = True
                    break

        if not is_duplicate:
            merged.append(rule_item)

    return merged


class AIService:
    """Facade for AI/LLM operations with document analysis and RAG.

    重构要点:
      - 移除 ensure_ready() 方法,改为在 __init__ 中直接注入依赖
      - 保留 llm property 懒加载(向后兼容容器注入场景)
      - analyze_document 中 LLM 解析失败时使用规则引擎结果
      - 合并逻辑改为:LLM 结果 + 规则引擎结果去重合并
      - 集成Skills技能库，支持智能技能选择和编排
    """

    def __init__(self, llm=None, vector_store=None, cache=None, container=None, skill_manager=None):
        self._llm = llm
        self._vector_store = vector_store
        self._cache = cache
        self._container = container
        self._skill_manager = skill_manager
        self._skill_orchestrator = None
        self._skill_agent = None
        self._trigger_manager = None

    @property
    def llm(self):
        """惰性访问 — None 时自动从容器取。"""
        if self._llm is None and self._container is not None:
            try:
                self._llm = self._container.llm_manager()
            except Exception:  # noqa: BLE001
                pass
        return self._llm

    @property
    def vector_store(self):
        """惰性访问 — None 时自动从容器取。"""
        if self._vector_store is None and self._container is not None:
            try:
                self._vector_store = self._container.vector_store()
            except Exception:  # noqa: BLE001
                pass
        return self._vector_store

    @property
    def cache(self):
        """惰性访问 — None 时自动从容器取。"""
        if self._cache is None and self._container is not None:
            try:
                self._cache = self._container.cache()
            except Exception:  # noqa: BLE001
                pass
        return self._cache

    @property
    def skill_manager(self):
        """惰性访问Skills技能管理器。"""
        if self._skill_manager is None and self._container is not None:
            try:
                self._skill_manager = self._container.skill_manager()
            except Exception:
                pass
        return self._skill_manager

    @property
    def skill_orchestrator(self):
        """惰性访问Skills技能编排器。"""
        if self._skill_orchestrator is None and self._container is not None:
            try:
                self._skill_orchestrator = self._container.skill_orchestrator()
            except Exception:
                pass
        return self._skill_orchestrator

    @property
    def skill_agent(self):
        """惰性访问审计技能智能融合Agent。"""
        if self._skill_agent is None and self._container is not None:
            try:
                self._skill_agent = self._container.skill_agent()
            except Exception:
                pass
        return self._skill_agent

    @property
    def trigger_manager(self):
        """惰性访问触发器管理器。"""
        if self._trigger_manager is None and self._container is not None:
            try:
                self._trigger_manager = self._container.trigger_manager()
            except Exception:
                pass
        return self._trigger_manager

    async def chat(self, messages: list[dict], temperature: float = 0.1) -> str:
        llm = self.llm
        if llm:
            try:
                return await llm.chat(messages, temperature)
            except Exception as e:
                logger.warning("LLM chat 失败,返回降级响应: %s", e)
        return self._chat_fallback(messages)

    def _chat_fallback(self, messages: list[dict]) -> str:
        """LLM 不可用时的降级响应。"""
        if not messages:
            return "AI 服务暂不可用"
        last_user = next((m for m in reversed(messages) if m.get("role") == "user"), None)
        if last_user:
            content = (last_user.get("content", "") or "")[:200]
            return (
                "(AI 服务暂未配置或不可用,已启用离线规则引擎。\n"
                f"您的输入: {content}...)\n\n"
                "提示:请联系管理员配置 LLM 服务以获得完整功能。"
            )
        return "AI 服务暂不可用"

    async def chat_stream(self, messages: list[dict], temperature: float = 0.1):
        if self.llm:
            try:
                async for chunk in self.llm.chat_stream(messages, temperature):
                    yield chunk
                return
            except Exception as e:
                logger.warning("LLM stream 失败: %s", e)
        yield self._chat_fallback(messages)

    async def analyze_document(self, text: str) -> dict:
        """分析文档内容,识别审计问题。

        优先级:
          1. LLM 调用(如果可用)
          2. 规则引擎(fallback/补充)

        合并策略:
          - LLM 结果 + 规则引擎结果去重合并
          - LLM 解析失败时使用规则引擎结果(而非空结果)

        返回结构:
          {
            "issues": [...],
            "summary": str,
            "chunks_analyzed": int,
            "duration_ms": int,
            "source": "llm" | "rule_engine" | "hybrid",
            "risk_level": "high" | "medium" | "low",
            "total_issues": int,
            "high_severity_count": int,
            "medium_severity_count": int,
            "truncated": bool,          # 输入是否被截到 _MAX_LLM_CHARS 以内
            "provenance": {...},        # Task 1: 真实服务方 + truncated 镜像
          }

        source 描述 issues、summary、risk_level 这组结论的共同来源：只有模型
        解析成功、真实由非 mock provider 服务、且确实返回了 issues 时才是
        llm/hybrid（summary/risk_level 采纳模型值）；其余情况一律 rule_engine，
        summary 与 risk_level 均由规则引擎给出，模型的散文文本不会进入结论。
        """
        start_time = time.time()
        is_truncated = len(text) > _MAX_LLM_CHARS
        truncated = text[:_MAX_LLM_CHARS] if is_truncated else text
        if is_truncated:
            # 长文档只喂了前 _MAX_LLM_CHARS 字，结论不能声称"已分析全文"
            logger.info("LLM 输入被截断: %d → %d 字符", len(text), _MAX_LLM_CHARS)
        result: dict[str, Any] = {
            "issues": [],
            "summary": "",
            "chunks_analyzed": 1,
            "duration_ms": 0,
            "source": "unknown",
            "risk_level": "low",
            "total_issues": 0,
            "high_severity_count": 0,
            "medium_severity_count": 0,
        }

        # 始终运行规则引擎(用于合并/兜底)
        rule_issues = _rule_based_analyze(truncated)

        # 尝试 LLM
        llm_issues: list[dict] = []
        llm_summary: str = ""
        llm_risk_level: str = ""
        llm_succeeded = False

        if self.llm:
            try:
                system_prompt = (
                    "你是一位专业的审计专家。请分析以下文档内容,识别潜在的审计问题。\n"
                    "请以JSON格式返回结果,包含以下字段:\n"
                    "1. issues: 问题列表,每个问题包含 issue(问题描述), severity(严重程度: high/medium/low), amount(涉及金额,可选), regulation_basis(法规依据,可选)\n"
                    "2. summary: 分析总结\n"
                    "3. risk_level: 整体风险等级(high/medium/low)"
                )
                llm_messages = [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"请分析以下文档内容:\n\n{truncated}"}
                ]
                content = await asyncio.wait_for(
                    self.llm.chat(llm_messages, temperature=0.1),
                    timeout=30.0
                )

                try:
                    parsed = AIAnalysisPayload.model_validate_json(content)
                    # exclude_none=True：模型没给的可选字段在 dict 里缺席，
                    # 下游 .get(key, "未分类") 兜底才能生效（见 schemas_ai）。
                    llm_issues = [i.model_dump(exclude_none=True) for i in parsed.issues]
                    llm_summary = parsed.summary
                    llm_risk_level = parsed.risk_level
                    llm_succeeded = True
                except ValidationError as e:
                    # 不合契约的模型输出（含非 JSON，model_validate_json 同样
                    # 抛 ValidationError）整次作废：原始文本不得借 summary 变成
                    # 审计结论。
                    logger.warning("LLM 返回不符合契约，退回规则引擎: %s", e)
                    llm_succeeded = False

            except TimeoutError:
                logger.warning("LLM analyze 超时(30s),降级到规则引擎")
            except Exception as e:
                logger.warning("LLM analyze 失败,使用规则引擎: %s", e)

        # 合并 LLM 和规则引擎结果
        # 来源标注以"真正服务了这次请求的 provider"为准，而不是配置写了什么：
        # mock 兜底出来的文本必须是 rule_engine/mock，绝不能标成 llm/hybrid
        # （docs/KNOWN_GAPS.md N16）。
        provider = getattr(self.llm, "last_provider", "none") if self.llm else "none"
        result["truncated"] = is_truncated
        result["provenance"] = {
            "llm_provider": provider,
            "used_mock": provider == "mock",
            "truncated": is_truncated,
        }
        # 不变式：source 描述的是 issues 与 summary/risk_level 这一组结论的
        # 共同来源——标成 rule_engine 时，三者都必须出自规则引擎，绝不允许
        # 模型散文藏在标着 rule_engine 的 summary 里（与 N16 同类缺陷）。
        if llm_succeeded and provider != "mock" and llm_issues:
            # 真模型成功且有结果:去重合并 LLM + 规则引擎
            result["issues"] = _merge_issues(llm_issues, rule_issues)
            result["summary"] = llm_summary
            result["source"] = "hybrid" if rule_issues else "llm"
        else:
            # 模型失败、解析失败、实际由 mock 服务、或模型成功但没有识别出
            # 任何问题：结论完全出自规则引擎，模型的 summary 文本也不采纳，
            # 由后面的规则引擎自动生成路径给出。
            result["issues"] = rule_issues
            result["source"] = "rule_engine"

        # 统计可量化字段
        issues = result["issues"]
        high_count = sum(1 for i in issues if (i.get("severity") or "").lower() == "high")
        medium_count = sum(1 for i in issues if (i.get("severity") or "").lower() == "medium")
        result["total_issues"] = len(issues)
        result["high_severity_count"] = high_count
        result["medium_severity_count"] = medium_count

        # 综合风险等级(优先使用 LLM 判断,规则引擎兜底)
        # 采纳条件与 source 不变式同源：只有结论真正出自模型（解析成功、非
        # mock、且模型确实给出了 issues）时，模型自报的 risk_level 才允许
        # 进入结果；否则 mock 或空 issues 的模型回答会悄悄改掉规则引擎结论
        # 的风险等级。
        if llm_succeeded and provider != "mock" and llm_issues and llm_risk_level:
            result["risk_level"] = llm_risk_level
        if high_count > 0:
            result["risk_level"] = "high"
        elif medium_count > 0:
            result["risk_level"] = "medium"
        elif not result.get("risk_level"):
            result["risk_level"] = "low"

        # 自动生成 summary(若 LLM 未给)
        if not result["summary"]:
            if issues:
                result["summary"] = (
                    f"共识别 {len(issues)} 个潜在审计问题"
                    f"(高风险 {high_count} 个,中风险 {medium_count} 个)。"
                )
                if result["source"] == "rule_engine":
                    result["summary"] += "建议结合 LLM 进行深度分析。"
            else:
                result["summary"] = "未识别出明显审计问题,建议人工复核。"

        result["duration_ms"] = int((time.time() - start_time) * 1000)
        return result

    async def verify_with_regulations(self, issues: list) -> list:
        """根据法规验证审计问题。"""
        if not issues:
            return []

        if not self.llm:
            return [{"original": i, "verification": "(LLM 不可用,跳过法规验证)"} for i in issues]

        try:
            system_prompt = "你是一位法规合规专家。请验证以下审计问题是否与相关法规一致,并给出合规建议。"
            content = await asyncio.wait_for(
                self.llm.chat([
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": "请验证以下审计问题:\n" + "\n".join(f"- {i}" for i in issues)}
                ], temperature=0.1),
                timeout=15.0
            )
            return [{"original": i, "verification": content} for i in issues]
        except TimeoutError:
            logger.warning("法规验证 LLM 超时(15s),使用内置法规依据")
            results = []
            for issue_text in issues:
                matched_reg = None
                if isinstance(issue_text, dict):
                    issue_text = issue_text.get("issue", str(issue_text))
                if isinstance(issue_text, str):
                    for pat in _AUDIT_PATTERNS:
                        try:
                            if re.search(pat["pattern"], issue_text, re.IGNORECASE):
                                matched_reg = pat
                                break
                        except re.error:
                            pass
                        if pat["name"].split("/")[0] in issue_text:
                            matched_reg = pat
                            break
                if matched_reg:
                    results.append({"original": issue_text, "verification": f"法规依据: {matched_reg['regulation']}"})
                else:
                    results.append({"original": issue_text, "verification": "(验证超时,使用内置规则匹配)"})
            return results
        except Exception as e:
            logger.error("法规验证失败: %s", e)
            return [{"original": i, "verification": f"(验证失败: {e})"} for i in issues]

    async def skill_chat(
        self,
        query: str,
        documents: list[dict] | None = None,
        metadata: dict | None = None,
        user_id: str | None = None,
        project_id: str | None = None,
    ) -> dict:
        """使用Skills技能库进行智能对话和审计分析。

        自动选择最合适的技能处理用户请求，支持：
        - 文档审计分析
        - 法规查询
        - 风险评估
        - 审计问答
        """
        from app.skills import SkillContext

        context = SkillContext(
            query=query,
            documents=documents or [],
            metadata=metadata or {},
            user_id=user_id,
            project_id=project_id,
            container=self._container,
        )

        if self.skill_agent:
            try:
                result = await self.skill_agent.run(
                    query=query,
                    context=context,
                    scene="chat",
                    auto_trigger=True,
                    documents=documents,
                    project_id=project_id,
                    user_id=user_id,
                    metadata=metadata,
                )
                response = {
                    "success": result.success,
                    "response": result.response,
                    "data": result.data,
                    "actions": result.actions,
                    "suggestions": result.suggestions,
                    "skills_used": result.skills_used,
                    "confidence": result.confidence,
                    "duration_ms": result.duration_ms,
                    "source": "skill_agent",
                    "expert_perspective": result.data.get("expert_perspective"),
                    "execution_trace": result.data.get("execution_trace", []),
                    "issues": result.data.get("issues", []),
                }
                if result.error:
                    response["error"] = result.error
                return response
            except Exception as e:
                logger.warning("SkillAgent执行失败，回退到execute_best_skill: %s", e)

        if self.skill_manager:
            try:
                result = await self.skill_manager.execute_best_skill(query, context)
                response = {
                    "success": result.success,
                    "response": result.response,
                    "data": result.data,
                    "actions": result.actions,
                    "suggestions": result.suggestions,
                    "skills_used": result.skills_used,
                    "confidence": result.confidence,
                    "duration_ms": result.duration_ms,
                    "source": "skills",
                }
                if result.error:
                    response["error"] = result.error
                return response
            except Exception as e:
                logger.warning("Skills执行失败，回退到普通chat: %s", e)

        messages = [{"role": "user", "content": query}]
        provider = "none"
        llm_answered = False
        llm_response = ""
        if self.llm:
            try:
                llm_response = await self.llm.chat(messages, temperature=0.1)
                provider = str(getattr(self.llm, "last_provider", "none") or "none")
                llm_answered = bool(llm_response)
            except Exception as e:
                logger.warning("skill_chat 的兜底对话失败，改用离线降级文本: %s", e)
        if not llm_answered:
            llm_response = self._chat_fallback(messages)
        # 批 2 G3（终审 §(A) N18 / KNOWN_GAPS N40 的第二处）：这里的旧写法是
        # `"source": "llm" if self.llm else "fallback"` —— 拿"manager 存在"当证据，
        # 于是 MockProvider 服务出来的文本、以及 `chat()` 内部吞掉异常后的离线降级
        # 文本，都被标成 llm。标签必须来自**真正服务了这次请求的 provider**，
        # 不知道就写 fallback，绝不写成 llm（N16 的规矩在第二条路上同样成立）。
        if llm_answered and provider != "mock":
            source = "llm"
        elif llm_answered:
            source = "mock"
        else:
            source = "fallback"
        return {
            "success": True,
            "response": llm_response,
            "data": {},
            "skills_used": [],
            "source": source,
            "provenance": {"llm_provider": provider, "used_mock": provider == "mock"},
        }

    async def skill_analyze_document(
        self,
        text: str,
        pipeline: str = "quick_analysis",
        project_id: str | None = None,
        metadata: dict | None = None,
    ) -> dict:
        """使用Skills编排器进行完整文档审计分析。

        Args:
            text: 待分析文档内容
            pipeline: 使用的流水线 (quick_analysis/full_audit_analysis/issue_verification)
            project_id: 项目ID
            metadata: 附加元数据
        """
        from app.skills import SkillContext

        context = SkillContext(
            query="请分析这份审计文档",
            documents=[{"content": text}],
            metadata=metadata or {},
            project_id=project_id,
            container=self._container,
        )

        if self.skill_orchestrator:
            try:
                result = await self.skill_orchestrator.execute_pipeline(pipeline, context)
                return {
                    "success": result.success,
                    "response": result.response,
                    "data": result.data,
                    "actions": result.actions,
                    "skills_used": result.skills_used,
                    "confidence": result.confidence,
                    "duration_ms": result.duration_ms,
                    "source": f"skills_pipeline:{pipeline}",
                    "issues": result.data.get("issues", []),
                    "risk_level": result.data.get("risk_level", "unknown"),
                    "summary": result.data.get("summary", ""),
                }
            except Exception as e:
                logger.warning("Skills流水线执行失败，回退到普通分析: %s", e)

        return await self.analyze_document(text)

    def list_available_skills(self) -> list[dict]:
        """列出所有可用的审计技能。"""
        if self.skill_manager:
            return self.skill_manager.list_skills()
        return []

    def list_available_pipelines(self) -> list[dict]:
        """列出所有可用的审计工作流流水线。"""
        if self.skill_orchestrator:
            return self.skill_orchestrator.list_pipelines()
        return []

    def get_skills_metrics(self) -> dict:
        """获取技能系统运行指标。"""
        if self.skill_manager:
            return self.skill_manager.get_global_metrics()
        return {"error": "Skills系统未初始化"}
