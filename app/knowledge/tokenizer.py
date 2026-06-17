"""中文分词与停用词 - Round 32 增强。

特性:
  - jieba 优先(若已安装)
  - 字符级 fallback
  - 中英文混合分词
  - 停用词过滤
  - Token 长度过滤
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Iterable


# ─── 停用词表 ───
_STOPWORDS_ZH: frozenset[str] = frozenset({
    "的", "了", "和", "是", "在", "就", "都", "而", "及", "与", "或",
    "一个", "没有", "我们", "你们", "他们", "它们", "自己", "这个", "那个",
    "这些", "那些", "可以", "应该", "必须", "需要", "已经", "正在", "将",
    "会", "能", "要", "可", "不", "也", "还", "只", "才", "便", "且",
    "但是", "然而", "因为", "所以", "如果", "虽然", "即使", "那么", "因此",
    "之", "乎", "者", "也", "矣", "哉", "其", "此", "彼", "夫",
})

_STOPWORDS_EN: frozenset[str] = frozenset({
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "is", "are", "was", "were", "be", "been",
    "being", "have", "has", "had", "do", "does", "did", "will", "would",
    "should", "could", "may", "might", "must", "shall", "can", "this",
    "that", "these", "those", "i", "you", "he", "she", "it", "we", "they",
    "me", "him", "her", "us", "them", "my", "your", "his", "its", "our",
})


def get_stopwords() -> frozenset[str]:
    """获取全部停用词(中英)。"""
    return _STOPWORDS_ZH | _STOPWORDS_EN


def is_chinese_char(ch: str) -> bool:
    """判断字符是否为汉字。"""
    return "\u4e00" <= ch <= "\u9fff"


# ─── 正则 ───
_RE_EN_TOKEN = re.compile(r"[a-zA-Z][a-zA-Z0-9]+")  # 英文 token
_RE_NUM_TOKEN = re.compile(r"\d+")
_RE_CN_RANGE = "\u4e00-\u9fff"


@lru_cache(maxsize=1)
def _has_jieba() -> bool:
    try:
        import jieba  # noqa: F401
        return True
    except ImportError:
        return False


def chinese_tokenize(
    text: str,
    min_length: int = 2,
    remove_stop: bool = True,
) -> list[str]:
    """中文分词 - 返回 token 列表。

    Args:
        text: 输入文本
        min_length: 最小 token 长度(过滤单字)
        remove_stop: 是否移除停用词
    """
    if not text or not text.strip():
        return []

    tokens: list[str] = []

    if _has_jieba():
        try:
            import jieba
            for tok in jieba.cut(text):
                tok = tok.strip()
                if not tok:
                    continue
                # 英文/数字 token 保留
                if re.match(r"^[a-zA-Z0-9]+$", tok):
                    if len(tok) >= 2:
                        tokens.append(tok.lower())
                    continue
                # 中文 token
                if all(is_chinese_char(c) for c in tok):
                    if len(tok) >= min_length:
                        tokens.append(tok)
                # 混合
                else:
                    tokens.append(tok)
        except Exception:
            tokens = []
    # Fallback - 字符级
    if not tokens:
        # 英文
        tokens.extend(t.lower() for t in _RE_EN_TOKEN.findall(text) if len(t) >= 2)
        # 数字
        tokens.extend(_RE_NUM_TOKEN.findall(text))
        # 中文(双字组合 + 单字)
        cn_chars = [c for c in text if is_chinese_char(c)]
        for i in range(len(cn_chars)):
            # 单字
            if min_length <= 1:
                tokens.append(cn_chars[i])
            # 双字组合
            if i + 1 < len(cn_chars) and min_length <= 2:
                tokens.append(cn_chars[i] + cn_chars[i + 1])
            # 三字组合
            if i + 2 < len(cn_chars) and min_length <= 3:
                tokens.append(cn_chars[i] + cn_chars[i + 1] + cn_chars[i + 2])

    # 停用词过滤
    if remove_stop and tokens:
        stop = get_stopwords()
        tokens = [t for t in tokens if t not in stop]

    # 去重但保序
    seen: set[str] = set()
    unique: list[str] = []
    for t in tokens:
        if t not in seen:
            seen.add(t)
            unique.append(t)
    return unique


def remove_stopwords(tokens: Iterable[str]) -> list[str]:
    """从 token 列表移除停用词。"""
    stop = get_stopwords()
    return [t for t in tokens if t not in stop]


# ─── 高级分词器类 ───
class Tokenizer:
    """可配置的分词器。"""

    def __init__(
        self,
        min_length: int = 2,
        remove_stop: bool = True,
        lowercase: bool = True,
    ):
        self.min_length = min_length
        self.remove_stop = remove_stop
        self.lowercase = lowercase

    def tokenize(self, text: str) -> list[str]:
        if self.lowercase:
            text = text.lower()
        return chinese_tokenize(
            text,
            min_length=self.min_length,
            remove_stop=self.remove_stop,
        )

    def __call__(self, text: str) -> list[str]:
        return self.tokenize(text)


# ─── 默认分词器 ───
default_tokenizer = Tokenizer()
