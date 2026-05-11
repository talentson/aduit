import json
import os
import re
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
import schedule
from bs4 import BeautifulSoup

from app.core.logger import logger
from app.knowledge.base import knowledge_manager
from app.services.knowledge_importer import KnowledgeImporter


class ActiveLearningModule:
    """主动学习模块"""

    def __init__(self):
        self.importer = KnowledgeImporter()
        self.learning_running = False
        self.local_docs_directory = os.path.join(os.path.dirname(__file__), "../../", "audit_docs")
        self.web_resources = [
            "http://www.audit.gov.cn",  # 审计署官网
            "http://www.mof.gov.cn",  # 财政部官网
            "http://www.sasac.gov.cn",  # 国资委官网
            "http://www.stats.gov.cn",  # 国家统计局官网
        ]
        self.verified_sources = [
            "audit.gov.cn",
            "mof.gov.cn",
            "sasac.gov.cn",
            "stats.gov.cn",
            "gov.cn",
        ]
        self.setup_schedule()

    def setup_schedule(self):
        """设置学习执行计划"""
        # 每小时检查一次是否需要执行
        schedule.every().hour.do(self.check_and_execute_learning)

    def check_and_execute_learning(self):
        """检查并执行学习任务"""
        # 检查是否是月中或月末
        today = datetime.now()
        if today.day in [15, 30, 31]:
            # 检查是否在24:00-05:00之间
            if 0 <= today.hour < 5:
                # 执行学习任务
                self.start_learning()

    def schedule_month_end_learning(self):
        """调度月学习任务"""
        # 检查是否是月中或月末
        today = datetime.now()
        if today.day in [15, 30, 31]:
            # 在24:00-05:00之间执行
            threading.Timer(60, self.start_learning).start()

    def start_learning(self):
        """开始学习任务"""
        if self.learning_running:
            return

        self.learning_running = True
        try:
            logger.info(f"开始执行主动学习任务")

            # 1. 本地文档学习
            self.learn_from_local_docs()

            # 2. 网络资源获取
            self.learn_from_web_resources()

            # 3. 知识整合
            self.integrate_knowledge()

            logger.info(f"主动学习任务执行完成")
        except Exception as e:
            logger.error(f"学习任务执行失败: {e}")
        finally:
            self.learning_running = False

    def learn_from_local_docs(self):
        """从本地文档学习"""
        logger.info(f"开始扫描本地文档")

        # 确保文档目录存在
        os.makedirs(self.local_docs_directory, exist_ok=True)

        # 扫描本地文档
        files = self.importer.scan_local_files(self.local_docs_directory)
        logger.info(f"发现 {len(files)} 个本地文档")

        # 导入文档
        for file_info in files:
            try:
                result = self.importer.import_file(file_info["path"])
                if result.get("success"):
                    item = result["item"]
                    # 验证数据质量
                    if self.verify_data_quality(item):
                        # 整合到知识库
                        self.integrate_to_knowledge_base(item)
                        logger.info(f"成功导入文档: {file_info['name']}")
                    else:
                        logger.warning(f"文档数据质量验证失败: {file_info['name']}")
                else:
                    logger.error(f"导入文档失败: {file_info['name']}, {result.get('error')}")
            except Exception as e:
                logger.error(f"处理文档时出错: {file_info['name']}, {e}")

    def learn_from_web_resources(self):
        """从网络资源学习"""
        logger.info(f"开始获取网络资源")

        for url in self.web_resources:
            try:
                logger.info(f"获取资源: {url}")
                result = self.importer.fetch_webpage(url)
                if result.get("success"):
                    item = result["item"]
                    # 验证数据质量
                    if self.verify_data_quality(item):
                        # 整合到知识库
                        self.integrate_to_knowledge_base(item)
                        logger.info(f"成功获取网络资源: {url}")
                    else:
                        logger.warning(f"网络资源数据质量验证失败: {url}")
                else:
                    logger.error(f"获取网络资源失败: {url}, {result.get('error')}")
            except Exception as e:
                logger.error(f"处理网络资源时出错: {url}, {e}")

    def verify_data_quality(self, item: Dict[str, Any]) -> bool:
        """验证数据质量"""
        # 1. 检查内容长度
        content = item.get("content", "")
        if len(content) < 100:
            return False

        # 2. 检查来源权威性
        source = item.get("source", "")
        is_authorized = any(domain in source for domain in self.verified_sources)

        # 3. 检查内容相关性
        relevant_keywords = ["审计", "法规", "政策", "准则", "指南", "案例", "测试"]
        content_lower = content.lower()
        has_relevant = any(keyword in content_lower for keyword in relevant_keywords)

        # 4. 检查重复内容
        # if self.is_duplicate_content(item):
        #     return False

        return is_authorized and has_relevant

    def is_duplicate_content(self, item: Dict[str, Any]) -> bool:
        """检查是否重复内容"""
        # 简单的重复检查，实际项目中可以使用更复杂的算法
        existing_items = self.importer.get_imported_items()
        item_content = item.get("content", "").strip()

        for existing_item in existing_items:
            existing_content = existing_item.get("content", "").strip()
            if item_content == existing_content:
                return True

        return False

    def integrate_to_knowledge_base(self, item: Dict[str, Any]):
        """整合到知识库"""
        try:
            # 生成向量（这里需要实际的向量生成方法）
            # 暂时使用占位符向量
            vector = [0.0] * 768

            # 添加到知识库
            metadata = {
                "type": item.get("content_type", "general"),
                "source": item.get("source", ""),
                "import_date": item.get("import_date", datetime.now().isoformat()),
                "keywords": item.get("keywords", []),
                "tags": item.get("tags", []),
            }

            knowledge_manager.add_document(item.get("content", ""), metadata, vector)

            # 如果是审计规则，添加到规则库
            if item.get("content_type") == "regulation":
                self.add_to_rules_database(item)

        except Exception as e:
            logger.info(f"整合到知识库失败: {e}")

    def add_to_rules_database(self, item: Dict[str, Any]):
        """添加到规则数据库"""
        try:
            # 从内容中提取规则
            rules = self.extract_rules_from_content(item.get("content", ""))
            # 转换为标准化规则格式
            standardized_rules = self.convert_to_standardized_rules(rules)
            for rule in standardized_rules:
                knowledge_manager.add_audit_rule(rule)

            # 分析识别率并生成报告
            stats = self.analyze_recognition_rate(standardized_rules)
            report = self.generate_recognition_report(stats)
            logger.info("\n" + report)
            self.save_recognition_stats(stats)

            # 与审计业务流程集成，生成标准化文书
            self.integrate_with_audit_process(standardized_rules)
        except Exception as e:
            logger.info(f"添加到规则数据库失败: {e}")

    def extract_rules_from_content(self, content: str) -> List[Dict[str, Any]]:
        """从内容中提取规则"""
        rules = []

        # 审计规则关键词
        rule_keywords = [
            "应当",
            "不得",
            "禁止",
            "必须",
            "要求",
            "规定",
            "违规",
            "违法",
            "处罚",
            "责任",
        ]

        # 规则类别映射
        categories = {
            "财务": ["财务", "资金", "会计", "审计"],
            "合规": ["合规", "法规", "法律", "条例"],
            "风险": ["风险", "控制", "管理"],
            "操作": ["操作", "流程", "程序"],
        }

        # 严重程度关键词
        severity_keywords = {
            "high": ["严重", "重大", "违法", "犯罪"],
            "medium": ["一般", "违规", "不符合"],
            "low": ["轻微", "瑕疵", "改进"],
        }

        # 分割内容为句子
        sentences = re.split("[。！？；]", content)

        for i, sentence in enumerate(sentences):
            sentence = sentence.strip()
            if not sentence:
                continue

            # 检查是否包含规则关键词
            if any(keyword in sentence for keyword in rule_keywords):
                # 确定规则类别
                category = "general"
                for cat, cat_keywords in categories.items():
                    if any(keyword in sentence for keyword in cat_keywords):
                        category = cat
                        break

                # 确定严重程度
                severity = "medium"
                for sev, sev_keywords in severity_keywords.items():
                    if any(keyword in sentence for keyword in sev_keywords):
                        severity = sev
                        break

                # 提取条件和操作
                conditions = []
                actions = []

                # 简单的条件和操作提取
                if "如果" in sentence or "若" in sentence:
                    conditions.append(sentence)
                if "应当" in sentence or "必须" in sentence:
                    actions.append(sentence)
                if "不得" in sentence or "禁止" in sentence:
                    actions.append(sentence)

                rule = {
                    "id": f"R{int(time.time())}_{i}",
                    "name": f"审计规则_{i+1}",
                    "category": category,
                    "severity": severity,
                    "description": sentence,
                    "conditions": conditions,
                    "actions": actions,
                    "source": "自动提取",
                    "confidence": self._calculate_rule_confidence(sentence, rule_keywords),
                }
                rules.append(rule)

        return rules

    def _calculate_rule_confidence(self, sentence: str, keywords: List[str]) -> float:
        """计算规则提取的置信度"""
        keyword_count = sum(1 for keyword in keywords if keyword in sentence)
        total_keywords = len(keywords)
        return min(keyword_count / total_keywords, 1.0)

    def convert_to_standardized_rules(self, rules: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """将提取的规则转换为标准化的审计规则格式"""
        standardized_rules = []

        for rule in rules:
            standardized_rule = {
                "rule_id": rule.get("id"),
                "rule_name": rule.get("name"),
                "category": rule.get("category", "general"),
                "severity": rule.get("severity", "medium"),
                "description": rule.get("description"),
                "conditions": rule.get("conditions", []),
                "actions": rule.get("actions", []),
                "source": rule.get("source"),
                "confidence": rule.get("confidence", 0.0),
                "created_at": datetime.now().isoformat(),
                "status": "active",
                "applicable_areas": self._determine_applicable_areas(rule),
                "compliance_requirements": self._extract_compliance_requirements(rule),
            }
            standardized_rules.append(standardized_rule)

        return standardized_rules

    def _determine_applicable_areas(self, rule: Dict[str, Any]) -> List[str]:
        """确定规则适用的领域"""
        description = rule.get("description", "")
        applicable_areas = []

        area_keywords = {
            "财务审计": ["财务", "会计", "资金", "预算"],
            "合规审计": ["合规", "法规", "法律", "条例"],
            "内部控制": ["控制", "流程", "程序", "管理"],
            "风险管理": ["风险", "评估", "预防", "应对"],
        }

        for area, keywords in area_keywords.items():
            if any(keyword in description for keyword in keywords):
                applicable_areas.append(area)

        if not applicable_areas:
            applicable_areas.append("通用")

        return applicable_areas

    def _extract_compliance_requirements(self, rule: Dict[str, Any]) -> List[str]:
        """提取合规要求"""
        description = rule.get("description", "")
        compliance_requirements = []

        # 简单的合规要求提取
        if "法规" in description:
            compliance_requirements.append("法律法规合规")
        if "制度" in description:
            compliance_requirements.append("内部制度合规")
        if "标准" in description:
            compliance_requirements.append("行业标准合规")

        return compliance_requirements

    def analyze_recognition_rate(
        self, rules: List[Dict[str, Any]], ground_truth: List[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """分析规则识别率"""
        stats = {
            "total_rules": len(rules),
            "high_confidence_rules": 0,
            "medium_confidence_rules": 0,
            "low_confidence_rules": 0,
            "average_confidence": 0.0,
            "recognition_accuracy": 0.0,
            "category_distribution": {},
        }

        if not rules:
            return stats

        # 计算置信度分布
        total_confidence = 0.0
        for rule in rules:
            confidence = rule.get("confidence", 0.0)
            total_confidence += confidence

            if confidence >= 0.8:
                stats["high_confidence_rules"] += 1
            elif confidence >= 0.5:
                stats["medium_confidence_rules"] += 1
            else:
                stats["low_confidence_rules"] += 1

            # 统计类别分布
            category = rule.get("category", "general")
            stats["category_distribution"][category] = (
                stats["category_distribution"].get(category, 0) + 1
            )

        # 计算平均置信度
        stats["average_confidence"] = total_confidence / len(rules)

        # 计算识别准确率（如果有 ground truth）
        if ground_truth:
            # 简单的准确率计算：匹配规则数量 / 总规则数量
            matched_rules = 0
            for rule in rules:
                for gt_rule in ground_truth:
                    if rule.get("description") == gt_rule.get("description"):
                        matched_rules += 1
                        break
            stats["recognition_accuracy"] = matched_rules / max(len(ground_truth), 1)

        return stats

    def generate_recognition_report(self, stats: Dict[str, Any]) -> str:
        """生成识别率统计报告"""
        report = f"""# 审计规则识别率统计报告

## 基本统计
- 总识别规则数: {stats['total_rules']}
- 高置信度规则 (≥0.8): {stats['high_confidence_rules']} ({stats['high_confidence_rules']/max(stats['total_rules'], 1)*100:.1f}%)
- 中等置信度规则 (0.5-0.8): {stats['medium_confidence_rules']} ({stats['medium_confidence_rules']/max(stats['total_rules'], 1)*100:.1f}%)
- 低置信度规则 (<0.5): {stats['low_confidence_rules']} ({stats['low_confidence_rules']/max(stats['total_rules'], 1)*100:.1f}%)
- 平均置信度: {stats['average_confidence']:.3f}
- 识别准确率: {stats['recognition_accuracy']*100:.1f}%

## 类别分布
"""

        for category, count in stats["category_distribution"].items():
            percentage = count / max(stats["total_rules"], 1) * 100
            report += f"- {category}: {count} ({percentage:.1f}%)\n"

        return report

    def save_recognition_stats(self, stats: Dict[str, Any], filename: str = None):
        """保存识别率统计数据"""
        if not filename:
            filename = f"recognition_stats_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"

        stats["timestamp"] = datetime.now().isoformat()

        try:
            with open(filename, "w", encoding="utf-8") as f:
                json.dump(stats, f, ensure_ascii=False, indent=2)
            logger.info(f"识别率统计数据已保存到: {filename}")
            return True
        except Exception as e:
            logger.info(f"保存识别率统计数据失败: {e}")
            return False

    def generate_audit_evidence_form(self, rules: List[Dict[str, Any]]) -> str:
        """生成审计取证单"""
        form = f"""# 审计取证单

## 基本信息
- 取证日期: {datetime.now().strftime('%Y-%m-%d')}
- 取证人员: 系统自动生成
- 取证方式: 文档分析
- 证据来源: 自动提取

## 审计发现问题
"""

        for i, rule in enumerate(rules):
            if rule.get("severity") in ["high", "medium"]:
                form += f"\n### 问题 {i+1}\n"
                form += f"- 问题描述: {rule.get('description')}\n"
                form += f"- 严重程度: {rule.get('severity')}\n"
                form += f"- 适用领域: {', '.join(rule.get('applicable_areas', []))}\n"
                form += f"- 合规要求: {', '.join(rule.get('compliance_requirements', []))}\n"
                form += f"- 识别置信度: {rule.get('confidence', 0.0):.3f}\n"

        return form

    def generate_audit_report(self, rules: List[Dict[str, Any]]) -> str:
        """生成审计报告"""
        # 统计问题数量
        high_severity_count = sum(1 for rule in rules if rule.get("severity") == "high")
        medium_severity_count = sum(1 for rule in rules if rule.get("severity") == "medium")
        low_severity_count = sum(1 for rule in rules if rule.get("severity") == "low")

        report = f"""# 审计报告

## 报告摘要
- 审计日期: {datetime.now().strftime('%Y-%m-%d')}
- 审计范围: 文档自动分析
- 问题总数: {len(rules)}
- 严重问题: {high_severity_count}
- 一般问题: {medium_severity_count}
- 轻微问题: {low_severity_count}

## 详细发现
"""

        for i, rule in enumerate(rules):
            report += f"\n### 发现 {i+1}\n"
            report += f"- 描述: {rule.get('description')}\n"
            report += f"- 类别: {rule.get('category')}\n"
            report += f"- 严重程度: {rule.get('severity')}\n"
            report += f"- 适用领域: {', '.join(rule.get('applicable_areas', []))}\n"
            report += f"- 合规要求: {', '.join(rule.get('compliance_requirements', []))}\n"
            report += f"- 识别置信度: {rule.get('confidence', 0.0):.3f}\n"

        report += "\n## 审计建议\n"
        report += "1. 针对严重问题，建议立即采取整改措施\n"
        report += "2. 对于一般问题，建议在下次审计周期前完成整改\n"
        report += "3. 对于轻微问题，建议持续改进\n"

        return report

    def integrate_with_audit_process(self, rules: List[Dict[str, Any]]):
        """与审计业务流程集成"""
        try:
            # 生成审计取证单
            evidence_form = self.generate_audit_evidence_form(rules)
            evidence_filename = f"audit_evidence_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
            with open(evidence_filename, "w", encoding="utf-8") as f:
                f.write(evidence_form)
            logger.info(f"审计取证单已生成: {evidence_filename}")

            # 生成审计报告
            audit_report = self.generate_audit_report(rules)
            report_filename = f"audit_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
            with open(report_filename, "w", encoding="utf-8") as f:
                f.write(audit_report)
            logger.info(f"审计报告已生成: {report_filename}")

            # 这里可以添加更多与审计业务流程集成的逻辑
            # 例如：将结果推送到审计管理系统、发送通知等

            return True
        except Exception as e:
            logger.info(f"与审计业务流程集成失败: {e}")
            return False

    def integrate_knowledge(self):
        """整合知识"""
        logger.info(f"[{datetime.now()}] 开始整合知识")

        # 1. 清理重复内容
        self.cleanup_duplicate_knowledge()

        # 2. 优化知识结构
        self.optimize_knowledge_structure()

        # 3. 构建知识关联
        self.build_knowledge_relationships()

    def cleanup_duplicate_knowledge(self):
        """清理重复知识"""
        # 实际项目中需要实现重复内容检测和清理
        pass

    def optimize_knowledge_structure(self):
        """优化知识结构"""
        # 实际项目中需要实现知识结构优化
        pass

    def build_knowledge_relationships(self):
        """构建知识关联"""
        # 实际项目中需要实现知识关联构建
        pass

    def run_scheduler(self):
        """运行调度器"""

        def scheduler_thread():
            while True:
                schedule.run_pending()
                time.sleep(60)

        thread = threading.Thread(target=scheduler_thread, daemon=True)
        thread.start()
        logger.info("主动学习调度器已启动")

    def manual_learn(self):
        """手动触发学习"""
        logger.info("手动触发主动学习任务")
        self.start_learning()


# 全局主动学习模块实例
active_learning_module = ActiveLearningModule()
