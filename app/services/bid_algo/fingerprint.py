"""文本指纹算法(算法①):SimHash / 编辑距离 / Jaccard / 非故意一致性特征。

全部纯 Python 标准库实现,无外部依赖。
"""
from __future__ import annotations

import hashlib
import math
import re
from collections import defaultdict
from collections.abc import Sequence

_BITES = 64

# 提取文本中的超长小数(>2 位小数),用于"相同异常小数位"特征
_ODD_DECIMAL_RE = re.compile(r"\d+\.\d{3,}")
# 用于切分"长句"的标点
_SENT_SPLIT = re.compile(r"[。；;！!？?\n\r]+")
# 非字母数字(用于清洗 token)
_NON_WORD = re.compile(r"\s+")
# 英文字符
_ASCII_WORD = re.compile(r"[A-Za-z0-9_]+")


def _clean(text: str) -> str:
    if not text:
        return ""
    return _NON_WORD.sub("", text)


def tokenize(text: str, n: int = 2) -> list[str]:
    """字符级 n-gram 分词(兼顾中英文)。

    中文按字符滑动窗口取 n-gram;英文按单词整体作为一个 token。
    """
    if not text:
        return []
    tokens: list[str] = []
    # 英文单词整体保留
    for w in _ASCII_WORD.findall(text):
        tokens.append("en:" + w.lower())
    # 中文/其它字符按字符 n-gram
    cjk = re.sub(r"[A-Za-z0-9_]+", "", text)
    cjk = _NON_WORD.sub("", cjk)
    if len(cjk) >= n:
        for i in range(len(cjk) - n + 1):
            tokens.append(cjk[i:i + n])
    return tokens


def _token_hash(token: str) -> int:
    return int(hashlib.md5(token.encode("utf-8", "ignore")).hexdigest(), 16)


def simhash(text: str, bits: int = _BITES, n: int = 2) -> int:
    """计算文本 64 位 SimHash 指纹。"""
    tokens = tokenize(text, n)
    if not tokens:
        return 0
    v = [0] * bits
    for tk in tokens:
        h = _token_hash(tk)
        for i in range(bits):
            v[i] += 1 if ((h >> i) & 1) else -1
    fp = 0
    for i in range(bits):
        if v[i] > 0:
            fp |= (1 << i)
    return fp


def hamming(a: int, b: int) -> int:
    """两个整数之间的汉明距离(异比特数)。"""
    return bin(a ^ b).count("1")


def simhash_sim(a: int, b: int, bits: int = _BITES) -> float:
    """SimHash 相似度 = 1 - 汉明距离/位数。"""
    if a == 0 and b == 0:
        return 0.0
    return 1.0 - hamming(a, b) / bits


def md5_text(text: str) -> str:
    """正文 MD5(用于宏观指纹)。"""
    return hashlib.md5(_clean(text).encode("utf-8", "ignore")).hexdigest()


def levenshtein(a: str, b: str) -> int:
    """经典编辑距离(DP),长度乘积过大时截断防止 O(n^2) 爆炸。"""
    if a == b:
        return 0
    la, lb = len(a), len(b)
    if la == 0:
        return lb
    if lb == 0:
        return la
    if la * lb > 1_600_000:  # 约 1266x1266,截断到各前 1200 字符
        a, b = a[:1200], b[:1200]
        la, lb = len(a), len(b)
    prev_row = list(range(lb + 1))
    for i in range(1, la + 1):
        cur_row = [i] + [0] * lb
        ca = a[i - 1]
        for j in range(1, lb + 1):
            cost = 0 if ca == b[j - 1] else 1
            cur_row[j] = min(prev_row[j] + 1, cur_row[j - 1] + 1, prev_row[j - 1] + cost)
        prev_row = cur_row
    return prev_row[lb]


def text_lev_sim(a: str, b: str) -> float:
    """文本级编辑相似度 = 1 - 编辑距离/较长长度。"""
    if not a and not b:
        return 0.0
    if not a or not b:
        return 0.0
    dist = levenshtein(a, b)
    return 1.0 - dist / max(len(a), len(b))


def _norm_feature(feature: str) -> str:
    """归一化工程量清单项目特征:去空白/单位/标点、小写。"""
    s = re.sub(r"[\s\u3000]+", "", feature or "")
    s = re.sub(r"[\(\)（）\/、,，.。:：%％]", "", s)
    return s.lower()


def boq_to_set(items: Sequence[dict]) -> set[tuple[str, str, float]]:
    """将工程量清单转为结构化集合: (序号, 归一特征, 单价四舍五入2位)。"""
    s: set[tuple[str, str, float]] = set()
    for it in items or []:
        seq = str(it.get("seq", ""))
        feat = _norm_feature(str(it.get("feature", "")))
        try:
            price = round(float(it.get("unit_price", 0) or 0), 2)
        except (TypeError, ValueError):
            price = 0.0
        if feat or seq:
            s.add((seq, feat, price))
    return s


def boq_jaccard(items_a: Sequence[dict], items_b: Sequence[dict]) -> float:
    """结构化工程量清单 Jaccard 相似度。"""
    sa, sb = boq_to_set(items_a), boq_to_set(items_b)
    if not sa and not sb:
        return 0.0
    if not sa or not sb:
        return 0.0
    inter = len(sa & sb)
    union = len(sa | sb)
    return inter / union if union else 0.0


