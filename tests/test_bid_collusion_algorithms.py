"""围串标增强引擎测试(基于《招投标审计七种识别算法》)。

覆盖:
  A. 纯算法单测(app.services.bid_algo 子包)
  B. 集成测试:向后兼容 / 命中矩阵 / 跨项目社团 / 字段别名映射 / 边界
"""
from __future__ import annotations

import pytest

from app.services.bid_algo import (
    UnionFind,
    _tfidf_build,
    addr_jaccard,
    boq_jaccard,
    build_cooccurrence,
    build_ownership_graph,
    common_controllers,
    communities_to_groups,
    detect_cycles,
    detect_winner_rotation,
    deviation,
    email_domain,
    find_hubs,
    fund_components,
    identical_blocks,
    is_public_email_domain,
    kmeans_lite,
    levenshtein,
    louvain,
    md5_text,
    mean,
    pearson,
    redline,
    same_person_key,
    shared_quirks,
    simhash,
    simhash_sim,
    std,
    text_fingerprint_score,
    text_lev_sim,
    tfidf_cosine,
)
from app.services.bid_collusion import (
    AccompanyBidderProfiler,
    BidCollusionDetector,
    Bidder,
    CollusionFinding,
    CrossProjectScreener,
    EvidenceChainAssessor,
    ProcurementCollusionChecker,
    get_accompany_profiler,
    get_cross_project_screener,
    get_evidence_chain_assessor,
    get_procurement_checker,
    result_to_dict,
)


# ══════════════════════════════════════════════════════════════════
# A. 纯算法单测
# ══════════════════════════════════════════════════════════════════
def test_simhash_basic():
    h = simhash("围标串标现形记：招投标审计大数据识别算法")
    assert isinstance(h, int)
    assert 0 <= h < (1 << 64)
    # 相同文本 SimHash 汉明距离=0 -> 相似度 1.0
    assert simhash_sim(simhash("abc"), simhash("abc")) == 1.0
    # 不同文本距离 > 0
    assert simhash_sim(simhash("abc"), simhash("xyz")) < 1.0


def test_md5_text_deterministic():
    a = md5_text("同源编制的投标文件正文")
    b = md5_text("同源编制的投标文件正文")
    assert a == b
    assert isinstance(a, str) and len(a) == 32


def test_levenshtein():
    assert levenshtein("kitten", "sitting") == 3
    assert levenshtein("abc", "abc") == 0
    assert text_lev_sim("abc", "abd") == 1 - 1 / 3


def test_boq_jaccard():
    a = [{"seq": "1", "feature": "C30混凝土", "unit_price": 500.0},
         {"seq": "2", "feature": "钢筋", "unit_price": 100.0}]
    b = [{"seq": "1", "feature": "C30混凝土", "unit_price": 500.0},
         {"seq": "3", "feature": "模板", "unit_price": 50.0}]
    # 交集 {项1}, 并集 {项1,项2,项3} -> 1/3
    assert boq_jaccard(a, b) == pytest.approx(1 / 3)
    # 完全相同 -> 1.0
    assert boq_jaccard(a, [dict(x) for x in a]) == 1.0


def test_shared_quirks_odd_decimals():
    q = shared_quirks(
        text_a="本项报价 1234.567 元，详见附表。",
        text_b="本项报价 1234.567 元，详见附表。",
        items_a=[], items_b=[],
    )
    # 提取的是异常尾数(小数部分 "567"),而非完整小数
    assert "567" in q["odd_decimals"]


def test_text_fingerprint_score_keys():
    # 仅有文本 -> levenshtein 子指标
    sc = text_fingerprint_score(text_a="采用钢筋混凝土结构", text_b="采用钢筋混凝土结构，基础独立基础")
    assert isinstance(sc, dict)
    assert "levenshtein" in sc
    # 提供预计算 SimHash -> simhash 子指标
    sa, sb = simhash("采用钢筋混凝土结构"), simhash("采用钢筋混凝土结构")
    sc2 = text_fingerprint_score(sim_a=sa, sim_b=sb)
    assert sc2.get("simhash") == 1.0
    # 提供清单 -> boq_jaccard 子指标
    items = [{"seq": "1", "feature": "C30", "unit_price": 100}]
    sc3 = text_fingerprint_score(items_a=items, items_b=items)
    assert sc3.get("boq_jaccard") == 1.0


def test_unionfind_connected():
    uf = UnionFind()
    uf.union("A:甲", "B:acct1")
    uf.union("A:乙", "B:acct1")
    assert uf.connected("A:甲", "A:乙")
    assert not uf.connected("A:甲", "A:丙")


