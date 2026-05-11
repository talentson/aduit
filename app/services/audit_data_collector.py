"""
历史审计数据收集和分析模块

该模块负责：
1. 从系统中收集历史审计数据
2. 分析历史数据以识别模式和趋势
3. 为自我进化引擎提供学习数据
4. 生成数据质量报告
"""

import json
from app.core.logger import logger
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.ai.self_evolution import evolution_engine
from app.core.logger import logger


@dataclass
class DataCollectionConfig:
    """数据收集配置"""

    collection_interval: int = 24  # 收集间隔（小时）
    max_data_size: int = 10000  # 最大数据量
    min_issue_count: int = 1  # 最小问题数量
    include_resolved: bool = True  # 包含已解决的问题
    data_quality_threshold: float = 0.8  # 数据质量阈值


@dataclass
class AuditDataPoint:
    """审计数据点"""

    audit_id: str  # 审计ID
    project_name: str  # 项目名称
    audit_target: str  # 审计目标
    audit_period: str  # 审计期间
    start_date: str  # 开始日期
    end_date: str  # 结束日期
    issues: List[Dict[str, Any]]  # 发现的问题
    metadata: Dict[str, Any] = field(default_factory=dict)  # 元数据


class AuditDataCollector:
    """审计数据收集器"""

    def __init__(self, config: Optional[DataCollectionConfig] = None):
        self.config = config or DataCollectionConfig()
        self.data_storage_path = Path("app/data/audit_history")
        self.data_storage_path.mkdir(exist_ok=True)
        self.last_collection_time: float = 0
        self.collected_data: List[AuditDataPoint] = []
        self._load_collected_data()
        logger.info("审计数据收集器初始化完成")

    def _load_collected_data(self):
        """加载已收集的数据"""
        try:
            data_file = self.data_storage_path / "collected_data.json"
            if data_file.exists():
                with open(data_file, "r", encoding="utf-8") as f:
                    data_points = json.load(f)
                    for data_point in data_points:
                        audit_data = AuditDataPoint(
                            audit_id=data_point["audit_id"],
                            project_name=data_point["project_name"],
                            audit_target=data_point["audit_target"],
                            audit_period=data_point["audit_period"],
                            start_date=data_point["start_date"],
                            end_date=data_point["end_date"],
                            issues=data_point["issues"],
                            metadata=data_point.get("metadata", {}),
                        )
                        self.collected_data.append(audit_data)

            logger.info(f"加载了 {len(self.collected_data)} 条审计数据")
        except Exception as e:
            logger.error(f"加载已收集数据失败: {e}")

    def _save_collected_data(self):
        """保存已收集的数据"""
        try:
            data_file = self.data_storage_path / "collected_data.json"
            data_points = []

            # 只保存最近的数据
            recent_data = self._get_recent_data()
            for data_point in recent_data:
                data_points.append(
                    {
                        "audit_id": data_point.audit_id,
                        "project_name": data_point.project_name,
                        "audit_target": data_point.audit_target,
                        "audit_period": data_point.audit_period,
                        "start_date": data_point.start_date,
                        "end_date": data_point.end_date,
                        "issues": data_point.issues,
                        "metadata": data_point.metadata,
                    }
                )

            with open(data_file, "w", encoding="utf-8") as f:
                json.dump(data_points, f, ensure_ascii=False, indent=2)

            logger.info("审计数据保存成功")
        except Exception as e:
            logger.error(f"保存审计数据失败: {e}")

    def _get_recent_data(self) -> List[AuditDataPoint]:
        """获取最近的数据"""
        # 按结束日期排序，取最近的数据
        sorted_data = sorted(self.collected_data, key=lambda x: x.end_date, reverse=True)
        return sorted_data[: self.config.max_data_size]

    def collect_data(
        self,
        audit_id: str,
        project_name: str,
        audit_target: str,
        audit_period: str,
        start_date: str,
        end_date: str,
        issues: List[Dict[str, Any]],
        metadata: Optional[Dict[str, Any]] = None,
    ):
        """
        收集审计数据

        Args:
            audit_id: 审计ID
            project_name: 项目名称
            audit_target: 审计目标
            audit_period: 审计期间
            start_date: 开始日期
            end_date: 结束日期
            issues: 发现的问题
            metadata: 元数据
        """
        # 检查是否已经收集过该审计数据
        existing_data = next((d for d in self.collected_data if d.audit_id == audit_id), None)
        if existing_data:
            logger.info(f"审计数据 {audit_id} 已存在，跳过收集")
            return

        # 检查问题数量是否达到阈值
        if len(issues) < self.config.min_issue_count:
            logger.info(f"审计 {audit_id} 问题数量不足，跳过收集")
            return

        # 创建数据点
        data_point = AuditDataPoint(
            audit_id=audit_id,
            project_name=project_name,
            audit_target=audit_target,
            audit_period=audit_period,
            start_date=start_date,
            end_date=end_date,
            issues=issues,
            metadata=metadata or {},
        )

        # 添加到收集的数据中
        self.collected_data.append(data_point)

        # 保存数据
        self._save_collected_data()

        # 分析数据并添加到进化引擎
        self._analyze_and_add_to_evolution(data_point)

        logger.info(f"成功收集审计数据 {audit_id}，包含 {len(issues)} 个问题")

    def _analyze_and_add_to_evolution(self, data_point: AuditDataPoint):
        """分析数据并添加到进化引擎"""
        try:
            # 转换问题格式
            formatted_issues = []
            for issue in data_point.issues:
                formatted_issue = {
                    "issue_id": issue.get("issue_id", ""),
                    "category": issue.get("category", "unknown"),
                    "description": issue.get("description", ""),
                    "severity": issue.get("severity", "一般"),
                    "confidence": issue.get("confidence", 0.5),
                    "evidence": issue.get("evidence", []),
                    "amount": issue.get("amount", 0),
                }
                formatted_issues.append(formatted_issue)

            # 添加到进化引擎
            evolution_engine.add_learning_data(
                audit_id=data_point.audit_id,
                project_name=data_point.project_name,
                audit_target=data_point.audit_target,
                audit_period=data_point.audit_period,
                issues=formatted_issues,
                metadata=data_point.metadata,
            )

            logger.info(f"成功将审计数据 {data_point.audit_id} 添加到进化引擎")
        except Exception as e:
            logger.error(f"分析数据并添加到进化引擎失败: {e}")

    def collect_from_directory(self, directory: str):
        """
        从目录中收集审计数据

        Args:
            directory: 包含审计数据的目录
        """
        try:
            data_dir = Path(directory)
            if not data_dir.exists():
                logger.error(f"目录不存在: {directory}")
                return

            # 查找JSON文件
            json_files = list(data_dir.glob("*.json"))
            logger.info(f"在目录 {directory} 中发现 {len(json_files)} 个JSON文件")

            for json_file in json_files:
                try:
                    with open(json_file, "r", encoding="utf-8") as f:
                        data = json.load(f)

                    # 提取必要字段
                    audit_id = data.get("audit_id", f"{json_file.stem}_{int(time.time())}")
                    project_name = data.get("project_name", "Unknown Project")
                    audit_target = data.get("audit_target", "Unknown Target")
                    audit_period = data.get("audit_period", "Unknown Period")
                    start_date = data.get("start_date", "Unknown")
                    end_date = data.get("end_date", "Unknown")
                    issues = data.get("issues", [])
                    metadata = data.get("metadata", {})

                    # 收集数据
                    self.collect_data(
                        audit_id=audit_id,
                        project_name=project_name,
                        audit_target=audit_target,
                        audit_period=audit_period,
                        start_date=start_date,
                        end_date=end_date,
                        issues=issues,
                        metadata=metadata,
                    )
                except Exception as e:
                    logger.error(f"处理文件 {json_file.name} 失败: {e}")
        except Exception as e:
            logger.error(f"从目录收集数据失败: {e}")

    def analyze_historical_data(self) -> Dict[str, Any]:
        """
        分析历史数据

        Returns:
            分析结果
        """
        try:
            analysis_result = {
                "total_audits": len(self.collected_data),
                "total_issues": 0,
                "issues_by_category": defaultdict(int),
                "issues_by_severity": defaultdict(int),
                "average_issues_per_audit": 0,
                "data_quality": 0.0,
                "temporal_trends": {},
                "top_categories": [],
                "top_issues": [],
            }

            # 计算基本统计信息
            all_issues = []
            for data_point in self.collected_data:
                analysis_result["total_issues"] += len(data_point.issues)
                for issue in data_point.issues:
                    category = issue.get("category", "unknown")
                    severity = issue.get("severity", "一般")
                    analysis_result["issues_by_category"][category] += 1
                    analysis_result["issues_by_severity"][severity] += 1
                    all_issues.append(issue)

            # 计算平均问题数量
            if analysis_result["total_audits"] > 0:
                analysis_result["average_issues_per_audit"] = (
                    analysis_result["total_issues"] / analysis_result["total_audits"]
                )

            # 计算数据质量
            analysis_result["data_quality"] = self._calculate_data_quality()

            # 分析时间趋势
            analysis_result["temporal_trends"] = self._analyze_temporal_trends()

            # 分析顶级类别
            sorted_categories = sorted(
                analysis_result["issues_by_category"].items(), key=lambda x: -x[1]
            )[:10]
            analysis_result["top_categories"] = sorted_categories

            # 分析顶级问题
            issue_counter = defaultdict(int)
            for issue in all_issues:
                description = issue.get("description", "unknown")
                issue_counter[description] += 1

            sorted_issues = sorted(issue_counter.items(), key=lambda x: -x[1])[:10]
            analysis_result["top_issues"] = sorted_issues

            logger.info("历史数据分析完成")
            return analysis_result
        except Exception as e:
            logger.error(f"分析历史数据失败: {e}")
            return {}

    def _calculate_data_quality(self) -> float:
        """计算数据质量"""
        if not self.collected_data:
            return 0.0

        quality_score = 0.0
        total_score = 0.0

        for data_point in self.collected_data:
            # 检查必要字段
            has_required_fields = all(
                [
                    data_point.audit_id,
                    data_point.project_name,
                    data_point.audit_target,
                    data_point.audit_period,
                    data_point.start_date,
                    data_point.end_date,
                    data_point.issues,
                ]
            )

            # 检查问题数量
            has_sufficient_issues = len(data_point.issues) >= self.config.min_issue_count

            # 检查问题质量
            issue_quality = 0.0
            for issue in data_point.issues:
                has_issue_fields = all(
                    [issue.get("category"), issue.get("description"), issue.get("severity")]
                )
                if has_issue_fields:
                    issue_quality += 1.0

            if data_point.issues:
                issue_quality /= len(data_point.issues)

            # 计算数据点质量
            point_quality = 0.0
            if has_required_fields:
                point_quality += 0.4
            if has_sufficient_issues:
                point_quality += 0.3
            point_quality += issue_quality * 0.3

            quality_score += point_quality
            total_score += 1.0

        if total_score > 0:
            return quality_score / total_score
        else:
            return 0.0

    def _analyze_temporal_trends(self) -> Dict[str, Any]:
        """分析时间趋势"""
        trends = {
            "issues_by_month": defaultdict(int),
            "severity_by_month": defaultdict(lambda: defaultdict(int)),
            "category_by_month": defaultdict(lambda: defaultdict(int)),
        }

        for data_point in self.collected_data:
            # 尝试从结束日期提取月份
            try:
                if data_point.end_date:
                    # 假设日期格式为 YYYY-MM-DD
                    if "-" in data_point.end_date:
                        month_key = data_point.end_date[:7]  # YYYY-MM
                        trends["issues_by_month"][month_key] += len(data_point.issues)

                        for issue in data_point.issues:
                            severity = issue.get("severity", "一般")
                            category = issue.get("category", "unknown")
                            trends["severity_by_month"][month_key][severity] += 1
                            trends["category_by_month"][month_key][category] += 1
            except Exception as e:
                logger.debug(f"分析时间趋势失败: {e}")

        return trends

    def generate_data_quality_report(self) -> Dict[str, Any]:
        """
        生成数据质量报告

        Returns:
            数据质量报告
        """
        analysis = self.analyze_historical_data()

        report = {
            "report_date": time.strftime("%Y-%m-%d %H:%M:%S"),
            "data_quality_score": analysis.get("data_quality", 0.0),
            "data_volume": {
                "total_audits": analysis.get("total_audits", 0),
                "total_issues": analysis.get("total_issues", 0),
                "average_issues_per_audit": analysis.get("average_issues_per_audit", 0),
            },
            "data_distribution": {
                "issues_by_category": analysis.get("issues_by_category", {}),
                "issues_by_severity": analysis.get("issues_by_severity", {}),
            },
            "top_findings": {
                "top_categories": analysis.get("top_categories", []),
                "top_issues": analysis.get("top_issues", []),
            },
            "temporal_trends": analysis.get("temporal_trends", {}),
            "recommendations": self._generate_recommendations(analysis),
        }

        # 保存报告
        report_file = (
            self.data_storage_path / f"data_quality_report_{time.strftime('%Y%m%d_%H%M%S')}.json"
        )
        try:
            with open(report_file, "w", encoding="utf-8") as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
            logger.info(f"数据质量报告已保存到 {report_file}")
        except Exception as e:
            logger.error(f"保存数据质量报告失败: {e}")

        return report

    def _generate_recommendations(self, analysis: Dict[str, Any]) -> List[str]:
        """
        生成数据质量改进建议

        Args:
            analysis: 分析结果

        Returns:
            建议列表
        """
        recommendations = []

        data_quality = analysis.get("data_quality", 0.0)
        if data_quality < self.config.data_quality_threshold:
            recommendations.append("提高数据收集的完整性，确保所有必要字段都被记录")
            recommendations.append("增加审计数据的数量，特别是包含足够多问题的审计")

        total_audits = analysis.get("total_audits", 0)
        if total_audits < 10:
            recommendations.append("收集更多的审计数据以提高分析的准确性")

        top_categories = analysis.get("top_categories", [])
        if top_categories:
            top_category = top_categories[0][0]
            recommendations.append(f"关注 {top_category} 类别的问题，这是最常见的问题类型")

        temporal_trends = analysis.get("temporal_trends", {})
        if temporal_trends.get("issues_by_month"):
            months = list(temporal_trends["issues_by_month"].keys())
            if len(months) > 1:
                recommendations.append("继续收集时间序列数据，以更好地分析问题趋势")

        return recommendations

    def get_collection_statistics(self) -> Dict[str, Any]:
        """
        获取收集统计信息

        Returns:
            统计信息
        """
        return {
            "total_collected": len(self.collected_data),
            "last_collection_time": self.last_collection_time,
            "next_collection_time": self.last_collection_time
            + self.config.collection_interval * 3600,
            "data_quality_score": self._calculate_data_quality(),
            "config": {
                "collection_interval": self.config.collection_interval,
                "max_data_size": self.config.max_data_size,
                "min_issue_count": self.config.min_issue_count,
                "include_resolved": self.config.include_resolved,
                "data_quality_threshold": self.config.data_quality_threshold,
            },
        }


# 全局实例
audit_data_collector = AuditDataCollector()