def extract_odd_decimals(text: str = "", items: Sequence[dict] = ()) -> set[str]:
    """提取异常小数尾数(>2 位小数部分的尾部),用于"相同异常小数位"特征。"""
    found: set[str] = set()
    if text:
        for m in _ODD_DECIMAL_RE.findall(text):
            frac = m.split(".")[-1]
            if len(frac) >= 3:
                found.add(frac)  # 完整尾数,如 "1379"
    for it in items or []:
        try:
            p = float(it.get("unit_price", 0) or 0)
        except (TypeError, ValueError):
            continue
        frac = f"{p:.6f}".split(".")[-1].rstrip("0")
        if len(frac) >= 3:
            found.add(frac)
    return found


def extract_long_phrases(text: str, min_len: int = 10) -> set[str]:
    """提取较长句子(>=min_len),用于跨文档"相同非通用表述"比对。"""
    if not text:
        return set()
    phrases: set[str] = set()
    for seg in _SENT_SPLIT.split(text):
        seg = seg.strip()
        # 去除过短/含英数为主的片段,聚焦中文长句
        if len(seg) < min_len:
            continue
        han = sum(1 for ch in seg if "\u4e00" <= ch <= "\u9fff")
        if han < min_len * 0.6:
            continue
        phrases.add(seg)
    return phrases


def shared_quirks(
    text_a: str = "",
    text_b: str = "",
    items_a: Sequence[dict] = (),
    items_b: Sequence[dict] = (),
) -> dict[str, list[str]]:
    """两文档间的"非故意一致性"特征比对。

    返回:
      {"odd_decimals": [...], "phrases": [...], "typos": [...]}
    """
    odd_a = extract_odd_decimals(text_a, items_a)
    odd_b = extract_odd_decimals(text_b, items_b)
    phrases_a = extract_long_phrases(text_a)
    phrases_b = extract_long_phrases(text_b)
    return {
        "odd_decimals": sorted(odd_a & odd_b),
        "phrases": sorted(phrases_a & phrases_b),
    }


def text_fingerprint_score(
    text_a: str = "",
    text_b: str = "",
    items_a: Sequence[dict] = (),
    items_b: Sequence[dict] = (),
    sim_a: int = 0,
    sim_b: int = 0,
    threshold: float = 0.85,
) -> dict[str, float]:
    """综合文本相似度评分,返回各子指标,取最大值作为主相似度。"""
    scores: dict[str, float] = {}
    # SimHash(若已预计算)
    if sim_a and sim_b:
        scores["simhash"] = simhash_sim(sim_a, sim_b)
    # 编辑距离(仅当文本非空且长度可控)
    if text_a and text_b and len(text_a) * len(text_b) <= 4_000_000:
        scores["levenshtein"] = text_lev_sim(text_a, text_b)
    # 结构化清单 Jaccard
    if items_a or items_b:
        scores["boq_jaccard"] = boq_jaccard(items_a, items_b)
    return scores


def max_text_sim(score: dict[str, float]) -> float:
    return max(score.values()) if score else 0.0


# ── TF-IDF 文本相似度(文章场景三:技术标书相似度矩阵)──
# 中文按字符 n-gram,英文按单词,纯标准库实现,无 sklearn 依赖。

def _tfidf_build(texts: Sequence[str], n: int = 2):
    """在语料 texts 上构建 TF-IDF 向量。

    返回 (vectors, idf):
      vectors: list[dict[term, float]]  (L2 归一化后的 TF-IDF 权重)
      idf:     dict[term, float]
    """
    docs_tokens = [tokenize(t, n) for t in texts]
    n_docs = len(docs_tokens)
    df: dict[str, int] = defaultdict(int)
    for toks in docs_tokens:
        for term in set(toks):
            df[term] += 1
    idf = {term: math.log((n_docs + 1) / (cnt + 1)) + 1.0 for term, cnt in df.items()}
    vectors: list[dict[str, float]] = []
    for toks in docs_tokens:
        if not toks:
            vectors.append({})
            continue
        tf = defaultdict(float)
        for term in toks:
            tf[term] += 1.0
        length = len(toks)
        vec: dict[str, float] = {}
        norm = 0.0
        for term, c in tf.items():
            w = (c / length) * idf[term]
            vec[term] = w
            norm += w * w
        norm = math.sqrt(norm) or 1.0
        vectors.append({term: w / norm for term, w in vec.items()})
    return vectors, idf


def tfidf_cosine(v1: dict[str, float], v2: dict[str, float]) -> float:
    """两个 TF-IDF 向量的余弦相似度。"""
    if not v1 or not v2:
        return 0.0
    common = set(v1) & set(v2)
    if not common:
        return 0.0
    dot = sum(v1[t] * v2[t] for t in common)
    n1 = math.sqrt(sum(w * w for w in v1.values()))
    n2 = math.sqrt(sum(w * w for w in v2.values()))
    if n1 == 0 or n2 == 0:
        return 0.0
    return dot / (n1 * n2)


def _sentences(text: str) -> list[str]:
    """将文本切分为句子(去空白后长度>=5)。"""
    if not text:
        return []
    out: list[str] = []
    for seg in _SENT_SPLIT.split(text):
        seg = seg.strip()
        if len(seg) >= 5:
            out.append(seg)
    return out


def identical_blocks(text_a: str, text_b: str, min_len: int = 20) -> list[str]:
    """返回两文本中完全相同、且长度>=min_len 的句子列表(大段文字完全一致)。

    直接对应文章场景三"存在大段文字完全一致 => 疑似围标"。
    """
    sa = set(_sentences(text_a))
    sb = set(_sentences(text_b))
    shared = sa & sb
    return [s for s in shared if len(s) >= min_len]