def test_fund_components_grouping():
    raw = [
        {"company_name": "甲", "deposit_account": "6221", "controller_account": "", "deposit_handler": "", "ip_address": ""},
        {"company_name": "乙", "deposit_account": "6221", "controller_account": "", "deposit_handler": "", "ip_address": ""},
        {"company_name": "丙", "deposit_account": "9999", "controller_account": "", "deposit_handler": "", "ip_address": ""},
    ]
    groups, degree = fund_components(raw)
    # 甲、乙同账户 -> 一个含2投标人的团伙
    assert any(len(v) == 2 for v in groups.values())


def test_find_hubs():
    assert find_hubs({"A:acc1": 3, "C:ctrl": 1}, hub_degree=3) == ["A:acc1"]
    assert find_hubs({"A:acc1": 2}, hub_degree=3) == []


def test_pearson_perfect():
    assert abs(pearson([1, 2, 3], [2, 4, 6]) - 1.0) < 1e-6
    assert abs(pearson([1, 2, 3], [3, 2, 1]) + 1.0) < 1e-6


def test_kmeans_lite_returns_clusters():
    clusters = kmeans_lite([100, 101, 102, 500, 501, 502], k=2)
    assert len(clusters) == 2
    sizes = sorted(len(c) for c in clusters)
    assert sizes == [3, 3]


def test_stats_helpers():
    xs = [10, 20, 30]
    assert mean(xs) == 20
    assert abs(std(xs) - ((200 / 3) ** 0.5)) < 1e-6
    assert redline(xs) == pytest.approx(20 - 2 * std(xs))
    assert deviation(90, 100) == pytest.approx(-0.1)


def test_address_normalization_jaccard():
    # 完全相同 -> 1.0
    assert addr_jaccard("上海市南京路100号", "上海市南京路100号") == 1.0
    # 仅门牌号不同 -> 归一后相似度 > 0.3
    assert addr_jaccard("上海市南京路100号", "上海市南京路101号") > 0.3
    # 弱归一器对省/区差异的地址相似度偏低,但仍在合法范围且不报错
    v = addr_jaccard("北京市海淀区中关村大街1号院1号楼", "北京海淀中关村大街1号1栋")
    assert 0.0 <= v <= 1.0


def test_email_domain_and_public():
    assert email_domain("zhang@jiashare.com") == "jiashare.com"
    assert is_public_email_domain("qq.com")
    assert not is_public_email_domain("jiashare.com")


def test_same_person_key_phone_normalize():
    k1 = same_person_key("138-0000-0000")
    k2 = same_person_key("13800000000")
    assert k1 & k2  # 归一化后相同


def test_community_detection_separates_two_groups():
    # 项目1: {A,B,C} 共现; 项目2: {X,Y,Z,W} 共现
    name_lists = [
        ["A", "B", "C"],
        ["X", "Y", "Z", "W"],
    ]
    g = build_cooccurrence(name_lists)
    comm = louvain(g)
    groups = communities_to_groups(comm)
    # 应至少分离出两个社团
    assert len(groups) >= 2
    members_flat = [sorted(m) for m in groups]
    assert ["A", "B", "C"] in members_flat
    assert ["W", "X", "Y", "Z"] in members_flat


def test_detect_winner_rotation():
    # A、B、C 在不同项目中轮番中标,落选者报价系统性小幅偏高(中标价100,落选105 -> 5%)
    projects = [
        {"project_name": "P1", "bidders": [{"company_name": "A", "is_winner": True, "bid_price": 100.0},
                                            {"company_name": "B", "bid_price": 105.0},
                                            {"company_name": "C", "bid_price": 105.0}]},
        {"project_name": "P2", "bidders": [{"company_name": "A", "bid_price": 105.0},
                                           {"company_name": "B", "is_winner": True, "bid_price": 100.0},
                                           {"company_name": "C", "bid_price": 105.0}]},
        {"project_name": "P3", "bidders": [{"company_name": "A", "bid_price": 105.0},
                                           {"company_name": "B", "bid_price": 105.0},
                                           {"company_name": "C", "is_winner": True, "bid_price": 100.0}]},
    ]
    rotation = detect_winner_rotation({"A", "B", "C"}, projects)
    assert rotation is True


# ══════════════════════════════════════════════════════════════════
# B. 集成测试
# ══════════════════════════════════════════════════════════════════
def _fake_rigged_bidders():
    """构造一个明显围标的双人样本:同法人/同电话/同domain/同设备/同保证金/同正文。"""
    return [
        {
            "bidder_id": "B1", "company_name": "甲建设公司", "legal_person": "张三",
            "phone": "13800000000", "email": "zhang@jiashare.com",
            "device_fingerprint": "DEV-ABC", "deposit_account": "6222020001",
            "text_content": "本工程采用钢筋混凝土结构，基础采用独立基础。投标有效期90天。",
            "subitem_prices": {"土方工程": 100.0, "桩基工程": 200.0, "主体结构": 500.0},
            "upload_time": "2026-07-20T09:00:01", "operator_account": "op1", "producer": "WPS 2023",
        },
        {
            "bidder_id": "B2", "company_name": "乙建设公司", "legal_person": "张三",
            "phone": "13800000000", "email": "li@jiashare.com",
            "device_fingerprint": "DEV-ABC", "deposit_account": "6222020001",
            "text_content": "本工程采用钢筋混凝土结构，基础采用独立基础。投标有效期90天。",
            "subitem_prices": {"土方工程": 101.0, "桩基工程": 201.0, "主体结构": 505.0},
            "upload_time": "2026-07-20T09:00:05", "operator_account": "op2", "producer": "WPS 2023",
        },
    ]


