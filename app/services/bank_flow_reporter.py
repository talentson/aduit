"""
银行流水分析报告生成器
自动生成结构化的资金流向分析报告
"""

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional

import pandas as pd
from jinja2 import Template

from .bank_flow_analyzer import AccountType, BankFlowAnalyzer, FlowPath, TransactionType
from .flow_visualizer import FlowVisualizer


@dataclass
class AnalysisSummary:
    """分析摘要"""

    total_accounts: int
    corporate_accounts: int
    personal_accounts: int
    total_transactions: int
    analysis_period: str
    suspicious_paths_count: int
    high_risk_count: int
    total_suspicious_amount: float


@dataclass
class RiskStatistics:
    """风险统计"""

    by_level: Dict[str, int]
    by_type: Dict[str, int]
    by_account: Dict[str, float]
    total_risk_amount: float


class ReportGenerator:
    """银行流水分析报告生成器"""

    def __init__(self, analyzer: BankFlowAnalyzer):
        self.analyzer = analyzer
        self.visualizer = FlowVisualizer(analyzer)

    def generate_comprehensive_report(
        self, suspicious_paths: List[FlowPath] = None, output_format: str = "html"
    ) -> str:
        """
        生成综合分析报告

        Args:
            suspicious_paths: 可疑路径列表
            output_format: 输出格式 ("html", "pdf", "json")

        Returns:
            生成的报告内容
        """
        # 准备报告数据
        summary = self._prepare_analysis_summary(suspicious_paths)
        risk_stats = self._calculate_risk_statistics(suspicious_paths)
        account_analysis = self._analyze_accounts()
        transaction_analysis = self._analyze_transactions()

        # 生成报告
        if output_format == "html":
            return self._generate_html_report(
                summary, risk_stats, account_analysis, transaction_analysis, suspicious_paths
            )
        elif output_format == "json":
            return self._generate_json_report(
                summary, risk_stats, account_analysis, transaction_analysis, suspicious_paths
            )
        elif output_format == "pdf":
            return self._generate_pdf_report(
                summary, risk_stats, account_analysis, transaction_analysis, suspicious_paths
            )
        else:
            raise ValueError(f"不支持的输出格式: {output_format}")

    def _prepare_analysis_summary(self, suspicious_paths: List[FlowPath]) -> AnalysisSummary:
        """准备分析摘要"""
        corporate_count = sum(
            1
            for acc in self.analyzer.accounts.values()
            if acc.account_type == AccountType.CORPORATE
        )
        personal_count = sum(
            1 for acc in self.analyzer.accounts.values() if acc.account_type == AccountType.PERSONAL
        )

        # 计算分析期间
        if self.analyzer.transactions:
            dates = [t.transaction_date for t in self.analyzer.transactions]
            period = f"{min(dates).strftime('%Y-%m-%d')} 至 {max(dates).strftime('%Y-%m-%d')}"
        else:
            period = "无交易数据"

        # 计算可疑金额
        suspicious_amount = sum(path.total_amount for path in suspicious_paths or [])
        high_risk_count = sum(1 for path in suspicious_paths or [] if path.risk_level == "高风险")

        return AnalysisSummary(
            total_accounts=len(self.analyzer.accounts),
            corporate_accounts=corporate_count,
            personal_accounts=personal_count,
            total_transactions=len(self.analyzer.transactions),
            analysis_period=period,
            suspicious_paths_count=len(suspicious_paths or []),
            high_risk_count=high_risk_count,
            total_suspicious_amount=suspicious_amount,
        )

    def _calculate_risk_statistics(self, suspicious_paths: List[FlowPath]) -> RiskStatistics:
        """计算风险统计"""
        if not suspicious_paths:
            return RiskStatistics({}, {}, {}, 0.0)

        # 按风险等级统计
        by_level = {}
        by_type = {}
        by_account = {}
        total_amount = 0.0

        for path in suspicious_paths:
            # 风险等级统计
            level = path.risk_level
            by_level[level] = by_level.get(level, 0) + 1

            # 风险类型统计
            for factor in path.risk_factors:
                by_type[factor] = by_type.get(factor, 0) + 1

            # 按账户统计金额
            source_account = self.analyzer.accounts.get(path.source_account)
            if source_account:
                account_key = (
                    f"{source_account.account_name} ({source_account.account_number[-4:]})"
                )
                by_account[account_key] = by_account.get(account_key, 0) + path.total_amount

            total_amount += path.total_amount

        return RiskStatistics(by_level, by_type, by_account, total_amount)

    def _analyze_accounts(self) -> Dict[str, Any]:
        """分析账户情况"""
        account_stats = {"by_type": {}, "balance_summary": {}, "activity_summary": {}}

        # 按类型统计
        type_counts = {}
        balances = {AccountType.CORPORATE: [], AccountType.PERSONAL: [], AccountType.UNKNOWN: []}

        for account in self.analyzer.accounts.values():
            type_counts[account.account_type.value] = (
                type_counts.get(account.account_type.value, 0) + 1
            )
            balances[account.account_type].append(account.balance)

        account_stats["by_type"] = type_counts

        # 余额统计
        for account_type, balance_list in balances.items():
            if balance_list:
                account_stats["balance_summary"][account_type.value] = {
                    "total": sum(balance_list),
                    "average": sum(balance_list) / len(balance_list),
                    "max": max(balance_list),
                    "min": min(balance_list),
                }

        return account_stats

    def _analyze_transactions(self) -> Dict[str, Any]:
        """分析交易情况"""
        transaction_stats = {
            "by_type": {},
            "amount_distribution": {},
            "daily_summary": {},
            "counterparty_analysis": {},
        }

        # 按交易类型统计
        type_counts = {}
        amounts = []

        for transaction in self.analyzer.transactions:
            type_counts[transaction.transaction_type.value] = (
                type_counts.get(transaction.transaction_type.value, 0) + 1
            )
            amounts.append(abs(transaction.amount))

        transaction_stats["by_type"] = type_counts

        # 金额分布统计
        if amounts:
            transaction_stats["amount_distribution"] = {
                "total": sum(amounts),
                "average": sum(amounts) / len(amounts),
                "max": max(amounts),
                "min": min(amounts),
                "median": sorted(amounts)[len(amounts) // 2] if amounts else 0,
            }

        # 每日交易统计
        daily_counts = {}
        daily_amounts = {}

        for transaction in self.analyzer.transactions:
            date_key = transaction.transaction_date.strftime("%Y-%m-%d")
            daily_counts[date_key] = daily_counts.get(date_key, 0) + 1
            daily_amounts[date_key] = daily_amounts.get(date_key, 0) + abs(transaction.amount)

        transaction_stats["daily_summary"] = {
            "busiest_day": (
                max(daily_counts.items(), key=lambda x: x[1])[0] if daily_counts else None
            ),
            "highest_amount_day": (
                max(daily_amounts.items(), key=lambda x: x[1])[0] if daily_amounts else None
            ),
            "average_daily_transactions": (
                sum(daily_counts.values()) / len(daily_counts) if daily_counts else 0
            ),
            "average_daily_amount": (
                sum(daily_amounts.values()) / len(daily_amounts) if daily_amounts else 0
            ),
        }

        return transaction_stats

    def _generate_html_report(
        self,
        summary: AnalysisSummary,
        risk_stats: RiskStatistics,
        account_analysis: Dict,
        transaction_analysis: Dict,
        suspicious_paths: List[FlowPath],
    ) -> str:
        """生成HTML报告"""
        template = self._get_html_template()
        html_template = Template(template)

        # 准备模板数据
        template_data = {
            "generated_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "summary": summary,
            "risk_stats": risk_stats,
            "account_analysis": account_analysis,
            "transaction_analysis": transaction_analysis,
            "suspicious_paths": suspicious_paths or [],
            "accounts": self.analyzer.accounts,
            "risk_rules": self.analyzer.risk_rules,
        }

        return html_template.render(**template_data)

    def _generate_json_report(
        self,
        summary: AnalysisSummary,
        risk_stats: RiskStatistics,
        account_analysis: Dict,
        transaction_analysis: Dict,
        suspicious_paths: List[FlowPath],
    ) -> str:
        """生成JSON报告"""
        report_data = {
            "metadata": {
                "generated_time": datetime.now().isoformat(),
                "report_type": "bank_flow_analysis",
            },
            "summary": {
                "total_accounts": summary.total_accounts,
                "corporate_accounts": summary.corporate_accounts,
                "personal_accounts": summary.personal_accounts,
                "total_transactions": summary.total_transactions,
                "analysis_period": summary.analysis_period,
                "suspicious_paths_count": summary.suspicious_paths_count,
                "high_risk_count": summary.high_risk_count,
                "total_suspicious_amount": summary.total_suspicious_amount,
            },
            "risk_analysis": {
                "by_level": risk_stats.by_level,
                "by_type": risk_stats.by_type,
                "by_account": risk_stats.by_account,
                "total_risk_amount": risk_stats.total_risk_amount,
            },
            "account_analysis": account_analysis,
            "transaction_analysis": transaction_analysis,
            "suspicious_paths": [
                {
                    "path_id": path.path_id,
                    "source_account": path.source_account,
                    "target_account": path.target_account,
                    "total_amount": path.total_amount,
                    "transaction_count": path.transaction_count,
                    "risk_level": path.risk_level,
                    "risk_factors": path.risk_factors,
                }
                for path in suspicious_paths or []
            ],
        }

        return json.dumps(report_data, ensure_ascii=False, indent=2)

    def _generate_pdf_report(
        self,
        summary: AnalysisSummary,
        risk_stats: RiskStatistics,
        account_analysis: Dict,
        transaction_analysis: Dict,
        suspicious_paths: List[FlowPath],
    ) -> bytes:
        """生成PDF报告（需要额外的PDF库支持）"""
        # 这里需要使用reportlab或其他PDF库
        # 暂时返回HTML格式
        html_report = self._generate_html_report(
            summary, risk_stats, account_analysis, transaction_analysis, suspicious_paths
        )
        return html_report.encode("utf-8")

    def _get_html_template(self) -> str:
        """获取HTML模板"""
        return """
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <title>银行资金流向分析报告</title>
            <style>
                body { font-family: "Microsoft YaHei", Arial, sans-serif; margin: 20px; line-height: 1.6; }
                .header { background: #1a73e8; color: white; padding: 20px; border-radius: 8px; margin-bottom: 20px; }
                .section { background: #f8f9fa; padding: 20px; margin: 20px 0; border-radius: 8px; }
                .stats-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; margin: 20px 0; }
                .stat-card { background: white; padding: 15px; border-radius: 6px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
                .stat-number { font-size: 24px; font-weight: bold; color: #1a73e8; }
                .stat-label { font-size: 14px; color: #666; margin-top: 5px; }
                .risk-high { border-left: 5px solid #d62728; }
                .risk-medium { border-left: 5px solid #ff7f0e; }
                .risk-low { border-left: 5px solid #ffbb78; }
                .path-item { background: white; margin: 10px 0; padding: 15px; border-radius: 6px; }
                table { width: 100%; border-collapse: collapse; margin: 15px 0; }
                th, td { padding: 10px; text-align: left; border-bottom: 1px solid #ddd; }
                th { background: #f1f3f4; }
                .highlight { background: #fff3cd; }
            </style>
        </head>
        <body>
            <div class="header">
                <h1>银行资金流向分析报告</h1>
                <p>生成时间: {{ generated_time }}</p>
            </div>
            
            <!-- 分析摘要 -->
            <div class="section">
                <h2>📊 分析摘要</h2>
                <div class="stats-grid">
                    <div class="stat-card">
                        <div class="stat-number">{{ summary.total_accounts }}</div>
                        <div class="stat-label">总账户数</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-number">{{ summary.corporate_accounts }}</div>
                        <div class="stat-label">对公账户</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-number">{{ summary.personal_accounts }}</div>
                        <div class="stat-label">个人账户</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-number">{{ summary.total_transactions }}</div>
                        <div class="stat-label">总交易笔数</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-number">{{ summary.suspicious_paths_count }}</div>
                        <div class="stat-label">可疑路径数</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-number">{{ "%.2f"|format(summary.total_suspicious_amount/10000) }}万</div>
                        <div class="stat-label">可疑金额</div>
                    </div>
                </div>
                <p><strong>分析期间:</strong> {{ summary.analysis_period }}</p>
            </div>
            
            <!-- 风险分析 -->
            {% if suspicious_paths %}
            <div class="section">
                <h2>⚠️ 风险分析</h2>
                <h3>风险等级分布</h3>
                <table>
                    <thead>
                        <tr>
                            <th>风险等级</th>
                            <th>路径数量</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for level, count in risk_stats.by_level.items() %}
                        <tr>
                            <td>{{ level }}</td>
                            <td>{{ count }}</td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
                
                <h3>风险类型分析</h3>
                <table>
                    <thead>
                        <tr>
                            <th>风险类型</th>
                            <th>出现次数</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for type, count in risk_stats.by_type.items() %}
                        <tr>
                            <td>{{ type }}</td>
                            <td>{{ count }}</td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
                
                <h3>高风险资金流向</h3>
                {% for path in suspicious_paths %}
                <div class="path-item risk-{{ 'high' if path.risk_level == '高风险' else 'medium' if path.risk_level == '可疑' else 'low' }}">
                    <h4>路径ID: {{ path.path_id }}</h4>
                    <p><strong>风险等级:</strong> {{ path.risk_level }}</p>
                    <p><strong>涉及金额:</strong> {{ "%.2f"|format(path.total_amount) }} 元</p>
                    <p><strong>交易笔数:</strong> {{ path.transaction_count }} 笔</p>
                    <p><strong>风险因素:</strong> {{ ", ".join(path.risk_factors) }}</p>
                    <details>
                        <summary>详细交易记录</summary>
                        <table>
                            <thead>
                                <tr>
                                    <th>日期</th>
                                    <th>对方账户</th>
                                    <th>金额</th>
                                    <th>摘要</th>
                                </tr>
                            </thead>
                            <tbody>
                                {% for trans in path.transactions[:5] %}
                                <tr>
                                    <td>{{ trans.transaction_date.strftime('%Y-%m-%d') }}</td>
                                    <td>{{ trans.counterparty_name }}</td>
                                    <td>{{ "%.2f"|format(trans.amount) }}</td>
                                    <td>{{ trans.transaction_summary }}</td>
                                </tr>
                                {% endfor %}
                                {% if path.transactions|length > 5 %}
                                <tr>
                                    <td colspan="4">... 还有 {{ path.transactions|length - 5 }} 笔交易</td>
                                </tr>
                                {% endif %}
                            </tbody>
                        </table>
                    </details>
                </div>
                {% endfor %}
            </div>
            {% endif %}
            
            <!-- 账户分析 -->
            <div class="section">
                <h2>🏦 账户分析</h2>
                <table>
                    <thead>
                        <tr>
                            <th>账户类型</th>
                            <th>账户数量</th>
                            <th>占比</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for type, count in account_analysis.by_type.items() %}
                        <tr>
                            <td>{{ type }}</td>
                            <td>{{ count }}</td>
                            <td>{{ "%.1f"|format(count/summary.total_accounts*100) }}%</td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
            
            <!-- 交易分析 -->
            <div class="section">
                <h2>💰 交易分析</h2>
                <table>
                    <thead>
                        <tr>
                            <th>统计项目</th>
                            <th>数值</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td>总交易笔数</td>
                            <td>{{ transaction_analysis.by_type.get('转出', 0) + transaction_analysis.by_type.get('转入', 0) }}</td>
                        </tr>
                        <tr>
                            <td>转出交易笔数</td>
                            <td>{{ transaction_analysis.by_type.get('转出', 0) }}</td>
                        </tr>
                        <tr>
                            <td>转入交易笔数</td>
                            <td>{{ transaction_analysis.by_type.get('转入', 0) }}</td>
                        </tr>
                        <tr class="highlight">
                            <td>平均每笔交易金额</td>
                            <td>{{ "%.2f"|format(transaction_analysis.amount_distribution.average) }} 元</td>
                        </tr>
                        <tr>
                            <td>最大单笔交易</td>
                            <td>{{ "%.2f"|format(transaction_analysis.amount_distribution.max) }} 元</td>
                        </tr>
                    </tbody>
                </table>
            </div>
            
            <!-- 风险规则说明 -->
            <div class="section">
                <h2>📋 风险识别规则</h2>
                <table>
                    <thead>
                        <tr>
                            <th>规则名称</th>
                            <th>描述</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for rule_key, rule in risk_rules.items() %}
                        <tr>
                            <td>{{ rule.name }}</td>
                            <td>{{ rule.description }}</td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
            
            <div style="text-align: center; margin-top: 30px; color: #666; font-size: 14px;">
                <p>本报告由银行资金流向分析系统自动生成</p>
                <p>如有疑问，请联系系统管理员</p>
            </div>
        </body>
        </html>
        """


# 便捷函数
def generate_bank_flow_report(
    analyzer: BankFlowAnalyzer, suspicious_paths: List[FlowPath] = None, format: str = "html"
) -> str:
    """生成银行流水分析报告的便捷函数"""
    generator = ReportGenerator(analyzer)
    return generator.generate_comprehensive_report(suspicious_paths, format)
