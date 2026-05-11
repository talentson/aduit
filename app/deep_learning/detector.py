"""
深度学习审计问题识别系统 - 自动识别模块
实现实时审计问题检测和分类
"""

import concurrent.futures
import json
from app.core.logger import logger
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import torch
from transformers import AutoConfig, AutoModel, AutoTokenizer

logging.basicConfig(level=logging.INFO)
# logger migrated to app.core.logger
@dataclass
class DetectionResult:
    """检测结果"""

    text: str
    is_issue: bool
    confidence: float
    category: str
    category_confidence: float
    severity: str
    severity_score: float
    evidence: str
    position: Tuple[int, int]
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "text": self.text,
            "is_issue": self.is_issue,
            "confidence": self.confidence,
            "category": self.category,
            "category_confidence": self.category_confidence,
            "severity": self.severity,
            "severity_score": self.severity_score,
            "evidence": self.evidence,
            "position": self.position,
            "metadata": self.metadata,
        }


class AuditIssueDetector:
    """审计问题检测器"""

    CATEGORY_MAP = {
        0: "财务违规",
        1: "程序违规",
        2: "管理问题",
        3: "资金问题",
        4: "质量问题",
        5: "其他问题",
    }

    SEVERITY_THRESHOLDS = {
        "重大": 0.8,
        "较大": 0.6,
        "一般": 0.4,
    }

    def __init__(
        self, model_path: str = None, device: str = None, confidence_threshold: float = 0.5
    ):
        self.model_path = model_path
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.confidence_threshold = confidence_threshold

        self.tokenizer = None
        self.model = None
        self.max_length = 512
        self.is_loaded = False

        if model_path:
            self.load_model(model_path)

    def load_model(self, model_path: str):
        """加载模型"""
        logger.info(f"加载模型: {model_path}")

        try:
            self.tokenizer = AutoTokenizer.from_pretrained(model_path)
            self.model = AutoModel.from_pretrained(model_path)
            self.model.to(self.device)
            self.model.eval()
            self.is_loaded = True
            logger.info("模型加载成功")
        except Exception as e:
            logger.error(f"模型加载失败: {e}")
            self.is_loaded = False

    def detect_from_text(self, text: str) -> List[DetectionResult]:
        """从文本中检测问题"""
        if not self.is_loaded:
            return self._rule_based_detect(text)

        paragraphs = self._split_text(text)
        results = []

        for para in paragraphs:
            if len(para.strip()) < 10:
                continue

            result = self._detect_paragraph(para)
            if result and result.is_issue:
                results.append(result)

        return results

    def detect_from_document(self, document: Dict[str, Any]) -> List[DetectionResult]:
        """从文档中检测问题"""
        all_results = []

        content = document.get("content", "")
        if content:
            all_results.extend(self.detect_from_text(content))

        paragraphs = document.get("paragraphs", [])
        for para in paragraphs:
            all_results.extend(self.detect_from_text(para))

        tables = document.get("tables", [])
        for table in tables:
            table_text = self._table_to_text(table)
            all_results.extend(self.detect_from_text(table_text))

        return self._deduplicate_results(all_results)

    def detect_batch(self, texts: List[str]) -> List[List[DetectionResult]]:
        """批量检测"""
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
            results = list(executor.map(self.detect_from_text, texts))
        return results

    def _detect_paragraph(self, text: str) -> Optional[DetectionResult]:
        """检测单个段落"""
        try:
            encoding = self.tokenizer(
                text,
                max_length=self.max_length,
                padding="max_length",
                truncation=True,
                return_tensors="pt",
            )

            with torch.no_grad():
                input_ids = encoding["input_ids"].to(self.device)
                attention_mask = encoding["attention_mask"].to(self.device)

                outputs = self.model(input_ids=input_ids, attention_mask=attention_mask)

                if hasattr(outputs, "logits"):
                    logits = outputs.logits
                else:
                    pooler_output = outputs.pooler_output
                    logits = self._classify(pooler_output)

                probs = torch.softmax(logits, dim=-1)
                pred_label = torch.argmax(probs, dim=-1).item()
                confidence = probs[0][pred_label].item()

                if pred_label == 0 or confidence < self.confidence_threshold:
                    return None

                category = self._get_category(outputs, text)
                severity = self._get_severity(confidence, text)
                evidence = self._extract_evidence(text)

                return DetectionResult(
                    text=text[:200],
                    is_issue=True,
                    confidence=confidence,
                    category=category["name"],
                    category_confidence=category["confidence"],
                    severity=severity["level"],
                    severity_score=severity["score"],
                    evidence=evidence,
                    position=(0, len(text)),
                    metadata={
                        "detection_time": datetime.now().isoformat(),
                        "model_version": "v1.0",
                    },
                )

        except Exception as e:
            logger.error(f"检测失败: {e}")
            return None

    def _rule_based_detect(self, text: str) -> List[DetectionResult]:
        """基于规则的检测（模型未加载时使用）"""
        results = []

        patterns = {
            "财务违规": [r"虚列.{0,5}支出", r"套取.{0,5}资金", r"挪用.{0,5}资金"],
            "程序违规": [r"未按规定.{0,10}招标", r"违规.{0,5}分包"],
            "管理问题": [r"管理.{0,5}不到位", r"监管.{0,5}缺失"],
            "资金问题": [r"资金.{0,5}闲置", r"进度款.{0,5}超付"],
            "质量问题": [r"质量.{0,5}不合格", r"工程.{0,5}缺陷"],
        }

        negative_patterns = [r"不存在", r"未发现", r"无.{0,5}问题"]

        for category, pattern_list in patterns.items():
            for pattern in pattern_list:
                matches = re.finditer(pattern, text)
                for match in matches:
                    context_start = max(0, match.start() - 20)
                    context = text[context_start : match.start()]

                    if any(re.search(np, context) for np in negative_patterns):
                        continue

                    evidence_start = max(0, match.start() - 50)
                    evidence_end = min(len(text), match.end() + 100)
                    evidence = text[evidence_start:evidence_end]

                    result = DetectionResult(
                        text=text[:200],
                        is_issue=True,
                        confidence=0.7,
                        category=category,
                        category_confidence=0.7,
                        severity="一般",
                        severity_score=0.5,
                        evidence=evidence,
                        position=(match.start(), match.end()),
                        metadata={"source": "rule_based"},
                    )
                    results.append(result)

        return results

    def _split_text(self, text: str, max_length: int = 500) -> List[str]:
        """分割文本"""
        if len(text) <= max_length:
            return [text]

        paragraphs = text.split("\n")
        chunks = []
        current_chunk = ""

        for para in paragraphs:
            if len(current_chunk) + len(para) <= max_length:
                current_chunk += para + "\n"
            else:
                if current_chunk:
                    chunks.append(current_chunk.strip())
                current_chunk = para + "\n"

        if current_chunk:
            chunks.append(current_chunk.strip())

        return chunks

    def _classify(self, hidden_state: torch.Tensor) -> torch.Tensor:
        """分类头"""
        if not hasattr(self, "classifier"):
            self.classifier = torch.nn.Linear(hidden_state.size(-1), 2).to(self.device)
        return self.classifier(hidden_state)

    def _get_category(self, outputs, text: str) -> Dict[str, Any]:
        """获取问题类别"""
        if hasattr(outputs, "category_logits"):
            probs = torch.softmax(outputs.category_logits, dim=-1)
            pred = torch.argmax(probs, dim=-1).item()
            return {
                "name": self.CATEGORY_MAP.get(pred, "其他问题"),
                "confidence": probs[0][pred].item(),
            }

        for cat_id, cat_name in self.CATEGORY_MAP.items():
            if cat_name in text:
                return {"name": cat_name, "confidence": 0.6}

        return {"name": "其他问题", "confidence": 0.5}

    def _get_severity(self, confidence: float, text: str) -> Dict[str, Any]:
        """获取严重程度"""
        severity_keywords = {
            "重大": ["重大", "严重", "巨额", "大量"],
            "较大": ["较大", "明显", "较多"],
            "一般": ["一般", "轻微", "少量"],
        }

        for level, keywords in severity_keywords.items():
            for kw in keywords:
                if kw in text:
                    return {"level": level, "score": self.SEVERITY_THRESHOLDS[level]}

        if confidence >= 0.8:
            return {"level": "重大", "score": confidence}
        elif confidence >= 0.6:
            return {"level": "较大", "score": confidence}
        else:
            return {"level": "一般", "score": confidence}

    def _extract_evidence(self, text: str) -> str:
        """提取证据"""
        amount_pattern = r"\d+(?:\.\d+)?\s*(?:万元|元|亿)"
        amounts = re.findall(amount_pattern, text)

        if amounts:
            return f"涉及金额: {', '.join(amounts)}"

        return text[:100]

    def _table_to_text(self, table: List[List[str]]) -> str:
        """表格转文本"""
        rows = []
        for row in table:
            row_text = " | ".join(str(cell) for cell in row)
            rows.append(row_text)
        return "\n".join(rows)

    def _deduplicate_results(self, results: List[DetectionResult]) -> List[DetectionResult]:
        """去重"""
        seen = set()
        unique_results = []

        for result in results:
            key = (result.text[:50], result.category)
            if key not in seen:
                seen.add(key)
                unique_results.append(result)

        return unique_results


