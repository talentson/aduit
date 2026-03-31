"""
审计训练大模型数据处理服务
优化文档解析、OCR识别、数据转换和质量评估
"""

import os
import json
import time
import hashlib
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Callable, Iterator
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime
import re
import tempfile

from app.core.logger import logger
from app.services.document_parser import DocumentParser


class DataQuality(str, Enum):
    """数据质量等级"""
    EXCELLENT = "excellent"
    GOOD = "good"
    FAIR = "fair"
    POOR = "poor"
    VERY_POOR = "very_poor"


@dataclass
class TrainingDataItem:
    """训练数据项"""
    id: str
    source_file: str
    content: str
    chunk_index: int
    total_chunks: int
    metadata: Dict[str, Any] = field(default_factory=dict)
    quality_score: float = 0.0
    quality_issues: List[str] = field(default_factory=list)
    is_valid: bool = True
    labels: List[str] = field(default_factory=list)
    created_at: str = ""


@dataclass
class ProcessingReport:
    """处理报告"""
    total_files: int = 0
    successful_files: int = 0
    failed_files: int = 0
    total_items: int = 0
    valid_items: int = 0
    invalid_items: int = 0
    processing_time: float = 0.0
    quality_distribution: Dict[str, int] = field(default_factory=dict)
    issues: List[str] = field(default_factory=list)


