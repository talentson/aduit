import json
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.core.logger import logger
from app.services.document_parser_optimized import create_parser
from app.services.llm import llm_manager
import logging
logger = logging.getLogger(__name__)


class EvidenceExtractor:
    """证据提取�?- 自动提取相关证据"""

    CONTEXT_WINDOW = 200

    def extract_evidence(self, text: str, keyword: str, context_size: int = None) -> Dict[str, Any]:
        """提取关键词相关的证据上下�?""
        context_size = context_size or self.CONTEXT_WINDOW
        evidence = {"keyword": keyword, "contexts": [], "positions": [], "count": 0}

        text_lower = text.lower()
        keyword_lower = keyword.lower()

        start = 0
        while True:
            pos = text_lower.find(keyword_lower, start)
            if pos == -1:
                break

            context_start = max(0, pos - context_size)
            context_end = min(len(text), pos + len(keyword) + context_size)

            context = text[context_start:context_end]

            evidence["contexts"].append(
                {
                    "text": context,
                    "position": pos,
                    "highlight_start": pos - context_start,
                    "highlight_end": pos - context_start + len(keyword),
                }
            )
            evidence["positions"].append(pos)
            evidence["count"] += 1

            start = pos + len(keyword)

        return evidence

    def extract_amounts(self, text: str) -> List[Dict[str, Any]]:
        """提取金额信息"""
        patterns = [
            r"(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(万元|元|�?",
            r"(¥|�?\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)",
            r"人民币\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(万元|元|�??",
        ]

        amounts = []
        for pattern in patterns:
            for match in re.finditer(pattern, text):
                amount_str = match.group(1).replace(",", "")
                try:
                    amount = float(amount_str)
                    if "�? in match.group(0):
                        amount *= 10000
                    elif "�? in match.group(0):
                        amount *= 100000000

                    amounts.append(
                        {
                            "original": match.group(0),
                            "amount": amount,
                            "position": match.start(),
                            "context": text[max(0, match.start() - 50) : match.end() + 50],
                        }
                    )
                except ValueError as exc:
                    logger.warning(f"[audit.evidence_extractor] Silent ValueError: {exc}", exc_info=True)
                    continue

        return amounts

    def extract_dates(self, text: str) -> List[Dict[str, Any]]:
        """提取日期信息"""
        patterns = [
            r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*�?",
            r"(\d{4})[年\-/](\d{1,2})[月\-/](\d{1,2})",
            r"(\d{1,2})\s*月\s*(\d{1,2})\s*�?,
        ]

        dates = []
        for pattern in patterns:
            for match in re.finditer(pattern, text):
                dates.append(
                    {
                        "original": match.group(0),
                        "position": match.start(),
                        "context": text[max(0, match.start() - 30) : match.end() + 30],
                    }
                )

        return dates


class AuditEvidenceExtractor:
    """审计取证单提取器 - 从文档和表格中提取核心内容形成审计取证单"""

    def __init__(self):
        self.parser = create_parser(enable_ocr=True)

    def extract_evidence(
        self, file_paths: List[str], project_name: str, audit_target: str, audit_period: str
    ) -> Dict[str, Any]:
        """从上传文档中提取审计证据"""

        logger.info(f"开始提取审计证�? {project_name}, 文件�? {len(file_paths)}")

        parsed_data = self.parser.parse_files(file_paths)

        evidence_data = {
            "project_info": {
                "project_name": project_name,
                "audit_target": audit_target,
                "audit_period": audit_period,
                "extraction_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            },
            "financial_data": [],
            "transactions": [],
            "contracts": [],
            "budget_data": [],
            "key_events": [],
            "issues_suspected": [],
            "evidence_summary": "",
        }

        self._extract_financial_data(parsed_data, evidence_data)
        self._extract_transactions(parsed_data, evidence_data)
        self._extract_contracts(parsed_data, evidence_data)
        self._extract_budget_data(parsed_data, evidence_data)
        self._extract_key_events(parsed_data, evidence_data)

        evidence_data["evidence_summary"] = self._generate_evidence_summary(evidence_data)

        return evidence_data

    def _extract_financial_data(self, parsed_data: Dict, evidence_data: Dict):
        """提取财务数据"""
        financial_patterns = [
            (r"收入[�?\s]*(\d+[,�?\d]*[万亿元]?)", "收入"),
            (r"支出[�?\s]*(\d+[,�?\d]*[万亿元]?)", "支出"),
            (r"利润[�?\s]*(\d+[,�?\d]*[万亿元]?)", "利润"),
            (r"资产[�?\s]*(\d+[,�?\d]*[万亿元]?)", "资产"),
            (r"负债[�?\s]*(\d+[,�?\d]*[万亿元]?)", "负�?),
            (r"净资产[�?\s]*(\d+[,�?\d]*[万亿元]?)", "净资产"),
            (r"预算[�?\s]*(\d+[,�?\d]*[万亿元]?)", "预算"),
            (r"决算[�?\s]*(\d+[,�?\d]*[万亿元]?)", "决算"),
        ]

        for doc in parsed_data.get("documents", []):
            text = doc.get("text", "")
            for pattern, data_type in financial_patterns:
                matches = re.findall(pattern, text)
                for match in matches:
                    evidence_data["financial_data"].append(
                        {
                            "type": data_type,
                            "value": match,
                            "source": doc.get("filename", "unknown"),
                            "extracted_at": datetime.now().isoformat(),
                        }
                    )

        for table in parsed_data.get("tables", []):
            headers = table.get("headers", [])
            rows = table.get("rows", [])

            for row in rows:
                row_text = " ".join(str(v) for v in row.values() if v)
                for pattern, data_type in financial_patterns:
                    if re.search(pattern, row_text):
                        evidence_data["financial_data"].append(
                            {
                                "type": data_type,
                                "value": row_text,
                                "source": table.get("filename", "unknown"),
                                "table_data": row,
                                "extracted_at": datetime.now().isoformat(),
                            }
                        )

    def _extract_transactions(self, parsed_data: Dict, evidence_data: Dict):
        """提取交易记录"""
        transaction_patterns = [
            r"(\d{4}[-/年]\d{1,2}[-/月]\d{1,2}[日]?)\s*[,，]\s*([^,，]+?)\s*[,，]\s*(\d+[,�?\d]*[元]?)",
            r"支付[了]?\s*(\d+[,�?\d]*[元]?)\s*给\s*([^\s]{2,20})",
            r"收到[了]?\s*(\d+[,�?\d]*[元]?)\s*来自\s*([^\s]{2,20})",
            r"转账[了]?\s*(\d+[,�?\d]*[元]?)\s*[,，]\s*([^\s]{2,20})",
        ]

        for doc in parsed_data.get("documents", []):
            text = doc.get("text", "")
            for pattern in transaction_patterns:
                matches = re.findall(pattern, text)
                for match in matches:
                    evidence_data["transactions"].append(
                        {
                            "date": match[0] if len(match) > 0 else "",
                            "description": match[1] if len(match) > 1 else "",
                            "amount": match[2] if len(match) > 2 else "",
                            "source": doc.get("filename", "unknown"),
                        }
                    )

        for table in parsed_data.get("tables", []):
            headers = table.get("headers", [])
            rows = table.get("rows", [])

            date_col = self._find_column(headers, ["日期", "时间", "transaction_date", "date"])
            amount_col = self._find_column(headers, ["金额", "数额", "amount", "money"])
            desc_col = self._find_column(headers, ["摘要", "说明", "description", "desc", "事项"])

            if date_col or amount_col:
                for row in rows:
                    transaction = {"source": table.get("filename", "unknown")}
                    if date_col and date_col in row:
                        transaction["date"] = row[date_col]
                    if amount_col and amount_col in row:
                        transaction["amount"] = row[amount_col]
                    if desc_col and desc_col in row:
                        transaction["description"] = row[desc_col]

                    if transaction.get("date") or transaction.get("amount"):
                        evidence_data["transactions"].append(transaction)

    def _extract_contracts(self, parsed_data: Dict, evidence_data: Dict):
        """提取合同信息"""
        contract_patterns = [
            r"合同[名称]?[�?\s]*([^\n]{2,50})",
            r"合同号[码]?[�?\s]*([A-Z0-9]{5,30})",
            r"签订日期[�?\s]*(\d{4}[-/年]\d{1,2}[-/月]\d{1,2}[日]?)",
            r"甲方[�?\s]*([^\n]{2,30})",
            r"乙方[�?\s]*([^\n]{2,30})",
            r"合同金额[�?\s]*(\d+[,�?\d]*[万亿元]?)",
        ]

        for doc in parsed_data.get("documents", []):
            text = doc.get("text", "")
            contract = {"source": doc.get("filename", "unknown")}

            for pattern in contract_patterns:
                match = re.search(pattern, text)
                if match:
                    key = (
                        pattern.split("[")[1]
                        .split("]")[0]
                        .replace("名称", "name")
                        .replace("�?, "id")
                        .replace("日期", "date")
                        .replace("金额", "amount")
                    )
                    contract[key] = match.group(1)

            if len(contract) > 1:
                evidence_data["contracts"].append(contract)

    def _extract_budget_data(self, parsed_data: Dict, evidence_data: Dict):
        """提取预算数据"""
        for table in parsed_data.get("tables", []):
            headers = [h.lower() for h in table.get("headers", [])]

            if any("预算" in h or "budget" in h for h in headers):
                rows = table.get("rows", [])
                for row in rows:
                    budget_item = {"source": table.get("filename", "unknown"), "data": row}
                    evidence_data["budget_data"].append(budget_item)

    def _extract_key_events(self, parsed_data: Dict, evidence_data: Dict):
        """提取关键事件"""
        event_keywords = [
            "违规",
            "违法",
            "违反",
            "处罚",
            "处分",
            "问责",
            "追责",
            "挪用",
            "套取",
            "骗取",
            "截留",
            "侵占",
            "贪污",
            "受贿",
            "招标",
            "投标",
            "中标",
            "采购",
            "签订",
            "变更",
            "终止",
        ]

        for doc in parsed_data.get("documents", []):
            text = doc.get("text", "")
            for keyword in event_keywords:
                if keyword in text:
                    pos = text.find(keyword)
                    context = text[max(0, pos - 50) : min(len(text), pos + 100)]
                    evidence_data["key_events"].append(
                        {
                            "keyword": keyword,
                            "context": context,
                            "source": doc.get("filename", "unknown"),
                        }
                    )

    def _find_column(self, headers: List[str], candidates: List[str]) -> Optional[str]:
        """查找匹配的列�?""
        for candidate in candidates:
            for header in headers:
                if candidate.lower() in header.lower():
                    return header
        return None

    def _generate_evidence_summary(self, evidence_data: Dict) -> str:
        """生成证据摘要"""
        summary_parts = []

        if evidence_data.get("financial_data"):
            summary_parts.append(f"发现财务数据 {len(evidence_data['financial_data'])} �?)

        if evidence_data.get("transactions"):
            summary_parts.append(f"发现交易记录 {len(evidence_data['transactions'])} �?)

        if evidence_data.get("contracts"):
            summary_parts.append(f"发现合同 {len(evidence_data['contracts'])} �?)

        if evidence_data.get("budget_data"):
            summary_parts.append(f"发现预算数据 {len(evidence_data['budget_data'])} �?)

        if evidence_data.get("key_events"):
            summary_parts.append(f"发现关键事件 {len(evidence_data['key_events'])} �?)

        return "; ".join(summary_parts) if summary_parts else "未发现明显异常数�?

    def generate_evidence_document(self, evidence_data: Dict, document_type: str = "取证�?) -> str:
        """生成审计取证单文�?""

        project_info = evidence_data.get("project_info", {})

        prompt = f"""请根据以下审计证据数据，生成一份规范的审计{document_type}�?

## 项目信息
- 审计项目：{project_info.get('project_name', '')}
- 被审计单位：{project_info.get('audit_target', '')}
- 审计期间：{project_info.get('audit_period', '')}

## 提取的审计证�?

### 财务数据
{json.dumps(evidence_data.get('financial_data', [])[:10], ensure_ascii=False, indent=2)}

### 交易记录
{json.dumps(evidence_data.get('transactions', [])[:10], ensure_ascii=False, indent=2)}

### 合同信息
{json.dumps(evidence_data.get('contracts', [])[:5], ensure_ascii=False, indent=2)}

### 关键事件
{json.dumps(evidence_data.get('key_events', [])[:10], ensure_ascii=False, indent=2)}

请生成完整的审计取证单，包括�?
1. 取证单编号（自动生成：QS-年月�?序号�?
2. 审计项目名称
3. 被审计单�?
4. 审计期间
5. 取证事项
6. 审计证据（详细列出提取的数据�?
7. 审计人员签字
8. 被审计单位签�?

输出格式：完整的Word文档内容（文本格式）
"""

        try:
            result = llm_manager.generate(
                model="ollama", prompt=prompt, temperature=0.3, max_tokens=3000
            )
            return result
        except Exception as e:
            logger.error(f"生成取证单失�? {str(e)}")
            return self._generate_evidence_document_fallback(evidence_data)

    def _generate_evidence_document_fallback(self, evidence_data: Dict) -> str:
        """生成取证单（备用方法�?""
        project_info = evidence_data.get("project_info", {})

        doc = f"""
审计取证�?

编号：QS-{datetime.now().strftime('%Y%m%d')}-001

一、项目信�?
审计项目：{project_info.get('project_name', '')}
被审计单位：{project_info.get('audit_target', '')}
审计期间：{project_info.get('audit_period', '')}

二、审计证据汇�?

"""

        if evidence_data.get("financial_data"):
            doc += "1. 财务数据\n"
            for i, data in enumerate(evidence_data["financial_data"][:10], 1):
                doc += f"   {i}. {data.get('type', '')}: {data.get('value', '')}\n"
            doc += "\n"

        if evidence_data.get("transactions"):
            doc += "2. 交易记录\n"
            for i, trans in enumerate(evidence_data["transactions"][:10], 1):
                doc += f"   {i}. {trans.get('date', '')} {trans.get('description', '')} {trans.get('amount', '')}\n"
            doc += "\n"

        if evidence_data.get("contracts"):
            doc += "3. 合同信息\n"
            for i, contract in enumerate(evidence_data["contracts"][:5], 1):
                doc += f"   {i}. {contract.get('name', '合同')}: {contract.get('amount', '')}\n"
            doc += "\n"

        doc += f"""
三、证据来�?
{evidence_data.get('evidence_summary', '')}

四、审计人员：                    日期�?

五、被审计单位负责人：            日期�?
"""

        return doc


def create_evidence_extractor() -> AuditEvidenceExtractor:
    """创建审计证据提取器实�?""
    return AuditEvidenceExtractor()


audit_evidence_extractor = AuditEvidenceExtractor()