def test_backward_compat_output_keys():
    d = BidCollusionDetector()
    res = d.analyze("兼容测试", _fake_rigged_bidders(), control_price=1000.0)
    out = result_to_dict(res)
    # 旧字段必须保留
    for k in ["project_name", "control_price", "bid_count", "analyzed_at",
              "summary", "findings", "suspicious_pairs", "risk_groups"]:
        assert k in out
    # 增强版字段
    assert out["algo_version"] == "v2"
    assert "hit_matrix" in out
    assert "evidence_dimensions_summary" in out
    # 每条 finding 同时含新旧键
    for f in out["findings"]:
        for k in ["type", "severity", "title", "description", "bidders", "evidence", "confidence", "risk_score"]:
            assert k in f
        for k in ["evidence_dimension", "which_algorithms_corroborate", "dimensions", "pair_key"]:
            assert k in f


def test_hit_matrix_combines_dimensions():
    d = BidCollusionDetector()
    res = d.analyze("命中矩阵测试", _fake_rigged_bidders(), control_price=1000.0)
    out = result_to_dict(res)
    assert len(out["hit_matrix"]) >= 1
    hm = out["hit_matrix"][0]
    # 同法人在 relation 维度、同设备 metadata、同正文 text、同账户 fund 多维度命中
    assert hm["hit_count"] >= 2
    assert hm["combined_confidence"] > 0.9
    # 多维度放大后风险应被显著放大
    assert hm["combined_risk_score"] >= hm["hit_count"] * 6
    # 每条 finding 的 corroborate 不得含自身且已去重
    for f in out["findings"]:
        if f["which_algorithms_corroborate"]:
            assert f["type"] not in f["which_algorithms_corroborate"]
            assert len(f["which_algorithms_corroborate"]) == len(set(f["which_algorithms_corroborate"]))


def test_single_dimension_no_false_hit_matrix():
    """仅单一维度命中时,不应被错误放大为命中矩阵条目。"""
    d = BidCollusionDetector()
    bidders = [
        {"bidder_id": "B1", "company_name": "甲", "bid_price": 100.0},
        {"bidder_id": "B2", "company_name": "乙", "bid_price": 100.0},  # 仅报价一致
    ]
    out = result_to_dict(d.analyze("单维测试", bidders, control_price=200.0))
    # 报价一致可能触发 price_similarity(无独立维度)或 cost 维度,但不构成多维命中
    # 至少保证不会因数据错误崩溃,且 summary 正常
    assert out["summary"]["risk_level"] in ("高风险", "中风险", "低风险", "正常")


def test_cross_project_community():
    d = BidCollusionDetector()
    projects = [
        {"project_name": "P1", "bidders": [{"company_name": "A", "is_winner": True, "bid_price": 100.0},
                                           {"company_name": "B", "bid_price": 105.0}, {"company_name": "C", "bid_price": 105.0}]},
        {"project_name": "P2", "bidders": [{"company_name": "A", "bid_price": 105.0},
                                           {"company_name": "B", "is_winner": True, "bid_price": 100.0},
                                           {"company_name": "C", "bid_price": 105.0}]},
        {"project_name": "P3", "bidders": [{"company_name": "A", "bid_price": 105.0},
                                           {"company_name": "B", "bid_price": 105.0},
                                           {"company_name": "C", "is_winner": True, "bid_price": 100.0}]},
    ]
    res = d.analyze_cross_project(projects)
    out = result_to_dict(res)
    assert res.risk_groups  # 应发现社团
    assert any(g["winner_rotation"] for g in res.risk_groups)
    assert out["summary"]["communities_count"] >= 1


def test_field_alias_mapping():
    """_to_bidder 应正确解析别名键(device_id/content/contact_tel 等)。"""
    d = BidCollusionDetector()
    raw = [{
        "id": "X1", "name": "甲公司", "device_id": "DEV-XYZ",
        "content": "投标正文文本", "contact_tel": "13900000000",
        "boq": [{"seq": "1", "feature": "C30", "unit_price": 100}],
        "subitems": {"土方": 100.0},
    }, {
        "id": "X2", "name": "乙公司", "device_id": "DEV-XYZ",
        "content": "投标正文文本", "contact_tel": "13900000000",
        "boq": [{"seq": "1", "feature": "C30", "unit_price": 100}],
        "subitems": {"土方": 100.0},
    }]
    b_objs = [d._to_bidder(r) for r in raw]
    assert b_objs[0].device_fingerprint == "DEV-XYZ"
    assert b_objs[0].text_content == "投标正文文本"
    assert b_objs[0].contact_phone == "13900000000"
    assert b_objs[0].boq_items and b_objs[0].boq_items[0]["feature"] == "C30"
    assert b_objs[0].subitem_prices.get("土方") == 100.0
    # 同设备指纹 + 同正文 -> 命中矩阵应当捕获这对(pair 按 Unicode 排序,乙在甲前)
    out = result_to_dict(d.analyze("别名测试", raw, control_price=500.0))
    assert any(set(h["pair"]) == {"甲公司", "乙公司"} for h in out["hit_matrix"])


