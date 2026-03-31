"""
AI增强服务模块 V3.1
添加更多AI模型支持：文本分类、情感分析、实体识别、摘要生成
"""

import hashlib
import json
import os
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple


class EnhancedAIModels:
    """增强AI模型服务"""

    def __init__(self):
        self.llm_manager = None
        self._init_llm_manager()

    def _init_llm_manager(self):
        """初始化LLM管理器"""
        try:
            from app.services.llm_service import llm_manager

            self.llm_manager = llm_manager
        except Exception:
            pass

    def text_classification(self, text: str, categories: List[str]) -> Dict[str, Any]:
        """
        文本分类
        使用规则+LLM混合方式实现文本分类
        """
        if not text or not categories:
            return {"error": "文本或分类列表为空"}

        text_length = len(text)
        if text_length > 10000:
            text = text[:10000] + "..."

        category_keywords = {
            "财务": [
                "财务",
                "会计",
                "账务",
                "资金",
                "资产",
                "负债",
                "收入",
                "支出",
                "预算",
                "决算",
                "发票",
                "凭证",
                "报表",
            ],
            "合规": [
                "合规",
                "法规",
                "法律",
                "规定",
                "制度",
                "政策",
                "标准",
                "规范",
                "准则",
                "条例",
            ],
            "采购": ["采购", "招标", "投标", "供应商", "合同", "询价", "竞价", "中标", "成交"],
            "项目": ["项目", "工程", "建设", "施工", "监理", "验收", "进度", "质量", "安全"],
            "人事": ["人事", "人员", "招聘", "培训", "考核", "薪酬", "福利", "社保", "劳动关系"],
            "IT": ["系统", "网络", "数据库", "安全", "权限", "备份", "运维", "IT", "信息化"],
            "资产": ["资产", "设备", "房产", "土地", "车辆", "无形", "折旧", "盘点"],
            "风险": ["风险", "内控", "控制", "防范", "预警", "评估", "审计"],
        }

        scores = {}
        text_lower = text.lower()

        for category in categories:
            score = 0
            keywords = category_keywords.get(category, [])
            for keyword in keywords:
                if keyword in text_lower:
                    score += 1
            scores[category] = score

        if max(scores.values()) > 0:
            top_category = max(scores, key=scores.get)
            return {
                "category": top_category,
                "confidence": scores[top_category]
                / max(len(category_keywords.get(top_category, [1])), 1),
                "all_scores": scores,
            }

        if self.llm_manager:
            try:
                categories_str = "、".join(categories)
                prompt = f"""请对以下文本进行分类，只选择一个最合适的类别。
                
文本内容：{text}

可选类别：{categories_str}

请直接输出类别名称，不要输出其他内容。
"""
                result = self.llm_manager.generate(
                    "ollama-llama3", prompt, temperature=0.3, max_tokens=100
                )

                for category in categories:
                    if category in result:
                        return {"category": category, "confidence": 0.7, "all_scores": scores}

                return {"category": result.strip(), "confidence": 0.6, "all_scores": scores}
            except Exception:
                pass

        return {
            "category": categories[0] if categories else "未分类",
            "confidence": 0.3,
            "all_scores": scores,
        }

    def sentiment_analysis(self, text: str) -> Dict[str, Any]:
        """
        情感分析
        分析文本的情感倾向
        """
        if not text:
            return {"error": "文本为空"}

        text_length = len(text)
        if text_length > 5000:
            text = text[:5000] + "..."

        positive_words = [
            "良好",
            "优秀",
            "合格",
            "通过",
            "正常",
            "规范",
            "完善",
            "合规",
            "达标",
            "有效",
            "积极",
            "正向",
        ]
        negative_words = [
            "违规",
            "违法",
            "不当",
            "问题",
            "缺陷",
            "风险",
            "隐患",
            "错误",
            "失误",
            "损失",
            "违规",
            "违纪",
        ]
        neutral_words = ["正常", "一般", "常规", "标准", "基本"]

        text_lower = text.lower()

        positive_count = sum(1 for word in positive_words if word in text_lower)
        negative_count = sum(1 for word in negative_words if word in text_lower)
        neutral_count = sum(1 for word in neutral_words if word in text_lower)

        total = positive_count + negative_count + neutral_count

        if total == 0:
            sentiment = "中性"
            confidence = 0.5
        elif positive_count > negative_count and positive_count > neutral_count:
            sentiment = "积极"
            confidence = min(positive_count / max(total, 1), 0.9)
        elif negative_count > positive_count and negative_count > neutral_count:
            sentiment = "消极"
            confidence = min(negative_count / max(total, 1), 0.9)
        else:
            sentiment = "中性"
            confidence = min(neutral_count / max(total, 1), 0.7)

        return {
            "sentiment": sentiment,
            "confidence": confidence,
            "scores": {
                "positive": positive_count,
                "negative": negative_count,
                "neutral": neutral_count,
            },
        }

    def extract_entities(
        self, text: str, entity_types: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        实体识别
        从文本中提取关键实体信息
        """
        if not text:
            return {"error": "文本为空"}

        if entity_types is None:
            entity_types = ["金额", "日期", "公司", "人物", "地点", "法规", "文件号"]

        entities = {
            "金额": [],
            "日期": [],
            "公司": [],
            "人物": [],
            "地点": [],
            "法规": [],
            "文件号": [],
        }

        amount_pattern = r"(?:人民币|RMB|USD|\$|¥)?\s*(\d{1,12}(?:,\d{3})*(?:\.\d{2})?)\s*(?:元|万|亿|美元|人民币)?"
        amount_matches = re.findall(amount_pattern, text)
        entities["金额"] = [{"value": a, "text": a + "元"} for a in amount_matches[:10]]

        date_pattern = r"(\d{4}[-/年]\d{1,2}[-/月]\d{1,2}[日]?)"
        date_matches = re.findall(date_pattern, text)
        entities["日期"] = [{"value": d} for d in date_matches[:10]]

        company_patterns = [
            r"([\u4e00-\u9fa5]{2,20}(?:公司|集团|企业|有限|股份))",
            r"([\u4e00-\u9fa5]{2,10}大学)",
            r"([\u4e00-\u9fa5]{2,10}医院)",
        ]
        for pattern in company_patterns:
            matches = re.findall(pattern, text)
            entities["公司"].extend([{"value": m} for m in matches[:5]])

        person_pattern = (
            r"([\u4e00-\u9fa5]{2,4}(?:总|经|理|董事|长|监|会计|师|员|负责人|主任|局长|处长|科长))"
        )
        person_matches = re.findall(person_pattern, text)
        entities["人物"] = [{"value": m} for m in person_matches[:10]]

        law_pattern = r"([\u4e00-\u9fa5]{2,20}(?:法|条例|准则|规定|通知|意见|批复))"
        law_matches = re.findall(law_pattern, text)
        entities["法规"] = [{"value": m} for m in law_matches[:10]]

        doc_pattern = r"([\u4e00-\u9fa5]{0,10}(?:文|函|批复|通知|报告|决定|命令|条例)\s*[\d\u4e00-\u9fa5]{5,30})"
        doc_matches = re.findall(doc_pattern, text)
        entities["文件号"] = [{"value": m.strip()} for m in doc_matches[:10]]

        result_entities = {k: v for k, v in entities.items() if v}

        return {
            "entities": result_entities,
            "total_count": sum(len(v) for v in result_entities.values()),
        }

    def generate_summary(self, text: str, max_length: int = 500) -> Dict[str, Any]:
        """
        文本摘要生成
        使用提取式和生成式混合方法
        """
        if not text:
            return {"error": "文本为空"}

        text = text.strip()

        if len(text) <= max_length:
            return {
                "summary": text,
                "method": "no_need",
                "original_length": len(text),
                "summary_length": len(text),
            }

        sentences = re.split(r"[。！？\n]", text)
        sentences = [s.strip() for s in sentences if s.strip()]

        if not sentences:
            return {
                "summary": text[:max_length],
                "method": "truncation",
                "original_length": len(text),
                "summary_length": max_length,
            }

        sentence_scores = {}
        for i, sentence in enumerate(sentences):
            score = len(sentence) / 100.0
            if any(word in sentence for word in ["主要", "关键", "重要", "核心", "总结", "结论"]):
                score += 2
            if any(word in sentence for word in ["审计", "问题", "发现", "风险", "合规"]):
                score += 1
            sentence_scores[i] = score

        top_sentences = sorted(sentence_scores.items(), key=lambda x: x[1], reverse=True)[:5]
        top_sentences = sorted(top_sentences, key=lambda x: x[0])

        summary = "。".join([sentences[i] for i, _ in top_sentences])

        if len(summary) > max_length:
            summary = summary[:max_length] + "..."

        if not summary and self.llm_manager:
            try:
                prompt = f"""请用{max_length}字以内总结以下文本的主要内容：

{text[:3000]}

请直接输出总结，不要有其他内容。
"""
                llm_summary = self.llm_manager.generate(
                    "ollama-llama3", prompt, temperature=0.3, max_tokens=max_length
                )
                if llm_summary:
                    summary = llm_summary
            except Exception:
                pass

        return {
            "summary": summary,
            "method": "extractive" if not self.llm_manager else "hybrid",
            "original_length": len(text),
            "summary_length": len(summary),
            "sentence_count": len(top_sentences),
        }

    def keyword_extraction(self, text: str, top_n: int = 10) -> Dict[str, Any]:
        """
        关键词提取
        提取文本中的关键词
        """
        if not text:
            return {"error": "文本为空"}

        stop_words = set(
            [
                "的",
                "了",
                "是",
                "在",
                "和",
                "与",
                "或",
                "及",
                "等",
                "对",
                "为",
                "有",
                "这",
                "那",
                "也",
                "而",
                "但",
                "而是",
                "可以",
                "能够",
                "应该",
                "需要",
                "进行",
                "通过",
                "根据",
                "按照",
                "关于",
                "对于",
                "由于",
                "因此",
                "所以",
                "如果",
                "则",
                "则",
            ]
        )

        words = re.findall(r"[\u4e00-\u9fa5]{2,6}", text)

        word_freq = {}
        for word in words:
            if word not in stop_words and len(word) >= 2:
                word_freq[word] = word_freq.get(word, 0) + 1

        total_words = sum(word_freq.values())

        if total_words > 0:
            word_scores = {word: freq / total_words for word, freq in word_freq.items()}
        else:
            word_scores = {}

        keywords = sorted(word_scores.items(), key=lambda x: x[1], reverse=True)[:top_n]

        return {
            "keywords": [{"word": w, "score": round(s, 4)} for w, s in keywords],
            "total_words": len(words),
            "unique_words": len(word_freq),
        }

    def similarity_compare(self, text1: str, text2: str) -> Dict[str, Any]:
        """
        文本相似度比较
        比较两个文本的相似程度
        """
        if not text1 or not text2:
            return {"error": "文本不能为空"}

        text1 = text1.lower()
        text2 = text2.lower()

        words1 = set(re.findall(r"[\u4e00-\u9fa5]{2,}", text1))
        words2 = set(re.findall(r"[\u4e00-\u9fa5]{2,}", text2))

        if not words1 or not words2:
            return {"similarity": 0.0, "method": "word_match"}

        intersection = words1 & words2
        union = words1 | words2

        jaccard_similarity = len(intersection) / len(union) if union else 0

        common_count = len(intersection)
        total_count = len(union)

        return {
            "similarity": round(jaccard_similarity, 4),
            "common_words": list(intersection)[:20],
            "common_count": common_count,
            "total_count": total_count,
            "method": "jaccard",
        }

    def audit_risk_score(self, issues: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        审计风险评分
        根据发现的问题计算风险评分
        """
        if not issues:
            return {"risk_level": "无", "risk_score": 0, "total_issues": 0}

        risk_weights = {"重大": 10, "重要": 5, "一般": 1, "高": 8, "中": 4, "低": 1}

        total_score = 0
        severity_counts = {"重大": 0, "重要": 0, "一般": 0, "高": 0, "中": 0, "低": 0}

        for issue in issues:
            severity = issue.get("severity", issue.get("risk_level", "一般"))
            weight = risk_weights.get(severity, 1)

            if severity in severity_counts:
                severity_counts[severity] += 1

            total_score += weight

        max_possible_score = len(issues) * 10
        normalized_score = (total_score / max_possible_score) * 100 if max_possible_score > 0 else 0

        if normalized_score >= 80:
            risk_level = "极高"
        elif normalized_score >= 60:
            risk_level = "高"
        elif normalized_score >= 40:
            risk_level = "中"
        elif normalized_score >= 20:
            risk_level = "低"
        else:
            risk_level = "极低"

        return {
            "risk_level": risk_level,
            "risk_score": round(normalized_score, 2),
            "total_score": total_score,
            "total_issues": len(issues),
            "severity_counts": severity_counts,
            "recommendation": self._get_risk_recommendation(risk_level),
        }

    def _get_risk_recommendation(self, risk_level: str) -> str:
        """获取风险建议"""
        recommendations = {
            "极高": "立即采取整改措施，建议暂停相关业务，全面排查风险",
            "高": "优先处理发现的问题，加强内部控制，及时整改",
            "中": "制定整改计划，逐步完善制度和流程",
            "低": "持续关注，可以安排后续跟踪检查",
            "极低": "保持现有管理措施，定期复查",
        }
        return recommendations.get(risk_level, "建议定期评估")


class TextAnalysisService:
    """文本分析服务"""

    def __init__(self):
        self.enhanced_models = EnhancedAIModels()

    def analyze_text(self, text: str, analysis_types: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        综合文本分析
        支持多种分析类型的组合
        """
        if not text:
            return {"error": "文本为空"}

        if analysis_types is None:
            analysis_types = ["classification", "sentiment", "entities", "keywords", "summary"]

        results = {}

        if "classification" in analysis_types:
            results["classification"] = self.enhanced_models.text_classification(
                text, ["财务", "合规", "采购", "项目", "人事", "IT", "资产", "风险"]
            )

        if "sentiment" in analysis_types:
            results["sentiment"] = self.enhanced_models.sentiment_analysis(text)

        if "entities" in analysis_types:
            results["entities"] = self.enhanced_models.extract_entities(text)

        if "keywords" in analysis_types:
            results["keywords"] = self.enhanced_models.keyword_extraction(text)

        if "summary" in analysis_types:
            results["summary"] = self.enhanced_models.generate_summary(text)

        return results

    def compare_documents(self, doc1: str, doc2: str) -> Dict[str, Any]:
        """
        文档比较
        比较两个文档的相似度和差异
        """
        similarity = self.enhanced_models.similarity_compare(doc1, doc2)

        analysis1 = self.analyze_text(doc1)
        analysis2 = self.analyze_text(doc2)

        return {
            "similarity": similarity,
            "doc1_analysis": analysis1,
            "doc2_analysis": analysis2,
            "recommendation": (
                "文档相似度较高，建议进行进一步比对分析"
                if similarity.get("similarity", 0) > 0.5
                else "文档内容差异较大"
            ),
        }


enhanced_ai_service = EnhancedAIModels()
text_analysis_service = TextAnalysisService()
