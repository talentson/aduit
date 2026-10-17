"""围串标算法常量与维度映射。

集中管理:
  - 各 finding_type 归属的证据维度(DIM_OF),用于"命中矩阵"组合置信度
  - 全局可调阈值(THRESHOLDS)
  - 公共邮箱域名(实体解析时排除)
纯标准库,无任何外部依赖。
"""
from __future__ import annotations

from dataclasses import dataclass

# ── 证据维度枚举(用于命中矩阵) ──
DIM_TEXT = "text"          # 文本指纹同源
DIM_FUND = "fund"          # 保证金资金图谱
DIM_PRICE = "price"        # 报价规律协同
DIM_RELATION = "relation"  # 关键人员/实体解析
DIM_METADATA = "metadata"  # 电子标元数据溯源
DIM_COMMUNITY = "community"  # 跨项目社团发现
DIM_COST = "cost"          # 成本红线偏离


# finding_type -> 证据维度
DIM_OF: dict[str, str] = {
    # 算法1 文本指纹
    "text_md5_identical": DIM_TEXT,
    "text_fingerprint": DIM_TEXT,
    "text_nonintentional": DIM_TEXT,
    "text_tfidf_similarity": DIM_TEXT,   # 文章场景三 TF-IDF 相似度矩阵
    "text_identical_block": DIM_TEXT,    # 文章场景三 大段文字完全一致
    # 算法2 保证金资金图谱
    "deposit_same_account": DIM_FUND,
    "fund_controller_link": DIM_FUND,
    "fund_handler_link": DIM_FUND,
    "fund_ip_link": DIM_FUND,
    "fund_hub": DIM_FUND,
    # 算法3 报价规律协同
    "price_collusion_corr": DIM_PRICE,
    "price_z_outlier": DIM_PRICE,
    "price_step_ladder": DIM_PRICE,
    "price_fixed_delta": DIM_PRICE,      # 文章场景三 分项报价固定差额规律
    # 算法5 实体解析
    "relationship": DIM_RELATION,
    "entity_same_phone": DIM_RELATION,
    "entity_same_legal": DIM_RELATION,
    "entity_same_domain": DIM_RELATION,
    "entity_same_address": DIM_RELATION,
    "entity_same_rep": DIM_RELATION,
    "entity_overlap": DIM_RELATION,
    # 算法5 增强:股权穿透图谱(文章场景三)
    "equity_same_controller": DIM_RELATION,   # 多层穿透指向同一实际控制人
    "equity_circular_holding": DIM_RELATION,  # 循环持股隐秘关联
    # 算法7 元数据溯源
    "metadata_mac": DIM_METADATA,
    "metadata_ip": DIM_METADATA,
    "metadata_disk": DIM_METADATA,
    "metadata_creator": DIM_METADATA,
    "meta_device_collision": DIM_METADATA,
    "meta_upload_burst": DIM_METADATA,
    "meta_producer_same": DIM_METADATA,
    "meta_multi_account": DIM_METADATA,
    # 算法4 社团发现
    "community_collusion": DIM_COMMUNITY,
    # 算法6 成本红线
    "cost_below_redline": DIM_COST,
    "cross_project_price_gap": DIM_COST,
    # 文章第1步 跨项目全量筛查
    "cross_proj_supplier_concentration": DIM_RELATION,
    "cross_proj_engineer_fixed": DIM_METADATA,
    "cross_proj_fail_then_win": DIM_COMMUNITY,
    "cross_proj_frequency_anomaly": DIM_COMMUNITY,
    # 文章第3步 陪标高风险画像
    "accompany_profile": DIM_COMMUNITY,
    "accompany_behavior_trajectory": DIM_COMMUNITY,
    "accompany_price_anomaly": DIM_PRICE,
    "accompany_invitation_pattern": DIM_METADATA,
    # 文章第4步 采购端串通协同
    "procurement_directed_invitation": DIM_METADATA,
    "procurement_score_bias": DIM_METADATA,
    "procurement_capacity_fake": DIM_RELATION,
    "procurement_post_award_flow": DIM_FUND,
}

# 所有维度
ALL_DIMENSIONS: set[str] = set(DIM_OF.values())


