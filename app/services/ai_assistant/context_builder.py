"""
上下文构建逻辑
审计文档解析、规则匹配、分析上下文组装
"""

import re
from typing import Any, Dict, List

from app.core.logger import logger
from app.services.ai_assistant.constants import (
    DATE_PATTERN,
    MONEY_PATTERN,
    SEARCH_KEYWORDS,
)
from app.services.audit_rules_database import audit_rules_database as rules_db


class ContextBuilderMixin:
    """上下文构建 Mixin - 审计文档信息提取、规则匹配、上下文组装"""

    def _extract_key_info(self, parsed_data: Dict) -> Dict[str, Any]:
        info = {
            "texts": [], "tables": [], "financial_data": [],
            "persons": [], "organizations": [],
            "money_amounts": [], "dates": [],
        }

        for doc in parsed_data.get("documents", []):
            text = doc.get("content", "")
            if text:
                info["texts"].append(text[:8000])

        for table in parsed_data.get("tables", []):
            table_info = {
                "headers": table.get("headers", table.get("data", [])[0] if table.get("data") else []),
                "rows": table.get("rows", table.get("data", [])[1:] if table.get("data") else [])[:100],
                "source": table.get("sheet_name", table.get("page", "unknown")),
            }
            info["tables"].append(table_info)

        for text in info["texts"]:
            matches = re.findall(MONEY_PATTERN, text)
            for amount, unit in matches:
                info["money_amounts"].append({"amount": amount, "unit": unit})

        for text in info["texts"]:
            matches = re.findall(DATE_PATTERN, text)
            info["dates"].extend(matches)

        return info

    def _match_rules(self, extracted_info: Dict) -> List[Dict]:
        matched = []
        all_text = " ".join(extracted_info.get("texts", []))

        for keyword in SEARCH_KEYWORDS:
            if keyword in all_text:
                rules = self.rules_db.search_rules(keyword)[:8]
                matched.extend(rules)

        seen = set()
        unique_matched = []
        for rule in matched:
            rule_id = rule.get("id", rule.get("name", ""))
            if rule_id not in seen:
                seen.add(rule_id)
                unique_matched.append(rule)

        return unique_matched[:30]

    def _build_analysis_context(self, extracted_info: Dict, matched_rules: List[Dict]) -> str:
        context_parts = []

        if matched_rules:
            context_parts.append("## 可能适用的审计规则")
            for rule in matched_rules[:15]:
                context_parts.append(f"- {rule.get('name', '')}: {rule.get('description', '')[:300]}")

        if extracted_info.get("texts"):
            context_parts.append("\n## 审计资料内容摘要")
            for i, text in enumerate(extracted_info["texts"][:5], 1):
                context_parts.append(f"\n【文档{i}】\n{text[:2000]}")

        if extracted_info.get("tables"):
            context_parts.append("\n## 表格数据")
            for i, table in enumerate(extracted_info["tables"][:5], 1):
                context_parts.append(f"\n【表格{i}】(来源: {table.get('source', 'unknown')})")
                if table.get("headers"):
                    context_parts.append(f"表头: {', '.join(table['headers'])}")
                if table.get("rows"):
                    for row in table["rows"][:10]:
                        context_parts.append(f"数据行: {row}")

        if extracted_info.get("money_amounts"):
            context_parts.append("\n## 金额信息")
            for amt in extracted_info["money_amounts"][:20]:
                context_parts.append(f"- {amt['amount']}{amt['unit']}")

        return "\n".join(context_parts)

    def _extract_info_from_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        info = {
            "texts": [], "tables": [], "financial_data": [],
            "persons": data.get("persons", []),
            "organizations": data.get("organizations", []),
            "money_amounts": [], "dates": data.get("dates", []),
        }

        if "texts" in data:
            info["texts"] = data["texts"][:50] if isinstance(data["texts"], list) else [str(data["texts"])][:50]
        elif "content" in data:
            info["texts"] = [str(data["content"])]

        if "tables" in data:
            for table in data["tables"][:20]:
                if isinstance(table, dict):
                    info["tables"].append(table)
                elif isinstance(table, list):
                    info["tables"].append({"headers": table[0] if table else [], "rows": table[1:] if len(table) > 1 else []})

        if "financial_data" in data:
            info["financial_data"] = data["financial_data"][:100] if isinstance(data["financial_data"], list) else []

        for text in info["texts"]:
            matches = re.findall(MONEY_PATTERN, str(text))
            for amount, unit in matches:
                info["money_amounts"].append({"amount": amount, "unit": unit})

        return info