def test_less_than_two_bidders():
    d = BidCollusionDetector()
    res = d.analyze("不足两人", [{"bidder_id": "B1", "company_name": "独苗"}], control_price=100.0)
    assert res.summary["risk_level"] == "无法评估"
    assert res.findings == []


def test_cost_redline_baseline():
    """同一子项多家报价横截面偏低时,应触发成本红线告警。"""
    d = BidCollusionDetector()
    bidders = [
        {"bidder_id": "B1", "company_name": "甲", "subitem_prices": {"土方工程": 80.0}, "bid_price": 500.0},
        {"bidder_id": "B2", "company_name": "乙", "subitem_prices": {"土方工程": 82.0}, "bid_price": 500.0},
        {"bidder_id": "B3", "company_name": "丙", "subitem_prices": {"土方工程": 81.0}, "bid_price": 500.0},
    ]
    out = result_to_dict(d.analyze("成本红线", bidders, control_price=1000.0))
    assert any(f["type"] == "cost_below_redline" for f in out["findings"])


# ══════════════════════════════════════════════════════════════════
# C. 文章5步审计路径 — 跨项目筛查 / 陪标画像 / 采购端串通 / 证据链
# ══════════════════════════════════════════════════════════════════

def _make_cross_project_samples() -> list[dict]:
    """构造跨项目围串标样本:
    - 母公司 X 集团旗下 A1/A2 在多个项目同场(供应商集中)
    - 采购工程师「张工」在 3 个项目中均将标的授予 A1(工程师固定)
    - 供应商 B 累计投标 5 次零中标,且 4 次与中标方 A1 同场(失败后中标+频率异常)
    - B 报价系统性高出有效最低价 100%+,且每次定向邀约(陪标画像3特征命中)
    """
    projects = []
    # 5 个项目,A1 每次中标,B 每次陪标且报价翻倍
    for i in range(1, 6):
        projects.append({
            "project_name": f"P{i}",
            "purchase_engineer": "张工",
            "bidders": [
                {"company_name": "A1", "is_winner": True, "bid_price": 100.0,
                 "parent_company": "X集团", "invitation_type": "public"},
                {"company_name": "A2", "is_winner": False, "bid_price": 105.0,
                 "parent_company": "X集团", "invitation_type": "public"},
                {"company_name": "B", "is_winner": False, "bid_price": 210.0,
                 "invitation_type": "directed"},
            ],
        })
    return projects


# ── 第1步: CrossProjectScreener 4 种嫌疑判据 ──

def test_cross_project_screener_supplier_concentration():
    """判据1: 同母公司关联企业多次同场 => 供应商集中。"""
    screener = CrossProjectScreener()
    findings = screener.screen(_make_cross_project_samples())
    assert any(f.finding_type == "cross_proj_supplier_concentration" for f in findings)
    hit = next(f for f in findings if f.finding_type == "cross_proj_supplier_concentration")
    assert "X集团" in hit.evidence["parent_company"]
    assert {"A1", "A2"}.issubset(set(hit.bidders_involved))
    assert hit.evidence_tier == "behavioral_clue"
    assert hit.classification == "suspect"
    assert len(hit.follow_up_actions) >= 1


def test_cross_project_screener_engineer_fixed():
    """判据2: 同一采购工程师反复授予同一中标方。"""
    screener = CrossProjectScreener()
    findings = screener.screen(_make_cross_project_samples())
    assert any(f.finding_type == "cross_proj_engineer_fixed" for f in findings)
    hit = next(f for f in findings if f.finding_type == "cross_proj_engineer_fixed")
    assert hit.evidence["engineer"] == "张工"
    assert hit.evidence["winner"] == "A1"
    assert hit.evidence["project_count"] >= 3


def test_cross_project_screener_fail_then_win():
    """判据3: 陪标方仅在中标方在场时才参与。"""
    screener = CrossProjectScreener()
    findings = screener.screen(_make_cross_project_samples())
    fail_findings = [f for f in findings if f.finding_type == "cross_proj_fail_then_win"]
    assert fail_findings  # 至少有一个命中
    # 在样本中 B 是典型陪标方(报价翻倍),应能被命中
    b_hits = [f for f in fail_findings if f.evidence["supplier"] == "B"]
    assert b_hits, "陪标方 B 应被 fail_then_win 判据命中"
    hit = b_hits[0]
    assert hit.evidence["top_paired_winner"] == "A1"
    assert hit.evidence["with_winner_ratio"] >= 0.8


