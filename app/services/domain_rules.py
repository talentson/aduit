"""业务领域规则库 - Round 131。

按 7 大审计领域组织 30+ 规则的元数据、严重度、法规依据。
作为规则引擎的配置中心,便于新增/调整/审计追溯。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from re import Pattern
from typing import Any


class Domain(StrEnum):
    """审计领域。"""
    ENGINEERING = "工程审计"
    PROCUREMENT = "政府采购"
    CONTRACT = "合同管理"
    FINANCIAL = "财务审计"
    PERFORMANCE = "绩效审计"
    INVESTMENT = "投资审计"
    COMPLIANCE = "合规审计"


class Severity(StrEnum):
    """规则严重度。"""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass(slots=True, frozen=True)
class AuditRule:
    """单条审计规则。"""
    code: str
    name: str
    domain: Domain
    pattern: str
    severity: Severity
    regulation: str
    description: str = ""
    remediation: str = ""

    def compiled(self) -> Pattern[str]:
        return re.compile(self.pattern)


@dataclass(slots=True)
class RuleMatch:
    """规则匹配结果。"""
    rule: AuditRule
    matched_text: str
    start: int
    end: int
    excerpt: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "code": self.rule.code,
            "name": self.rule.name,
            "domain": self.rule.domain.value,
            "severity": self.rule.severity.value,
            "regulation": self.rule.regulation,
            "remediation": self.rule.remediation,
            "matched_text": self.matched_text,
            "excerpt": self.excerpt,
            "position": [self.start, self.end],
        }


# ─── 规则库 ───
RULES: list[AuditRule] = [
    # ─── 工程审计 ───
    AuditRule(
        code="ENG-001",
        name="超概算/超预算",
        domain=Domain.ENGINEERING,
        pattern=r"超(概算|预算|计划|估算|立项)",
        severity=Severity.HIGH,
        regulation="《政府投资条例》第二十二条",
        description="项目实际投资超过核定的投资概算或预算",
        remediation="核实超支原因,按规定程序报批调整概算,追究相关责任",
    ),
    AuditRule(
        code="ENG-002",
        name="阴阳清单",
        domain=Domain.ENGINEERING,
        pattern=r"(阴阳清单|清单.{0,8}(不一致|不匹配)|预算清单与实际)",
        severity=Severity.HIGH,
        regulation="《建设工程工程量清单计价规范》(GB50500)",
        remediation="比对备案清单与执行清单,查处违规操作",
    ),
    AuditRule(
        code="ENG-003",
        name="虚报工程量",
        domain=Domain.ENGINEERING,
        pattern=r"(虚报|多计|重复计列).{0,8}(工程量|工作量)",
        severity=Severity.HIGH,
        regulation="《建设工程价款结算暂行办法》第十条",
        remediation="重新核算工程量,扣减多计金额,追究责任",
    ),
    AuditRule(
        code="ENG-004",
        name="未按图施工",
        domain=Domain.ENGINEERING,
        pattern=r"(未按图施工|擅自变更设计|擅自修改图纸)",
        severity=Severity.MEDIUM,
        regulation="《建设工程质量管理条例》第二十八条",
        remediation="要求整改,补办变更手续,核实施工质量",
    ),
    AuditRule(
        code="ENG-005",
        name="签证不规范",
        domain=Domain.ENGINEERING,
        pattern=r"(签证).{0,10}(不规范|程序不当|事后补签|无日期)",
        severity=Severity.MEDIUM,
        regulation="《建设工程价款结算暂行办法》第九条",
        remediation="完善签证管理制度,补办手续,加强过程管控",
    ),
    # ─── 政府采购 ───
    AuditRule(
        code="PRO-001",
        name="未公开招标",
        domain=Domain.PROCUREMENT,
        pattern=r"(未公开招标|未招标|应招标未招标|规避招标)",
        severity=Severity.HIGH,
        regulation="《中华人民共和国招标投标法》第三条",
        remediation="依法依规重新组织招标,追究相关人员责任",
    ),
    AuditRule(
        code="PRO-002",
        name="化整为零规避招标",
        domain=Domain.PROCUREMENT,
        pattern=r"(化整为零|拆分项目|肢解工程).{0,15}(规避|逃避).{0,5}招标",
        severity=Severity.HIGH,
        regulation="《政府采购法》第二十八条",
        remediation="认定规避行为,责成整改,移送处理",
    ),
    AuditRule(
        code="PRO-003",
        name="单一来源采购违规",
        domain=Domain.PROCUREMENT,
        pattern=r"(单一来源).{0,10}(采购|招标).{0,8}(违规|不符合|未公示)",
        severity=Severity.HIGH,
        regulation="《政府采购法》第三十一条",
        remediation="审查单一来源依据,公示异议期内合规性",
    ),
    AuditRule(
        code="PRO-004",
        name="专家抽取违规",
        domain=Domain.PROCUREMENT,
        pattern=r"(评标|评审)专家.{0,15}(抽取|选择|组成).{0,8}(违规|不合规|未随机)",
        severity=Severity.MEDIUM,
        regulation="《评标委员会和评标方法暂行规定》",
        remediation="重新随机抽取专家,加强回避制度",
    ),
    AuditRule(
        code="PRO-005",
        name="代理机构未备案",
        domain=Domain.PROCUREMENT,
        pattern=r"(招标|采购)代理.{0,10}(未备案|不具备资质|超出经营范围)",
        severity=Severity.MEDIUM,
        regulation="《政府采购代理机构管理暂行办法》",
        remediation="取消代理资格,重新选定合规代理机构",
    ),
    AuditRule(
        code="PRO-006",
        name="阴阳合同",
        domain=Domain.PROCUREMENT,
        pattern=r"(阴阳合同|合同价不一致|另行约定|黑白合同)",
        severity=Severity.HIGH,
        regulation="《中华人民共和国招标投标法》第四十六条",
        remediation="认定阴阳合同效力,追缴违法所得,移送处理",
    ),
    # ─── 合同管理 ───
    AuditRule(
        code="CON-001",
        name="合同未备案",
        domain=Domain.CONTRACT,
        pattern=r"合同.{0,8}(未备案|未审批|未经法务审核)",
        severity=Severity.MEDIUM,
        regulation="《中华人民共和国合同法》",
        remediation="补办合同备案,完善合同审批流程",
    ),
    AuditRule(
        code="CON-002",
        name="合同条款重大变更",
        domain=Domain.CONTRACT,
        pattern=r"合同.{0,10}(条款|内容).{0,8}(重大变更|实质变更|擅自变更)",
        severity=Severity.HIGH,
        regulation="《中华人民共和国民法典》",
        remediation="审查变更程序合规性,评估影响",
    ),
    AuditRule(
        code="CON-003",
        name="合同履约监管缺失",
        domain=Domain.CONTRACT,
        pattern=r"(合同|履约).{0,8}(监管|监督|检查).{0,8}(缺失|不到位|未开展)",
        severity=Severity.MEDIUM,
        regulation="内部审计相关规定",
        remediation="建立合同履约台账,定期检查履约情况",
    ),
    # ─── 财务审计 ───
    AuditRule(
        code="FIN-001",
        name="白条入账",
        domain=Domain.FINANCIAL,
        pattern=r"(白条|不合规票据|无发票|收据入账)",
        severity=Severity.MEDIUM,
        regulation="《会计法》第十四条",
        remediation="补办合规票据,加强原始凭证审核",
    ),
    AuditRule(
        code="FIN-002",
        name="账实不符",
        domain=Domain.FINANCIAL,
        pattern=r"(账实不符|账账不符|账表不符)",
        severity=Severity.HIGH,
        regulation="《会计基础工作规范》",
        remediation="盘点实物,核对账目,查明差异原因",
    ),
    AuditRule(
        code="FIN-003",
        name="私设小金库",
        domain=Domain.FINANCIAL,
        pattern=r"(小金库|账外账|账外资金)",
        severity=Severity.HIGH,
        regulation="《财政违法行为处罚处分条例》",
        remediation="追缴资金,移送纪检司法机关处理",
    ),
    AuditRule(
        code="FIN-004",
        name="虚假发票",
        domain=Domain.FINANCIAL,
        pattern=r"(虚假发票|虚开发票|假发票)",
        severity=Severity.HIGH,
        regulation="《中华人民共和国发票管理办法》",
        remediation="追回资金,移送税务与司法机关",
    ),
    AuditRule(
        code="FIN-005",
        name="挪用公款",
        domain=Domain.FINANCIAL,
        pattern=r"(挪用|挤占|截留).{0,5}(公款|专项资金|专款)",
        severity=Severity.HIGH,
        regulation="《中华人民共和国刑法》第三百八十四条",
        remediation="追缴挪用款,追究法律责任",
    ),
    # ─── 绩效审计 ───
    AuditRule(
        code="PER-001",
        name="绩效目标未达成",
        domain=Domain.PERFORMANCE,
        pattern=r"(绩效目标|绩效指标).{0,8}(未达成|未完成|偏差大)",
        severity=Severity.MEDIUM,
        regulation="《中共中央 国务院关于全面实施预算绩效管理的意见》",
        remediation="分析未达成原因,提出改进建议",
    ),
    AuditRule(
        code="PER-002",
        name="资金闲置",
        domain=Domain.PERFORMANCE,
        pattern=r"(资金).{0,5}(闲置|沉淀|趴账).{0,8}(时间|超过|长期)",
        severity=Severity.MEDIUM,
        regulation="财政资金管理相关规定",
        remediation="加快资金使用,提高资金效益",
    ),
    # ─── 投资审计 ───
    AuditRule(
        code="INV-001",
        name="未批先建",
        domain=Domain.INVESTMENT,
        pattern=r"(未批先建|未办手续|无审批|先建后批)",
        severity=Severity.HIGH,
        regulation="《政府投资条例》",
        remediation="补办审批手续,追究相关责任",
    ),
    AuditRule(
        code="INV-002",
        name="擅自扩大规模",
        domain=Domain.INVESTMENT,
        pattern=r"擅自.{0,5}(扩大|增加).{0,8}(建设|投资|规模)",
        severity=Severity.HIGH,
        regulation="《政府投资条例》",
        remediation="核实扩大规模依据,追责问责",
    ),
    AuditRule(
        code="INV-003",
        name="项目长期未开工",
        domain=Domain.INVESTMENT,
        pattern=r"(项目).{0,8}(长期|超过|未.{0,3}开工|停工)",
        severity=Severity.MEDIUM,
        regulation="《政府投资条例》",
        remediation="分析原因,盘活项目,追责问责",
    ),
    # ─── 合规审计 ───
    AuditRule(
        code="CMP-001",
        name="违反三公经费",
        domain=Domain.COMPLIANCE,
        pattern=r"(三公经费|公款(旅游|吃喝|送礼))",
        severity=Severity.HIGH,
        regulation="《党政机关厉行节约反对浪费条例》",
        remediation="追回资金,严肃处理,完善制度",
    ),
    AuditRule(
        code="CMP-002",
        name="违反八项规定",
        domain=Domain.COMPLIANCE,
        pattern=r"(违反.{0,3}八项规定|违反.{0,3}中央八项)",
        severity=Severity.HIGH,
        regulation="《中央八项规定》",
        remediation="严肃处理,通报曝光,健全长效机制",
    ),
    AuditRule(
        code="CMP-003",
        name="利益冲突",
        domain=Domain.COMPLIANCE,
        pattern=r"(利益冲突|关联交易|利益输送)",
        severity=Severity.HIGH,
        regulation="《中国共产党廉洁自律准则》",
        remediation="调查核实,严肃处理,完善回避制度",
    ),
    AuditRule(
        code="CMP-004",
        name="信息不公开",
        domain=Domain.COMPLIANCE,
        pattern=r"(信息).{0,5}(未公开|应公开未公开|不公开)",
        severity=Severity.MEDIUM,
        regulation="《政府信息公开条例》",
        remediation="责成公开,完善公开机制",
    ),
]


class RuleEngine:
    """规则匹配引擎。"""

    def __init__(self, rules: list[AuditRule] | None = None) -> None:
        self._rules: list[AuditRule] = list(rules if rules is not None else RULES)
        self._compiled: list[tuple[AuditRule, Pattern[str]]] = [
            (r, r.compiled()) for r in self._rules
        ]

    @property
    def rule_count(self) -> int:
        return len(self._rules)

    def by_domain(self, domain: Domain) -> list[AuditRule]:
        return [r for r in self._rules if r.domain == domain]

    def by_severity(self, severity: Severity) -> list[AuditRule]:
        return [r for r in self._rules if r.severity == severity]

    def by_code(self, code: str) -> AuditRule | None:
        for r in self._rules:
            if r.code == code:
                return r
        return None

    def match(self, text: str, context_chars: int = 40) -> list[RuleMatch]:
        """对文本执行所有规则匹配。"""
        out: list[RuleMatch] = []
        seen_codes: set[str] = set()
        for rule, pattern in self._compiled:
            for m in pattern.finditer(text):
                # 同一规则不重复触发(取首次)
                key = f"{rule.code}@{m.start()}"
                if key in seen_codes:
                    continue
                seen_codes.add(key)
                start_ctx = max(0, m.start() - context_chars)
                end_ctx = min(len(text), m.end() + context_chars)
                out.append(
                    RuleMatch(
                        rule=rule,
                        matched_text=m.group(0),
                        start=m.start(),
                        end=m.end(),
                        excerpt=text[start_ctx:end_ctx],
                    )
                )
        return out

    def match_summary(self, text: str) -> dict[str, Any]:
        """汇总匹配结果。"""
        matches = self.match(text)
        by_severity: dict[str, int] = {s.value: 0 for s in Severity}
        by_domain: dict[str, int] = {d.value: 0 for d in Domain}
        for m in matches:
            by_severity[m.rule.severity.value] += 1
            by_domain[m.rule.domain.value] += 1
        return {
            "total": len(matches),
            "by_severity": by_severity,
            "by_domain": by_domain,
            "matches": [m.to_dict() for m in matches],
        }


# 工具:从字典数据创建规则
def make_rule_from_dict(d: dict[str, Any]) -> AuditRule:
    """从字典构造规则,用于加载外部配置。"""
    return AuditRule(
        code=d["code"],
        name=d["name"],
        domain=Domain(d["domain"]),
        pattern=d["pattern"],
        severity=Severity(d["severity"]),
        regulation=d["regulation"],
        description=d.get("description", ""),
        remediation=d.get("remediation", ""),
    )


__all__ = [
    "Domain",
    "Severity",
    "AuditRule",
    "RuleMatch",
    "RuleEngine",
    "RULES",
    "make_rule_from_dict",
]
