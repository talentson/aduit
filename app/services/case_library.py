"""审计案例库 - Round 135。

存储历史审计案例,支持检索、相似度匹配与经验复用。
"""
from __future__ import annotations

import json
import re
import threading
import time
import uuid
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from app.services.domain_rules import Domain, Severity


@dataclass(slots=True)
class AuditCase:
    """单个审计案例。"""
    case_id: str
    title: str
    domain: Domain
    severity: Severity
    summary: str
    description: str
    findings: list[str] = field(default_factory=list)
    regulations: list[str] = field(default_factory=list)
    amount: float = 0.0  # 涉及金额
    year: int = 0
    region: str = ""
    tags: list[str] = field(default_factory=list)
    remediation: str = ""
    lessons: str = ""
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    references: list[str] = field(default_factory=list)  # 引用规则代码

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["domain"] = self.domain.value
        d["severity"] = self.severity.value
        return d


class CaseLibrary:
    """案例库:内存存储 + 简单全文检索。"""

    def __init__(self) -> None:
        self._cases: dict[str, AuditCase] = {}
        self._index: dict[str, set[str]] = defaultdict(set)  # 词 -> case_ids
        self._by_domain: dict[Domain, set[str]] = defaultdict(set)
        self._by_severity: dict[Severity, set[str]] = defaultdict(set)
        self._by_tag: dict[str, set[str]] = defaultdict(set)
        self._lock = threading.RLock()

    @property
    def size(self) -> int:
        return len(self._cases)

    def add(self, case: AuditCase) -> str:
        with self._lock:
            case.case_id = case.case_id or str(uuid.uuid4())
            self._cases[case.case_id] = case
            self._index_case(case)
            return case.case_id

    def _index_case(self, case: AuditCase) -> None:
        """索引案例:中文 bigram + 单词 token,支持短查询。"""
        text = f"{case.title} {case.summary} {case.description}"
        text_lower = text.lower()
        # 单词 token (英文/数字)
        tokens = set(re.findall(r"[a-z0-9_]+", text_lower))
        for t in tokens:
            if len(t) >= 2:
                self._index[t].add(case.case_id)
        # 中文:按汉字切分为连续区间
        cn_segments = re.findall(r"[\u4e00-\u9fff]+", text)
        for seg in cn_segments:
            if len(seg) >= 2:
                self._index[seg].add(case.case_id)
            # 同时索引所有 bigram 以支持短查询
            for i in range(len(seg) - 1):
                bigram = seg[i:i + 2]
                self._index[bigram].add(case.case_id)
        self._by_domain[case.domain].add(case.case_id)
        self._by_severity[case.severity].add(case.case_id)
        for tag in case.tags:
            self._by_tag[tag.lower()].add(case.case_id)

    def get(self, case_id: str) -> AuditCase | None:
        return self._cases.get(case_id)

    def remove(self, case_id: str) -> bool:
        with self._lock:
            case = self._cases.pop(case_id, None)
            if case is None:
                return False
            self._by_domain[case.domain].discard(case_id)
            self._by_severity[case.severity].discard(case_id)
            for tag in case.tags:
                self._by_tag[tag.lower()].discard(case_id)
            for ids in self._index.values():
                ids.discard(case_id)
            return True

    def search(
        self,
        query: str = "",
        *,
        domain: Domain | None = None,
        severity: Severity | None = None,
        tags: list[str] | None = None,
        year: int | None = None,
        limit: int = 20,
    ) -> list[AuditCase]:
        """搜索案例。

        策略:
          - 英文/数字 token 取交集(AND)
          - 中文使用 bigram 取并集(OR),并按命中 bigram 数排序
        """
        candidates: set[str] | None = None
        match_scores: dict[str, int] = {}
        if query:
            query_lower = query.lower()
            # 英文/数字 token - 交集
            eng_tokens = [t for t in re.findall(r"[a-z0-9_]+", query_lower) if len(t) >= 2]
            for t in eng_tokens:
                ids = self._index.get(t, set())
                candidates = ids if candidates is None else candidates & ids
            # 中文 bigram - 并集并计分
            cn_segments = re.findall(r"[\u4e00-\u9fff]+", query)
            for seg in cn_segments:
                for i in range(len(seg) - 1):
                    bigram = seg[i:i + 2]
                    for cid in self._index.get(bigram, set()):
                        match_scores[cid] = match_scores.get(cid, 0) + 1
            if cn_segments and match_scores:
                cn_candidates = set(match_scores.keys())
                candidates = cn_candidates if candidates is None else (candidates & cn_candidates)
            elif cn_segments and not match_scores:
                # 有中文查询但无匹配
                return []
            if candidates is None or not candidates:
                return []
        if domain is not None:
            ids = self._by_domain.get(domain, set())
            candidates = ids if candidates is None else candidates & ids
        if severity is not None:
            ids = self._by_severity.get(severity, set())
            candidates = ids if candidates is None else candidates & ids
        if tags:
            for tag in tags:
                ids = self._by_tag.get(tag.lower(), set())
                candidates = ids if candidates is None else candidates & ids
        if candidates is None:
            candidates = set(self._cases.keys())
        results: list[AuditCase] = []
        for cid in candidates:
            c = self._cases.get(cid)
            if c is None:
                continue
            if year is not None and c.year != year:
                continue
            results.append(c)
        # 按 (严重度, 匹配分, 金额) 排序
        results.sort(key=lambda c: (c.severity.value, -match_scores.get(c.case_id, 0), -c.amount))
        return results[:limit]

    def find_similar(self, case: AuditCase, limit: int = 5) -> list[AuditCase]:
        """找相似案例(同领域、同严重度)。"""
        results = self.search(
            domain=case.domain,
            severity=case.severity,
            limit=limit * 2,
        )
        # 排除自己
        return [c for c in results if c.case_id != case.case_id][:limit]

    def statistics(self) -> dict[str, Any]:
        return {
            "total": self.size,
            "by_domain": {d.value: len(ids) for d, ids in self._by_domain.items()},
            "by_severity": {s.value: len(ids) for s, ids in self._by_severity.items()},
            "by_tag": {t: len(ids) for t, ids in self._by_tag.items()},
        }

    def export(self) -> list[dict[str, Any]]:
        return [c.to_dict() for c in self._cases.values()]

    def save_to_file(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(self.export(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def load_from_file(self, path: str | Path) -> int:
        path = Path(path)
        if not path.exists():
            return 0
        raw = json.loads(path.read_text(encoding="utf-8"))
        # 支持两种格式: 1) 新格式: list of dicts (title/domain/severity)
        #              2) 旧格式: dict of dicts (case_name/case_type)
        if isinstance(raw, dict):
            data = list(raw.values())
        else:
            data = raw
        count = 0
        # 领域映射: 中文类型名 -> Domain枚举值
        domain_map = {
            "预算执行审计": Domain.FINANCIAL,
            "财务收支审计": Domain.FINANCIAL,
            "建设项目审计": Domain.ENGINEERING,
            "工程审计": Domain.ENGINEERING,
            "政府采购审计": Domain.PROCUREMENT,
            "经济责任审计": Domain.COMPLIANCE,
            "合规审计": Domain.COMPLIANCE,
            "绩效审计": Domain.COMPLIANCE,
            "投资审计": Domain.INVESTMENT,
            "合同审计": Domain.CONTRACT,
        }
        severity_map = {
            "重大": Severity.HIGH,
            "重要": Severity.MEDIUM,
            "一般": Severity.LOW,
            "high": Severity.HIGH,
            "medium": Severity.MEDIUM,
            "low": Severity.LOW,
        }
        for d in data:
            try:
                # 新格式字段
                if "title" in d and "domain" in d:
                    case = AuditCase(
                        case_id=d.get("case_id", str(uuid.uuid4())),
                        title=d["title"],
                        domain=Domain(d["domain"]) if isinstance(d["domain"], str) and d["domain"] in [e.value for e in Domain] else Domain.FINANCIAL,
                        severity=Severity(d["severity"]) if isinstance(d.get("severity"), str) and d.get("severity") in [e.value for e in Severity] else Severity.MEDIUM,
                        summary=d.get("summary", ""),
                        description=d.get("description", ""),
                        findings=d.get("findings", []),
                        regulations=d.get("regulations", []),
                        amount=float(d.get("amount", 0.0)),
                        year=int(d.get("year", 0)),
                        region=d.get("region", ""),
                        tags=d.get("tags", []),
                        remediation=d.get("remediation", ""),
                        lessons=d.get("lessons", ""),
                        created_at=self._parse_time(d.get("created_at")),
                        updated_at=self._parse_time(d.get("updated_at")),
                        references=d.get("references", []),
                    )
                # 旧格式字段 (case_name/case_type/issues)
                else:
                    case_type = d.get("case_type", "财务收支审计")
                    domain = domain_map.get(case_type, Domain.FINANCIAL)
                    issues = d.get("issues", [])
                    findings = []
                    max_sev = Severity.LOW
                    for iss in issues:
                        desc = iss.get("description", "") if isinstance(iss, dict) else str(iss)
                        sev_name = iss.get("severity", "一般") if isinstance(iss, dict) else "一般"
                        sev = severity_map.get(sev_name, Severity.LOW)
                        if sev == Severity.HIGH:
                            max_sev = Severity.HIGH
                        elif sev == Severity.MEDIUM and max_sev != Severity.HIGH:
                            max_sev = Severity.MEDIUM
                        if desc:
                            findings.append(desc)
                    description = f"{d.get('audit_target', '')} {d.get('audit_period', '')}审计发现{len(findings)}个问题。"
                    summary = findings[0] if findings else ""
                    # 解析年份
                    period = d.get("audit_period", "")
                    year = 0
                    ym = re.search(r"(20\d{2})", period)
                    if ym:
                        year = int(ym.group(1))
                    case = AuditCase(
                        case_id=d.get("case_id", str(uuid.uuid4())),
                        title=d.get("case_name", "未命名案例"),
                        domain=domain,
                        severity=max_sev,
                        summary=summary,
                        description=description,
                        findings=findings,
                        regulations=d.get("regulations", []),
                        amount=0.0,
                        year=year,
                        region="",
                        tags=d.get("tags", []),
                        remediation="",
                        lessons=d.get("lessons", ""),
                        created_at=self._parse_time(d.get("created_at")),
                        references=[],
                    )
                self.add(case)
                count += 1
            except Exception as e:
                import logging
                logging.getLogger("audit.case_library").warning("加载案例失败: %s | keys=%s", e, list(d.keys())[:8])
                continue
        return count

    @staticmethod
    def _parse_time(val: Any) -> float:
        if not val:
            return time.time()
        if isinstance(val, (int, float)):
            return float(val)
        if isinstance(val, str):
            try:
                from datetime import datetime
                dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
                return dt.timestamp()
            except Exception:
                return time.time()
        return time.time()


# 预置案例(便于演示)
SAMPLE_CASES: list[AuditCase] = [
    AuditCase(
        case_id="case-001",
        title="某市政道路工程超概算审计",
        domain=Domain.ENGINEERING,
        severity=Severity.HIGH,
        summary="项目结算金额超出初步设计概算 23.6%",
        description="项目批复概算 8000 万元,实际结算 9875 万元,超出 1875 万元(23.6%)。"
                   "经核查,主要原因为设计变更未按规定程序报批,且部分签证事后补签。",
        findings=["超概算 23.6%", "设计变更程序违规", "签证事后补签"],
        regulations=["《政府投资条例》第二十二条", "《建设工程价款结算暂行办法》"],
        amount=18_750_000,
        year=2024,
        region="江西省",
        tags=["市政", "道路", "超概算", "变更"],
        remediation="对超支部分进行核实,扣减不合理费用,追究相关单位责任",
        lessons="应强化初步设计概算的准确性,严格设计变更审批程序",
        references=["ENG-001", "ENG-004", "ENG-005"],
    ),
    AuditCase(
        case_id="case-002",
        title="某信息化项目未公开招标",
        domain=Domain.PROCUREMENT,
        severity=Severity.HIGH,
        summary="应公开招标项目采用单一来源采购",
        description="项目预算 500 万元,采用单一来源采购方式,但公示期不足且未提供专家论证意见,"
                   "涉嫌违反政府采购相关规定。",
        findings=["未公开招标", "单一来源依据不足"],
        regulations=["《政府采购法》第三十一条"],
        amount=5_000_000,
        year=2023,
        region="江西省",
        tags=["信息化", "政府采购", "单一来源"],
        remediation="认定采购方式违规,责成重新组织采购,移送财政部门",
        lessons="严格单一来源采购的适用条件与公示要求",
        references=["PRO-001", "PRO-003"],
    ),
    AuditCase(
        case_id="case-003",
        title="某医院账外设立小金库案",
        domain=Domain.FINANCIAL,
        severity=Severity.HIGH,
        summary="通过伪造支出设立账外资金 230 万元",
        description="某医院将部分药品回扣、体检收入等未入单位法定账簿,"
                   "设立账外账,用于发放职工福利及业务招待。",
        findings=["私设小金库", "伪造支出凭证", "账外资金 230 万元"],
        regulations=["《财政违法行为处罚处分条例》", "《会计法》"],
        amount=2_300_000,
        year=2023,
        region="江西省",
        tags=["医院", "小金库", "财务"],
        remediation="追缴全部账外资金,移送纪检与司法机关",
        lessons="完善医疗机构收入管理与监督",
        references=["FIN-003"],
    ),
]


def build_sample_library() -> CaseLibrary:
    """构造含预置案例的库,用于演示/测试。"""
    lib = CaseLibrary()
    for c in SAMPLE_CASES:
        lib.add(c)
    return lib


__all__ = [
    "AuditCase",
    "CaseLibrary",
    "SAMPLE_CASES",
    "build_sample_library",
]
