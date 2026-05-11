"""
深度学习审计问题识别系统 - 数据采集模块
负责收集、预处理和标准化审计实例文档
"""

import concurrent.futures
import hashlib
import json
from app.core.logger import logger
import os
import re
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
from docx import Document
from pypdf import PdfReader

logging.basicConfig(level=logging.INFO)
# logger migrated to app.core.logger
@dataclass
class AuditDocument:
    """审计文档数据结构"""

    doc_id: str
    file_path: str
    file_type: str
    doc_category: str
    year: str
    project_name: str
    content: str
    paragraphs: List[str] = field(default_factory=list)
    tables: List[List[List[str]]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AuditIssue:
    """审计问题数据结构"""

    issue_id: str
    doc_id: str
    category: str
    sub_category: str
    description: str
    evidence: str
    severity: str
    amount: Optional[float] = None
    amount_text: Optional[str] = None
    responsible_unit: Optional[str] = None
    context: str = ""
    confidence: float = 0.0
    is_labeled: bool = False
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class AuditDataCollector:
    """审计数据采集器"""

    ISSUE_PATTERNS = {
        "财务违规": [
            r"虚列.{0,5}支出",
            r"套取.{0,5}资金",
            r"挪用.{0,5}资金",
            r"违规.{0,5}报销",
            r"超标准.{0,5}支出",
            r"私设.{0,5}小金库",
            r"公款.{0,5}私存",
        ],
        "程序违规": [
            r"未按规定.{0,10}招标",
            r"违规.{0,5}分包",
            r"未履行.{0,5}审批",
            r"程序.{0,5}不规范",
            r"未执行.{0,5}合同",
        ],
        "管理问题": [
            r"管理.{0,5}不到位",
            r"监管.{0,5}缺失",
            r"制度.{0,5}不健全",
            r"内控.{0,5}失效",
            r"档案.{0,5}缺失",
        ],
        "资金问题": [
            r"资金.{0,5}闲置",
            r"资金.{0,5}沉淀",
            r"进度款.{0,5}超付",
            r"工程款.{0,5}拖欠",
            r"应缴.{0,5}未缴",
        ],
        "质量问题": [
            r"质量.{0,5}不合格",
            r"工程.{0,5}缺陷",
            r"验收.{0,5}不合格",
            r"材料.{0,5}不合格",
        ],
        "其他问题": [
            r"存在.{0,5}问题",
            r"发现.{0,5}问题",
        ],
    }

    SEVERITY_KEYWORDS = {
        "重大": ["重大", "严重", "巨额", "大量", "严重违规"],
        "较大": ["较大", "明显", "较多", "显著"],
        "一般": ["一般", "轻微", "少量", "个别"],
    }

    NEGATIVE_KEYWORDS = ["不存在", "未发现", "无", "没有", "未查出", "基本合规", "总体正常"]

    def __init__(self, base_path: str, output_path: str = None):
        self.base_path = Path(base_path)
        self.output_path = Path(output_path) if output_path else self.base_path / "processed_data"
        self.output_path.mkdir(parents=True, exist_ok=True)

        self.documents: List[AuditDocument] = []
        self.issues: List[AuditIssue] = []
        self.stats = defaultdict(int)

    def collect_all_documents(self) -> List[AuditDocument]:
        """收集所有审计实例文档"""
        logger.info(f"开始收集文档，基础路径: {self.base_path}")

        audit_instances = self.base_path / "审计实例"
        if not audit_instances.exists():
            logger.warning(f"审计实例目录不存在: {audit_instances}")
            return []

        all_files = []
        for root, dirs, files in os.walk(audit_instances):
            for file in files:
                if file.startswith("~$") or file.startswith("."):
                    continue
                file_path = Path(root) / file
                all_files.append(file_path)

        logger.info(f"发现 {len(all_files)} 个文件")

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
            futures = {executor.submit(self._process_file, fp): fp for fp in all_files}
            for future in concurrent.futures.as_completed(futures):
                try:
                    doc = future.result()
                    if doc:
                        self.documents.append(doc)
                        self.stats[doc.file_type] += 1
                except Exception as e:
                    logger.error(f"处理文件失败: {e}")

        logger.info(f"成功收集 {len(self.documents)} 个文档")
        self._save_stats()
        return self.documents

    def _process_file(self, file_path: Path) -> Optional[AuditDocument]:
        """处理单个文件"""
        ext = file_path.suffix.lower()

        supported_formats = {
            ".docx": self._parse_docx,
            ".doc": self._parse_doc,
            ".pdf": self._parse_pdf,
            ".xlsx": self._parse_xlsx,
            ".xls": self._parse_xls,
            ".wps": self._parse_doc,
        }

        if ext not in supported_formats:
            return None

        try:
            content, paragraphs, tables = supported_formats[ext](file_path)

            if not content.strip():
                return None

            doc_id = self._generate_doc_id(str(file_path))
            relative_path = file_path.relative_to(self.base_path)
            parts = relative_path.parts

            doc_category = parts[2] if len(parts) > 2 else "未知"
            year = self._extract_year(parts[1]) if len(parts) > 1 else "未知"
            project_name = self._extract_project_name(file_path.stem)

            doc = AuditDocument(
                doc_id=doc_id,
                file_path=str(file_path),
                file_type=ext[1:],
                doc_category=doc_category,
                year=year,
                project_name=project_name,
                content=content,
                paragraphs=paragraphs,
                tables=tables,
                metadata={
                    "file_size": file_path.stat().st_size,
                    "modified_time": datetime.fromtimestamp(file_path.stat().st_mtime).isoformat(),
                },
            )

            return doc

        except Exception as e:
            logger.error(f"解析文件失败 {file_path}: {e}")
            return None

    def _parse_docx(self, file_path: Path) -> Tuple[str, List[str], List]:
        """解析DOCX文件"""
        doc = Document(str(file_path))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        content = "\n".join(paragraphs)

        tables = []
        for table in doc.tables:
            table_data = [[cell.text for cell in row.cells] for row in table.rows]
            tables.append(table_data)

        return content, paragraphs, tables

    def _parse_doc(self, file_path: Path) -> Tuple[str, List[str], List]:
        """解析DOC文件（使用python-docx尝试）"""
        try:
            return self._parse_docx(file_path)
        except Exception:
            return "", [], []

    def _parse_pdf(self, file_path: Path) -> Tuple[str, List[str], List]:
        """解析PDF文件"""
        reader = PdfReader(str(file_path))
        paragraphs = []
        for page in reader.pages:
            text = page.extract_text()
            if text:
                paragraphs.append(text)
        content = "\n".join(paragraphs)
        return content, paragraphs, []

    def _parse_xlsx(self, file_path: Path) -> Tuple[str, List[str], List]:
        """解析XLSX文件"""
        df_dict = pd.read_excel(file_path, sheet_name=None)
        paragraphs = []
        tables = []

        for sheet_name, df in df_dict.items():
            text = df.to_string()
            paragraphs.append(f"[工作表: {sheet_name}]\n{text}")
            tables.append(df.values.tolist())

        content = "\n".join(paragraphs)
        return content, paragraphs, tables

    def _parse_xls(self, file_path: Path) -> Tuple[str, List[str], List]:
        """解析XLS文件"""
        return self._parse_xlsx(file_path)

    def _generate_doc_id(self, file_path: str) -> str:
        """生成文档ID"""
        return hashlib.md5(file_path.encode()).hexdigest()[:16]

    def _extract_year(self, folder_name: str) -> str:
        """从文件夹名称提取年份"""
        match = re.search(r"(\d{4})", folder_name)
        return match.group(1) if match else "未知"

    def _extract_project_name(self, file_stem: str) -> str:
        """从文件名提取项目名称"""
        name = re.sub(r"^\d+[+]*", "", file_stem)
        name = re.sub(r"[（(].*?[）)]", "", name)
        name = re.sub(r"审计报告|征求意见稿|通知书|决定书|移送处理书", "", name)
        return name.strip()[:50] if name.strip() else "未知项目"

    def extract_issues_from_documents(self) -> List[AuditIssue]:
        """从文档中提取审计问题"""
        logger.info("开始从文档中提取审计问题...")

        for doc in self.documents:
            doc_issues = self._extract_issues_from_doc(doc)
            self.issues.extend(doc_issues)

        logger.info(f"共提取 {len(self.issues)} 个潜在问题")
        return self.issues

    def _extract_issues_from_doc(self, doc: AuditDocument) -> List[AuditIssue]:
        """从单个文档提取问题"""
        issues = []

        for para_idx, para in enumerate(doc.paragraphs):
            if len(para) < 10:
                continue

            for category, patterns in self.ISSUE_PATTERNS.items():
                for pattern in patterns:
                    matches = re.finditer(pattern, para)
                    for match in matches:
                        if self._is_negative_context(para, match.start()):
                            continue

                        issue = self._create_issue(
                            doc=doc,
                            category=category,
                            description=para,
                            match_text=match.group(),
                            start_pos=match.start(),
                        )
                        if issue:
                            issues.append(issue)

        return issues

    def _is_negative_context(self, text: str, pos: int) -> bool:
        """检查是否为否定上下文"""
        context_start = max(0, pos - 20)
        context = text[context_start:pos]

        for neg_word in self.NEGATIVE_KEYWORDS:
            if neg_word in context:
                return True
        return False

    def _create_issue(
        self, doc: AuditDocument, category: str, description: str, match_text: str, start_pos: int
    ) -> Optional[AuditIssue]:
        """创建审计问题对象"""
        issue_id = hashlib.md5(f"{doc.doc_id}_{description}_{match_text}".encode()).hexdigest()[:16]

        context_start = max(0, start_pos - 100)
        context_end = min(len(description), start_pos + len(match_text) + 200)
        context = description[context_start:context_end]

        severity = self._determine_severity(description)
        amount, amount_text = self._extract_amount(description)
        responsible_unit = self._extract_responsible_unit(description)

        issue = AuditIssue(
            issue_id=issue_id,
            doc_id=doc.doc_id,
            category=category,
            sub_category=self._determine_sub_category(category, description),
            description=description[:500],
            evidence=context,
            severity=severity,
            amount=amount,
            amount_text=amount_text,
            responsible_unit=responsible_unit,
            context=context,
            confidence=0.5,
            is_labeled=False,
        )

        return issue

    def _determine_severity(self, text: str) -> str:
        """确定问题严重程度"""
        for severity, keywords in self.SEVERITY_KEYWORDS.items():
            for keyword in keywords:
                if keyword in text:
                    return severity
        return "一般"

    def _determine_sub_category(self, category: str, text: str) -> str:
        """确定问题子类别"""
        sub_categories = {
            "财务违规": ["虚列支出", "套取资金", "挪用资金", "违规报销", "超标准支出"],
            "程序违规": ["招标违规", "分包违规", "审批违规", "合同违规"],
            "管理问题": ["管理缺失", "监管不力", "制度缺陷", "内控问题"],
            "资金问题": ["资金闲置", "资金沉淀", "超付工程款", "拖欠工程款"],
            "质量问题": ["工程质量", "材料问题", "验收问题"],
        }

        if category in sub_categories:
            for sub_cat in sub_categories[category]:
                if sub_cat in text:
                    return sub_cat

        return category

    def _extract_amount(self, text: str) -> Tuple[Optional[float], Optional[str]]:
        """提取金额"""
        patterns = [
            r"(\d+(?:\.\d+)?)\s*(万元|元|亿)",
            r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(万元|元|亿)",
        ]

        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                amount_str = match.group(1).replace(",", "")
                unit = match.group(2)
                try:
                    amount = float(amount_str)
                    if unit == "万元":
                        amount *= 10000
                    elif unit == "亿":
                        amount *= 100000000
                    return amount, match.group(0)
                except (ValueError, AttributeError):
                    pass

        return None, None

    def _extract_responsible_unit(self, text: str) -> Optional[str]:
        """提取责任单位"""
        patterns = [
            r"([^\s,，。；;]+?(?:公司|单位|部门|项目|中心|局|院|校))",
        ]

        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return match.group(1)[:50]

        return None

    def save_dataset(self, format: str = "json"):
        """保存数据集"""
        self.output_path.mkdir(parents=True, exist_ok=True)

        if format == "json":
            self._save_as_json()
        elif format == "csv":
            self._save_as_csv()
        else:
            self._save_as_json()
            self._save_as_csv()

        logger.info(f"数据集已保存到: {self.output_path}")

    def _save_as_json(self):
        """保存为JSON格式"""
        data = {
            "documents": [doc.to_dict() for doc in self.documents],
            "issues": [issue.to_dict() for issue in self.issues],
            "stats": dict(self.stats),
            "created_at": datetime.now().isoformat(),
        }

        with open(self.output_path / "audit_dataset.json", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def _save_as_csv(self):
        """保存为CSV格式"""
        if self.documents:
            docs_df = pd.DataFrame([doc.to_dict() for doc in self.documents])
            docs_df.to_csv(self.output_path / "documents.csv", index=False, encoding="utf-8-sig")

        if self.issues:
            issues_df = pd.DataFrame([issue.to_dict() for issue in self.issues])
            issues_df.to_csv(self.output_path / "issues.csv", index=False, encoding="utf-8-sig")

    def _save_stats(self):
        """保存统计信息"""
        stats_path = self.output_path / "collection_stats.json"
        with open(stats_path, "w", encoding="utf-8") as f:
            json.dump(dict(self.stats), f, ensure_ascii=False, indent=2)

    def get_dataset_summary(self) -> Dict[str, Any]:
        """获取数据集摘要"""
        return {
            "total_documents": len(self.documents),
            "total_issues": len(self.issues),
            "file_types": dict(self.stats),
            "categories": dict(Counter([i.category for i in self.issues])),
            "severities": dict(Counter([i.severity for i in self.issues])),
            "years": dict(Counter([d.year for d in self.documents])),
        }


from collections import Counter


def collect_audit_data(
    base_path: str, output_path: str = None
) -> Tuple[List[AuditDocument], List[AuditIssue]]:
    """便捷函数：收集审计数据"""
    collector = AuditDataCollector(base_path, output_path)
    documents = collector.collect_all_documents()
    issues = collector.extract_issues_from_documents()
    collector.save_dataset()

    return documents, issues


if __name__ == "__main__":
    base_path = Path(__file__).parent.parent.parent.parent
    documents, issues = collect_audit_data(str(base_path))

    logger.info(f"\n数据收集完成!")
    logger.info(f"文档数量: {len(documents)}")
    logger.info(f"问题数量: {len(issues)}")