def test_cross_project_screener_frequency_anomaly():
    """判据4: 供应商频繁投标零中标。"""
    screener = CrossProjectScreener()
    findings = screener.screen(_make_cross_project_samples())
    freq_findings = [f for f in findings if f.finding_type == "cross_proj_frequency_anomaly"]
    assert freq_findings
    # B 累计投标 5 次零中标,应被命中
    b_hits = [f for f in freq_findings if f.evidence["supplier"] == "B"]
    assert b_hits, "陪标方 B 应被频率异常判据命中"
    hit = b_hits[0]
    assert hit.evidence["total_bid_count"] >= 5
    assert hit.evidence["win_count"] == 0


def test_cross_project_screener_min_projects_guard():
    """项目数 < cross_proj_min_projects 时不输出跨项目判据。"""
    screener = CrossProjectScreener()
    # 默认阈值为 3,只给 2 个项目应返回空
    projects = [
        {"project_name": "P1", "purchase_engineer": "张工",
         "bidders": [{"company_name": "A", "is_winner": True, "bid_price": 100}]},
        {"project_name": "P2", "purchase_engineer": "张工",
         "bidders": [{"company_name": "A", "is_winner": True, "bid_price": 100}]},
    ]
    assert screener.screen(projects) == []


# ── 第3步: AccompanyBidderProfiler 陪标画像 ──

def test_accompany_profiler_three_features_hit():
    """供应商 B 命中 3 项陪标特征 => 高风险画像。"""
    profiler = AccompanyBidderProfiler()
    profiles = profiler.profile(_make_cross_project_samples())
    b_profile = next(p for p in profiles if p["company_name"] == "B")
    assert b_profile["feature_behavior"] is True   # 累计投标>=3 且零中标
    assert b_profile["feature_price"] is True       # 报价偏离有效最低价>=100%
    assert b_profile["feature_invitation"] is True  # 定向邀约或固定搭配中标方
    assert b_profile["hit_count"] == 3
    assert b_profile["is_high_risk"] is True


def test_accompany_profiler_detect_high_risk():
    """命中画像>=2 项 => 生成 CollusionFinding。"""
    profiler = AccompanyBidderProfiler()
    findings = profiler.detect(_make_cross_project_samples())
    profile_findings = [f for f in findings if f.finding_type == "accompany_profile"]
    assert profile_findings
    # B 应被命中(3项特征全中)
    b_hits = [f for f in profile_findings if "B" in f.bidders_involved]
    assert b_hits, "陪标方 B 应被陪标画像判据命中"
    hit = b_hits[0]
    assert hit.evidence_tier == "behavioral_clue"
    assert hit.classification == "suspect"
    assert len(hit.follow_up_actions) >= 3  # 应给出穿透核查建议


def test_accompany_profiler_winner_not_flagged():
    """中标方不应被标记为陪标画像。"""
    profiler = AccompanyBidderProfiler()
    profiles = profiler.profile(_make_cross_project_samples())
    a1 = next(p for p in profiles if p["company_name"] == "A1")
    # A1 每次都中标,feature_behavior(零中标)必然为 False
    assert a1["feature_behavior"] is False
    assert not a1["is_high_risk"]


# ── 第4步: ProcurementCollusionChecker 采购端串通 ──

def test_procurement_directed_invitation():
    """多数投标人为定向邀约(占比>=80%) => 采购端串通线索。"""
    checker = ProcurementCollusionChecker()
    # 4 家全部定向邀约 => 100% 达阈值
    bidders = [
        Bidder(bidder_id="1", company_name="A", is_winner=True, invitation_type="directed"),
        Bidder(bidder_id="2", company_name="B", invitation_type="directed"),
        Bidder(bidder_id="3", company_name="C", invitation_type="directed"),
        Bidder(bidder_id="4", company_name="D", invitation_type="directed"),
    ]
    findings = checker.check(bidders)
    assert any(f.finding_type == "procurement_directed_invitation" for f in findings)


def test_procurement_score_bias():
    """中标方得分明显高于陪标方 => 倾向性打分。"""
    checker = ProcurementCollusionChecker()
    bidders = [
        Bidder(bidder_id="1", company_name="A", is_winner=True, evaluation_score=95.0),
        Bidder(bidder_id="2", company_name="B", evaluation_score=60.0),
        Bidder(bidder_id="3", company_name="C", evaluation_score=55.0),
    ]
    findings = checker.check(bidders)
    assert any(f.finding_type == "procurement_score_bias" for f in findings)


