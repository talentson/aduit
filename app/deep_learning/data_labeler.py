"""
深度学习审计问题识别系统 - 数据标注模块
负责标注、增强和准备训练数据
"""

import hashlib
import json
from app.core.logger import logger
import os
import random
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

logging.basicConfig(level=logging.INFO)
# logger migrated to app.core.logger
@dataclass
class LabeledSample:
    """标注样本"""

    sample_id: str
    text: str
    label: int  # 0: 无问题, 1: 有问题
    category: Optional[str] = None
    sub_category: Optional[str] = None
    severity: Optional[str] = None
    evidence_start: int = 0
    evidence_end: int = 0
    confidence: float = 1.0
    source: str = "manual"  # manual, auto, augmented
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sample_id": self.sample_id,
            "text": self.text,
            "label": self.label,
            "category": self.category,
            "sub_category": self.sub_category,
            "severity": self.severity,
            "evidence_start": self.evidence_start,
            "evidence_end": self.evidence_end,
            "confidence": self.confidence,
            "source": self.source,
            "metadata": self.metadata,
        }


class DataLabeler:
    """数据标注器"""

    ISSUE_TEMPLATES = {
        "财务违规": [
            "审计发现虚列支出{amount}万元，涉及{unit}项目",
            "存在套取资金问题，金额{amount}万元",
            "发现挪用专项资金{amount}万元用于{purpose}",
            "违规报销费用{amount}元，无相关凭证",
            "超标准支出{amount}万元，超出规定标准{percent}%",
            "私设小金库，涉及金额{amount}万元",
            "公款私存{amount}万元，违反财务管理规定",
        ],
        "程序违规": [
            "未按规定进行招标，涉及金额{amount}万元",
            "违规分包工程，分包金额{amount}万元",
            "未履行审批程序，支出{amount}万元",
            "程序不规范，合同签订存在瑕疵",
            "未执行合同约定，造成损失{amount}万元",
        ],
        "管理问题": [
            "项目管理不到位，导致工期延误{days}天",
            "监管缺失，造成资金损失{amount}万元",
            "内控制度不健全，存在管理漏洞",
            "档案管理不规范，部分资料缺失",
            "验收程序不规范，存在质量问题",
        ],
        "资金问题": [
            "资金闲置{amount}万元，未及时使用",
            "资金沉淀{amount}万元，影响资金效益",
            "进度款超付{amount}万元，超出合同约定",
            "拖欠工程款{amount}万元，影响工程进度",
            "应缴未缴财政资金{amount}万元",
        ],
        "质量问题": [
            "工程质量不合格，存在{defect}问题",
            "材料质量不合格，涉及金额{amount}万元",
            "验收不合格，需返工处理",
            "工程存在安全隐患，需整改",
        ],
    }

    NON_ISSUE_TEMPLATES = [
        "经审计，该项目财务管理规范，未发现违规问题",
        "项目执行情况良好，各项程序合规",
        "资金使用规范，账目清晰完整",
        "未发现虚列支出、套取资金等问题",
        "内部控制制度健全，执行有效",
        "工程质量管理到位，验收程序规范",
        "不存在挪用资金、违规报销等问题",
        "招标程序规范，合同执行情况良好",
        "项目档案资料完整，管理规范",
        "审计期间未发现重大违规问题",
    ]

    PURPOSES = ["日常支出", "人员经费", "办公费用", "设备采购", "工程建设", "项目开发", "其他支出"]

    DEFECTS = ["渗漏", "裂缝", "空鼓", "脱落", "变形", "沉降"]

    def __init__(self, output_path: str = None):
        self.output_path = Path(output_path) if output_path else Path("./labeled_data")
        self.output_path.mkdir(parents=True, exist_ok=True)

        self.samples: List[LabeledSample] = []
        self.label_stats = Counter()

    def label_from_issues(self, issues: List[Dict], documents: List[Dict]) -> List[LabeledSample]:
        """从已提取的问题创建标注样本"""
        logger.info(f"从 {len(issues)} 个问题创建标注样本...")

        doc_map = {doc["doc_id"]: doc for doc in documents}

        for issue in issues:
            doc = doc_map.get(issue["doc_id"])
            if not doc:
                continue

            text = issue.get("description", "")
            if len(text) < 20:
                continue

            sample = LabeledSample(
                sample_id=self._generate_sample_id(text),
                text=text,
                label=1,
                category=issue.get("category"),
                sub_category=issue.get("sub_category"),
                severity=issue.get("severity"),
                evidence_start=0,
                evidence_end=len(text),
                confidence=issue.get("confidence", 0.5),
                source="auto",
                metadata={
                    "doc_id": issue["doc_id"],
                    "issue_id": issue["issue_id"],
                    "amount": issue.get("amount"),
                    "responsible_unit": issue.get("responsible_unit"),
                },
            )

            self.samples.append(sample)
            self.label_stats["positive"] += 1

        logger.info(f"创建了 {len(self.samples)} 个正样本")
        return self.samples

    def create_negative_samples(
        self, documents: List[Dict], ratio: float = 0.3
    ) -> List[LabeledSample]:
        """从文档中创建负样本（无问题样本）"""
        logger.info("创建负样本...")

        negative_samples = []

        for doc in documents:
            paragraphs = doc.get("paragraphs", [])

            for para in paragraphs:
                if len(para) < 20 or len(para) > 500:
                    continue

                if self._contains_issue_keywords(para):
                    continue

                if random.random() > ratio:
                    continue

                sample = LabeledSample(
                    sample_id=self._generate_sample_id(para),
                    text=para,
                    label=0,
                    source="auto",
                    metadata={"doc_id": doc["doc_id"]},
                )

                negative_samples.append(sample)
                self.label_stats["negative"] += 1

        self.samples.extend(negative_samples)
        logger.info(f"创建了 {len(negative_samples)} 个负样本")
        return negative_samples

    def _contains_issue_keywords(self, text: str) -> bool:
        """检查文本是否包含问题关键词"""
        issue_keywords = [
            "虚列",
            "套取",
            "挪用",
            "违规",
            "超标准",
            "小金库",
            "公款私存",
            "未按规定",
            "程序不规范",
            "管理不到位",
            "监管缺失",
            "内控",
            "资金闲置",
            "超付",
            "拖欠",
            "质量不合格",
            "存在缺陷",
            "问题",
            "发现",
        ]

        negative_keywords = ["不存在", "未发现", "无", "没有", "未查出"]

        has_issue = any(kw in text for kw in issue_keywords)
        has_negative = any(kw in text for kw in negative_keywords)

        return has_issue and not has_negative

    def augment_samples(self, target_count: int = 1000) -> List[LabeledSample]:
        """数据增强"""
        logger.info(f"进行数据增强，目标数量: {target_count}")

        augmented = []
        positive_samples = [s for s in self.samples if s.label == 1]
        negative_samples = [s for s in self.samples if s.label == 0]

        while len(self.samples) + len(augmented) < target_count:
            if random.random() < 0.5:
                sample = self._generate_positive_sample()
            else:
                sample = self._generate_negative_sample()

            augmented.append(sample)

        self.samples.extend(augmented)
        logger.info(f"增强了 {len(augmented)} 个样本")
        return augmented

    def _generate_positive_sample(self) -> LabeledSample:
        """生成正样本"""
        category = random.choice(list(self.ISSUE_TEMPLATES.keys()))
        template = random.choice(self.ISSUE_TEMPLATES[category])

        amount = random.randint(1, 500)
        unit = random.choice(["工程", "项目", "采购", "服务"])
        purpose = random.choice(self.PURPOSES)
        defect = random.choice(self.DEFECTS)
        percent = random.randint(10, 100)
        days = random.randint(10, 365)

        text = template.format(
            amount=amount, unit=unit, purpose=purpose, defect=defect, percent=percent, days=days
        )

        return LabeledSample(
            sample_id=self._generate_sample_id(text),
            text=text,
            label=1,
            category=category,
            source="augmented",
        )

    def _generate_negative_sample(self) -> LabeledSample:
        """生成负样本"""
        text = random.choice(self.NON_ISSUE_TEMPLATES)

        return LabeledSample(
            sample_id=self._generate_sample_id(text + str(random.random())),
            text=text,
            label=0,
            source="augmented",
        )

    def balance_dataset(self) -> List[LabeledSample]:
        """平衡数据集"""
        positive = [s for s in self.samples if s.label == 1]
        negative = [s for s in self.samples if s.label == 0]

        logger.info(f"平衡前 - 正样本: {len(positive)}, 负样本: {len(negative)}")

        if len(positive) > len(negative):
            negative = negative * (len(positive) // len(negative) + 1)
            negative = negative[: len(positive)]
        elif len(negative) > len(positive):
            positive = positive * (len(negative) // len(positive) + 1)
            positive = positive[: len(negative)]

        self.samples = positive + negative
        random.shuffle(self.samples)

        logger.info(f"平衡后 - 总样本: {len(self.samples)}")
        return self.samples

    def split_dataset(
        self, train_ratio: float = 0.8, val_ratio: float = 0.1
    ) -> Tuple[List, List, List]:
        """划分数据集"""
        random.shuffle(self.samples)

        total = len(self.samples)
        train_end = int(total * train_ratio)
        val_end = int(total * (train_ratio + val_ratio))

        train_set = self.samples[:train_end]
        val_set = self.samples[train_end:val_end]
        test_set = self.samples[val_end:]

        logger.info(
            f"数据集划分 - 训练: {len(train_set)}, 验证: {len(val_set)}, 测试: {len(test_set)}"
        )

        return train_set, val_set, test_set

    def save_labeled_data(self, train_set: List, val_set: List, test_set: List):
        """保存标注数据"""

        def save_split(samples: List, filename: str):
            data = [s.to_dict() for s in samples]
            with open(self.output_path / filename, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

        save_split(train_set, "train.json")
        save_split(val_set, "val.json")
        save_split(test_set, "test.json")

        stats = {
            "total": len(self.samples),
            "train": len(train_set),
            "val": len(val_set),
            "test": len(test_set),
            "positive": len([s for s in self.samples if s.label == 1]),
            "negative": len([s for s in self.samples if s.label == 0]),
            "categories": dict(Counter([s.category for s in self.samples if s.category])),
            "created_at": datetime.now().isoformat(),
        }

        with open(self.output_path / "dataset_stats.json", "w", encoding="utf-8") as f:
            json.dump(stats, f, ensure_ascii=False, indent=2)

        logger.info(f"数据已保存到: {self.output_path}")

    def _generate_sample_id(self, text: str) -> str:
        """生成样本ID"""
        return hashlib.md5((text + str(random.random())).encode()).hexdigest()[:16]

    def export_for_training(self, output_format: str = "huggingface") -> Dict[str, Any]:
        """导出为训练格式"""
        if output_format == "huggingface":
            return self._export_huggingface()
        else:
            return self._export_standard()

    def _export_huggingface(self) -> Dict[str, Any]:
        """导出为HuggingFace格式"""
        return {
            "texts": [s.text for s in self.samples],
            "labels": [s.label for s in self.samples],
            "categories": [s.category for s in self.samples],
        }

    def _export_standard(self) -> Dict[str, Any]:
        """导出为标准格式"""
        return {"data": [s.to_dict() for s in self.samples]}


def prepare_training_data(
    issues: List[Dict],
    documents: List[Dict],
    output_path: str = None,
    augment: bool = True,
    target_count: int = 2000,
) -> Tuple[List[LabeledSample], List[LabeledSample], List[LabeledSample]]:
    """准备训练数据"""
    labeler = DataLabeler(output_path)

    labeler.label_from_issues(issues, documents)
    labeler.create_negative_samples(documents)

    if augment:
        labeler.augment_samples(target_count)

    labeler.balance_dataset()
    train_set, val_set, test_set = labeler.split_dataset()
    labeler.save_labeled_data(train_set, val_set, test_set)

    return train_set, val_set, test_set


if __name__ == "__main__":
    logger.info("数据标注模块已加载")
