"""文本/实体工具(算法⑤):地址归一化、实体键提取。

纯标准库实现。
"""
from __future__ import annotations

import re

from app.services.bid_algo.constants import PUBLIC_EMAIL_DOMAINS

# 地址后缀(用于尾部归一化)
_ADDR_SUFFIX = ("省", "市", "自治区", "特别行政区", "区", "县", "旗", "新区")
# 地址切分 token
_ADDR_TOKEN = re.compile(r"(路|街道|街|号|大厦|大楼|栋|幢|室|层|广场|园区|苑|庄|村|组|巷|里|弄)")


def normalize_address(addr: str) -> set[str]:
    """地址归一化:去空白,剥尾部省市区后缀,按路/街/号等切 token 成集合。"""
    if not addr:
        return set()
    s = re.sub(r"\s+", "", addr)
    changed = True
    while changed:
        changed = False
        for suf in _ADDR_SUFFIX:
            if s.endswith(suf) and len(s) > 1:
                s = s[:-1]
                changed = True
                break
    # 去掉常见标点
    s = re.sub(r"[(),（），。、/]", "", s)
    tokens = {t for t in _ADDR_TOKEN.split(s) if t}
    # 保留核心街道名(去掉纯数字与 token 关键字后的剩余)
    core = re.sub(r"(路|街道|街|号|大厦|大楼|栋|幢|室|层|广场|园区|苑|庄|村|组|巷|里|弄)", "", s)
    core = re.sub(r"\d+", "", core)
    if core:
        tokens.add(core)
    return tokens


def addr_jaccard(addr_a: str, addr_b: str) -> float:
    """两地址归一集合的 Jaccard 相似度。"""
    sa, sb = normalize_address(addr_a), normalize_address(addr_b)
    if not sa and not sb:
        return 0.0
    if not sa or not sb:
        return 0.0
    union = len(sa | sb)
    return len(sa & sb) / union if union else 0.0


def email_domain(email: str) -> str:
    """从邮箱抽取域名(小写)。"""
    if not email or "@" not in email:
        return ""
    return email.rsplit("@", 1)[-1].strip().lower()


def is_public_email_domain(domain: str) -> bool:
    """是否为公共邮箱域名(如 qq.com),同域名不视为组织关联。"""
    return domain in PUBLIC_EMAIL_DOMAINS


def same_person_key(*phones: str) -> set[str]:
    """从若干电话字段中提取归一手机号集合(去空、去非数字、保留 11 位手机号)。"""
    keys: set[str] = set()
    for p in phones:
        if not p:
            continue
        digits = re.sub(r"\D", "", str(p))
        if len(digits) >= 7:  # 座机或手机均纳入,但过短忽略
            keys.add(digits)
    return keys
