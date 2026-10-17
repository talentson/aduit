"""围标串标审查核心引擎。

实现以下围标串标检测能力:
  1. 投标文件雷同检测(MAC地址、硬盘序列号、IP地址、文件元数据雷同)
  2. 报价规律性差异分析(呈等差数列/等比数列/规律性差异)
  3. 报价异常一致分析(多家报价差异率极小)
  4. 关联关系分析(股东交叉、法人相同、地址相同、联系方式相同)
  5. 陪标特征识别(中标率异常、报价规律性陪标、轮流中标)
  6. 投标行为异常(同一IP/MAC上传多份标书、同一电脑制作多份标书)
  7. 报价与控制价偏离分析(异常接近或异常偏离)
  8. 保证金来源异常(同一账户转出多份保证金)
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from difflib import SequenceMatcher

from app.core.logging import get_logger
from app.services.bid_algo.community import (
    build_cooccurrence,
    communities_to_groups,
    detect_winner_rotation,
    louvain,
)
from app.services.bid_algo.constants import (
    ALL_DIMENSIONS,
    DEFAULT_THRESHOLDS,
    DIM_COMMUNITY,
    DIM_COST,
    DIM_FUND,
    DIM_METADATA,
    DIM_OF,
    DIM_PRICE,
    DIM_RELATION,
    DIM_TEXT,
    Thresholds,
)
from app.services.bid_algo.fingerprint import (
    _tfidf_build,
    identical_blocks,
    max_text_sim,
    md5_text,
    shared_quirks,
    text_fingerprint_score,
    tfidf_cosine,
)
from app.services.bid_algo.fund_graph import find_hubs, fund_components
from app.services.bid_algo.graph_penetration import (
    build_ownership_graph,
    common_controllers,
    detect_cycles,
)
from app.services.bid_algo.stats import deviation, kmeans_lite, mean, pearson, redline, std
from app.services.bid_algo.text_utils import addr_jaccard, is_public_email_domain, same_person_key

logger = get_logger("audit.bid_review")


@dataclass
class Bidder:
    """投标人信息。"""
    bidder_id: str
    company_name: str
    legal_person: str = ""
    id_number: str = ""
    address: str = ""
    phone: str = ""
    email: str = ""
    bid_price: float = 0.0
    bid_date: str = ""
    mac_address: str = ""
    ip_address: str = ""
    disk_serial: str = ""
    creator: str = ""
    document_hash: str = ""
    deposit_account: str = ""
    is_winner: bool = False
    bid_rank: int = 0
    # ── 算法⑦ 电子标元数据溯源 ──
    device_fingerprint: str = ""      # 设备指纹(别名 device_id / machine_id)
    upload_time: str = ""             # 上传时间戳(ISO)(别名 upload_at / upload_timestamp)
    operator_account: str = ""        # 操作/上传账号(别名 uploader / account / operator)
    producer: str = ""                # 文档 producer(别名 producer_software)
    software: str = ""                # 制作软件(别名 make_software / app_name)
    # ── 算法⑤ 关键人员实体解析 ──
    contact_person: str = ""          # 联系人(别名 contact / contacts)
    contact_phone: str = ""           # 联系人电话(别名 contact_tel)
    authorized_rep: str = ""          # 授权代理人(别名 authorized_person / agent)
    legal_representative_phone: str = ""  # 法人/负责人电话(别名 legal_phone)
    email_domain: str = ""            # 邮箱域名(_to_bidder 中由 email 自动派生)
    social_security_overlap: float = 0.0   # 社保/关键人员重叠率(0~1)(别名 ss_overlap)
    management_overlap: float = 0.0   # 高管重叠率
    # ── 算法⑤增强:股权穿透图谱(文章场景三)──
    shareholders: list = field(default_factory=list)    # 股权结构:[{"name","ratio"}](别名 shareholders_list/股权结构)
    executives: list = field(default_factory=list)      # 董监高/高管名单:[str](别名 executives_list/高管/directors)
    # ── 算法② 保证金资金图谱 ──
    deposit_handler: str = ""         # 保证金经办人(别名 handler / deposit_operator)
    controller_account: str = ""      # 实际控制人/保证金回流账户(别名 controller / actual_controller / refund_account)
    # ── 算法①/③/⑥ 文本指纹与报价 ──
    text_content: str = ""            # 投标文件全文(别名 content / text / doc_text)
    simhash: int = 0                  # 预计算文本 SimHash(64位)(别名 text_simhash)
    boq_items: list = field(default_factory=list)    # 工程量清单: [{"seq","feature","unit_price"}]
    subitem_prices: dict = field(default_factory=dict)  # 子项描述->单价
    parsed_doc_id: str = ""           # 关联的 ParsedBidDocument.doc_id
    # ── 算法④ 跨项目社团发现 ──
    group_id: str = ""                # 可预先标注的已知分组(可选)
    win_history: list = field(default_factory=list)   # 历史中标记录(由 cross_projects 提供)
    # ── 文章第1/3/4步 跨项目筛查与陪标画像 ──
    purchase_engineer: str = ""       # 采购工程师(别名 buyer / procurement_engineer / purchaser)
    invitation_type: str = ""         # 邀约类型: "directed"定向/"public"公开(别名 invite_type)
    parent_company: str = ""          # 母公司/实际控制集团(别名 parent / group_company)
    affiliated_companies: list = field(default_factory=list)  # 关联企业清单(别名 affiliates)
    historical_bid_count: int = 0     # 历史累计投标次数(别名 total_bid_count / bid_count_history)
    historical_win_count: int = 0     # 历史累计中标次数(别名 total_win_count / win_count_history)
    fixed_winner_partner: str = ""    # 固定搭配的中标企业(别名 fixed_partner / paired_winner)
    evaluation_score: float = 0.0     # 评标得分(别名 score / eval_score)
    effective_lowest_price: float = 0.0  # 本项目有效最低价(用于陪标报价偏离判据)
    has_real_capacity: bool = True     # 是否具备真实履约产能(False=实地核查无产能)(别名 real_capacity)
    post_award_fund_flow: str = ""    # 中标后资金回流标记(咨询费/协作费等)(别名 post_award_payment)


@dataclass
class CollusionFinding:
    """串标嫌疑发现。"""
    finding_type: str
    severity: str
    title: str
    description: str
    bidders_involved: list[str]
    evidence: dict
    confidence: float
    risk_score: int
    # ── 命中矩阵支撑字段 ──
    evidence_dimension: str = ""      # 该发现的独立证据维度(text/fund/price/relation/metadata/community/cost)
    which_algorithms_corroborate: list = field(default_factory=list)  # 同对投标人其它维度命中的 finding_type
    dimensions: list = field(default_factory=list)   # 该 finding 自身涉及的维度
    pair_key: str = ""                # 关联可疑投标人对 key("A||B",排序后)
    # ── 文章第2/5步 证据分层与分层次表述 ──
    # evidence_tier: 证据等级
    #   "behavioral_clue" 行为线索(单一高价/零中标/报价规律等,非法定推定)
    #   "legal_presumption" 法定推定情形(标书同源/IP设备/授权人重合/保证金同源/股权关联等可直接推定串标)
    #   "complete_chain" 完整证据链定性(多维度闭环后已可定性)
    evidence_tier: str = "behavioral_clue"
    # classification: 审计分层次表述阶段
    #   "suspect" 疑点描述(仅有行为线索)
    #   "pending_verification" 待核实取证(已锁定核查方向,需补充配套证据)
    #   "confirmed" 已定性(完整证据链闭环)
    classification: str = "suspect"
    # follow_up_actions: 下一步核查建议清单(文章第5步"待核实取证事项")
    follow_up_actions: list = field(default_factory=list)


@dataclass
class CollusionAnalysisResult:
    """串标分析结果。"""
    project_name: str
    control_price: float
    bid_count: int
    findings: list[CollusionFinding] = field(default_factory=list)
    suspicious_pairs: list[dict] = field(default_factory=list)
    risk_groups: list[dict] = field(default_factory=list)
    summary: dict = field(default_factory=dict)
    analyzed_at: str = ""
    # ── 命中矩阵 / 增强版支撑字段 ──
    hit_matrix: list = field(default_factory=list)            # 每对可疑投标人的跨维度印证
    evidence_dimensions_summary: dict = field(default_factory=dict)  # 维度统计
    algo_version: str = "v2"                                  # 标识增强版
    # ── 文章第4步 证据链完整性评估 ──
    summary_evidence_chain: dict = field(default_factory=dict)  # 4类证据完整性评估结果


class BidCollusionDetector:
    """围标串标检测器。"""

    def __init__(self):
        self.similarity_threshold = 0.85
        self.price_cluster_threshold = 0.02
        self.thresholds = DEFAULT_THRESHOLDS

    def analyze(self, project_name: str, bidders: list[dict], control_price: float = 0.0) -> CollusionAnalysisResult:
        """执行完整的串标分析。"""
        result = CollusionAnalysisResult(
            project_name=project_name,
            control_price=control_price,
            bid_count=len(bidders),
            analyzed_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )

        bidder_objs = [self._to_bidder(b) for b in bidders]
        if len(bidder_objs) < 2:
            result.summary = {"risk_level": "无法评估", "risk_score": 0, "findings_count": 0, "message": "投标人不足2家"}
            return result

        self._check_metadata_leakage(bidder_objs, result)
        self._check_price_similarity(bidder_objs, control_price, result)
        self._check_price_pattern(bidder_objs, result)
        self._check_relationship(bidder_objs, result)
        self._check_deposit_anomaly(bidder_objs, result)
        self._check_winner_pattern(bidder_objs, result)
        self._check_document_similarity(bidder_objs, result)

        # ── 增强算法(基于《招投标审计七种识别算法》文章)──
        self._check_text_fingerprint(bidder_objs, result)       # 算法① 文本指纹
        self._check_fund_graph(bidder_objs, result)             # 算法② 保证金资金图谱
        self._check_price_collusion(bidder_objs, result)        # 算法③ 报价规律协同
        self._check_entity_resolution(bidder_objs, result)      # 算法⑤ 关键人员实体解析
        self._check_equity_penetration(bidder_objs, result)     # 算法⑤增强 股权穿透图谱
        baseline = self._build_within_project_baseline(bidder_objs)  # 算法⑥ 成本红线基线
        self._check_cost_redline(bidder_objs, control_price, result, baseline=baseline)
        self._check_metadata_trace(bidder_objs, result)         # 算法⑦ 电子标元数据溯源
        self._check_procurement_collusion(bidder_objs, result)  # 文章第4步 采购端串通协同
        self._build_hit_matrix(result)                          # 命中矩阵:跨维度证据组合
        self._classify_findings_by_tier(result)                 # 文章第2/5步 证据分层与分层次表述

        total_risk = sum(f.risk_score for f in result.findings)
        if total_risk >= 40:
            risk_level = "高风险"
        elif total_risk >= 20:
            risk_level = "中风险"
        elif total_risk >= 10:
            risk_level = "低风险"
        else:
            risk_level = "正常"

        result.summary = {
            "risk_level": risk_level,
            "risk_score": total_risk,
            "findings_count": len(result.findings),
            "bidders_count": len(bidder_objs),
            "suspicious_pairs_count": len(result.suspicious_pairs),
            "message": f"发现{len(result.findings)}项串标嫌疑",
        }
        return result

    def _to_bidder(self, data: dict) -> Bidder:
        b = Bidder(
            bidder_id=data.get("bidder_id", data.get("id", "")),
            company_name=data.get("company_name", data.get("name", "")),
            legal_person=data.get("legal_person", data.get("legal_representative", "")),
            id_number=data.get("id_number", data.get("credit_code", "")),
            address=data.get("address", ""),
            phone=data.get("phone", data.get("contact_phone", "")),
            email=data.get("email", ""),
            bid_price=float(data.get("bid_price", data.get("price", 0)) or 0),
            bid_date=data.get("bid_date", ""),
            mac_address=data.get("mac_address", data.get("mac", "").upper().replace("-", ":").replace("_", ":")),
            ip_address=data.get("ip_address", data.get("ip", "")),
            disk_serial=data.get("disk_serial", data.get("hard_disk_serial", "").upper()),
            creator=data.get("creator", data.get("author", "")),
            document_hash=data.get("document_hash", data.get("file_hash", "")),
            deposit_account=data.get("deposit_account", data.get("guarantee_account", "")),
            is_winner=bool(data.get("is_winner", data.get("winner", False))),
            bid_rank=int(data.get("bid_rank", data.get("rank", 0)) or 0),
            # ── 算法⑦ 元数据溯源 ──
            device_fingerprint=data.get("device_fingerprint", data.get("device_id", data.get("machine_id", ""))),
            upload_time=data.get("upload_time", data.get("upload_at", data.get("upload_timestamp", ""))),
            operator_account=data.get("operator_account", data.get("uploader", data.get("account", data.get("operator", "")))),
            producer=data.get("producer", data.get("producer_software", "")),
            software=data.get("software", data.get("make_software", data.get("app_name", ""))),
            # ── 算法⑤ 实体解析 ──
            contact_person=data.get("contact_person", data.get("contact", data.get("contacts", ""))),
            contact_phone=data.get("contact_phone", data.get("contact_tel", "")),
            authorized_rep=data.get("authorized_rep", data.get("authorized_person", data.get("agent", ""))),
            legal_representative_phone=data.get("legal_representative_phone", data.get("legal_phone", "")),
            social_security_overlap=float(data.get("social_security_overlap", data.get("ss_overlap", 0)) or 0),
            management_overlap=float(data.get("management_overlap", 0) or 0),
            # ── 算法⑤增强 股权穿透 ──
            shareholders=data.get("shareholders", data.get("shareholders_list", data.get("股权结构", []))) or [],
            executives=data.get("executives", data.get("executives_list", data.get("高管", data.get("directors", [])))) or [],
            # ── 算法② 资金图谱 ──
            deposit_handler=data.get("deposit_handler", data.get("handler", data.get("deposit_operator", ""))),
            controller_account=data.get("controller_account", data.get("controller", data.get("actual_controller", data.get("refund_account", "")))),
            # ── 算法①/③/⑥ 文本与报价 ──
            text_content=data.get("text_content", data.get("content", data.get("text", data.get("doc_text", "")))),
            simhash=int(data.get("simhash", data.get("text_simhash", 0)) or 0),
            boq_items=data.get("boq_items", data.get("boq", []) or []),
            subitem_prices=data.get("subitem_prices", data.get("subitems", {}) or {}),
            parsed_doc_id=data.get("parsed_doc_id", data.get("doc_id", "")),
            # ── 算法④ 跨项目 ──
            group_id=data.get("group_id", ""),
            win_history=data.get("win_history", []) or [],
            # ── 文章第1/3/4步 跨项目筛查与陪标画像 ──
            purchase_engineer=data.get("purchase_engineer", data.get("buyer", data.get("procurement_engineer", data.get("purchaser", "")))),
            invitation_type=str(data.get("invitation_type", data.get("invite_type", ""))).lower(),
            parent_company=data.get("parent_company", data.get("parent", data.get("group_company", ""))),
            affiliated_companies=data.get("affiliated_companies", data.get("affiliates", []) or []),
            historical_bid_count=int(data.get("historical_bid_count", data.get("total_bid_count", data.get("bid_count_history", 0))) or 0),
            historical_win_count=int(data.get("historical_win_count", data.get("total_win_count", data.get("win_count_history", 0))) or 0),
            fixed_winner_partner=data.get("fixed_winner_partner", data.get("fixed_partner", data.get("paired_winner", ""))),
            evaluation_score=float(data.get("evaluation_score", data.get("score", data.get("eval_score", 0))) or 0),
            effective_lowest_price=float(data.get("effective_lowest_price", data.get("lowest_price", 0)) or 0),
            has_real_capacity=bool(data.get("has_real_capacity", data.get("real_capacity", True))),
            post_award_fund_flow=data.get("post_award_fund_flow", data.get("post_award_payment", "")),
        )
        # 邮箱域名自动派生(优先用显式传入,否则由 email 解析)
        em = data.get("email", "")
        if em and "@" in em:
            derived = em.rsplit("@", 1)[-1].strip().lower()
            if derived and not b.email_domain:
                b.email_domain = derived
        return b

    def _check_metadata_leakage(self, bidders: list[Bidder], result: CollusionAnalysisResult):
        """检查元数据泄露：同一MAC/IP/硬盘序列号/制作机器。"""
        mac_groups = defaultdict(list)
        ip_groups = defaultdict(list)
        disk_groups = defaultdict(list)
        creator_groups = defaultdict(list)

        for b in bidders:
            if b.mac_address:
                mac_groups[b.mac_address].append(b.company_name)
            if b.ip_address:
                ip_groups[b.ip_address].append(b.company_name)
            if b.disk_serial:
                disk_groups[b.disk_serial].append(b.company_name)
            if b.creator:
                creator_groups[b.creator].append(b.company_name)

        for mac, names in mac_groups.items():
            if len(names) >= 2:
                result.findings.append(CollusionFinding(
                    finding_type="metadata_mac",
                    severity="重大",
                    title="投标文件MAC地址雷同",
                    description=f"发现{len(names)}家投标人使用同一MAC地址({mac})制作或上传投标文件，极有可能为同一台电脑操作",
                    bidders_involved=names,
                    evidence={"mac_address": mac, "bidders": names},
                    confidence=0.95,
                    risk_score=20,
                ))

        for ip, names in ip_groups.items():
            if len(names) >= 2:
                result.findings.append(CollusionFinding(
                    finding_type="metadata_ip",
                    severity="重要",
                    title="投标文件IP地址雷同",
                    description=f"发现{len(names)}家投标人从同一IP地址({ip})上传投标文件",
                    bidders_involved=names,
                    evidence={"ip_address": ip, "bidders": names},
                    confidence=0.80,
                    risk_score=12,
                ))

        for disk, names in disk_groups.items():
            if len(names) >= 2:
                result.findings.append(CollusionFinding(
                    finding_type="metadata_disk",
                    severity="重大",
                    title="投标文件硬盘序列号雷同",
                    description=f"发现{len(names)}家投标人使用同一硬盘({disk})制作投标文件，确认为同一台电脑",
                    bidders_involved=names,
                    evidence={"disk_serial": disk, "bidders": names},
                    confidence=0.95,
                    risk_score=20,
                ))

        for creator, names in creator_groups.items():
            if len(names) >= 2 and creator not in ("", "admin", "user", "administrator"):
                result.findings.append(CollusionFinding(
                    finding_type="metadata_creator",
                    severity="重要",
                    title="投标文件创建者相同",
                    description=f"发现{len(names)}家投标人的文件创建者均为「{creator}」，可能为同一人制作",
                    bidders_involved=names,
                    evidence={"creator": creator, "bidders": names},
                    confidence=0.75,
                    risk_score=10,
                ))

    def _check_price_similarity(self, bidders: list[Bidder], control_price: float, result: CollusionAnalysisResult):
        """检查报价异常一致性。"""
        prices = sorted([b.bid_price for b in bidders if b.bid_price > 0])
        if len(prices) < 2:
            return

        sum(prices) / len(prices)
        for i in range(len(prices)):
            for j in range(i + 1, len(prices)):
                if prices[i] == 0 or prices[j] == 0:
                    continue
                diff_rate = abs(prices[i] - prices[j]) / max(prices[i], prices[j])
                if diff_rate < self.price_cluster_threshold:
                    bidders_i = [b.company_name for b in bidders if abs(b.bid_price - prices[i]) < 0.01]
                    bidders_j = [b.company_name for b in bidders if abs(b.bid_price - prices[j]) < 0.01]
                    involved = list(set(bidders_i + bidders_j))
                    result.suspicious_pairs.append({
                        "bidder_a": bidders_i[0] if bidders_i else "",
                        "bidder_b": bidders_j[0] if bidders_j else "",
                        "price_a": prices[i],
                        "price_b": prices[j],
                        "diff_rate": round(diff_rate, 4),
                        "reason": "报价差异率极低",
                    })
                    if diff_rate < 0.005:
                        result.findings.append(CollusionFinding(
                            finding_type="price_identical",
                            severity="重大",
                            title="投标报价高度雷同",
                            description=f"{', '.join(involved)}报价差异率仅{diff_rate*100:.2f}%，疑似统一报价",
                            bidders_involved=involved,
                            evidence={"prices": [prices[i], prices[j]], "diff_rate": round(diff_rate, 4)},
                            confidence=0.85,
                            risk_score=15,
                        ))

        if control_price > 0:
            for b in bidders:
                if b.bid_price <= 0:
                    continue
                ratio = b.bid_price / control_price
                if ratio > 0.995:
                    result.findings.append(CollusionFinding(
                        finding_type="price_control_ceil",
                        severity="一般",
                        title="报价接近控制价上限",
                        description=f"{b.company_name}报价为控制价的{ratio*100:.2f}%，异常接近上限，疑似围标抬价",
                        bidders_involved=[b.company_name],
                        evidence={"bid_price": b.bid_price, "control_price": control_price, "ratio": round(ratio, 4)},
                        confidence=0.50,
                        risk_score=5,
                    ))
                elif ratio < 0.60:
                    result.findings.append(CollusionFinding(
                        finding_type="price_abnormal_low",
                        severity="重要",
                        title="报价异常低于成本",
                        description=f"{b.company_name}报价仅为控制价的{ratio*100:.2f}%，疑似恶意低价抢标或陪标报价",
                        bidders_involved=[b.company_name],
                        evidence={"bid_price": b.bid_price, "control_price": control_price, "ratio": round(ratio, 4)},
                        confidence=0.55,
                        risk_score=8,
                    ))

    def _check_price_pattern(self, bidders: list[Bidder], result: CollusionAnalysisResult):
        """检查报价规律性差异（等差数列等比数列陪标）。"""
        prices = sorted([b.bid_price for b in bidders if b.bid_price > 0])
        if len(prices) < 3:
            return

        diffs = [prices[i+1] - prices[i] for i in range(len(prices)-1)]
        if not diffs:
            return

        avg_diff = sum(diffs) / len(diffs)
        if avg_diff == 0:
            return
        diff_variance = sum((d - avg_diff)**2 for d in diffs) / len(diffs)
        diff_std = math.sqrt(diff_variance)
        cv = diff_std / avg_diff if avg_diff > 0 else float("inf")

        if cv < 0.15 and len(prices) >= 3:
            involved = [b.company_name for b in bidders if b.bid_price > 0]
            result.findings.append(CollusionFinding(
                finding_type="price_arithmetic",
                severity="重要",
                title="报价呈等差数列规律",
                description=f"投标报价呈等差数列分布(标准差系数{cv:.3f})，典型的陪标报价特征",
                bidders_involved=involved,
                evidence={"prices": prices, "differences": diffs, "cv": round(cv, 4)},
                confidence=0.70,
                risk_score=12,
            ))

        ratios = [prices[i+1]/prices[i] for i in range(len(prices)-1) if prices[i] > 0]
        if len(ratios) >= 2:
            avg_ratio = sum(ratios) / len(ratios)
            ratio_var = sum((r - avg_ratio)**2 for r in ratios) / len(ratios)
            ratio_std = math.sqrt(ratio_var)
            rcv = ratio_std / avg_ratio if avg_ratio > 0 else float("inf")
            if rcv < 0.05 and avg_ratio > 1.0:
                involved = [b.company_name for b in bidders if b.bid_price > 0]
                result.findings.append(CollusionFinding(
                    finding_type="price_geometric",
                    severity="重要",
                    title="报价呈等比数列规律",
                    description=f"投标报价呈等比数列分布(变异系数{rcv:.4f})，疑似协商报价",
                    bidders_involved=involved,
                    evidence={"prices": prices, "ratios": ratios, "rcv": round(rcv, 4)},
                    confidence=0.65,
                    risk_score=10,
                ))

        last_digits = [str(int(p % 10000)).zfill(4) for p in prices if p > 10000]
        digit_counter = Counter(last_digits)
        for digits, cnt in digit_counter.items():
            if cnt >= 2 and digits not in ("0000", "8888", "6666"):
                bidders_with_digit = [b.company_name for b in bidders if b.bid_price > 10000 and str(int(b.bid_price % 10000)).zfill(4) == digits]
                result.findings.append(CollusionFinding(
                    finding_type="price_tail_same",
                    severity="一般",
                    title="报价尾数相同",
                    description=f"发现{cnt}家投标人报价尾数均为「{digits}」，疑似同一人制定报价策略",
                    bidders_involved=bidders_with_digit,
                    evidence={"tail_digits": digits, "bidders": bidders_with_digit},
                    confidence=0.50,
                    risk_score=5,
                ))

    def _check_relationship(self, bidders: list[Bidder], result: CollusionAnalysisResult):
        """检查投标人之间的关联关系。"""
        for i, b1 in enumerate(bidders):
            for j in range(i+1, len(bidders)):
                b2 = bidders[j]
                links = []
                if b1.legal_person and b1.legal_person == b2.legal_person:
                    links.append(("法人/负责人相同", b1.legal_person))
                if b1.id_number and b1.id_number == b2.id_number:
                    links.append(("统一社会信用代码/身份证号相同", b1.id_number))
                if b1.phone and b1.phone == b2.phone:
                    links.append(("联系电话相同", b1.phone))
                if b1.email and b1.email == b2.email:
                    links.append(("邮箱相同", b1.email))
                if b1.address and b2.address and self._address_similar(b1.address, b2.address):
                    links.append(("注册地址高度相似", f"{b1.address} / {b2.address}"))

                if links:
                    for link_type, link_val in links:
                        result.findings.append(CollusionFinding(
                            finding_type="relationship",
                            severity="重大",
                            title=f"投标人{link_type}",
                            description=f"{b1.company_name}与{b2.company_name}{link_type}（{link_val}），存在关联关系",
                            bidders_involved=[b1.company_name, b2.company_name],
                            evidence={"link_type": link_type, "link_value": link_val},
                            confidence=0.90,
                            risk_score=18,
                        ))

    def _address_similar(self, addr1: str, addr2: str) -> bool:
        """判断两个地址是否高度相似。"""
        if not addr1 or not addr2:
            return False
        if addr1 == addr2:
            return True
        common_suffixes = ["路", "街", "号", "大厦", "楼", "室", "层", "栋", "园区", "广场"]
        clean1 = re.sub(r'\s+', '', addr1)
        clean2 = re.sub(r'\s+', '', addr2)
        if clean1 == clean2:
            return True
        ratio = SequenceMatcher(None, clean1, clean2).ratio()
        if ratio > 0.90:
            return True
        if len(clean1) >= 6 and clean1[:6] == clean2[:6]:
            shared = sum(1 for s in common_suffixes if s in clean1 and s in clean2)
            if shared >= 2:
                return True
        return False

    def _check_deposit_anomaly(self, bidders: list[Bidder], result: CollusionAnalysisResult):
        """检查投标保证金来源异常。"""
        acct_groups = defaultdict(list)
        for b in bidders:
            if b.deposit_account:
                acct_groups[b.deposit_account].append(b.company_name)
        for acct, names in acct_groups.items():
            if len(names) >= 2:
                result.findings.append(CollusionFinding(
                    finding_type="deposit_same_account",
                    severity="重大",
                    title="投标保证金来自同一账户",
                    description=f"发现{len(names)}家投标人的投标保证金从同一账户({acct})转出，资金来源一致",
                    bidders_involved=names,
                    evidence={"account": acct, "bidders": names},
                    confidence=0.90,
                    risk_score=18,
                ))

    def _check_winner_pattern(self, bidders: list[Bidder], result: CollusionAnalysisResult):
        """检查中标/陪标模式。"""
        winners = [b for b in bidders if b.is_winner]
        if not winners:
            return
        for w in winners:
            if w.bid_price <= 0:
                continue
            others = [b for b in bidders if b.bidder_id != w.bidder_id and b.bid_price > 0]
            if not others:
                continue
            all_higher = all(b.bid_price > w.bid_price for b in others)
            all_lower = all(b.bid_price < w.bid_price for b in others)
            if all_higher and len(others) >= 2:
                avg_diff = sum(b.bid_price - w.bid_price for b in others) / len(others)
                if avg_diff / w.bid_price < 0.03:
                    result.findings.append(CollusionFinding(
                        finding_type="winner_surrounded",
                        severity="重要",
                        title="中标价被其他报价紧密包围",
                        description=f"中标人{w.company_name}的报价被其他{len(others)}家报价紧密围绕，平均高出{avg_diff/w.bid_price*100:.2f}%，疑似陪标",
                        bidders_involved=[w.company_name] + [b.company_name for b in others],
                        evidence={"winner": w.company_name, "winner_price": w.bid_price, "avg_diff_rate": round(avg_diff/w.bid_price, 4)},
                        confidence=0.60,
                        risk_score=10,
                    ))
            elif all_lower and len(others) >= 2:
                avg_diff = sum(w.bid_price - b.bid_price for b in others) / len(others)
                if avg_diff / w.bid_price < 0.03:
                    result.findings.append(CollusionFinding(
                        finding_type="winner_undercut",
                        severity="重要",
                        title="中标价异常低于其他报价",
                        description=f"中标人{w.company_name}的报价异常低于其他{len(others)}家报价，平均低{avg_diff/w.bid_price*100:.2f}%，疑似低价围标",
                        bidders_involved=[w.company_name] + [b.company_name for b in others],
                        evidence={"winner": w.company_name, "winner_price": w.bid_price, "avg_diff_rate": round(avg_diff/w.bid_price, 4)},
                        confidence=0.55,
                        risk_score=8,
                    ))

    def _check_document_similarity(self, bidders: list[Bidder], result: CollusionAnalysisResult):
        """检查投标文件哈希相同（完全相同文件）。"""
        hash_groups = defaultdict(list)
        for b in bidders:
            if b.document_hash:
                hash_groups[b.document_hash].append(b.company_name)
        for h, names in hash_groups.items():
            if len(names) >= 2:
                result.findings.append(CollusionFinding(
                    finding_type="document_hash",
                    severity="重大",
                    title="投标文件完全相同",
                    description=f"发现{len(names)}家投标人提交的文件哈希值完全相同({h[:16]}...)，属于完全雷同文件",
                    bidders_involved=names,
                    evidence={"hash": h, "bidders": names},
                    confidence=0.98,
                    risk_score=25,
                ))

    # ══════════════════════════════════════════════════════════════════
    # 以下为基于《招投标审计七种识别算法》增强的新检测方法(算法①~⑦)
    # 既有 7 个 _check_* 方法保持不变,新方法以追加方式落地。
    # ══════════════════════════════════════════════════════════════════

    def _check_text_fingerprint(self, bidders: list[Bidder], result: CollusionAnalysisResult):
        """算法① 文本指纹相似度:SimHash/编辑距离/结构化清单Jaccard/非故意一致性/TF-IDF/大段一致。"""
        th = self.thresholds
        # 构建 TF-IDF 语料(仅含正文者),用于文章场景三"技术标书相似度矩阵"
        text_bidders = [b for b in bidders if b.text_content]
        tfidf_vecs, _ = _tfidf_build([b.text_content for b in text_bidders]) if text_bidders else ([], {})
        tfidf_of = {b.company_name: tfidf_vecs[idx] for idx, b in enumerate(text_bidders)}
        n = len(bidders)
        for i in range(n):
            for j in range(i + 1, n):
                b1, b2 = bidders[i], bidders[j]
                if not (b1.text_content or b1.boq_items or b1.simhash) and \
                   not (b2.text_content or b2.boq_items or b2.simhash):
                    continue  # 两方均无文本数据,静默降级
                scores = text_fingerprint_score(
                    text_a=b1.text_content, text_b=b2.text_content,
                    items_a=b1.boq_items, items_b=b2.boq_items,
                    sim_a=b1.simhash, sim_b=b2.simhash,
                )
                sim = max_text_sim(scores)
                # MD5 宏观指纹(若有全文)
                if b1.text_content and b2.text_content and md5_text(b1.text_content) == md5_text(b2.text_content):
                    result.findings.append(CollusionFinding(
                        finding_type="text_md5_identical", severity="重大",
                        title="投标文件正文完全相同",
                        description=f"{b1.company_name} 与 {b2.company_name} 投标文件正文 MD5 一致,属同一文本",
                        bidders_involved=[b1.company_name, b2.company_name],
                        evidence={"md5": md5_text(b1.text_content)},
                        confidence=0.95, risk_score=24, evidence_dimension=DIM_TEXT,
                    ))
                    continue
                if sim >= th.text_sim_threshold:
                    if sim >= 0.95:
                        sev, conf, rs = "重大", 0.95, 18
                    elif sim >= 0.90:
                        sev, conf, rs = "重要", 0.90, 14
                    else:
                        sev, conf, rs = "一般", 0.85, 10
                    result.findings.append(CollusionFinding(
                        finding_type="text_fingerprint", severity=sev,
                        title="投标文件文本高度雷同",
                        description=f"{b1.company_name} 与 {b2.company_name} 文本相似度 {sim:.2%}(SimHash/编辑距离/清单Jaccard)",
                        bidders_involved=[b1.company_name, b2.company_name],
                        evidence={"similarity": round(sim, 4), "sub_scores": {k: round(v, 4) for k, v in scores.items()}},
                        confidence=conf, risk_score=rs, evidence_dimension=DIM_TEXT,
                    ))
                # 非故意一致性(相同错别字/异常小数/相同长句)
                quirk = shared_quirks(
                    text_a=b1.text_content, text_b=b2.text_content,
                    items_a=b1.boq_items, items_b=b2.boq_items,
                )
                if len(quirk["odd_decimals"]) >= th.quirk_odd_decimals or \
                   len(quirk["phrases"]) >= th.quirk_shared_phrases:
                    detail = []
                    if quirk["odd_decimals"]:
                        detail.append(f"相同异常小数尾数{quirk['odd_decimals']}")
                    if quirk["phrases"]:
                        detail.append(f"相同长句{len(quirk['phrases'])}处")
                    result.findings.append(CollusionFinding(
                        finding_type="text_nonintentional", severity="重大",
                        title="文本非故意一致性(同源编制强证据)",
                        description=f"{b1.company_name} 与 {b2.company_name} 出现{detail}等非故意一致特征,高度疑似同源编制",
                        bidders_involved=[b1.company_name, b2.company_name],
                        evidence=quirk,
                        confidence=0.92, risk_score=22, evidence_dimension=DIM_TEXT,
                    ))
                # ── 文章场景三:TF-IDF 相似度矩阵 ──
                v1 = tfidf_of.get(b1.company_name)
                v2 = tfidf_of.get(b2.company_name)
                if v1 is not None and v2 is not None:
                    tf_sim = tfidf_cosine(v1, v2)
                    if tf_sim >= th.tfidf_threshold:
                        if tf_sim >= 0.95:
                            sev, conf, rs = "重大", 0.95, 18
                        elif tf_sim >= 0.90:
                            sev, conf, rs = "重要", 0.90, 14
                        else:
                            sev, conf, rs = "一般", 0.85, 10
                        result.findings.append(CollusionFinding(
                            finding_type="text_tfidf_similarity", severity=sev,
                            title="投标文件 TF-IDF 文本高度相似",
                            description=f"{b1.company_name} 与 {b2.company_name} 技术标书 TF-IDF 余弦相似度 {tf_sim:.2%},呈同源编制特征",
                            bidders_involved=[b1.company_name, b2.company_name],
                            evidence={"tfidf_cosine": round(tf_sim, 4)},
                            confidence=conf, risk_score=rs, evidence_dimension=DIM_TEXT,
                        ))
                    # ── 文章场景三:大段文字完全一致 ──
                    blocks = identical_blocks(b1.text_content, b2.text_content, th.identical_block_min_len)
                    if blocks:
                        result.findings.append(CollusionFinding(
                            finding_type="text_identical_block", severity="重大",
                            title="存在大段文字完全一致",
                            description=f"{b1.company_name} 与 {b2.company_name} 投标文件中存在 {len(blocks)} 处长度≥{th.identical_block_min_len}字的大段完全一致文字,疑似直接复制",
                            bidders_involved=[b1.company_name, b2.company_name],
                            evidence={"block_count": len(blocks),
                                      "samples": [b[:th.identical_block_min_len] for b in blocks[:3]]},
                            confidence=0.94, risk_score=20, evidence_dimension=DIM_TEXT,
                        ))

    def _check_fund_graph(self, bidders: list[Bidder], result: CollusionAnalysisResult):
        """算法② 保证金资金穿透:资金图谱/连通分量/操盘账户。

        注:同账户(deposit_same_account)由既有 _check_deposit_anomaly 负责,
        本方法聚焦同控制人/同经办人/同IP缴保与职业围标操盘账户。
        """
        th = self.thresholds
        raw = [{
            "company_name": b.company_name,
            "deposit_account": b.deposit_account,
            "controller_account": b.controller_account,
            "deposit_handler": b.deposit_handler,
            "ip_address": b.ip_address,
        } for b in bidders]
        groups, degree = fund_components(raw)
        # 同账户/同控制人/同经办人/同IP 的团伙
        acct_map = defaultdict(list)
        ctrl_map = defaultdict(list)
        handler_map = defaultdict(list)
        ip_map = defaultdict(list)
        for b in bidders:
            if b.deposit_account:
                acct_map[b.deposit_account].append(b.company_name)
            if b.controller_account:
                ctrl_map[b.controller_account].append(b.company_name)
            if b.deposit_handler:
                handler_map[b.deposit_handler].append(b.company_name)
            if b.ip_address:
                ip_map[b.ip_address].append(b.company_name)
        for acct, names in acct_map.items():
            if len(names) >= 2:
                result.findings.append(CollusionFinding(
                    finding_type="deposit_same_account", severity="重大",
                    title="投标保证金来自同一账户",
                    description=f"发现{len(names)}家投标人保证金从同一账户({acct})转出:{','.join(names)}",
                    bidders_involved=list(names),
                    evidence={"account": acct, "bidders": list(names)},
                    confidence=0.90, risk_score=18, evidence_dimension=DIM_FUND,
                ))
        for ctrl, names in ctrl_map.items():
            if len(names) >= 2:
                result.findings.append(CollusionFinding(
                    finding_type="fund_controller_link", severity="重大",
                    title="保证金回流同一实际控制人",
                    description=f"发现{len(names)}家投标人保证金回流至同一控制人账户({ctrl})",
                    bidders_involved=list(names),
                    evidence={"controller": ctrl, "bidders": list(names)},
                    confidence=0.88, risk_score=16, evidence_dimension=DIM_FUND,
                ))
        for hd, names in handler_map.items():
            if len(names) >= 2:
                result.findings.append(CollusionFinding(
                    finding_type="fund_handler_link", severity="重要",
                    title="保证金由同一经办人代缴",
                    description=f"发现{len(names)}家保证金由同一经办人({hd})代缴",
                    bidders_involved=list(names),
                    evidence={"handler": hd, "bidders": list(names)},
                    confidence=0.78, risk_score=12, evidence_dimension=DIM_FUND,
                ))
        for ip, names in ip_map.items():
            if len(names) >= 2:
                result.findings.append(CollusionFinding(
                    finding_type="fund_ip_link", severity="重要",
                    title="缴保来自同一IP",
                    description=f"发现{len(names)}家保证金缴纳来自同一IP({ip})",
                    bidders_involved=list(names),
                    evidence={"ip": ip, "bidders": list(names)},
                    confidence=0.70, risk_score=8, evidence_dimension=DIM_FUND,
                ))
        hubs = find_hubs(degree, th.hub_degree)
        for hub in hubs:
            names = groups.get(hub) or []
            # hub 形如 "A:acct1" => 取其连接的投标人
            connected = [b.company_name for b in bidders
                         if b.deposit_account == hub[2:] or b.controller_account == hub[2:]
                         or b.deposit_handler == hub[2:] or b.ip_address == hub[2:]]
            if len(connected) >= th.hub_degree:
                result.findings.append(CollusionFinding(
                    finding_type="fund_hub", severity="重大",
                    title="疑似职业围标操盘账户",
                    description=f"账户/节点 {hub[2:]} 同时为 {len(connected)} 家投标人服务,呈职业围标特征",
                    bidders_involved=connected,
                    evidence={"hub": hub[2:], "degree": len(connected)},
                    confidence=0.92, risk_score=22, evidence_dimension=DIM_FUND,
                ))

    def _check_price_collusion(self, bidders: list[Bidder], result: CollusionAnalysisResult):
        """算法③ 报价规律协同:分项单价Pearson/协同簇/阶梯抬价/z-score。"""
        th = self.thresholds
        # 分项单价相关性
        prices_by_name = defaultdict(dict)  # 子项 -> {公司: 单价}
        for b in bidders:
            for k, v in (b.subitem_prices or {}).items():
                try:
                    prices_by_name[k][b.company_name] = float(v)
                except (TypeError, ValueError):
                    pass
        names = [b.company_name for b in bidders]
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                n1, n2 = names[i], names[j]
                # 提取两公司共有的子项向量
                common = [k for k in prices_by_name if n1 in prices_by_name[k] and n2 in prices_by_name[k]]
                if len(common) >= 3:
                    x = [prices_by_name[k][n1] for k in common]
                    y = [prices_by_name[k][n2] for k in common]
                    r = pearson(x, y)
                    if r >= th.pearson_high:
                        result.findings.append(CollusionFinding(
                            finding_type="price_collusion_corr", severity="重要",
                            title="分项报价高度协同",
                            description=f"{n1} 与 {n2} 在 {len(common)} 个子项上的单价相关系数 r={r:.3f},呈协同报价",
                            bidders_involved=[n1, n2],
                            evidence={"pearson": round(r, 4), "items": len(common)},
                            confidence=max(0.6, round(r, 2)), risk_score=14, evidence_dimension=DIM_PRICE,
                        ))
                    # ── 文章场景三:固定差额规律(A 恒比 B 低固定比例)──
                    diffs = [prices_by_name[k][n1] - prices_by_name[k][n2] for k in common]
                    if all(d > 0 for d in diffs) or all(d < 0 for d in diffs):
                        m = mean(diffs)
                        if m != 0:
                            cv = std(diffs) / abs(m) if abs(m) else 0.0
                            if cv <= th.fixed_delta_cv:
                                ref = [prices_by_name[k][n2] for k in common] if m > 0 \
                                    else [prices_by_name[k][n1] for k in common]
                                offset = abs(m) / mean(ref) if mean(ref) else 0.0
                                direction = "低于" if m > 0 else "高于"
                                result.findings.append(CollusionFinding(
                                    finding_type="price_fixed_delta", severity="重要",
                                    title="分项报价呈固定差额规律",
                                    description=f"{n1} 在 {len(common)} 个子项上系统性{direction}{n2},"
                                                f"平均差额 {abs(m):.2f}(约{offset:.1%}),差额变异系数 {cv:.3f},疑似串通报价",
                                    bidders_involved=[n1, n2],
                                    evidence={"mean_delta": round(m, 2), "cv": round(cv, 4),
                                              "items": len(common), "offset_rate": round(offset, 4)},
                                    confidence=0.70, risk_score=12, evidence_dimension=DIM_PRICE,
                                ))
        # 1D K-means 协同簇(基于总报价)
        valid = [b for b in bidders if b.bid_price > 0]
        if len(valid) >= 3:
            clusters = kmeans_lite([b.bid_price for b in valid], k=2)
            for cl in clusters:
                if len(cl) >= th.kmeans_min_cluster:
                    cv = (std(cl) / mean(cl)) if mean(cl) else 0.0
                    if cv <= th.kmeans_cv_threshold:
                        members = [b.company_name for b in valid if b.bid_price in cl]
                        result.findings.append(CollusionFinding(
                            finding_type="price_kmeans_cluster", severity="重要",
                            title="报价聚集形成协同簇",
                            description=f"发现{len(members)}家报价高度聚集(簇内变异系数{cv:.3f}),疑似协同簇",
                            bidders_involved=members,
                            evidence={"cluster_prices": [round(p, 2) for p in cl], "cv": round(cv, 4)},
                            confidence=0.70, risk_score=12, evidence_dimension=DIM_PRICE,
                        ))
        # 阶梯状抬价(基于总报价)
        prices = sorted([b.bid_price for b in valid])
        if len(prices) >= 3:
            diffs = [prices[i + 1] - prices[i] for i in range(len(prices) - 1)]
            if diffs and mean(diffs) > 0:
                dstd = std(diffs)
                if dstd / mean(diffs) < 0.15:
                    involved = [b.company_name for b in valid]
                    result.findings.append(CollusionFinding(
                        finding_type="price_step_ladder", severity="重要",
                        title="报价呈阶梯状抬价",
                        description=f"投标报价呈等间距阶梯分布(步长变异系数{dstd / mean(diffs):.3f}),疑似陪标抬价同盟",
                        bidders_involved=involved,
                        evidence={"prices": [round(p, 2) for p in prices], "step_cv": round(dstd / mean(diffs), 4)},
                        confidence=0.68, risk_score=12, evidence_dimension=DIM_PRICE,
                    ))

    def _check_entity_resolution(self, bidders: list[Bidder], result: CollusionAnalysisResult):
        """算法⑤ 关键人员实体解析:同手机/同法人/同域名/同地址/同授权人/社保重叠。"""
        th = self.thresholds
        for i in range(len(bidders)):
            for j in range(i + 1, len(bidders)):
                b1, b2 = bidders[i], bidders[j]
                # 同手机号(任一电话字段)
                p1 = same_person_key(b1.phone, b1.contact_phone, b1.legal_representative_phone)
                p2 = same_person_key(b2.phone, b2.contact_phone, b2.legal_representative_phone)
                if p1 & p2:
                    result.findings.append(CollusionFinding(
                        finding_type="entity_same_phone", severity="重大",
                        title="联系电话相同",
                        description=f"{b1.company_name} 与 {b2.company_name} 存在相同联系电话,疑似关联企业",
                        bidders_involved=[b1.company_name, b2.company_name],
                        evidence={"phones": sorted(p1 & p2)},
                        confidence=0.90, risk_score=18, evidence_dimension=DIM_RELATION,
                    ))
                # 同一法人控制多家
                if b1.legal_person and b1.legal_person == b2.legal_person:
                    result.findings.append(CollusionFinding(
                        finding_type="entity_same_legal", severity="重大",
                        title="同一法定代表人控制多家企业",
                        description=f"{b1.company_name} 与 {b2.company_name} 法定代表人均为「{b1.legal_person}」,一套人马多块牌子",
                        bidders_involved=[b1.company_name, b2.company_name],
                        evidence={"legal_person": b1.legal_person},
                        confidence=0.92, risk_score=18, evidence_dimension=DIM_RELATION,
                    ))
                # 同企业邮箱域名(排除公共邮箱)
                if b1.email_domain and b2.email_domain and b1.email_domain == b2.email_domain \
                        and not is_public_email_domain(b1.email_domain):
                    result.findings.append(CollusionFinding(
                        finding_type="entity_same_domain", severity="重要",
                        title="共用企业邮箱域名",
                        description=f"{b1.company_name} 与 {b2.company_name} 共用邮箱域名 @{b1.email_domain},疑似同一组织",
                        bidders_involved=[b1.company_name, b2.company_name],
                        evidence={"domain": b1.email_domain},
                        confidence=0.80, risk_score=12, evidence_dimension=DIM_RELATION,
                    ))
                # 地址归一后高度相似
                if b1.address and b2.address:
                    aj = addr_jaccard(b1.address, b2.address)
                    if aj >= th.address_jaccard:
                        result.findings.append(CollusionFinding(
                            finding_type="entity_same_address", severity="重要",
                            title="注册地址高度相似",
                            description=f"{b1.company_name} 与 {b2.company_name} 注册地址归一后相似度 {aj:.2%},疑似同一经营场所",
                            bidders_involved=[b1.company_name, b2.company_name],
                            evidence={"addr1": b1.address, "addr2": b2.address, "jaccard": round(aj, 4)},
                            confidence=0.82, risk_score=14, evidence_dimension=DIM_RELATION,
                        ))
                # 同授权代理人
                if b1.authorized_rep and b1.authorized_rep == b2.authorized_rep:
                    result.findings.append(CollusionFinding(
                        finding_type="entity_same_rep", severity="重要",
                        title="授权代理人相同",
                        description=f"{b1.company_name} 与 {b2.company_name} 授权代理人均为「{b1.authorized_rep}」,疑似同一操盘人",
                        bidders_involved=[b1.company_name, b2.company_name],
                        evidence={"authorized_rep": b1.authorized_rep},
                        confidence=0.85, risk_score=14, evidence_dimension=DIM_RELATION,
                    ))
                # 社保/高管重叠
                if max(b1.social_security_overlap, b2.social_security_overlap) >= th.overlap_threshold or \
                        max(b1.management_overlap, b2.management_overlap) >= th.overlap_threshold:
                    ov = max(b1.social_security_overlap, b2.social_security_overlap,
                             b1.management_overlap, b2.management_overlap)
                    result.findings.append(CollusionFinding(
                        finding_type="entity_overlap", severity="重要",
                        title="关键人员/社保重叠",
                        description=f"{b1.company_name} 与 {b2.company_name} 关键人员重叠率 {ov:.0%},疑似壳公司群体",
                        bidders_involved=[b1.company_name, b2.company_name],
                        evidence={"overlap": round(ov, 2)},
                        confidence=0.78, risk_score=12, evidence_dimension=DIM_RELATION,
                    ))

    def _check_equity_penetration(self, bidders: list[Bidder], result: CollusionAnalysisResult):
        """算法⑤增强:股权穿透图谱(文章场景三)。

        多层穿透找同一实际控制人 + 循环持股检测。依赖 Bidder.shareholders /
        parent_company / legal_person / executives 字段(由工商数据填充)。
        """
        th = self.thresholds
        # 仅保留具备工商结构信息的投标人
        equipped = [b for b in bidders if (b.shareholders or b.parent_company
                                           or b.legal_person or b.executives)]
        comps = [b.company_name for b in equipped]
        if len(comps) < 2:
            return
        g = build_ownership_graph([{
            "company_name": b.company_name,
            "shareholders": b.shareholders,
            "parent_company": b.parent_company,
            "legal_person": b.legal_person,
            "executives": b.executives,
        } for b in equipped])
        # 1) 多层穿透指向同一实际控制人
        shared = common_controllers(g, comps, max_depth=th.equity_max_depth)
        for (c1, c2), controllers in shared.items():
            result.findings.append(CollusionFinding(
                finding_type="equity_same_controller", severity="重大",
                title="股权穿透指向同一实际控制人",
                description=f"{c1} 与 {c2} 经多层股权穿透后共同指向实际控制人: {sorted(controllers)},"
                            f"属同一利益集团操控",
                bidders_involved=[c1, c2],
                evidence={"common_controllers": sorted(controllers)},
                confidence=0.90, risk_score=18, evidence_dimension=DIM_RELATION,
            ))
        # 2) 循环持股(隐秘关联)
        cycles = detect_cycles(g)
        bidder_set = set(comps)
        seen: set = set()
        for cyc in cycles:
            members = [n for n in set(cyc) if n in bidder_set]
            if len(members) >= 2:
                key = tuple(sorted(members))
                if key in seen:
                    continue
                seen.add(key)
                result.findings.append(CollusionFinding(
                    finding_type="equity_circular_holding", severity="重大",
                    title="存在循环持股(隐秘关联)",
                    description=f"投标人 {members} 之间存在循环持股结构,构成隐秘关联,常规工商查询易被掩盖",
                    bidders_involved=members,
                    evidence={"cycle": cyc},
                    confidence=0.88, risk_score=16, evidence_dimension=DIM_RELATION,
                ))

    def _check_cost_redline(self, bidders: list[Bidder], control_price: float,
                            result: CollusionAnalysisResult, baseline: dict | None = None):
        """算法⑥ 异常报价偏离成本红线。baseline: 子项描述->历史单价列表。"""
        th = self.thresholds
        # 子项横向比价(基于 baseline)
        if baseline:
            for b in bidders:
                for k, v in (b.subitem_prices or {}).items():
                    hist = baseline.get(k)
                    if not hist or len(hist) < th.baseline_min_sample:
                        continue
                    try:
                        price = float(v)
                    except (TypeError, ValueError):
                        continue
                    rl = redline(hist)
                    if rl > 0 and price < rl and price > 0:
                        below = (rl - price) / rl
                        if below >= -th.cost_deviation:
                            result.findings.append(CollusionFinding(
                                finding_type="cost_below_redline", severity="重要",
                                title="报价低于成本红线",
                                description=f"{b.company_name} 子项「{k}」单价 {price:.2f} 低于历史成本红线 {rl:.2f}(低{below:.0%})",
                                bidders_involved=[b.company_name],
                                evidence={"item": k, "price": round(price, 2), "redline": round(rl, 2)},
                                confidence=round(0.6 + 0.1 * min(below, 1.0), 2), risk_score=12,
                                evidence_dimension=DIM_COST,
                            ))
        # 总报价偏离控制价(已有 price_similarity 覆盖接近/异常低,这里补"显著低于成本红线"语义)
        if control_price > 0:
            for b in bidders:
                if b.bid_price <= 0:
                    continue
                dev = deviation(b.bid_price, control_price)
                if dev <= th.cost_deviation:
                    result.findings.append(CollusionFinding(
                        finding_type="cost_below_redline", severity="重要",
                        title="总报价显著低于控制价(疑似低于成本)",
                        description=f"{b.company_name} 报价为控制价的{(1 + dev) * 100:.1f}%,显著低于成本红线",
                        bidders_involved=[b.company_name],
                        evidence={"bid_price": b.bid_price, "control_price": control_price, "deviation": round(dev, 4)},
                        confidence=0.65, risk_score=12, evidence_dimension=DIM_COST,
                    ))

    def _check_metadata_trace(self, bidders: list[Bidder], result: CollusionAnalysisResult):
        """算法⑦ 电子标元数据溯源:设备指纹碰撞/上传时间集中/producer相同/同设备多账号。"""
        th = self.thresholds
        # 设备指纹碰撞
        dev_groups = defaultdict(list)
        for b in bidders:
            key = b.device_fingerprint or ((b.mac_address + "|" + b.disk_serial) if b.mac_address or b.disk_serial else "")
            if key:
                dev_groups[key].append(b)
        for key, grp in dev_groups.items():
            names = [g.company_name for g in grp]
            if len(names) >= 2:
                result.findings.append(CollusionFinding(
                    finding_type="meta_device_collision", severity="重大",
                    title="设备指纹碰撞(同源终端)",
                    description=f"发现{len(names)}家投标人投标文件来自同一设备指纹,同源编制强证据",
                    bidders_involved=names,
                    evidence={"device_fingerprint": key[:32], "bidders": names},
                    confidence=0.95, risk_score=20, evidence_dimension=DIM_METADATA,
                ))
                # 同设备多账号切换
                accts = {g.operator_account for g in grp if g.operator_account}
                if len(accts) >= 2:
                    result.findings.append(CollusionFinding(
                        finding_type="meta_multi_account", severity="重大",
                        title="同一设备多账号切换上传",
                        description=f"同一设备指纹对应 {len(accts)} 个不同上传账号,疑似代上传/围标",
                        bidders_involved=names,
                        evidence={"accounts": sorted(accts)},
                        confidence=0.90, risk_score=18, evidence_dimension=DIM_METADATA,
                    ))
        # 上传时间集中
        times = []
        for b in bidders:
            if b.upload_time:
                try:
                    times.append((datetime.fromisoformat(b.upload_time), b.company_name))
                except (ValueError, TypeError):
                    pass
        times.sort(key=lambda x: x[0])
        for i in range(len(times)):
            burst = [times[i][1]]
            for j in range(i + 1, len(times)):
                dt = (times[j][0] - times[i][0]).total_seconds()
                if dt <= th.upload_burst_seconds:
                    burst.append(times[j][1])
                else:
                    break
            if len(burst) >= 2:
                result.findings.append(CollusionFinding(
                    finding_type="meta_upload_burst", severity="重要",
                    title="投标文件上传时间高度集中",
                    description=f"发现{len(burst)}家投标人在 {th.upload_burst_seconds}s 内集中上传,疑似协同操作",
                    bidders_involved=list(burst),
                    evidence={"window_seconds": th.upload_burst_seconds, "bidders": list(burst)},
                    confidence=0.80, risk_score=12, evidence_dimension=DIM_METADATA,
                ))
        # producer/software 相同
        prod_groups = defaultdict(list)
        for b in bidders:
            p = b.producer or b.software
            if p:
                prod_groups[p].append(b.company_name)
        for p, names in prod_groups.items():
            if len(names) >= 2:
                result.findings.append(CollusionFinding(
                    finding_type="meta_producer_same", severity="一般",
                    title="投标文件制作软件相同",
                    description=f"发现{len(names)}家投标人使用同一制作软件「{p}」",
                    bidders_involved=names,
                    evidence={"producer": p, "bidders": names},
                    confidence=0.70, risk_score=6, evidence_dimension=DIM_METADATA,
                ))

    def _build_within_project_baseline(self, bidders: list[Bidder]) -> dict:
        """算法⑥ 成本红线基线:用本项目多家投标人对同一子项的横截面报价构成基线。

        返回 {子项描述: [单价, ...]}。当某子项样本数 < baseline_min_sample 时不纳入(由
        _check_cost_redline 内部判断),避免过度敏感。
        """
        baseline: dict[str, list[float]] = defaultdict(list)
        for b in bidders:
            for k, v in (b.subitem_prices or {}).items():
                try:
                    baseline[k].append(float(v))
                except (TypeError, ValueError):
                    pass
        return dict(baseline)

    def _build_hit_matrix(self, result: CollusionAnalysisResult):
        """命中矩阵:对每对可疑投标人聚合命中维度,组合置信度与风险放大。"""
        th = self.thresholds
        pair_dims: dict[str, dict] = defaultdict(lambda: defaultdict(list))
        for f in result.findings:
            if len(f.bidders_involved) < 2:
                continue
            a, b = sorted(f.bidders_involved[:2])
            pk = f"{a}||{b}"
            dim = f.evidence_dimension or DIM_OF.get(f.finding_type, "")
            if dim:
                pair_dims[pk][dim].append(f.finding_type)
                f.pair_key = pk
                f.dimensions = [dim]
        hit_matrix = []
        for pk, dims in pair_dims.items():
            unique_dims = list(dims.keys())
            hit_count = len(unique_dims)
            # 回写:标注同对其它维度佐证
            for f in result.findings:
                if f.pair_key == pk:
                    _seen2: set[str] = set()
                    others = [t for d in unique_dims for t in dims[d]
                              if t != f.finding_type and not (t in _seen2 or _seen2.add(t))]
                    f.which_algorithms_corroborate = others
                    f.dimensions = unique_dims
            if hit_count >= th.hit_matrix_min_dims:
                confs = [f.confidence for f in result.findings if f.pair_key == pk]
                combined_conf = 1 - math.prod(1 - c for c in confs) if confs else 0.0
                base_risk = sum(f.risk_score for f in result.findings if f.pair_key == pk)
                combined_risk = int(min(100, base_risk * (1 + 0.3 * (hit_count - 1))))
                # 去重(dims 可能因新旧方法重复命中同一 finding_type)
                _seen: set[str] = set()
                algo_list = [t for d in unique_dims for t in dims[d]
                             if not (t in _seen or _seen.add(t))]
                hit_matrix.append({
                    "pair": pk.split("||"),
                    "dimensions_hit": unique_dims,
                    "hit_count": hit_count,
                    "algorithms": algo_list,
                    "combined_confidence": round(combined_conf, 3),
                    "combined_risk_score": combined_risk,
                    "corroborated": True,
                })
                for f in result.findings:
                    if f.pair_key == pk:
                        f.confidence = round(min(1.0, max(f.confidence, combined_conf)), 3)
                        f.risk_score = int(min(100, f.risk_score * (1 + 0.3 * (hit_count - 1))))
        result.hit_matrix = hit_matrix
        result.evidence_dimensions_summary = {
            d: sum(1 for f in result.findings if (f.evidence_dimension or DIM_OF.get(f.finding_type, "")) == d)
            for d in ALL_DIMENSIONS
        }

    def _check_procurement_collusion(self, bidders: list[Bidder], result: CollusionAnalysisResult):
        """文章第4步: 采购端串通协同证据检测(委托 ProcurementCollusionChecker)。"""
        checker = get_procurement_checker()
        result.findings.extend(checker.check(bidders))

    def _classify_findings_by_tier(self, result: CollusionAnalysisResult):
        """文章第2/5步: 给所有 findings 标注证据等级与分层次表述阶段。

        evidence_tier 证据等级:
          - legal_presumption 法定推定情形(可直接推定串标,文章第2步硬性客观标准)
          - behavioral_clue 行为线索(非法定推定,需证据补强)
          - complete_chain 完整证据链(命中矩阵跨>=3维度闭环)
        classification 表述阶段:
          - suspect 疑点描述(仅有行为线索)
          - pending_verification 待核实取证(已有法定推定方向,需补全配套证据)
          - confirmed 已定性(完整证据链闭环)
        """
        # 法定推定情形 finding_type 清单(文章第2步硬性客观标准)
        LEGAL_PRESUMPTION_TYPES = {
            # 标书同源编制/上传
            "metadata_mac", "metadata_ip", "metadata_disk", "metadata_creator",
            "document_hash", "text_md5_identical", "text_fingerprint", "text_nonintentional",
            "text_tfidf_similarity", "text_identical_block",
            "meta_device_collision", "meta_multi_account", "meta_upload_burst",
            # 投标授权人/联系人/社保人员重合
            "entity_same_phone", "entity_same_legal", "entity_same_rep",
            "entity_same_domain", "entity_same_address", "entity_overlap",
            "relationship",
            # 股权穿透(文章场景三)
            "equity_same_controller", "equity_circular_holding",
            # 保证金同源/资金回流
            "deposit_same_account", "fund_controller_link", "fund_handler_link",
            "fund_hub", "procurement_post_award_flow",
            # 实地核查无产能(壳公司)
            "procurement_capacity_fake",
        }
        for f in result.findings:
            # 若已显式设置(新增类构造时已标注),保留;否则按 finding_type 推断
            if not f.evidence_tier or f.evidence_tier == "behavioral_clue":
                if f.finding_type in LEGAL_PRESUMPTION_TYPES:
                    f.evidence_tier = "legal_presumption"
                else:
                    f.evidence_tier = "behavioral_clue"
            # classification: 按证据等级与命中矩阵维度数推断
            if not f.classification or f.classification == "suspect":
                if f.evidence_tier == "legal_presumption":
                    f.classification = "pending_verification"
                else:
                    f.classification = "suspect"
            # 若命中矩阵显示跨>=3维度印证,升级为 complete_chain/confirmed
            if f.dimensions and len(f.dimensions) >= 3:
                f.evidence_tier = "complete_chain"
                f.classification = "confirmed"
            # 若无 follow_up_actions,根据 finding_type 生成默认核查建议
            if not f.follow_up_actions:
                f.follow_up_actions = self._default_follow_up_actions(f.finding_type)

    @staticmethod
    def _default_follow_up_actions(finding_type: str) -> list[str]:
        """为未设置 follow_up_actions 的 finding 生成默认核查建议。"""
        defaults = {
            "metadata_mac": ["调取电子招投标后台日志,核查标书上传MAC地址"],
            "metadata_ip": ["调取电子招投标后台日志,核查标书上传IP地址"],
            "metadata_disk": ["核查标书制作设备硬盘序列号"],
            "price_identical": ["核查报价策略是否协商统一"],
            "price_arithmetic": ["核查报价是否呈等差规律陪标"],
            "deposit_same_account": ["核查保证金缴纳账户流水"],
            "winner_surrounded": ["核查中标价与其他报价的关联性"],
            "community_collusion": ["穿透核查社团成员股权/人员/资金关联"],
        }
        return defaults.get(finding_type, ["结合其他证据进一步核查"])

    def analyze_cross_project(self, projects: list[dict]) -> CollusionAnalysisResult:
        """算法④ 跨项目社团发现:无状态,历史项目由 projects 入参提供。

        projects: [{"project_name":str, "bidders":[{company_name, is_winner, bid_price, ...}], ...}]
        返回 CollusionAnalysisResult(重点使用 risk_groups / findings)。
        """
        result = CollusionAnalysisResult(
            project_name=f"跨项目社团分析({len(projects)}个项目)",
            control_price=0.0,
            bid_count=sum(len(p.get("bidders", [])) for p in projects),
            analyzed_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        if len(projects) < 2:
            result.summary = {"risk_level": "无法评估", "risk_score": 0,
                              "findings_count": 0, "message": "历史项目不足2个"}
            return result
        name_lists = [[b.get("company_name") for b in p.get("bidders", [])] for p in projects]
        g = build_cooccurrence(name_lists)
        comm = louvain(g)
        groups = communities_to_groups(comm)
        risk_groups = []
        for members in groups:
            rotation = detect_winner_rotation(members, projects)
            strength = sum(g.adj[a][b] for a in members for b in g.adj[a] if b in members and a < b)
            if rotation:
                sev, conf, rs = "重大", 0.90, 28
            else:
                sev, conf, rs = "重要", 0.75, 20
            risk_groups.append({
                "community_id": "|".join(sorted(members))[:40],
                "members": sorted(members),
                "project_count": len(projects),
                "cooccurrence_strength": round(strength, 2),
                "winner_rotation": rotation,
                "risk_score": rs,
                "confidence": conf,
                "severity": sev,
            })
            result.findings.append(CollusionFinding(
                finding_type="community_collusion", severity=sev,
                title="发现围标紧密社团" + ("（中标轮换）" if rotation else ""),
                description=f"社团成员 {sorted(members)} 在多个项目中紧密共现"
                            + ("且存在中标轮换、落选者系统性小幅偏高" if rotation else ""),
                bidders_involved=sorted(members),
                evidence={"members": sorted(members), "winner_rotation": rotation,
                          "cooccurrence_strength": round(strength, 2)},
                confidence=conf, risk_score=rs, evidence_dimension=DIM_COMMUNITY,
            ))
        result.risk_groups = risk_groups
        total_risk = sum(f.risk_score for f in result.findings)
        result.summary = {
            "risk_level": "高风险" if total_risk >= 20 else ("中风险" if total_risk >= 10 else "低风险"),
            "risk_score": total_risk,
            "findings_count": len(result.findings),
            "communities_count": len(risk_groups),
            "message": f"发现{len(risk_groups)}个可疑围标社团",
        }
        return result

    def analyze_cross_project_screening(self, projects: list[dict]) -> CollusionAnalysisResult:
        """文章第1/3/4/5步: 全量数据筛查主入口。

        整合:
          第1步 CrossProjectScreener 4种嫌疑判据(行为线索)
          第3步 AccompanyBidderProfiler 陪标高风险画像(3特征聚合)
          第4步 EvidenceChainAssessor 4类证据完整性评估
          第4步 analyze_cross_project 社团发现(辅助)
          第5步 _classify_findings_by_tier 证据分层与分层次表述

        projects: [{"project_name","purchase_engineer",
                    "bidders":[{"company_name","is_winner","bid_price",
                                "parent_company","invitation_type",...}]}]
        """
        result = CollusionAnalysisResult(
            project_name=f"全量数据筛查({len(projects)}个项目)",
            control_price=0.0,
            bid_count=sum(len(p.get("bidders", [])) for p in projects),
            analyzed_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            algo_version="v3-screening",
        )
        if len(projects) < 2:
            result.summary = {"risk_level": "无法评估", "risk_score": 0,
                              "findings_count": 0, "message": "项目不足2个,无法执行全量筛查"}
            return result

        # 第1步: 跨项目4种嫌疑判据
        screener = get_cross_project_screener()
        result.findings.extend(screener.screen(projects))
        # 第3步: 陪标高风险画像
        profiler = get_accompany_profiler()
        result.findings.extend(profiler.detect(projects))
        # 第4步辅助: 跨项目社团发现
        community_result = self.analyze_cross_project(projects)
        result.findings.extend(community_result.findings)
        result.risk_groups = community_result.risk_groups
        # 第5步: 证据分层与分层次表述
        self._classify_findings_by_tier(result)
        # 第4步: 4类证据完整性评估
        assessor = get_evidence_chain_assessor()
        result.summary_evidence_chain = assessor.assess(result.findings)

        total_risk = sum(f.risk_score for f in result.findings)
        if total_risk >= 40:
            risk_level = "高风险"
        elif total_risk >= 20:
            risk_level = "中风险"
        elif total_risk >= 10:
            risk_level = "低风险"
        else:
            risk_level = "正常"
        ec = result.summary_evidence_chain
        result.summary = {
            "risk_level": risk_level,
            "risk_score": total_risk,
            "findings_count": len(result.findings),
            "projects_count": len(projects),
            "evidence_chain_complete": ec["is_complete_chain"],
            "evidence_chain_completeness": ec["overall_completeness"],
            "high_risk_profiles": sum(1 for p in profiler.profile(projects) if p["is_high_risk"]),
            "message": f"全量筛查发现{len(result.findings)}项嫌疑,"
                       f"证据链完整性{ec['overall_completeness']*100:.0f}%",
        }
        return result


def result_to_dict(result: CollusionAnalysisResult) -> dict:
    """将分析结果转换为可序列化字典。"""
    return {
        "project_name": result.project_name,
        "control_price": result.control_price,
        "bid_count": result.bid_count,
        "analyzed_at": result.analyzed_at,
        "summary": result.summary,
        "algo_version": result.algo_version,
        "findings": [
            {
                "type": f.finding_type,
                "severity": f.severity,
                "title": f.title,
                "description": f.description,
                "bidders": f.bidders_involved,
                "evidence": f.evidence,
                "confidence": round(f.confidence, 2),
                "risk_score": f.risk_score,
                # ── 命中矩阵支撑字段(增强版新增,旧字段保持兼容)──
                "evidence_dimension": f.evidence_dimension,
                "which_algorithms_corroborate": f.which_algorithms_corroborate,
                "dimensions": f.dimensions,
                "pair_key": f.pair_key,
                # ── 文章第2/5步 证据分层与分层次表述 ──
                "evidence_tier": f.evidence_tier,
                "classification": f.classification,
                "follow_up_actions": f.follow_up_actions,
            }
            for f in result.findings
        ],
        "suspicious_pairs": result.suspicious_pairs,
        "risk_groups": result.risk_groups,
        "hit_matrix": result.hit_matrix,
        "evidence_dimensions_summary": result.evidence_dimensions_summary,
        # ── 文章第4步 证据链完整性评估 ──
        "summary_evidence_chain": result.summary_evidence_chain,
    }


_detector_instance: BidCollusionDetector | None = None


def get_collusion_detector() -> BidCollusionDetector:
    global _detector_instance
    if _detector_instance is None:
        _detector_instance = BidCollusionDetector()
    return _detector_instance


# ══════════════════════════════════════════════════════════════════
# 文章《AI智能体+证据链:围标串标审计实战路径》5步审计路径实现
#   第1步 CrossProjectScreener      AI智能体锁定异常数据(4种判据)
#   第3步 AccompanyBidderProfiler   陪标高风险画像(3特征聚合)
#   第4步 ProcurementCollusionChecker 采购端串通协同证据
#   第4步 EvidenceChainAssessor     4类证据完整性评估
#   第5步 分类表述由 _classify_findings_by_tier 在 analyze() 中完成
# ══════════════════════════════════════════════════════════════════


class CrossProjectScreener:
    """文章第1步: AI智能体锁定异常数据 — 跨项目全量筛查。

    对被审计单位全量投标项目清单执行4种嫌疑判据:
      1. 供应商高度集中(同母公司/关联企业多次同场投标)
      2. 采购工程师固定(同一采购工程师反复将项目授予同一中标方)
      3. 投标失败后中标(陪标方仅在中标方在场时才参与,否则不投)
      4. 供应商出现频率异常(频繁出现但从未中标)

    所有发现均为"行为线索"(behavioral_clue),非法定推定,需后续证据补强。
    """

    def __init__(self, thresholds: Thresholds = DEFAULT_THRESHOLDS):
        self.th = thresholds

    def screen(self, projects: list[dict]) -> list[CollusionFinding]:
        """对全量投标项目清单执行4种判据筛查。

        projects: [{"project_name", "purchase_engineer",
                    "bidders":[{"company_name","is_winner","parent_company",...}]}]
        """
        if len(projects) < self.th.cross_proj_min_projects:
            return []
        findings: list[CollusionFinding] = []
        findings.extend(self._check_supplier_concentration(projects))
        findings.extend(self._check_engineer_fixed(projects))
        findings.extend(self._check_fail_then_win(projects))
        findings.extend(self._check_frequency_anomaly(projects))
        return findings

    def _check_supplier_concentration(self, projects: list[dict]) -> list[CollusionFinding]:
        """判据1: 供应商高度集中 — 同母公司/关联企业多次同场投标。"""
        findings: list[CollusionFinding] = []
        # 按母公司聚合,统计同场次数
        parent_occurrences: dict[str, list[tuple[str, str]]] = defaultdict(list)  # parent -> [(project, company)]
        for p in projects:
            seen_parents: set[str] = set()
            for b in p.get("bidders", []):
                parent = b.get("parent_company") or b.get("parent") or b.get("group_company") or ""
                if not parent:
                    continue
                parent_occurrences[parent].append((p.get("project_name", ""), b.get("company_name", "")))
                seen_parents.add(parent)
        for parent, occ in parent_occurrences.items():
            # 同一母公司下不同子公司多次同场投标
            projects_involved = {p for p, _ in occ}
            companies = sorted({c for _, c in occ})
            if len(companies) >= 2 and len(projects_involved) >= self.th.cross_proj_min_projects:
                findings.append(CollusionFinding(
                    finding_type="cross_proj_supplier_concentration", severity="重要",
                    title="供应商高度集中(同母公司关联企业多次同场)",
                    description=f"母公司「{parent}」旗下 {len(companies)} 家关联企业"
                                f"在 {len(projects_involved)} 个项目中同场投标:{','.join(companies[:5])}",
                    bidders_involved=companies,
                    evidence={"parent_company": parent, "companies": companies,
                              "project_count": len(projects_involved), "projects": sorted(projects_involved)[:10]},
                    confidence=0.75, risk_score=14,
                    evidence_tier="behavioral_clue", classification="suspect",
                    follow_up_actions=[
                        "调取关联企业工商内档,核查股东/法人/实控人亲属关系",
                        "核查关联企业注册地址、财务开票账户是否相同",
                        "实地核查是否共用生产/财务人员",
                    ],
                ))
        return findings

    def _check_engineer_fixed(self, projects: list[dict]) -> list[CollusionFinding]:
        """判据2: 采购工程师固定 — 同一采购工程师反复将项目授予同一中标方。"""
        findings: list[CollusionFinding] = []
        # (engineer, winner) -> [project]
        eng_winner: dict[tuple[str, str], list[str]] = defaultdict(list)
        for p in projects:
            eng = p.get("purchase_engineer") or p.get("buyer") or p.get("procurement_engineer") or ""
            if not eng:
                continue
            for b in p.get("bidders", []):
                if b.get("is_winner") or b.get("winner"):
                    eng_winner[(eng, b.get("company_name", ""))].append(p.get("project_name", ""))
        for (eng, winner), projs in eng_winner.items():
            if len(projs) >= self.th.cross_proj_engineer_repeat:
                findings.append(CollusionFinding(
                    finding_type="cross_proj_engineer_fixed", severity="重要",
                    title="采购工程师固定授予同一中标方",
                    description=f"采购工程师「{eng}」在 {len(projs)} 个项目中均将标的授予「{winner}」"
                                f",存在定向输送嫌疑",
                    bidders_involved=[winner],
                    evidence={"engineer": eng, "winner": winner,
                              "project_count": len(projs), "projects": projs[:10]},
                    confidence=0.70, risk_score=12,
                    evidence_tier="behavioral_clue", classification="suspect",
                    follow_up_actions=[
                        f"核查采购工程师{eng}与中标方{winner}是否存在利益关系",
                        "核查邀约流程是否随机抽取库内供应商",
                        "核查技术需求/评分细则是否提前同步给中标方",
                    ],
                ))
        return findings

    def _check_fail_then_win(self, projects: list[dict]) -> list[CollusionFinding]:
        """判据3: 投标失败后中标 — 陪标方仅在中标方在场时才参与。"""
        findings: list[CollusionFinding] = []
        # 统计每个供应商参与的项目,以及这些项目中中标方是谁
        supplier_projects: dict[str, list[dict]] = defaultdict(list)  # supplier -> [{project, winner, co_bidders}]
        for p in projects:
            bidders = p.get("bidders", [])
            winner = next((b.get("company_name", "") for b in bidders
                           if b.get("is_winner") or b.get("winner")), "")
            co_bidders = {b.get("company_name", "") for b in bidders}
            for b in bidders:
                name = b.get("company_name", "")
                if name and name != winner:
                    supplier_projects[name].append({
                        "project": p.get("project_name", ""),
                        "winner": winner,
                        "in_co_bidders": winner in co_bidders,
                    })
        for supplier, records in supplier_projects.items():
            if len(records) < self.th.cross_proj_min_projects:
                continue
            # 该供应商参与的项目中,中标方在场的比例
            with_winner = [r for r in records if r["winner"] and r["in_co_bidders"]]
            if not with_winner:
                continue
            ratio = len(with_winner) / len(records)
            if ratio >= self.th.cross_proj_fail_then_win_ratio:
                # 找出最常搭配的中标方
                winner_counts = Counter(r["winner"] for r in with_winner)
                top_winner, top_cnt = winner_counts.most_common(1)[0]
                findings.append(CollusionFinding(
                    finding_type="cross_proj_fail_then_win", severity="重要",
                    title="投标失败后中标(陪标方仅在中标方在场时参与)",
                    description=f"供应商「{supplier}」累计参与 {len(records)} 个项目均未中标,"
                                f"其中 {int(ratio * 100)}% 的项目与中标方「{top_winner}」同场,"
                                f"符合陪标专业户特征",
                    bidders_involved=[supplier, top_winner],
                    evidence={"supplier": supplier, "total_projects": len(records),
                              "with_winner_ratio": round(ratio, 3),
                              "top_paired_winner": top_winner, "top_paired_count": top_cnt},
                    confidence=0.72, risk_score=13,
                    evidence_tier="behavioral_clue", classification="suspect",
                    follow_up_actions=[
                        f"核查供应商{supplier}历史投标记录,确认是否全程零中标",
                        f"穿透核查{supplier}与{top_winner}股权/人员/资金关联",
                        "核查{supplier}是否每次均被定向邀约",
                    ],
                ))
        return findings

    def _check_frequency_anomaly(self, projects: list[dict]) -> list[CollusionFinding]:
        """判据4: 供应商出现频率异常 — 频繁出现但从未中标。"""
        findings: list[CollusionFinding] = []
        bid_count: dict[str, int] = defaultdict(int)
        win_count: dict[str, int] = defaultdict(int)
        proj_list: dict[str, list[str]] = defaultdict(list)
        for p in projects:
            for b in p.get("bidders", []):
                name = b.get("company_name", "")
                if not name:
                    continue
                bid_count[name] += 1
                proj_list[name].append(p.get("project_name", ""))
                if b.get("is_winner") or b.get("winner"):
                    win_count[name] += 1
        for name, cnt in bid_count.items():
            if cnt >= self.th.cross_proj_frequency_high and win_count[name] == 0:
                findings.append(CollusionFinding(
                    finding_type="cross_proj_frequency_anomaly", severity="重要",
                    title="供应商出现频率异常(频繁投标零中标)",
                    description=f"供应商「{name}」累计投标 {cnt} 次均未中标,"
                                f"符合陪标专业户长期凑标特征",
                    bidders_involved=[name],
                    evidence={"supplier": name, "total_bid_count": cnt, "win_count": 0,
                              "projects": proj_list[name][:10]},
                    confidence=0.68, risk_score=10,
                    evidence_tier="behavioral_clue", classification="suspect",
                    follow_up_actions=[
                        f"核查{name}投标报价是否系统性偏高(高出有效最低价100%以上)",
                        "核查{name}是否每次均被定向邀约凑数",
                        f"穿透核查{name}与各项目中标方的关联关系",
                    ],
                ))
        return findings


class AccompanyBidderProfiler:
    """文章第3步: 陪标高风险画像 — 3特征聚合。

    典型陪标高风险画像(同时满足以下特征):
      特征1 行为轨迹异常: 累计多次投标,全程无中标记录,仅作为凑数供应商参与
      特征2 报价逻辑违背市场规律: 单次报价较有效最低价高出100%以上,无成本/工艺差异化支撑
      特征3 采购邀约特征佐证: 每次招标均被定向邀约,固定搭配某家中标企业同步投标

    命中画像仅作为"疑点描述阶段"线索,需配合第4步配套证据补强。
    """

    def __init__(self, thresholds: Thresholds = DEFAULT_THRESHOLDS):
        self.th = thresholds

    def profile(self, projects: list[dict]) -> list[dict]:
        """生成每个供应商的陪标画像。

        返回 [{"company_name","feature_behavior","feature_price","feature_invitation",
               "hit_count","is_high_risk","details"}]
        """
        # 聚合每个供应商的跨项目数据
        supplier_data: dict[str, dict] = defaultdict(lambda: {
            "bid_count": 0, "win_count": 0, "projects": [],
            "price_deviations": [], "invitation_directed_count": 0,
            "paired_winners": defaultdict(int),
        })
        for p in projects:
            bidders = p.get("bidders", [])
            winner = next((b.get("company_name", "") for b in bidders
                           if b.get("is_winner") or b.get("winner")), "")
            # 有效最低价(非0报价中的最小值)
            prices = [float(b.get("bid_price", 0) or 0) for b in bidders
                      if float(b.get("bid_price", 0) or 0) > 0]
            lowest = min(prices) if prices else 0.0
            for b in bidders:
                name = b.get("company_name", "")
                if not name:
                    continue
                sd = supplier_data[name]
                sd["bid_count"] += 1
                sd["projects"].append(p.get("project_name", ""))
                if b.get("is_winner") or b.get("winner"):
                    sd["win_count"] += 1
                # 特征2: 报价偏离有效最低价
                bp = float(b.get("bid_price", 0) or 0)
                if bp > 0 and lowest > 0 and name != winner:
                    sd["price_deviations"].append((bp - lowest) / lowest)
                # 特征3: 定向邀约
                inv = str(b.get("invitation_type", b.get("invite_type", ""))).lower()
                if inv == "directed":
                    sd["invitation_directed_count"] += 1
                # 特征3: 固定搭配中标方
                if winner and name != winner:
                    sd["paired_winners"][winner] += 1
        # 生成画像
        profiles: list[dict] = []
        for name, sd in supplier_data.items():
            feat_behavior = (sd["bid_count"] >= self.th.accompany_min_bid_count
                             and sd["win_count"] == 0)
            feat_price = bool(sd["price_deviations"]) and any(
                d >= self.th.accompany_price_deviation for d in sd["price_deviations"]
            )
            top_winner = ""
            top_winner_ratio = 0.0
            if sd["paired_winners"]:
                top_winner, top_cnt = Counter(sd["paired_winners"]).most_common(1)[0]
                top_winner_ratio = top_cnt / sd["bid_count"] if sd["bid_count"] else 0
            feat_invitation = (
                top_winner_ratio >= self.th.accompany_fixed_partner_ratio
                or (sd["invitation_directed_count"] / sd["bid_count"] if sd["bid_count"] else 0)
                >= self.th.procurement_directed_ratio
            )
            hit_count = sum([feat_behavior, feat_price, feat_invitation])
            profiles.append({
                "company_name": name,
                "feature_behavior": feat_behavior,
                "feature_price": feat_price,
                "feature_invitation": feat_invitation,
                "hit_count": hit_count,
                "is_high_risk": hit_count >= 2,
                "details": {
                    "bid_count": sd["bid_count"],
                    "win_count": sd["win_count"],
                    "max_price_deviation": round(max(sd["price_deviations"]), 3) if sd["price_deviations"] else 0,
                    "directed_invitation_count": sd["invitation_directed_count"],
                    "top_paired_winner": top_winner,
                    "top_paired_winner_ratio": round(top_winner_ratio, 3),
                },
            })
        return profiles

    def detect(self, projects: list[dict]) -> list[CollusionFinding]:
        """检测命中陪标高风险画像的供应商(hit_count>=2)。"""
        findings: list[CollusionFinding] = []
        for prof in self.profile(projects):
            if not prof["is_high_risk"]:
                continue
            d = prof["details"]
            feature_hits = []
            if prof["feature_behavior"]:
                feature_hits.append("行为轨迹异常")
            if prof["feature_price"]:
                feature_hits.append("报价违背市场规律")
            if prof["feature_invitation"]:
                feature_hits.append("采购邀约特征佐证")
            findings.append(CollusionFinding(
                finding_type="accompany_profile", severity="重要",
                title=f"陪标高风险画像命中({'/'.join(feature_hits)})",
                description=f"供应商「{prof['company_name']}」命中 {prof['hit_count']}/3 项陪标特征:"
                            f"累计投标{d['bid_count']}次中标{d['win_count']}次,"
                            f"最大报价偏离有效最低价{d['max_price_deviation']*100:.0f}%,"
                            f"常搭配中标方「{d['top_paired_winner']}」(同场率{d['top_paired_winner_ratio']*100:.0f}%)",
                bidders_involved=[prof["company_name"]],
                evidence={"profile": prof, "feature_hits": feature_hits},
                confidence=0.78, risk_score=16,
                evidence_tier="behavioral_clue", classification="suspect",
                follow_up_actions=[
                    "调取电子招投标后台日志,核查标书上传IP/MAC/设备是否与中标方重合",
                    "比对全套投标文件技术方案排版/分项成本/错别字是否复制",
                    "穿透核查与常搭配中标方的股权/人员/资金关联",
                    "核查保证金是否由中标方代付,项目结算后是否有咨询费/协作费回流",
                ],
            ))
        return findings


class ProcurementCollusionChecker:
    """文章第4步: 采购端串通协同证据检测。

    补充采购端串通协同证据(当前既有算法覆盖同质化/关联/资金3类,
    本类聚焦第4类采购端串通):
      - 采购定向邀约: 每次项目固定邀约该供应商凑数,不随机抽取库内其他优质供应商
      - 评标倾向性打分: 评审专家刻意压低该供应商得分,保障预设中标方排名第一
      - 实地核查无产能: 该供应商无对应工装模具产线/设备/专职技术人员(壳公司)
      - 中标后资金回流: 中标方验收后向该供应商支付无真实业务的咨询费/协作费
    """

    def __init__(self, thresholds: Thresholds = DEFAULT_THRESHOLDS):
        self.th = thresholds

    def check(self, bidders: list[Bidder]) -> list[CollusionFinding]:
        """对单项目内的投标人执行采购端串通检测。"""
        findings: list[CollusionFinding] = []
        findings.extend(self._check_directed_invitation(bidders))
        findings.extend(self._check_score_bias(bidders))
        findings.extend(self._check_capacity_fake(bidders))
        findings.extend(self._check_post_award_flow(bidders))
        return findings

    def _check_directed_invitation(self, bidders: list[Bidder]) -> list[CollusionFinding]:
        """定向邀约线索: 多家投标人均为定向邀约。"""
        findings: list[CollusionFinding] = []
        directed = [b for b in bidders if b.invitation_type == "directed"]
        total = len([b for b in bidders if b.invitation_type])  # 有邀约类型标记的总数
        if total >= 3 and len(directed) / total >= self.th.procurement_directed_ratio:
            findings.append(CollusionFinding(
                finding_type="procurement_directed_invitation", severity="重要",
                title="采购定向邀约凑数",
                description=f"本项目 {len(directed)}/{total} 家投标人均为定向邀约"
                            f",未随机抽取库内其他优质供应商,疑似采购端串通凑标",
                bidders_involved=[b.company_name for b in directed],
                evidence={"directed_count": len(directed), "total_marked": total,
                          "ratio": round(len(directed) / total, 3)},
                confidence=0.72, risk_score=12,
                evidence_tier="behavioral_clue", classification="suspect",
                follow_up_actions=[
                    "核查供应商库抽取记录,确认是否随机抽取",
                    "核查未被邀约的优质供应商是否有合规投标意愿",
                    "核查技术需求/评分细则是否提前同步给定向邀约方",
                ],
            ))
        return findings

    def _check_score_bias(self, bidders: list[Bidder]) -> list[CollusionFinding]:
        """评标倾向性打分: 中标方得分明显高于陪标方。"""
        findings: list[CollusionFinding] = []
        scored = [b for b in bidders if b.evaluation_score > 0]
        if len(scored) < 3:
            return findings
        winners = [b for b in scored if b.is_winner]
        losers = [b for b in scored if not b.is_winner]
        if not winners or not losers:
            return findings
        winner_score = max(b.evaluation_score for b in winners)
        loser_max = max(b.evaluation_score for b in losers)
        if winner_score - loser_max >= self.th.procurement_score_gap:
            findings.append(CollusionFinding(
                finding_type="procurement_score_bias", severity="重要",
                title="评标倾向性打分(刻意压低陪标方得分)",
                description=f"中标方评标得分 {winner_score:.1f} 明显高于"
                            f"陪标方最高分 {loser_max:.1f}(差距{winner_score - loser_max:.1f}分),"
                            f"疑似评审专家刻意压低陪标方得分保障预设中标方",
                bidders_involved=[b.company_name for b in scored],
                evidence={"winner_score": round(winner_score, 2),
                          "loser_max_score": round(loser_max, 2),
                          "gap": round(winner_score - loser_max, 2)},
                confidence=0.65, risk_score=10,
                evidence_tier="behavioral_clue", classification="suspect",
                follow_up_actions=[
                    "调取评标专家打分明细,核查是否存在系统性压分",
                    "核查评标专家与中标方是否存在利益关系",
                    "复核技术评分项是否存在主观倾向性条款",
                ],
            ))
        return findings

    def _check_capacity_fake(self, bidders: list[Bidder]) -> list[CollusionFinding]:
        """实地核查无产能: 标记为无真实履约产能的壳公司。"""
        findings: list[CollusionFinding] = []
        for b in bidders:
            if not b.has_real_capacity:
                findings.append(CollusionFinding(
                    finding_type="procurement_capacity_fake", severity="重大",
                    title="实地核查无真实履约产能(疑似壳公司)",
                    description=f"供应商「{b.company_name}」经实地核查无对应工装模具产线/设备/专职技术人员,"
                                f"无真实履约产能,疑似壳公司专为陪标设立",
                    bidders_involved=[b.company_name],
                    evidence={"has_real_capacity": False},
                    confidence=0.85, risk_score=16,
                    evidence_tier="legal_presumption", classification="pending_verification",
                    follow_up_actions=[
                        "调取该供应商生产设备清单/工装模具照片",
                        "核查专职技术人员社保缴纳记录",
                        "核查历史履约项目交付记录",
                    ],
                ))
        return findings

    def _check_post_award_flow(self, bidders: list[Bidder]) -> list[CollusionFinding]:
        """中标后资金回流: 中标方验收后向陪标方支付咨询费/协作费。"""
        findings: list[CollusionFinding] = []
        for b in bidders:
            if b.post_award_fund_flow:
                findings.append(CollusionFinding(
                    finding_type="procurement_post_award_flow", severity="重大",
                    title="中标后资金回流(咨询费/协作费铁证)",
                    description=f"供应商「{b.company_name}」存在中标方验收后支付的无真实业务支撑的"
                                f"「{b.post_award_fund_flow}」,与投标场次对应,构成资金往来铁证",
                    bidders_involved=[b.company_name],
                    evidence={"post_award_fund_flow": b.post_award_fund_flow},
                    confidence=0.92, risk_score=22,
                    evidence_tier="legal_presumption", classification="pending_verification",
                    follow_up_actions=[
                        "调取中标方与该供应商资金流水明细",
                        "核查咨询费/协作费是否有真实业务合同支撑",
                        "比对资金支付时间与投标场次的对应关系",
                    ],
                ))
        return findings


class EvidenceChainAssessor:
    """文章第4步: 4类证据完整性评估。

    4类配套证据(形成完整证据链):
      1. 投标操作与文件同质化证据(核心书证)
         - IP/MAC/设备/授权人/联系电话/标书内容雷同
      2. 供应商主体关联穿透证据
         - 股东/法人/实控人亲属/交叉持股/注册地址/社保/产能
      3. 资金往来铁证(最具说服力)
         - 保证金代付/中标后咨询费协作费回流
      4. 采购端串通协同证据
         - 定向邀约/标前信息泄露/评标倾向性打分
    """

    # 每类证据对应的 finding_type 清单
    CATEGORY_FINDINGS: dict[str, list[str]] = {
        "operation_homogenization": [
            "metadata_mac", "metadata_ip", "metadata_disk", "metadata_creator",
            "document_hash", "text_md5_identical", "text_fingerprint",
            "text_nonintentional", "meta_device_collision", "meta_multi_account",
            "meta_upload_burst", "meta_producer_same",
        ],
        "entity_penetration": [
            "relationship", "entity_same_phone", "entity_same_legal",
            "entity_same_domain", "entity_same_address", "entity_same_rep",
            "entity_overlap", "procurement_capacity_fake",
        ],
        "fund_flow": [
            "deposit_same_account", "fund_controller_link", "fund_handler_link",
            "fund_ip_link", "fund_hub", "procurement_post_award_flow",
        ],
        "procurement_collusion": [
            "procurement_directed_invitation", "procurement_score_bias",
            "cross_proj_engineer_fixed", "accompany_invitation_pattern",
        ],
    }

    def assess(self, findings: list[CollusionFinding]) -> dict:
        """评估4类证据完整性。

        返回 {"categories": {cat: {"hit_count","findings","completeness","label"}},
              "overall_completeness", "is_complete_chain", "gap_actions"}
        """
        categories: dict[str, dict] = {}
        for cat, types in self.CATEGORY_FINDINGS.items():
            hit = [f for f in findings if f.finding_type in types]
            # 完整性: 命中 finding_type 种类数 / 该类应有 finding_type 总数(去重维度)
            unique_types_hit = len({f.finding_type for f in hit})
            total_types = len(set(types))
            completeness = round(unique_types_hit / total_types, 3) if total_types else 0.0
            categories[cat] = {
                "label": {
                    "operation_homogenization": "投标操作与文件同质化证据(核心书证)",
                    "entity_penetration": "供应商主体关联穿透证据",
                    "fund_flow": "资金往来铁证(最具说服力)",
                    "procurement_collusion": "采购端串通协同证据",
                }[cat],
                "hit_count": len(hit),
                "unique_types_hit": unique_types_hit,
                "total_types": total_types,
                "completeness": completeness,
                "findings": [{"type": f.finding_type, "title": f.title, "severity": f.severity}
                             for f in hit],
            }
        overall = round(sum(c["completeness"] for c in categories.values()) / len(categories), 3)
        # 完整证据链判定: 至少3类证据完整性>=0.3 且资金往来类有命中
        fund_hit = categories["fund_flow"]["hit_count"] > 0
        qualified = sum(1 for c in categories.values() if c["completeness"] >= 0.3)
        is_complete = qualified >= 3 and fund_hit
        gap_actions = self._build_gap_actions(categories)
        return {
            "categories": categories,
            "overall_completeness": overall,
            "is_complete_chain": is_complete,
            "qualified_category_count": qualified,
            "fund_flow_hit": fund_hit,
            "gap_actions": gap_actions,
        }

    def _build_gap_actions(self, categories: dict[str, dict]) -> list[str]:
        """针对未命中或完整性不足的证据类,生成补充取证建议。"""
        actions: list[str] = []
        if categories["operation_homogenization"]["hit_count"] == 0:
            actions.append("调取电子招投标后台日志(IP/MAC/设备指纹),比对标书上传操作")
            actions.append("比对全套投标文件技术方案排版/分项成本/错别字是否复制")
        if categories["entity_penetration"]["hit_count"] == 0:
            actions.append("调取关联企业工商内档,核查股东/法人/实控人亲属关系/交叉持股")
            actions.append("核查注册地址、财务开票账户、社保缴纳人员是否重合")
            actions.append("实地核查是否具备真实履约产能(工装模具/设备/专职技术人员)")
        if categories["fund_flow"]["hit_count"] == 0:
            actions.append("核查投标保证金是否由中标方统一代付,开标后原路返还")
            actions.append("调取中标方项目验收后资金流水,核查咨询费/协作费回流")
        if categories["procurement_collusion"]["hit_count"] == 0:
            actions.append("核查供应商库抽取记录,确认是否随机抽取而非定向邀约")
            actions.append("核查技术需求/评分细则是否提前同步给中标方")
            actions.append("调取评标专家打分明细,核查是否存在倾向性压分")
        return actions


# 文章5步路径组件单例
_cross_project_screener: CrossProjectScreener | None = None
_accompany_profiler: AccompanyBidderProfiler | None = None
_procurement_checker: ProcurementCollusionChecker | None = None
_evidence_chain_assessor: EvidenceChainAssessor | None = None


def get_cross_project_screener() -> CrossProjectScreener:
    global _cross_project_screener
    if _cross_project_screener is None:
        _cross_project_screener = CrossProjectScreener()
    return _cross_project_screener


def get_accompany_profiler() -> AccompanyBidderProfiler:
    global _accompany_profiler
    if _accompany_profiler is None:
        _accompany_profiler = AccompanyBidderProfiler()
    return _accompany_profiler


def get_procurement_checker() -> ProcurementCollusionChecker:
    global _procurement_checker
    if _procurement_checker is None:
        _procurement_checker = ProcurementCollusionChecker()
    return _procurement_checker


def get_evidence_chain_assessor() -> EvidenceChainAssessor:
    global _evidence_chain_assessor
    if _evidence_chain_assessor is None:
        _evidence_chain_assessor = EvidenceChainAssessor()
    return _evidence_chain_assessor