class RealtimeDetector:
    """实时检测器"""

    def __init__(self, detector: AuditIssueDetector):
        self.detector = detector
        self.detection_history = []
        self.max_history = 1000

    def detect_stream(self, text_stream):
        """流式检测"""
        for text in text_stream:
            results = self.detector.detect_from_text(text)
            if results:
                self._add_to_history(results)
                yield results

    def detect_with_context(self, text: str, context: str = "") -> List[DetectionResult]:
        """带上下文的检测"""
        full_text = f"{context}\n{text}" if context else text
        results = self.detector.detect_from_text(full_text)

        for result in results:
            result.metadata["has_context"] = bool(context)

        return results

    def _add_to_history(self, results: List[DetectionResult]):
        """添加到历史记录"""
        for result in results:
            self.detection_history.append(
                {"timestamp": datetime.now().isoformat(), "result": result.to_dict()}
            )

        if len(self.detection_history) > self.max_history:
            self.detection_history = self.detection_history[-self.max_history :]

    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        if not self.detection_history:
            return {"total": 0}

        categories = {}
        severities = {}

        for item in self.detection_history:
            cat = item["result"]["category"]
            sev = item["result"]["severity"]
            categories[cat] = categories.get(cat, 0) + 1
            severities[sev] = severities.get(sev, 0) + 1

        return {
            "total": len(self.detection_history),
            "categories": categories,
            "severities": severities,
        }


def create_detector(
    model_path: str = None, confidence_threshold: float = 0.5
) -> AuditIssueDetector:
    """创建检测器"""
    return AuditIssueDetector(model_path=model_path, confidence_threshold=confidence_threshold)


if __name__ == "__main__":
    detector = create_detector()

    test_text = "审计发现虚列支出50万元，涉及工程项目采购。"
    results = detector.detect_from_text(test_text)

    for r in results:
        logger.info(f"问题: {r.category}, 置信度: {r.confidence}")
