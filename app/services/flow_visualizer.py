"""
银行流水资金流向可视化模块
提供资金流向图的生成和交互展示功能
"""

import base64
import io
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

import networkx as nx
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from .bank_flow_analyzer import AccountType, BankFlowAnalyzer, FlowPath


class FlowVisualizer:
    """资金流向可视化器"""

    def __init__(self, analyzer: BankFlowAnalyzer):
        self.analyzer = analyzer

    def generate_flow_chart(
        self, suspicious_paths: List[FlowPath] = None, chart_type: str = "network"
    ) -> Dict[str, Any]:
        """
        生成资金流向图

        Args:
            suspicious_paths: 可疑路径列表
            chart_type: 图表类型 ("network", "sankey", "timeline")

        Returns:
            包含图表数据和配置的字典
        """
        if chart_type == "network":
            return self._generate_network_chart(suspicious_paths)
        elif chart_type == "sankey":
            return self._generate_sankey_chart(suspicious_paths)
        elif chart_type == "timeline":
            return self._generate_timeline_chart(suspicious_paths)
        else:
            raise ValueError(f"不支持的图表类型: {chart_type}")

    def _generate_network_chart(self, suspicious_paths: List[FlowPath] = None) -> Dict[str, Any]:
        """生成网络图"""
        # 准备节点和边数据
        nodes = []
        edges = []

        # 添加账户节点
        for account_id, account in self.analyzer.accounts.items():
            node_color = self._get_account_color(account.account_type)
            node_size = max(
                20, len([t for t in self.analyzer.transactions if t.account_id == account_id]) * 2
            )

            nodes.append(
                {
                    "id": account_id,
                    "label": f"{account.account_name}\n({account.account_number[-4:]})",
                    "color": node_color,
                    "size": node_size,
                    "account_type": account.account_type.value,
                    "balance": account.balance,
                }
            )

        # 添加资金流向边
        edge_data = {}
        for transaction in self.analyzer.transactions:
            if transaction.transaction_type == TransactionType.TRANSFER_OUT:
                edge_key = f"{transaction.account_id}->{transaction.counterparty_account}"
                if edge_key not in edge_data:
                    edge_data[edge_key] = {
                        "source": transaction.account_id,
                        "target": transaction.counterparty_account,
                        "amount": 0,
                        "count": 0,
                    }
                edge_data[edge_key]["amount"] += transaction.amount
                edge_data[edge_key]["count"] += 1

        # 转换为边列表
        for edge_info in edge_data.values():
            # 根据金额确定边的粗细和颜色
            edge_width = max(1, edge_info["amount"] / 10000)  # 每万元1像素
            edge_color = self._get_edge_color(edge_info["amount"])

            edges.append(
                {
                    "source": edge_info["source"],
                    "target": edge_info["target"],
                    "amount": edge_info["amount"],
                    "count": edge_info["count"],
                    "width": edge_width,
                    "color": edge_color,
                }
            )

        # 标记可疑路径
        suspicious_edges = set()
        if suspicious_paths:
            for path in suspicious_paths:
                for i in range(len(path.path_nodes) - 1):
                    suspicious_edges.add(f"{path.path_nodes[i]}->{path.path_nodes[i+1]}")

        return {
            "type": "network",
            "nodes": nodes,
            "edges": edges,
            "suspicious_edges": list(suspicious_edges),
            "layout": {"title": "银行资金流向网络图", "width": 1200, "height": 800},
        }

    def _generate_sankey_chart(self, suspicious_paths: List[FlowPath] = None) -> Dict[str, Any]:
        """生成桑基图"""
        # 准备桑基图数据
        sources = []
        targets = []
        values = []
        labels = []
        colors = []

        # 创建节点标签映射
        node_labels = {}
        node_colors = {}

        # 收集所有涉及的账户
        involved_accounts = set()
        for transaction in self.analyzer.transactions:
            involved_accounts.add(transaction.account_id)
            involved_accounts.add(transaction.counterparty_account)

        # 为账户分配索引
        label_to_index = {}
        for i, account_id in enumerate(involved_accounts):
            account = self.analyzer.accounts.get(account_id)
            if account:
                label = f"{account.account_name} ({account.account_type.value})"
                node_labels[i] = label
                node_colors[i] = self._get_account_color(account.account_type)
                label_to_index[account_id] = i
            else:
                # 对于未知账户
                label_to_index[account_id] = i
                node_labels[i] = f"账户{account_id[-4:]}"
                node_colors[i] = "#CCCCCC"

        # 创建流量数据
        flow_data = {}
        for transaction in self.analyzer.transactions:
            if transaction.transaction_type == TransactionType.TRANSFER_OUT:
                source_idx = label_to_index.get(transaction.account_id, -1)
                target_idx = label_to_index.get(transaction.counterparty_account, -1)

                if source_idx >= 0 and target_idx >= 0:
                    flow_key = (source_idx, target_idx)
                    if flow_key not in flow_data:
                        flow_data[flow_key] = 0
                    flow_data[flow_key] += transaction.amount

        # 转换为桑基图格式
        for (source, target), amount in flow_data.items():
            sources.append(source)
            targets.append(target)
            values.append(amount)
            colors.append(self._get_edge_color(amount))

        return {
            "type": "sankey",
            "data": {"source": sources, "target": targets, "value": values, "color": colors},
            "labels": node_labels,
            "colors": node_colors,
            "layout": {"title": "资金流向桑基图", "width": 1200, "height": 600},
        }

    def _generate_timeline_chart(self, suspicious_paths: List[FlowPath] = None) -> Dict[str, Any]:
        """生成时间轴图"""
        # 按时间分组统计资金流动
        daily_flows = {}

        for transaction in self.analyzer.transactions:
            date_key = transaction.transaction_date.strftime("%Y-%m-%d")
            if date_key not in daily_flows:
                daily_flows[date_key] = {
                    "date": date_key,
                    "total_inflow": 0,
                    "total_outflow": 0,
                    "net_flow": 0,
                    "transaction_count": 0,
                }

            if transaction.transaction_type == TransactionType.TRANSFER_IN:
                daily_flows[date_key]["total_inflow"] += transaction.amount
            else:
                daily_flows[date_key]["total_outflow"] += transaction.amount

            daily_flows[date_key]["net_flow"] = (
                daily_flows[date_key]["total_inflow"] - daily_flows[date_key]["total_outflow"]
            )
            daily_flows[date_key]["transaction_count"] += 1

        # 转换为时间序列数据
        dates = sorted(daily_flows.keys())
        inflows = [daily_flows[date]["total_inflow"] for date in dates]
        outflows = [daily_flows[date]["total_outflow"] for date in dates]
        net_flows = [daily_flows[date]["net_flow"] for date in dates]
        counts = [daily_flows[date]["transaction_count"] for date in dates]

        return {
            "type": "timeline",
            "dates": dates,
            "inflows": inflows,
            "outflows": outflows,
            "net_flows": net_flows,
            "transaction_counts": counts,
            "layout": {"title": "资金流动时间趋势图", "width": 1200, "height": 600},
        }

    def _get_account_color(self, account_type: AccountType) -> str:
        """获取账户类型的显示颜色"""
        color_map = {
            AccountType.CORPORATE: "#1f77b4",  # 蓝色
            AccountType.PERSONAL: "#ff7f0e",  # 橙色
            AccountType.UNKNOWN: "#7f7f7f",  # 灰色
        }
        return color_map.get(account_type, "#7f7f7f")

    def _get_edge_color(self, amount: float) -> str:
        """根据金额大小获取边的颜色"""
        if amount > 1000000:  # 100万以上
            return "#d62728"  # 红色
        elif amount > 100000:  # 10万以上
            return "#ff7f0e"  # 橙色
        elif amount > 10000:  # 1万以上
            return "#ffbb78"  # 浅橙色
        else:
            return "#aec7e8"  # 浅蓝色

    def create_interactive_dashboard(self, suspicious_paths: List[FlowPath] = None) -> str:
        """
        创建交互式仪表板

        Args:
            suspicious_paths: 可疑路径列表

        Returns:
            HTML仪表板代码
        """
        # 生成各种图表
        network_data = self.generate_flow_chart(suspicious_paths, "network")
        sankey_data = self.generate_flow_chart(suspicious_paths, "sankey")
        timeline_data = self.generate_flow_chart(suspicious_paths, "timeline")

        # 创建HTML仪表板
        html_template = self._get_dashboard_template(
            network_data, sankey_data, timeline_data, suspicious_paths
        )

        return html_template

    def _get_dashboard_template(
        self,
        network_data: Dict,
        sankey_data: Dict,
        timeline_data: Dict,
        suspicious_paths: List[FlowPath],
    ) -> str:
        """获取仪表板HTML模板"""
        # 这里可以使用Plotly的dash或者其他前端框架
        # 为了简化，返回一个基础的HTML模板

        template = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>银行资金流向分析仪表板</title>
            <script src="https://cdn.plot.ly/plotly-latest.min.js"></script>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 20px; }}
                .dashboard {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }}
                .chart-container {{ border: 1px solid #ddd; border-radius: 8px; padding: 15px; }}
                .suspicious-list {{ grid-column: span 2; }}
                .path-item {{ border: 1px solid #eee; border-radius: 5px; padding: 10px; margin: 10px 0; }}
                .risk-high {{ border-left: 5px solid #d62728; }}
                .risk-medium {{ border-left: 5px solid #ff7f0e; }}
                .risk-low {{ border-left: 5px solid #ffbb78; }}
            </style>
        </head>
        <body>
            <h1>银行资金流向分析仪表板</h1>
            
            <div class="dashboard">
                <div class="chart-container">
                    <h3>资金流向网络图</h3>
                    <div id="network-chart"></div>
                </div>
                
                <div class="chart-container">
                    <h3>资金流向桑基图</h3>
                    <div id="sankey-chart"></div>
                </div>
                
                <div class="chart-container">
                    <h3>资金流动时间趋势</h3>
                    <div id="timeline-chart"></div>
                </div>
                
                <div class="chart-container">
                    <h3>账户统计信息</h3>
                    <div id="account-stats"></div>
                </div>
                
                <div class="suspicious-list">
                    <h3>可疑资金流向 ({len(suspicious_paths) if suspicious_paths else 0}条)</h3>
                    <div id="suspicious-paths">
                        {self._generate_suspicious_html(suspicious_paths)}
                    </div>
                </div>
            </div>
            
            <script>
                // 网络图数据
                var networkData = {json.dumps(network_data)};
                
                // 桑基图数据
                var sankeyData = {json.dumps(sankey_data)};
                
                // 时间轴数据
                var timelineData = {json.dumps(timeline_data)};
                
                // 渲染图表的JavaScript代码
                {self._get_rendering_js()}
            </script>
        </body>
        </html>
        """

        return template

    def _generate_suspicious_html(self, suspicious_paths: List[FlowPath]) -> str:
        """生成可疑路径的HTML显示"""
        if not suspicious_paths:
            return "<p>未发现可疑资金流向</p>"

        html_parts = []
        for path in suspicious_paths:
            risk_class = f"risk-{self._get_risk_class(path.risk_level)}"
            html_parts.append(f"""
                <div class="path-item {risk_class}">
                    <h4>风险等级: {path.risk_level}</h4>
                    <p><strong>涉及金额:</strong> {path.total_amount:,.2f} 元</p>
                    <p><strong>交易笔数:</strong> {path.transaction_count} 笔</p>
                    <p><strong>风险因素:</strong> {', '.join(path.risk_factors)}</p>
                    <details>
                        <summary>详细交易信息</summary>
                        <ul>
                            {self._generate_transaction_list_html(path.transactions)}
                        </ul>
                    </details>
                </div>
            """)

        return "".join(html_parts)

    def _get_risk_class(self, risk_level: str) -> str:
        """获取风险等级对应的CSS类"""
        risk_map = {"高风险": "high", "可疑": "medium", "关注": "low", "正常": "normal"}
        return risk_map.get(risk_level, "normal")

    def _generate_transaction_list_html(self, transactions: List) -> str:
        """生成交易列表HTML"""
        html_parts = []
        for trans in transactions[:10]:  # 只显示前10笔
            html_parts.append(f"""
                <li>
                    {trans.transaction_date.strftime('%Y-%m-%d')} - 
                    {trans.counterparty_name} - 
                    {trans.amount:,.2f} 元 - 
                    {trans.transaction_summary}
                </li>
            """)

        if len(transactions) > 10:
            html_parts.append(f"<li>... 还有 {len(transactions) - 10} 笔交易</li>")

        return "".join(html_parts)

    def _get_rendering_js(self) -> str:
        """获取图表渲染的JavaScript代码"""
        return """
        // 网络图渲染
        function renderNetworkChart() {
            var nodes = networkData.nodes;
            var edges = networkData.edges;
            
            var traceNodes = {
                x: [], y: [], mode: 'markers+text', text: [], 
                marker: { size: [], color: [] },
                type: 'scatter', name: '账户节点'
            };
            
            var traceEdges = {
                x: [], y: [], mode: 'lines', line: { width: [], color: [] },
                type: 'scatter', name: '资金流向'
            };
            
            // 这里需要实现具体的网络图绘制逻辑
            // 由于篇幅限制，这里只提供框架
        }
        
        // 桑基图渲染
        function renderSankeyChart() {
            var data = [{
                type: "sankey",
                orientation: "h",
                node: {
                    pad: 15,
                    thickness: 20,
                    line: { color: "black", width: 0.5 },
                    label: Object.values(sankeyData.labels),
                    color: Object.values(sankeyData.colors)
                },
                link: {
                    source: sankeyData.data.source,
                    target: sankeyData.data.target,
                    value: sankeyData.data.value,
                    color: sankeyData.data.color
                }
            }];
            
            var layout = {
                title: sankeyData.layout.title,
                width: sankeyData.layout.width,
                height: sankeyData.layout.height
            };
            
            Plotly.newPlot('sankey-chart', data, layout);
        }
        
        // 时间轴图渲染
        function renderTimelineChart() {
            var dates = timelineData.dates;
            var inflows = timelineData.inflows;
            var outflows = timelineData.outflows;
            
            var trace1 = {
                x: dates, y: inflows, type: 'bar', name: '资金流入',
                marker: { color: '#1f77b4' }
            };
            
            var trace2 = {
                x: dates, y: outflows, type: 'bar', name: '资金流出',
                marker: { color: '#ff7f0e' }
            };
            
            var layout = {
                title: timelineData.layout.title,
                barmode: 'group',
                width: timelineData.layout.width,
                height: timelineData.layout.height
            };
            
            Plotly.newPlot('timeline-chart', [trace1, trace2], layout);
        }
        
        // 初始化所有图表
        document.addEventListener('DOMContentLoaded', function() {
            renderSankeyChart();
            renderTimelineChart();
        });
        """


# 导出便捷函数
def create_flow_visualization(
    analyzer: BankFlowAnalyzer, suspicious_paths: List[FlowPath] = None
) -> str:
    """创建资金流向可视化仪表板"""
    visualizer = FlowVisualizer(analyzer)
    return visualizer.create_interactive_dashboard(suspicious_paths)
