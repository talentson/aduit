import json
import logging
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

logger = logging.getLogger("data_collection.classifier")


class DataClassifier:
    """数据分类器"""

    def __init__(self):
        # 预定义的分类规则
        self.classification_rules = {
            "financial": {
                "keywords": ["财务", "资金", "预算", "支出", "收入", "报销", "发票", "审计", "会计", "出纳"],
                "patterns": [r"\d+\.?\d*元", r"\d+\.?\d*万元", r"预算.*\d+", r"支出.*\d+", r"收入.*\d+"]
            },
            "contract": {
                "keywords": ["合同", "协议", "条款", "签署", "盖章", "甲方", "乙方", "丙方"],
                "patterns": [r"合同.*编号", r"协议.*编号", r"签署日期", r"生效日期"]
            },
            "project": {
                "keywords": ["项目", "工程", "建设", "施工", "招标", "投标", "中标", "监理", "设计"],
                "patterns": [r"项目.*名称", r"工程.*名称", r"招标.*编号", r"中标.*单位"]
            },
            "regulation": {
                "keywords": ["规定", "办法", "条例", "准则", "规范", "标准", "制度", "政策"],
                "patterns": [r".*规定", r".*办法", r".*条例", r".*准则"]
            },
            "report": {
                "keywords": ["报告", "总结", "汇报", "分析", "评估", "审计报告", "财务报告"],
                "patterns": [r".*报告", r".*总结", r".*汇报"]
            },
            "personnel": {
                "keywords": ["人事", "人员", "招聘", "培训", "考核", "薪资", "福利", "离职"],
                "patterns": [r"人事.*管理", r"人员.*名单", r"薪资.*表"]
            },
            "asset": {
                "keywords": ["资产", "设备", "固定资产", "库存", "物资", "采购", "入库", "出库"],
                "patterns": [r"固定资产.*清单", r"设备.*清单", r"库存.*表"]
            },
            "meeting": {
                "keywords": ["会议", "纪要", "讨论", "决议", "会议记录"],
                "patterns": [r"会议.*纪要", r"会议.*记录", r"讨论.*内容"]
            }
        }

        # 预定义的标记规则
        self.tagging_rules = {
            "urgent": {
                "keywords": ["紧急", "加急", "立即", "马上", "限期"],
                "patterns": [r"紧急.*", r"限期.*天"]
            },
            "important": {
                "keywords": ["重要", "关键", "核心", "重点"],
                "patterns": [r"重要.*", r"重点.*"]
            },
            "confidential": {
                "keywords": ["机密", "保密", "内部", "非公开"],
                "patterns": [r"机密.*", r"保密.*"]
            },
            "pending": {
                "keywords": ["待处理", "待审核", "待审批", "待确认"],
                "patterns": [r"待.*"]
            },
            "completed": {
                "keywords": ["已完成", "已处理", "已审核", "已审批"],
                "patterns": [r"已.*"]
            }
        }

    def classify(self, data: Any, data_type: str = "general") -> Dict[str, Any]:
        """对数据进行分类"""
        try:
            logger.info(f"开始对数据进行分类，类型: {data_type}")
            start_time = datetime.now()

            # 提取文本内容
            text = self._extract_text(data, data_type)
            
            # 执行分类
            categories = self._perform_classification(text)
            
            # 执行标记
            tags = self._perform_tagging(text)

            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()

            logger.info(f"数据分类完成，耗时: {duration:.2f}秒")

            return {
                "success": True,
                "categories": categories,
                "tags": tags,
                "duration": duration,
                "timestamp": end_time.isoformat(),
            }

        except Exception as e:
            logger.error(f"数据分类失败: {str(e)}")
            return {"success": False, "error": str(e), "timestamp": datetime.now().isoformat()}

    def _extract_text(self, data: Any, data_type: str) -> str:
        """从数据中提取文本"""
        text = ""

        if data_type == "document":
            # 从文档数据中提取文本
            if isinstance(data, dict) and "parsed_data" in data:
                parsed_data = data["parsed_data"]
                if isinstance(parsed_data, dict):
                    if "texts" in parsed_data:
                        for item in parsed_data["texts"]:
                            if isinstance(item, dict) and "text" in item:
                                text += item["text"] + " "
                    elif "documents" in parsed_data:
                        for doc in parsed_data["documents"]:
                            if isinstance(doc, dict) and "content" in doc:
                                text += doc["content"] + " "
        elif data_type == "web":
            # 从网络数据中提取文本
            if isinstance(data, dict) and "data" in data:
                web_data = data["data"]
                if isinstance(web_data, dict):
                    if "content" in web_data:
                        text = web_data["content"]
                    if "title" in web_data:
                        text = web_data["title"] + " " + text
        elif data_type == "erp":
            # 从ERP数据中提取文本
            if isinstance(data, dict) and "financial_data" in data:
                financial_data = data["financial_data"]
                if isinstance(financial_data, dict):
                    text = json.dumps(financial_data, ensure_ascii=False)
        elif data_type == "database":
            # 从数据库数据中提取文本
            if isinstance(data, dict) and "data" in data:
                db_data = data["data"]
                if isinstance(db_data, list):
                    for item in db_data:
                        text += json.dumps(item, ensure_ascii=False) + " "
        elif data_type == "audit_official":
            # 从审计官方数据中提取文本
            if isinstance(data, dict) and "data" in data:
                audit_data = data["data"]
                if isinstance(audit_data, dict) and "items" in audit_data:
                    for item in audit_data["items"]:
                        if isinstance(item, dict):
                            if "title" in item:
                                text += item["title"] + " "
                            if "content" in item:
                                text += item["content"] + " "
        else:
            # 通用数据提取
            if isinstance(data, dict):
                text = json.dumps(data, ensure_ascii=False)
            elif isinstance(data, list):
                text = json.dumps(data, ensure_ascii=False)
            else:
                text = str(data)

        return text

    def _perform_classification(self, text: str) -> List[Dict[str, Any]]:
        """执行分类"""
        categories = []

        for category, rules in self.classification_rules.items():
            score = 0
            matched_keywords = []
            matched_patterns = []

            # 检查关键词
            for keyword in rules.get("keywords", []):
                if keyword in text:
                    score += 2
                    matched_keywords.append(keyword)

            # 检查模式
            import re
            for pattern in rules.get("patterns", []):
                if re.search(pattern, text):
                    score += 3
                    matched_patterns.append(pattern)

            # 如果得分超过阈值，添加到分类结果
            if score >= 5:
                categories.append({
                    "category": category,
                    "score": score,
                    "matched_keywords": matched_keywords,
                    "matched_patterns": matched_patterns
                })

        # 按得分排序
        categories.sort(key=lambda x: x["score"], reverse=True)

        return categories

    def _perform_tagging(self, text: str) -> List[Dict[str, Any]]:
        """执行标记"""
        tags = []

        for tag, rules in self.tagging_rules.items():
            score = 0
            matched_keywords = []
            matched_patterns = []

            # 检查关键词
            for keyword in rules.get("keywords", []):
                if keyword in text:
                    score += 2
                    matched_keywords.append(keyword)

            # 检查模式
            import re
            for pattern in rules.get("patterns", []):
                if re.search(pattern, text):
                    score += 3
                    matched_patterns.append(pattern)

            # 如果得分超过阈值，添加到标记结果
            if score >= 3:
                tags.append({
                    "tag": tag,
                    "score": score,
                    "matched_keywords": matched_keywords,
                    "matched_patterns": matched_patterns
                })

        # 按得分排序
        tags.sort(key=lambda x: x["score"], reverse=True)

        return tags

    def add_classification_rule(self, category: str, keywords: List[str], patterns: List[str]):
        """添加分类规则"""
        self.classification_rules[category] = {
            "keywords": keywords,
            "patterns": patterns
        }
        logger.info(f"添加分类规则: {category}")

    def add_tagging_rule(self, tag: str, keywords: List[str], patterns: List[str]):
        """添加标记规则"""
        self.tagging_rules[tag] = {
            "keywords": keywords,
            "patterns": patterns
        }
        logger.info(f"添加标记规则: {tag}")

    def get_categories(self) -> List[str]:
        """获取所有分类"""
        return list(self.classification_rules.keys())

    def get_tags(self) -> List[str]:
        """获取所有标记"""
        return list(self.tagging_rules.keys())
