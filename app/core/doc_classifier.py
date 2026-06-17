"""R147: 文档自动分类。

基于关键词权重的快速分类器(轻量级,无 ML 依赖):
- 工程类
- 财务类
- 内控类
- 经济责任类
- 绩效类
- 通用

支持中文,基于词典匹配。
"""
from __future__ import annotations


# 关键词权重(值越高越倾向)
_CATEGORY_KEYWORDS: dict[str, dict[str, int]] = {
    "工程": {"工程": 5, "造价": 4, "施工": 4, "建设": 3, "招标": 4, "结算": 4, "监理": 3, "设计": 2},
    "财务": {"财务": 5, "报表": 4, "收支": 3, "资产": 3, "损益": 4, "利润": 3, "会计": 3, "审计报告": 3},
    "内控": {"内控": 5, "内部控制": 5, "控制": 2, "合规": 4, "制度": 2, "风险": 2},
    "经济责任": {"经济责任": 5, "离任": 4, "任中": 3, "履职": 3, "责任": 2},
    "绩效": {"绩效": 5, "评价": 3, "专项": 2, "资金": 2},
    "审计案例": {"案例": 4, "实例": 3, "某单位": 3, "某公司": 3, "查处": 2},
    "审计方法": {"方法": 3, "技巧": 3, "步骤": 2, "流程": 2, "程序": 2},
}


class DocClassifier:
    """轻量级文档分类器。"""

    def classify(self, text: str) -> str:
        if not text:
            return "通用"
        scores: dict[str, int] = {}
        for cat, keywords in _CATEGORY_KEYWORDS.items():
            s = 0
            for kw, weight in keywords.items():
                if kw in text:
                    s += weight
            if s > 0:
                scores[cat] = s
        if not scores:
            return "通用"
        return max(scores, key=scores.get)

    def classify_with_scores(self, text: str) -> dict[str, float]:
        """返回所有类别的得分(归一化)。"""
        if not text:
            return {}
        scores: dict[str, int] = {}
        for cat, keywords in _CATEGORY_KEYWORDS.items():
            s = sum(weight for kw, weight in keywords.items() if kw in text)
            if s > 0:
                scores[cat] = s
        total = sum(scores.values()) or 1
        return {k: v / total for k, v in scores.items()}


__all__ = ["DocClassifier"]