class TrainingDataConverter:
    """训练数据格式转换器"""

    SUPPORTED_FORMATS = ["jsonl", "json", "csv", "parquet", "huggingface"]

    def __init__(self):
        self.chunk_size = 500
        self.chunk_overlap = 50

    def convert_to_jsonl(self, items: List[TrainingDataItem], output_path: str) -> Dict[str, Any]:
        """转换为JSONL格式"""
        try:
            with open(output_path, 'w', encoding='utf-8') as f:
                for item in items:
                    if item.is_valid:
                        record = {
                            "id": item.id,
                            "content": item.content,
                            "metadata": item.metadata,
                            "labels": item.labels,
                            "quality_score": item.quality_score
                        }
                        f.write(json.dumps(record, ensure_ascii=False) + '\n')

            return {
                "success": True,
                "output_path": output_path,
                "item_count": sum(1 for item in items if item.is_valid),
                "format": "jsonl"
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    def convert_to_huggingface(self, items: List[TrainingDataItem], output_dir: str) -> Dict[str, Any]:
        """转换为HuggingFace数据集格式"""
        try:
            from datasets import Dataset

            valid_items = [item for item in items if item.is_valid]

            data_dict = {
                "id": [item.id for item in valid_items],
                "content": [item.content for item in valid_items],
                "metadata": [json.dumps(item.metadata, ensure_ascii=False) for item in valid_items],
                "labels": [json.dumps(item.labels, ensure_ascii=False) for item in valid_items],
            }

            dataset = Dataset.from_dict(data_dict)
            dataset.save_to_disk(output_dir)

            return {
                "success": True,
                "output_dir": output_dir,
                "item_count": len(valid_items),
                "format": "huggingface"
            }
        except ImportError:
            return {"success": False, "error": "请安装 datasets 库: pip install datasets"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    def convert_to_custom_format(
        self,
        items: List[TrainingDataItem],
        output_path: str,
        format_type: str,
        template: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """转换为自定义格式"""
        try:
            valid_items = [item for item in items if item.is_valid]

            if format_type == "chatml":
                return self._convert_to_chatml(valid_items, output_path)
            elif format_type == "instruction":
                return self._convert_to_instruction(valid_items, output_path, template)
            elif format_type == "qa":
                return self._convert_to_qa(valid_items, output_path)
            else:
                return {"success": False, "error": f"不支持的格式: {format_type}"}

        except Exception as e:
            return {"success": False, "error": str(e)}

    def _convert_to_chatml(self, items: List[TrainingDataItem], output_path: str) -> Dict[str, Any]:
        """转换为ChatML格式"""
        with open(output_path, 'w', encoding='utf-8') as f:
            for item in items:
                chat_item = {
                    "messages": [
                        {"role": "system", "content": "你是一个专业的审计AI助手。"},
                        {"role": "user", "content": f"请分析以下审计资料并识别问题：\n{item.content[:1000]}"},
                        {"role": "assistant", "content": json.dumps(item.metadata, ensure_ascii=False)}
                    ]
                }
                f.write(json.dumps(chat_item, ensure_ascii=False) + '\n')

        return {"success": True, "output_path": output_path, "item_count": len(items), "format": "chatml"}

    def _convert_to_instruction(
        self,
        items: List[TrainingDataItem],
        output_path: str,
        template: Optional[Dict]
    ) -> Dict[str, Any]:
        """转换为指令微调格式"""
        default_template = {
            "instruction": "分析以下审计资料，识别其中的违规问题和风险点。",
            "input": "{content}",
            "output": "{metadata}"
        }
        tmpl = template or default_template

        with open(output_path, 'w', encoding='utf-8') as f:
            for item in items:
                record = {
                    "instruction": tmpl["instruction"],
                    "input": tmpl["input"].format(content=item.content[:2000]),
                    "output": tmpl["output"].format(metadata=json.dumps(item.metadata, ensure_ascii=False))
                }
                f.write(json.dumps(record, ensure_ascii=False) + '\n')

        return {"success": True, "output_path": output_path, "item_count": len(items), "format": "instruction"}

    def _convert_to_qa(self, items: List[TrainingDataItem], output_path: str) -> Dict[str, Any]:
        """转换为问答格式"""
        with open(output_path, 'w', encoding='utf-8') as f:
            for item in items:
                qa_item = {
                    "question": f"根据以下资料识别审计问题：{item.content[:500]}",
                    "answer": json.dumps(item.metadata, ensure_ascii=False),
                    "context": item.content
                }
                f.write(json.dumps(qa_item, ensure_ascii=False) + '\n')

        return {"success": True, "output_path": output_path, "item_count": len(items), "format": "qa"}


class DataQualityEvaluator:
    """数据质量评估器"""

    def __init__(self):
        self.min_content_length = 50
        self.max_content_length = 10000
        self.min_quality_score = 0.3

    def evaluate(self, item: TrainingDataItem) -> TrainingDataItem:
        """评估数据质量"""
        issues = []
        score = 100.0

        if len(item.content) < self.min_content_length:
            issues.append(f"内容过短: {len(item.content)} 字符")
            score -= 30
        elif len(item.content) > self.max_content_length:
            issues.append(f"内容过长: {len(item.content)} 字符")
            score -= 20

        if not item.content.strip():
            issues.append("内容为空")
            score -= 50

        chinese_ratio = self._calculate_chinese_ratio(item.content)
        if chinese_ratio < 0.3:
            issues.append(f"中文比例过低: {chinese_ratio:.2%}")
            score -= 20

        repeated_chars = self._check_repeated_chars(item.content)
        if repeated_chars > 0.3:
            issues.append(f"字符重复率过高: {repeated_chars:.2%}")
            score -= 25

        special_chars_ratio = self._count_special_chars(item.content)
        if special_chars_ratio > 0.5:
            issues.append(f"特殊字符比例过高: {special_chars_ratio:.2%}")
            score -= 15

        item.quality_score = max(0.0, score)
        item.quality_issues = issues
        item.is_valid = score >= self.min_quality_score * 100 and len(item.content) >= self.min_content_length

        return item

    def _calculate_chinese_ratio(self, text: str) -> float:
        """计算中文比例"""
        chinese_chars = len(re.findall(r'[\u4e00-\u9fa5]', text))
        total_chars = len(text)
        return chinese_chars / total_chars if total_chars > 0 else 0.0

    def _check_repeated_chars(self, text: str) -> float:
        """检查字符重复率"""
        if len(text) < 10:
            return 0.0

        window_size = 5
        repeated = 0
        for i in range(len(text) - window_size):
            if text[i] == text[i+1] == text[i+2]:
                repeated += 1

        return repeated / (len(text) - window_size) if len(text) > window_size else 0.0

    def _count_special_chars(self, text: str) -> float:
        """计算特殊字符比例"""
        special = len(re.findall(r'[^\u4e00-\u9fa5a-zA-Z0-9\s]', text))
        total = len(text)
        return special / total if total > 0 else 0.0

    def get_quality_distribution(self, items: List[TrainingDataItem]) -> Dict[str, int]:
        """获取质量分布"""
        distribution = {
            "excellent": 0,
            "good": 0,
            "fair": 0,
            "poor": 0,
            "very_poor": 0
        }

        for item in items:
            if item.quality_score >= 90:
                distribution["excellent"] += 1
            elif item.quality_score >= 75:
                distribution["good"] += 1
            elif item.quality_score >= 60:
                distribution["fair"] += 1
            elif item.quality_score >= 40:
                distribution["poor"] += 1
            else:
                distribution["very_poor"] += 1

        return distribution


class TrainingDataProcessor:
    """训练数据处理器"""

    def __init__(self):
        self.parser = DocumentParser(enable_ocr=True)
        self.converter = TrainingDataConverter()
        self.quality_evaluator = DataQualityEvaluator()
        self.chunk_size = 500
        self.chunk_overlap = 50
        self._lock = threading.Lock()

    def process_document(
        self,
        file_path: str,
        labels: Optional[List[str]] = None,
        metadata_template: Optional[Dict] = None
    ) -> List[TrainingDataItem]:
        """处理单个文档"""
        try:
            result = self.parser.parse(file_path)
            if "error" in result and not result.get("content"):
                return []

            content = result.get("content", "")
            if not content:
                return []

            chunks = self._chunk_text(content)

            items = []
            for i, chunk in enumerate(chunks):
                item = TrainingDataItem(
                    id=self._generate_item_id(file_path, i),
                    source_file=os.path.basename(file_path),
                    content=chunk,
                    chunk_index=i,
                    total_chunks=len(chunks),
                    metadata=self._extract_metadata(result, metadata_template),
                    labels=labels or [],
                    created_at=datetime.now().isoformat()
                )

                item = self.quality_evaluator.evaluate(item)
                items.append(item)

            return items

        except Exception as e:
            logger.error(f"处理文档失败: {file_path}, error: {e}")
            return []

    def process_documents(
        self,
        file_paths: List[str],
        progress_callback: Optional[Callable[[float, str], None]] = None
    ) -> List[TrainingDataItem]:
        """批量处理文档"""
        all_items = []
        total = len(file_paths)

        for i, file_path in enumerate(file_paths):
            if progress_callback:
                progress = ((i + 1) / total) * 100
                progress_callback(progress, f"处理文件: {os.path.basename(file_path)}")

            items = self.process_document(file_path)
            all_items.extend(items)

        return all_items

    def process_with_stream(
        self,
        file_paths: List[str]
    ) -> Iterator[Dict[str, Any]]:
        """流式处理文档"""
        total = len(file_paths)

        for i, file_path in enumerate(file_paths):
            yield {
                "type": "progress",
                "current": i + 1,
                "total": total,
                "percent": ((i + 1) / total) * 100,
                "file": os.path.basename(file_path)
            }

            try:
                items = self.process_document(file_path)
                yield {
                    "type": "result",
                    "file": os.path.basename(file_path),
                    "items_count": len(items),
                    "valid_count": sum(1 for item in items if item.is_valid),
                    "items": [item.__dict__ for item in items[:3]]
                }
            except Exception as e:
                yield {
                    "type": "error",
                    "file": os.path.basename(file_path),
                    "error": str(e)
                }

    def _chunk_text(self, text: str) -> List[str]:
        """文本分块"""
        text = re.sub(r'\s+', ' ', text)
        text = text.strip()

        if len(text) <= self.chunk_size:
            return [text] if text else []

        chunks = []
        start = 0

        while start < len(text):
            end = start + self.chunk_size

            if end < len(text):
                newline_pos = text.rfind("\n", start, end)
                if newline_pos > start:
                    end = newline_pos

            chunk = text[start:end].strip()
            if chunk:
                chunks.append(chunk)

            start = end - self.chunk_overlap

        return chunks

    def _extract_metadata(
        self,
        parse_result: Dict[str, Any],
        template: Optional[Dict]
    ) -> Dict[str, Any]:
        """提取元数据"""
        metadata = {
            "format": parse_result.get("format", "unknown"),
            "title": parse_result.get("title", ""),
            "page_count": parse_result.get("metadata", {}).get("pages", 1),
            "table_count": len(parse_result.get("tables", []))
        }

        if template:
            metadata.update(template)

        return metadata

    def _generate_item_id(self, file_path: str, chunk_index: int) -> str:
        """生成数据项ID"""
        raw = f"{file_path}_{chunk_index}_{time.time()}"
        return hashlib.md5(raw.encode()).hexdigest()[:16]

    def generate_report(self, items: List[TrainingDataItem]) -> ProcessingReport:
        """生成处理报告"""
        report = ProcessingReport(
            total_items=len(items),
            valid_items=sum(1 for item in items if item.is_valid),
            invalid_items=sum(1 for item in items if not item.is_valid),
            processing_time=0.0,
            quality_distribution=self.quality_evaluator.get_quality_distribution(items)
        )

        issues_counter = {}
        for item in items:
            for issue in item.quality_issues:
                issues_counter[issue] = issues_counter.get(issue, 0) + 1

        report.issues = [
            {"issue": k, "count": v}
            for k, v in sorted(issues_counter.items(), key=lambda x: x[1], reverse=True)
        ][:10]

        return report


class AuditTrainingDataPipeline:
    """审计训练数据流水线"""

    def __init__(self):
        self.processor = TrainingDataProcessor()
        self.converter = TrainingDataConverter()
        self.quality_evaluator = DataQualityEvaluator()

    def run_full_pipeline(
        self,
        input_files: List[str],
        output_dir: str,
        output_format: str = "jsonl",
        labels: Optional[List[str]] = None,
        progress_callback: Optional[Callable[[float, str], None]] = None
    ) -> Dict[str, Any]:
        """运行完整流水线"""
        start_time = time.time()

        if progress_callback:
            progress_callback(5.0, "开始处理文档...")

        items = self.processor.process_documents(input_files, progress_callback)

        if progress_callback:
            progress_callback(70.0, f"处理完成，开始转换格式... 共 {len(items)} 条数据")

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = os.path.join(output_dir, f"training_data_{timestamp}.{output_format}")

        if output_format == "jsonl":
            result = self.converter.convert_to_jsonl(items, output_path)
        elif output_format == "huggingface":
            hf_dir = os.path.join(output_dir, f"training_data_{timestamp}")
            result = self.converter.convert_to_huggingface(items, hf_dir)
        else:
            result = self.converter.convert_to_custom_format(items, output_path, output_format)

        processing_time = time.time() - start_time

        if progress_callback:
            progress_callback(100.0, "处理完成")

        report = self.processor.generate_report(items)
        report.processing_time = processing_time

        return {
            "success": result.get("success", False),
            "output": result,
            "report": {
                "total_files": len(input_files),
                "total_items": report.total_items,
                "valid_items": report.valid_items,
                "quality_distribution": report.quality_distribution,
                "processing_time": processing_time,
                "top_issues": report.issues[:5]
            }
        }

    def evaluate_and_filter(
        self,
        items: List[TrainingDataItem],
        min_quality: float = 0.6
    ) -> List[TrainingDataItem]:
        """评估并过滤数据"""
        filtered = []
        for item in items:
            evaluated = self.quality_evaluator.evaluate(item)
            if evaluated.quality_score >= min_quality * 100:
                filtered.append(evaluated)
        return filtered

    def augment_data(
        self,
        items: List[TrainingDataItem],
        augmentation_types: List[str] = ["synonym", "paraphrase"]
    ) -> List[TrainingDataItem]:
        """数据增强"""
        augmented = []

        for item in items:
            augmented.append(item)

            if "synonym" in augmentation_types:
                aug_item = self._synonym_augment(item)
                if aug_item:
                    augmented.append(aug_item)

            if "paraphrase" in augmentation_types:
                aug_item = self._paraphrase_augment(item)
                if aug_item:
                    augmented.append(aug_item)

        return augmented

    def _synonym_augment(self, item: TrainingDataItem) -> Optional[TrainingDataItem]:
        """同义词增强"""
        synonyms = {
            "违规": ["违法", "违纪", "不合规"],
            "审计": ["检查", "核查", "审查"],
            "资金": ["款项", "经费", "款项"],
            "问题": ["情况", "事项", "问题点"]
        }

        content = item.content
        for word, syns in synonyms.items():
            for syn in syns:
                if word in content:
                    content = content.replace(word, syn)
                    break

        if content == item.content:
            return None

        new_item = TrainingDataItem(
            id=f"{item.id}_syn",
            source_file=item.source_file,
            content=content,
            chunk_index=item.chunk_index,
            total_chunks=item.total_chunks,
            metadata={**item.metadata, "augmentation": "synonym"},
            labels=item.labels + ["augmented"],
            created_at=datetime.now().isoformat()
        )
        return self.quality_evaluator.evaluate(new_item)

    def _paraphrase_augment(self, item: TrainingDataItem) -> Optional[TrainingDataItem]:
        """改写增强"""
        patterns = [
            (r"违规(\w+)", r"存在违规行为\1"),
            (r"(\d+)万元", r"约\1万元人民币"),
            (r"根据(.+?)规定", r"依据\1的相关条款"),
        ]

        content = item.content
        for pattern, replacement in patterns:
            new_content = re.sub(pattern, replacement, content)
            if new_content != content:
                content = new_content
                break

        if content == item.content:
            return None

        new_item = TrainingDataItem(
            id=f"{item.id}_para",
            source_file=item.source_file,
            content=content,
            chunk_index=item.chunk_index,
            total_chunks=item.total_chunks,
            metadata={**item.metadata, "augmentation": "paraphrase"},
            labels=item.labels + ["augmented"],
            created_at=datetime.now().isoformat()
        )
        return self.quality_evaluator.evaluate(new_item)


_training_pipeline: Optional[AuditTrainingDataPipeline] = None


def get_training_pipeline() -> AuditTrainingDataPipeline:
    """获取训练数据流水线单例"""
    global _training_pipeline
    if _training_pipeline is None:
        _training_pipeline = AuditTrainingDataPipeline()
    return _training_pipeline