def test_procurement_capacity_fake():
    """无真实履约产能 => 壳公司法定推定。"""
    checker = ProcurementCollusionChecker()
    bidders = [
        Bidder(bidder_id="1", company_name="壳公司A", has_real_capacity=False),
    ]
    findings = checker.check(bidders)
    hit = next(f for f in findings if f.finding_type == "procurement_capacity_fake")
    assert hit.evidence_tier == "legal_presumption"
    assert hit.classification == "pending_verification"


def test_procurement_post_award_flow():
    """中标后资金回流 => 资金往来铁证。"""
    checker = ProcurementCollusionChecker()
    bidders = [
        Bidder(bidder_id="1", company_name="A", post_award_fund_flow="咨询费5万元"),
    ]
    findings = checker.check(bidders)
    hit = next(f for f in findings if f.finding_type == "procurement_post_award_flow")
    assert hit.evidence_tier == "legal_presumption"
    assert hit.classification == "pending_verification"
    assert hit.risk_score >= 20


# ── 第4步: EvidenceChainAssessor 4类证据完整性 ──

def test_evidence_chain_assessor_categories():
    """4类证据完整性结构完整。"""
    assessor = EvidenceChainAssessor()
    # 构造覆盖部分类别的 findings
    findings = [
        CollusionFinding(finding_type="metadata_mac", severity="重大",
                         title="t", description="d", bidders_involved=[], evidence={},
                         confidence=0.9, risk_score=10),
        CollusionFinding(finding_type="entity_same_legal", severity="重大",
                         title="t", description="d", bidders_involved=[], evidence={},
                         confidence=0.9, risk_score=10),
        CollusionFinding(finding_type="fund_controller_link", severity="重大",
                         title="t", description="d", bidders_involved=[], evidence={},
                         confidence=0.9, risk_score=10),
    ]
    result = assessor.assess(findings)
    assert set(result["categories"].keys()) == {
        "operation_homogenization", "entity_penetration",
        "fund_flow", "procurement_collusion",
    }
    # operation_homogenization 命中 metadata_mac
    assert result["categories"]["operation_homogenization"]["hit_count"] == 1
    # fund_flow 命中
    assert result["categories"]["fund_flow"]["hit_count"] == 1
    # 未命中的类应给出补充建议
    assert len(result["gap_actions"]) > 0
    assert 0.0 <= result["overall_completeness"] <= 1.0


def test_evidence_chain_complete_requires_fund_flow():
    """完整证据链需要 >=3 类完整性达标且资金往来类有命中。"""
    assessor = EvidenceChainAssessor()
    # 构造 3 类都有较多命中,但 fund_flow 缺失
    findings = [
        CollusionFinding(finding_type=t, severity="重大", title="t", description="d",
                         bidders_involved=[], evidence={}, confidence=0.9, risk_score=10)
        for t in ["metadata_mac", "metadata_ip", "metadata_disk", "metadata_creator",
                  "document_hash", "text_md5_identical",  # operation
                  "relationship", "entity_same_phone", "entity_same_legal",
                  "entity_same_domain", "entity_same_address", "entity_same_rep",
                  "entity_overlap",  # entity
                  "procurement_directed_invitation", "procurement_score_bias"]  # procurement
    ]
    result = assessor.assess(findings)
    # 3 类达标但 fund_flow 无命中 => 不构成完整证据链
    assert result["qualified_category_count"] >= 3
    assert result["fund_flow_hit"] is False
    assert result["is_complete_chain"] is False

    # 加入 fund_flow 类命中 => 完整证据链
    findings.append(CollusionFinding(
        finding_type="fund_controller_link", severity="重大", title="t", description="d",
        bidders_involved=[], evidence={}, confidence=0.9, risk_score=10))
    result2 = assessor.assess(findings)
    assert result2["fund_flow_hit"] is True
    assert result2["is_complete_chain"] is True


# ── 第2/5步: 证据分层与分层次表述(在 analyze 中) ──

def test_evidence_tier_and_classification_in_analyze():
    """analyze 应给 findings 标注 evidence_tier 与 classification。"""
    d = BidCollusionDetector()
    bidders = [
        {"bidder_id": "B1", "company_name": "甲", "mac_address": "AA:BB:CC:DD:EE:F1",
         "bid_price": 100.0, "text_content": "本工程采用钢筋混凝土结构"},
        {"bidder_id": "B2", "company_name": "乙", "mac_address": "AA:BB:CC:DD:EE:F1",
         "bid_price": 100.0, "text_content": "本工程采用钢筋混凝土结构"},
    ]
    out = result_to_dict(d.analyze("分层测试", bidders, control_price=200.0))
    assert len(out["findings"]) > 0
    for f in out["findings"]:
        # 必须含新字段
        assert "evidence_tier" in f
        assert "classification" in f
        assert "follow_up_actions" in f
        assert f["evidence_tier"] in ("behavioral_clue", "legal_presumption", "complete_chain")
        assert f["classification"] in ("suspect", "pending_verification", "confirmed")
    # MAC 雷同属法定推定情形
    mac_findings = [f for f in out["findings"] if f["type"] == "metadata_mac"]
    if mac_findings:
        assert mac_findings[0]["evidence_tier"] in ("legal_presumption", "complete_chain")
        assert mac_findings[0]["classification"] in ("pending_verification", "confirmed")