@dataclass
class Thresholds:
    """可调阈值集合,集中管理便于校准。"""

    # 算法1 文本指纹
    simhash_hamming_near: int = 3        # 64位汉明距离<此值 => 近重复(强)
    simhash_hamming_sus: int = 8         # <此值 => 可疑
    text_sim_threshold: float = 0.85     # SimHash/Jaccard/编辑相似度>此值列为重点
    boq_jaccard_threshold: float = 0.85  # 结构化清单 Jaccard 阈值
    quirk_phrase_min_len: int = 10       # 非故意一致性:相同长句最小长度
    quirk_shared_phrases: int = 1        # 相同长句数>=此值 => 命中
    quirk_odd_decimals: int = 1          # 相同异常小数尾数>=此值 => 命中
    tfidf_threshold: float = 0.85        # 文章场景三:TF-IDF 余弦相似度>此值 => 疑似围标
    identical_block_min_len: int = 20    # 大段文字完全一致:相同句子长度>=此值才计入

    # 算法2 资金图谱
    hub_degree: int = 3                  # 账户连接投标人>=此值 => 操盘账户

    # 算法3 报价协同
    pearson_high: float = 0.98           # 分项单价相关系数>此值 => 高度协同
    pearson_mid: float = 0.95
    kmeans_min_cluster: int = 2          # 协同簇最小样本数
    kmeans_cv_threshold: float = 0.05    # 簇内变异系数上限
    zscore_outlier: float = 2.0          # |z|>此值 => 离群
    fixed_delta_min_items: int = 3       # 固定差额规律:共有子项>=此值才判定
    fixed_delta_cv: float = 0.10         # 差额变异系数<=此值 => 系统性固定差额

    # 算法5 实体解析
    address_jaccard: float = 0.9         # 地址归一后相似度阈值
    overlap_threshold: float = 0.5       # 社保/高管重叠率阈值

    # 算法6 成本红线
    cost_deviation: float = -0.30        # 偏离度<此值 => 显著低于成本红线
    baseline_min_sample: int = 3         # 基准价最少样本数

    # 算法7 元数据溯源
    upload_burst_seconds: int = 60       # 上传间隔<此秒数 => 集中上传

    # 命中矩阵
    hit_matrix_min_dims: int = 2         # 命中>=此独立维度 => 组合印证
    equity_max_depth: int = 6            # 股权穿透最大层数(防过深)

    # ── 文章第1步 跨项目全量筛查阈值 ──
    cross_proj_min_projects: int = 3          # 供应商至少出现在>=此项目数才分析频率异常
    cross_proj_engineer_repeat: int = 3       # 同一采购工程师将>=此项目授予同一中标方 => 固定
    cross_proj_fail_then_win_ratio: float = 0.8  # 陪标方在>=此比例项目中仅当中标方在场才参与
    cross_proj_frequency_high: int = 5        # 供应商累计出现>=此次但零中标 => 频率异常

    # ── 文章第3步 陪标高风险画像阈值 ──
    accompany_min_bid_count: int = 3          # 累计投标>=此次且零中标 => 行为轨迹异常
    accompany_price_deviation: float = 1.0    # 报价高出有效最低价>=此倍(100%) => 违背市场规律
    accompany_fixed_partner_ratio: float = 0.6  # 与固定中标方同场>=此比例 => 采购邀约佐证

    # ── 文章第4步 采购端串通协同阈值 ──
    procurement_directed_ratio: float = 0.8    # 定向邀约占比>=此值 => 采购端串通线索
    procurement_score_gap: float = 20.0        # 评标得分差距>=此分 => 倾向性打分线索


DEFAULT_THRESHOLDS = Thresholds()


# 公共邮箱域名(实体解析时同域名不视为强关联)
PUBLIC_EMAIL_DOMAINS: set[str] = {
    "qq.com", "163.com", "126.com", "gmail.com", "hotmail.com", "outlook.com",
    "sina.com", "sohu.com", "yahoo.com", "foxmail.com", "139.com", "189.cn",
    "aliyun.com", "icloud.com", "live.com", "msn.com",
}
