import json
from app.core.logger import logger
from datetime import datetime
from typing import Any, Dict, List, Optional

# logger migrated to app.core.logger
class DataQualityEvaluator:
    """数据质量评估器"""

    def __init__(self):
        pass

    def evaluate(self, data: Any, data_type: str = "general") -> Dict[str, Any]:
        """评估数据质量"""
        try:
            logger.info(f"开始评估数据质量，类型: {data_type}")
            start_time = datetime.now()

            # 根据数据类型执行不同的评估逻辑
            if data_type == "erp":
                evaluation = self._evaluate_erp_data(data)
            elif data_type == "document":
                evaluation = self._evaluate_document_data(data)
            elif data_type == "web":
                evaluation = self._evaluate_web_data(data)
            elif data_type == "iot":
                evaluation = self._evaluate_iot_data(data)
            elif data_type == "database":
                evaluation = self._evaluate_database_data(data)
            elif data_type == "audit_official":
                evaluation = self._evaluate_audit_official_data(data)
            else:
                evaluation = self._evaluate_general_data(data)

            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()

            # 计算总体质量得分
            overall_score = self._calculate_overall_score(evaluation)
            evaluation["overall_score"] = overall_score
            evaluation["overall_status"] = self._get_status(overall_score)
            evaluation["duration"] = duration
            evaluation["timestamp"] = end_time.isoformat()

            logger.info(f"数据质量评估完成，总体得分: {overall_score}")

            return evaluation

        except Exception as e:
            logger.error(f"数据质量评估失败: {str(e)}")
            return {"success": False, "error": str(e), "timestamp": datetime.now().isoformat()}

    def _evaluate_general_data(self, data: Any) -> Dict[str, Any]:
        """评估通用数据质量"""
        evaluation = {
            "success": True,
            "metrics": {
                "completeness": self._evaluate_completeness(data),
                "accuracy": self._evaluate_accuracy(data),
                "consistency": self._evaluate_consistency(data),
                "timeliness": self._evaluate_timeliness(data),
                "reliability": self._evaluate_reliability(data),
                "validity": self._evaluate_validity(data),
                "uniqueness": self._evaluate_uniqueness(data),
            },
            "issues": [],
        }

        return evaluation

    def _evaluate_erp_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """评估ERP数据质量"""
        evaluation = {
            "success": True,
            "metrics": {
                "completeness": 0,
                "accuracy": 0,
                "consistency": 0,
                "timeliness": 0,
                "reliability": 0,
                "validity": 0,
                "uniqueness": 0,
            },
            "issues": [],
        }

        # 检查数据结构
        if isinstance(data, dict):
            # 评估完整性
            required_fields = ["financial_data", "system_name", "source_path"]
            present_fields = [field for field in required_fields if field in data]
            completeness_score = len(present_fields) / len(required_fields) * 100
            evaluation["metrics"]["completeness"] = completeness_score

            # 评估财务数据
            if "financial_data" in data:
                financial_data = data["financial_data"]
                # 检查财务数据完整性
                if isinstance(financial_data, dict):
                    financial_sections = [
                        "general_ledger",
                        "accounts_payable",
                        "accounts_receivable",
                    ]
                    for section in financial_sections:
                        if section in financial_data and financial_data[section]:
                            evaluation["metrics"]["completeness"] += 10
                        else:
                            evaluation["issues"].append(f"缺少{section}数据")

            # 评估准确性
            evaluation["metrics"]["accuracy"] = self._evaluate_erp_accuracy(data)

            # 评估一致性
            evaluation["metrics"]["consistency"] = self._evaluate_erp_consistency(data)

            # 评估时效性
            evaluation["metrics"]["timeliness"] = self._evaluate_erp_timeliness(data)

            # 评估可靠性
            evaluation["metrics"]["reliability"] = 90  # 默认值

            # 评估有效性
            evaluation["metrics"]["validity"] = self._evaluate_erp_validity(data)

            # 评估唯一性
            evaluation["metrics"]["uniqueness"] = self._evaluate_erp_uniqueness(data)

        return evaluation

    def _evaluate_document_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """评估文档数据质量"""
        evaluation = {
            "success": True,
            "metrics": {
                "completeness": 0,
                "accuracy": 0,
                "consistency": 0,
                "timeliness": 0,
                "reliability": 0,
                "validity": 0,
                "uniqueness": 0,
            },
            "issues": [],
        }

        if isinstance(data, dict):
            # 评估完整性
            if "parsed_data" in data:
                parsed_data = data["parsed_data"]
                if "documents" in parsed_data or "texts" in parsed_data:
                    evaluation["metrics"]["completeness"] = 90
                else:
                    evaluation["metrics"]["completeness"] = 60
                    evaluation["issues"].append("文档解析结果为空")

            # 评估准确性
            evaluation["metrics"]["accuracy"] = 85  # 默认值

            # 评估一致性
            evaluation["metrics"]["consistency"] = 80  # 默认值

            # 评估时效性
            evaluation["metrics"]["timeliness"] = 95  # 默认值

            # 评估可靠性
            evaluation["metrics"]["reliability"] = 85  # 默认值

            # 评估有效性
            evaluation["metrics"]["validity"] = 88  # 默认值

            # 评估唯一性
            evaluation["metrics"]["uniqueness"] = 90  # 默认值

        return evaluation

    def _evaluate_web_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """评估网络数据质量"""
        evaluation = {
            "success": True,
            "metrics": {
                "completeness": 0,
                "accuracy": 0,
                "consistency": 0,
                "timeliness": 0,
                "reliability": 0,
                "validity": 0,
                "uniqueness": 0,
            },
            "issues": [],
        }

        if isinstance(data, dict):
            # 评估完整性
            if "data" in data:
                web_data = data["data"]
                if isinstance(web_data, dict):
                    if "content" in web_data and web_data["content"]:
                        evaluation["metrics"]["completeness"] = 90
                    else:
                        evaluation["metrics"]["completeness"] = 60
                        evaluation["issues"].append("网络数据内容为空")

            # 评估准确性
            evaluation["metrics"]["accuracy"] = 75  # 默认值

            # 评估一致性
            evaluation["metrics"]["consistency"] = 70  # 默认值

            # 评估时效性
            evaluation["metrics"]["timeliness"] = 95  # 默认值

            # 评估可靠性
            evaluation["metrics"]["reliability"] = 70  # 默认值

            # 评估有效性
            evaluation["metrics"]["validity"] = 75  # 默认值

            # 评估唯一性
            evaluation["metrics"]["uniqueness"] = 80  # 默认值

        return evaluation

    def _evaluate_iot_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """评估物联网数据质量"""
        evaluation = {
            "success": True,
            "metrics": {
                "completeness": 0,
                "accuracy": 0,
                "consistency": 0,
                "timeliness": 0,
                "reliability": 0,
                "validity": 0,
                "uniqueness": 0,
            },
            "issues": [],
        }

        if isinstance(data, dict):
            # 评估完整性
            if "data" in data:
                iot_data = data["data"]
                if isinstance(iot_data, dict):
                    if "images" in iot_data or "temperature" in iot_data:
                        evaluation["metrics"]["completeness"] = 85
                    else:
                        evaluation["metrics"]["completeness"] = 60
                        evaluation["issues"].append("物联网数据内容为空")

            # 评估准确性
            evaluation["metrics"]["accuracy"] = 90  # 默认值

            # 评估一致性
            evaluation["metrics"]["consistency"] = 85  # 默认值

            # 评估时效性
            evaluation["metrics"]["timeliness"] = 95  # 默认值

            # 评估可靠性
            evaluation["metrics"]["reliability"] = 80  # 默认值

            # 评估有效性
            evaluation["metrics"]["validity"] = 88  # 默认值

            # 评估唯一性
            evaluation["metrics"]["uniqueness"] = 90  # 默认值

        return evaluation

    def _evaluate_database_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """评估数据库数据质量"""
        evaluation = {
            "success": True,
            "metrics": {
                "completeness": 0,
                "accuracy": 0,
                "consistency": 0,
                "timeliness": 0,
                "reliability": 0,
                "validity": 0,
                "uniqueness": 0,
            },
            "issues": [],
        }

        if isinstance(data, dict):
            # 评估完整性
            if "data" in data and data["data"]:
                evaluation["metrics"]["completeness"] = 90
            else:
                evaluation["metrics"]["completeness"] = 60
                evaluation["issues"].append("数据库查询结果为空")

            # 评估准确性
            evaluation["metrics"]["accuracy"] = 95  # 默认值

            # 评估一致性
            evaluation["metrics"]["consistency"] = 90  # 默认值

            # 评估时效性
            evaluation["metrics"]["timeliness"] = 85  # 默认值

            # 评估可靠性
            evaluation["metrics"]["reliability"] = 95  # 默认值

            # 评估有效性
            evaluation["metrics"]["validity"] = 90  # 默认值

            # 评估唯一性
            evaluation["metrics"]["uniqueness"] = 85  # 默认值

        return evaluation

    def _evaluate_audit_official_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """评估审计官方数据质量"""
        evaluation = {
            "success": True,
            "metrics": {
                "completeness": 0,
                "accuracy": 0,
                "consistency": 0,
                "timeliness": 0,
                "reliability": 0,
                "validity": 0,
                "uniqueness": 0,
            },
            "issues": [],
        }

        if isinstance(data, dict):
            # 评估完整性
            if "data" in data and "items" in data["data"] and data["data"]["items"]:
                evaluation["metrics"]["completeness"] = 90
            else:
                evaluation["metrics"]["completeness"] = 60
                evaluation["issues"].append("审计官方数据为空")

            # 评估准确性
            evaluation["metrics"]["accuracy"] = 85  # 默认值

            # 评估一致性
            evaluation["metrics"]["consistency"] = 80  # 默认值

            # 评估时效性
            evaluation["metrics"]["timeliness"] = 90  # 默认值

            # 评估可靠性
            evaluation["metrics"]["reliability"] = 95  # 默认值

            # 评估有效性
            evaluation["metrics"]["validity"] = 90  # 默认值

            # 评估唯一性
            evaluation["metrics"]["uniqueness"] = 85  # 默认值

        return evaluation

    def _evaluate_completeness(self, data: Any) -> float:
        """评估数据完整性"""
        if data is None:
            return 0
        if isinstance(data, dict):
            return len(data.keys()) / 10 * 100 if len(data.keys()) < 10 else 100
        if isinstance(data, list):
            return len(data) / 100 * 100 if len(data) < 100 else 100
        return 80

    def _evaluate_accuracy(self, data: Any) -> float:
        """评估数据准确性"""
        # 这里可以添加更复杂的准确性评估逻辑
        return 85

    def _evaluate_consistency(self, data: Any) -> float:
        """评估数据一致性"""
        # 这里可以添加更复杂的一致性评估逻辑
        return 80

    def _evaluate_timeliness(self, data: Any) -> float:
        """评估数据时效性"""
        # 检查数据的时间戳
        if isinstance(data, dict) and "timestamp" in data:
            try:
                data_time = datetime.fromisoformat(data["timestamp"])
                now = datetime.now()
                # 检查数据是否在过去30天内
                days_diff = (now - data_time).days
                if days_diff <= 30:
                    return 95
                elif days_diff <= 90:
                    return 85
                else:
                    return 70
            except (ValueError, TypeError):
                pass
        return 80

    def _evaluate_reliability(self, data: Any) -> float:
        """评估数据可靠性"""
        # 这里可以添加更复杂的可靠性评估逻辑
        return 85

    def _evaluate_validity(self, data: Any) -> float:
        """评估数据有效性"""
        # 这里可以添加更复杂的有效性评估逻辑
        return 85

    def _evaluate_uniqueness(self, data: Any) -> float:
        """评估数据唯一性"""
        # 这里可以添加更复杂的唯一性评估逻辑
        return 85

    def _evaluate_erp_accuracy(self, data: Dict[str, Any]) -> float:
        """评估ERP数据准确性"""
        # 检查财务数据的数值格式
        if "financial_data" in data:
            financial_data = data["financial_data"]
            if isinstance(financial_data, dict):
                for section in ["general_ledger", "accounts_payable", "accounts_receivable"]:
                    if section in financial_data:
                        for entry in financial_data[section]:
                            if "balance" in entry:
                                try:
                                    float(entry["balance"])
                                except (ValueError, TypeError):
                                    return 60
        return 90

    def _evaluate_erp_consistency(self, data: Dict[str, Any]) -> float:
        """评估ERP数据一致性"""
        # 检查财务数据的一致性
        if "financial_data" in data:
            financial_data = data["financial_data"]
            if isinstance(financial_data, dict):
                # 简单的一致性检查
                if "general_ledger" in financial_data:
                    return 85
        return 80

    def _evaluate_erp_timeliness(self, data: Dict[str, Any]) -> float:
        """评估ERP数据时效性"""
        # 检查数据的时间戳
        if "timestamp" in data:
            try:
                data_time = datetime.fromisoformat(data["timestamp"])
                now = datetime.now()
                # 检查数据是否在过去30天内
                days_diff = (now - data_time).days
                if days_diff <= 30:
                    return 95
                elif days_diff <= 90:
                    return 85
                else:
                    return 70
            except (ValueError, TypeError):
                pass
        return 80

    def _evaluate_erp_validity(self, data: Dict[str, Any]) -> float:
        """评估ERP数据有效性"""
        # 检查财务数据的有效性
        if "financial_data" in data:
            financial_data = data["financial_data"]
            if isinstance(financial_data, dict):
                return 90
        return 80

    def _evaluate_erp_uniqueness(self, data: Dict[str, Any]) -> float:
        """评估ERP数据唯一性"""
        # 检查财务数据的唯一性
        if "financial_data" in data:
            financial_data = data["financial_data"]
            if isinstance(financial_data, dict):
                return 85
        return 80

    def _calculate_overall_score(self, evaluation: Dict[str, Any]) -> float:
        """计算总体质量得分"""
        if "metrics" in evaluation:
            metrics = evaluation["metrics"]
            weights = {
                "completeness": 0.25,
                "accuracy": 0.2,
                "consistency": 0.15,
                "timeliness": 0.15,
                "reliability": 0.1,
                "validity": 0.1,
                "uniqueness": 0.05,
            }

            total_score = 0
            for metric, weight in weights.items():
                if metric in metrics:
                    total_score += metrics[metric] * weight

            return round(total_score, 2)
        return 0

    def _get_status(self, score: float) -> str:
        """根据得分获取状态"""
        if score >= 90:
            return "优秀"
        elif score >= 80:
            return "良好"
        elif score >= 70:
            return "一般"
        elif score >= 60:
            return "较差"
        else:
            return "差"

    def generate_quality_report(self, evaluation: Dict[str, Any]) -> Dict[str, Any]:
        """生成质量报告"""
        report = {
            "report_id": f"QUALITY_{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "generated_at": datetime.now().isoformat(),
            "overall_score": evaluation.get("overall_score", 0),
            "overall_status": evaluation.get("overall_status", "未知"),
            "metrics": evaluation.get("metrics", {}),
            "issues": evaluation.get("issues", []),
            "recommendations": self._generate_recommendations(evaluation),
            "detailed_analysis": self._generate_detailed_analysis(evaluation),
        }

        return report

    def _generate_recommendations(self, evaluation: Dict[str, Any]) -> List[str]:
        """生成改进建议"""
        recommendations = []

        if "metrics" in evaluation:
            metrics = evaluation["metrics"]
            if metrics.get("completeness", 0) < 80:
                recommendations.append("提高数据完整性，确保所有必要字段都有值")
            if metrics.get("accuracy", 0) < 80:
                recommendations.append("提高数据准确性，确保数值格式正确")
            if metrics.get("consistency", 0) < 80:
                recommendations.append("提高数据一致性，确保数据逻辑关系正确")
            if metrics.get("timeliness", 0) < 80:
                recommendations.append("提高数据时效性，确保数据及时更新")
            if metrics.get("reliability", 0) < 80:
                recommendations.append("提高数据可靠性，确保数据来源可信")
            if metrics.get("validity", 0) < 80:
                recommendations.append("提高数据有效性，确保数据符合业务规则")
            if metrics.get("uniqueness", 0) < 80:
                recommendations.append("提高数据唯一性，避免重复数据")

        if "issues" in evaluation and evaluation["issues"]:
            recommendations.append("解决已发现的数据质量问题")

        return recommendations

    def _generate_detailed_analysis(self, evaluation: Dict[str, Any]) -> Dict[str, Any]:
        """生成详细分析"""
        analysis = {
            "strengths": [],
            "weaknesses": [],
            "opportunities": [],
        }

        if "metrics" in evaluation:
            metrics = evaluation["metrics"]
            for metric, score in metrics.items():
                if score >= 90:
                    analysis["strengths"].append(f"{metric}表现优秀")
                elif score < 70:
                    analysis["weaknesses"].append(f"{metric}需要改进")

        if "issues" in evaluation and evaluation["issues"]:
            analysis["weaknesses"].extend(evaluation["issues"])

        analysis["opportunities"].append("利用数据质量评估结果优化数据收集流程")
        analysis["opportunities"].append("建立数据质量监控机制")

        return analysis