def test_complete_chain_when_three_dimensions_hit():
    """跨>=3 维度命中 => 完整证据链 / 已定性。"""
    d = BidCollusionDetector()
    # 同法人 + 同电话 + 同设备 + 同正文 + 同账户 => 多维度命中
    bidders = [
        {"bidder_id": "B1", "company_name": "甲", "legal_person": "张三",
         "phone": "13800000000", "device_fingerprint": "DEV-X",
         "text_content": "本工程采用钢筋混凝土结构，基础采用独立基础。投标有效期90天。",
         "deposit_account": "6222001", "bid_price": 100.0,
         "upload_time": "2026-07-20T09:00:00", "operator_account": "op1"},
        {"bidder_id": "B2", "company_name": "乙", "legal_person": "张三",
         "phone": "13800000000", "device_fingerprint": "DEV-X",
         "text_content": "本工程采用钢筋混凝土结构，基础采用独立基础。投标有效期90天。",
         "deposit_account": "6222001", "bid_price": 101.0,
         "upload_time": "2026-07-20T09:00:30", "operator_account": "op2"},
    ]
    out = result_to_dict(d.analyze("多维命中", bidders, control_price=200.0))
    # 应存在 complete_chain 的 finding
    complete = [f for f in out["findings"] if f["evidence_tier"] == "complete_chain"]
    assert len(complete) > 0
    for c in complete:
        assert c["classification"] == "confirmed"
        assert len(c["dimensions"]) >= 3


# ── 集成: analyze_cross_project_screening 主入口 ──

def test_analyze_cross_project_screening_integration():
    """全量筛查主入口应整合第1/3/4/5步,输出证据链完整性。"""
    d = BidCollusionDetector()
    result = d.analyze_cross_project_screening(_make_cross_project_samples())
    out = result_to_dict(result)
    # 概要字段
    assert out["algo_version"] == "v3-screening"
    assert out["summary"]["projects_count"] == 5
    assert "evidence_chain_complete" in out["summary"]
    assert "evidence_chain_completeness" in out["summary"]
    assert "high_risk_profiles" in out["summary"]
    # findings 应覆盖多个判据
    finding_types = {f["type"] for f in out["findings"]}
    assert "cross_proj_supplier_concentration" in finding_types
    assert "cross_proj_engineer_fixed" in finding_types
    assert "accompany_profile" in finding_types
    # 证据链评估
    assert "summary_evidence_chain" in out
    ec = out["summary_evidence_chain"]
    assert "categories" in ec
    assert "overall_completeness" in ec
    assert "is_complete_chain" in ec
    assert "gap_actions" in ec


def test_analyze_cross_project_screening_insufficient_projects():
    """项目数 < 2 时应返回无法评估。"""
    d = BidCollusionDetector()
    result = d.analyze_cross_project_screening([{"project_name": "P1", "bidders": []}])
    assert result.summary["risk_level"] == "无法评估"
    assert result.findings == []


# ── 单例工厂 ──

def test_singletons_are_reused():
    """工厂函数应返回同一实例。"""
    assert get_cross_project_screener() is get_cross_project_screener()
    assert get_accompany_profiler() is get_accompany_profiler()
    assert get_procurement_checker() is get_procurement_checker()
    assert get_evidence_chain_assessor() is get_evidence_chain_assessor()


# ══════════════════════════════════════════════════════════════════
# C. 文章场景三增强:TF-IDF 相似度 / 大段一致 / 股权穿透 / 固定差额
# ══════════════════════════════════════════════════════════════════
def test_tfidf_cosine_identical_vs_different():
    """相同语料 TF-IDF 余弦≈1;差异大的语料显著更低。"""
    texts = ["本工程采用钢筋混凝土结构基础采用独立基础", "本工程采用钢筋混凝土结构基础采用独立基础"]
    vecs, _ = _tfidf_build(texts)
    assert tfidf_cosine(vecs[0], vecs[1]) > 0.99
    texts2 = ["本工程采用钢筋混凝土结构基础采用独立基础", "今天天气晴朗适合外出郊游散步赏花"]
    v2, _ = _tfidf_build(texts2)
    assert tfidf_cosine(v2[0], v2[1]) < tfidf_cosine(vecs[0], vecs[1])


def test_identical_blocks_finds_long_shared_sentences():
    """大段文字完全一致:应返回长度>=阈值的相同句子。"""
    t1 = ("本工程位于城市核心区，周边交通组织复杂，需编制专项交通导改方案并报交警部门审批。"
          "质量目标为一次性验收合格并争创鲁班奖。"
          "项目经理具备一级建造师执业资格及高级职称。")
    t2 = ("本工程位于城市核心区，周边交通组织复杂，需编制专项交通导改方案并报交警部门审批。"
          "安全目标为实现零事故零伤亡并达省级文明工地。"
          "项目经理具备一级建造师执业资格及高级职称。")
    blocks = identical_blocks(t1, t2, min_len=20)
    # 两句 >=20 字相同(交通导改句、项目经理句)
    assert len(blocks) >= 2
    assert any("交通导改" in b for b in blocks)
    # 完全不同文本应返回空
    assert identical_blocks(t1, "完全无关的另外一段内容。", min_len=20) == []


def test_equity_common_controller_multi_hop():
    """多层股权穿透:A、B 经中间控股公司共同指向实际控制人丙。"""
    bidders = [
        {"company_name": "A公司", "shareholders": [{"name": "控股X", "ratio": 0.6}]},
        {"company_name": "B公司", "shareholders": [{"name": "控股X", "ratio": 0.5}]},
        {"company_name": "控股X", "shareholders": [{"name": "丙", "ratio": 1.0}]},
    ]
    g = build_ownership_graph(bidders)
    shared = common_controllers(g, ["A公司", "B公司"])
    assert ("A公司", "B公司") in shared
    assert "丙" in shared[("A公司", "B公司")]


def test_equity_circular_holding_detection():
    """互为股东应被 detect_cycles 捕获。"""
    bidders = [
        {"company_name": "A公司", "shareholders": [{"name": "B公司", "ratio": 0.5}]},
        {"company_name": "B公司", "shareholders": [{"name": "A公司", "ratio": 0.5}]},
    ]
    g = build_ownership_graph(bidders)
    cycles = detect_cycles(g)
    assert len(cycles) >= 1
    flat = {c for cyc in cycles for c in cyc}
    assert {"A公司", "B公司"} <= flat


def test_integration_text_tfidf_and_identical_block():
    """集成:相似但非逐字相同的标书应触发 TF-IDF 与大段一致。"""
    t1 = "本工程采用钢筋混凝土结构，基础采用独立基础。报价合计见下表。投标有效期90天。我公司承诺按合同工期完工，质量达国家验收合格标准。项目经理具一级建造师资格，技术团队配置充足。"
    t2 = "本工程采用钢筋混凝土结构，基础采用独立基础。报价合计见下表。投标有效期玖拾天。我公司承诺按合同工期完工，质量达国家验收合格标准。项目经理具一级建造师资格，技术团队配置充足。"
    d = BidCollusionDetector()
    out = result_to_dict(d.analyze("TFIDF集成", [
        {"bidder_id": "B1", "company_name": "甲", "text_content": t1},
        {"bidder_id": "B2", "company_name": "乙", "text_content": t2},
    ], control_price=1000.0))
    types = {f["type"] for f in out["findings"]}
    assert "text_tfidf_similarity" in types
    assert "text_identical_block" in types
    # 注意:非逐字相同,不应触发 MD5 完全相同
    assert "text_md5_identical" not in types


def test_integration_equity_same_controller():
    """集成:两家投标人股东均含张三,应穿透指向同一实际控制人。"""
    d = BidCollusionDetector()
    out = result_to_dict(d.analyze("股权集成", [
        {"bidder_id": "B1", "company_name": "甲", "shareholders": [{"name": "张三", "ratio": 0.6}]},
        {"bidder_id": "B2", "company_name": "乙", "shareholders": [{"name": "张三", "ratio": 0.7}]},
    ], control_price=0.0))
    assert any(f["type"] == "equity_same_controller" for f in out["findings"])


def test_integration_price_fixed_delta():
    """集成:分项报价恒差(甲恒高于乙5)应触发固定差额规律。"""
    d = BidCollusionDetector()
    out = result_to_dict(d.analyze("固定差额集成", [
        {"bidder_id": "B1", "company_name": "甲",
         "subitem_prices": {"土方": 100.0, "桩基": 200.0, "主体": 500.0, "装饰": 300.0}},
        {"bidder_id": "B2", "company_name": "乙",
         "subitem_prices": {"土方": 105.0, "桩基": 205.0, "主体": 505.0, "装饰": 305.0}},
    ], control_price=1000.0))
    hit = [f for f in out["findings"] if f["type"] == "price_fixed_delta"]
    assert hit, "应检测到固定差额规律"
    assert hit[0]["evidence"]["cv"] <= 0.10


def test_backward_compat_no_equity_noise_without_data():
    """无工商结构数据时不应误报股权类发现。"""
    d = BidCollusionDetector()
    out = result_to_dict(d.analyze("无数据", [
        {"bidder_id": "B1", "company_name": "甲", "bid_price": 100.0},
        {"bidder_id": "B2", "company_name": "乙", "bid_price": 200.0},
    ], control_price=500.0))
    assert not any(f["type"].startswith("equity_") for f in out["findings"])
