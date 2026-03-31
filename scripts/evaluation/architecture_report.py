#!/usr/bin/env python3
"""
架构评估报告生成器
- 整合分析结果
- 生成问题清单
- 输出多格式报告
"""

import json
import yaml
from pathlib import Path
from typing import Dict, List, Any
from datetime import datetime
import sys

class ArchitectureReportGenerator:
    """架构评估报告生成器"""
    
    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.reports_dir = self.project_path / '.codeartsdoer' / 'specs' / 'audit-system-comprehensive-analysis' / 'reports'
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        
    def generate_report(self) -> Dict:
        """生成架构评估报告"""
        print("开始生成架构评估报告...")
        
        # 1. 加载各分析结果
        layer_report = self._load_layer_report()
        coupling_report = self._load_coupling_report()
        dependency_report = self._load_dependency_report()
        
        # 2. 统一数据格式
        unified_data = self._unify_data(layer_report, coupling_report, dependency_report)
        
        # 3. 按严重程度分类问题
        classified_issues = self._classify_issues(unified_data)
        
        # 4. 生成改进建议
        recommendations = self._generate_recommendations(unified_data, classified_issues)
        
        # 5. 计算架构评分
        scores = self._calculate_scores(unified_data, classified_issues)
        
        # 6. 生成综合报告
        report = self._create_comprehensive_report(
            unified_data, classified_issues, recommendations, scores
        )
        
        return report
    
    def _load_layer_report(self) -> Dict:
        """加载分层架构分析报告"""
        report_path = self.reports_dir / 'layer_analysis_report.json'
        if report_path.exists():
            with open(report_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        else:
            print(f"警告: 分层架构分析报告不存在: {report_path}")
            return {
                'summary': {'total_violations': 0, 'critical_violations': 0, 'high_violations': 0},
                'violations': []
            }
    
    def _load_coupling_report(self) -> Dict:
        """加载模块耦合度分析报告"""
        report_path = self.reports_dir / 'coupling_analysis_report.json'
        if report_path.exists():
            with open(report_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        else:
            print(f"警告: 模块耦合度分析报告不存在: {report_path}")
            return {
                'summary': {'high_coupling_modules': 0, 'problematic_modules': 0},
                'high_coupling_modules': [],
                'problematic_modules': []
            }
    
    def _load_dependency_report(self) -> Dict:
        """加载服务依赖关系分析报告"""
        report_path = self.reports_dir / 'dependency_analysis_report.json'
        if report_path.exists():
            with open(report_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        else:
            print(f"警告: 服务依赖关系分析报告不存在: {report_path}")
            return {
                'summary': {'circular_dependencies_count': 0, 'deep_dependencies_count': 0},
                'circular_dependencies': [],
                'deep_dependencies': []
            }
    
    def _unify_data(self, layer_report: Dict, coupling_report: Dict, dependency_report: Dict) -> Dict:
        """统一数据格式"""
        print("统一数据格式...")
        
        unified_data = {
            'timestamp': datetime.now().isoformat(),
            'project_path': str(self.project_path),
            'layer_analysis': {
                'summary': layer_report.get('summary', {}),
                'violations': layer_report.get('violations', []),
                'layer_statistics': layer_report.get('layer_statistics', {})
            },
            'coupling_analysis': {
                'summary': coupling_report.get('summary', {}),
                'high_coupling_modules': coupling_report.get('high_coupling_modules', []),
                'problematic_modules': coupling_report.get('problematic_modules', []),
                'coupling_metrics': coupling_report.get('coupling_metrics', {})
            },
            'dependency_analysis': {
                'summary': dependency_report.get('summary', {}),
                'circular_dependencies': dependency_report.get('circular_dependencies', []),
                'deep_dependencies': dependency_report.get('deep_dependencies', []),
                'high_fan_in_services': dependency_report.get('high_fan_in_services', []),
                'high_fan_out_services': dependency_report.get('high_fan_out_services', [])
            }
        }
        
        return unified_data
    
    def _classify_issues(self, unified_data: Dict) -> Dict:
        """按严重程度分类问题"""
        print("分类问题...")
        
        issues = {
            'critical': [],
            'high': [],
            'medium': [],
            'low': []
        }
        
        # 分层架构问题
        for violation in unified_data['layer_analysis']['violations']:
            severity = violation.get('severity', 'medium')
            issues[severity].append({
                'type': 'layer_violation',
                'severity': severity,
                'description': violation.get('description', ''),
                'source': violation.get('source_file', ''),
                'details': violation
            })
        
        # 循环依赖问题
        for circular_dep in unified_data['dependency_analysis']['circular_dependencies']:
            issues['critical'].append({
                'type': 'circular_dependency',
                'severity': 'critical',
                'description': circular_dep.get('description', ''),
                'source': ', '.join(circular_dep.get('services', [])),
                'details': circular_dep
            })
        
        # 深度依赖问题
        for deep_dep in unified_data['dependency_analysis']['deep_dependencies']:
            if deep_dep.get('depth', 0) >= 5:
                issues['high'].append({
                    'type': 'deep_dependency',
                    'severity': 'high',
                    'description': f"深度依赖链: {deep_dep.get('service')} (深度: {deep_dep.get('depth')})",
                    'source': deep_dep.get('service', ''),
                    'details': deep_dep
                })
            else:
                issues['medium'].append({
                    'type': 'deep_dependency',
                    'severity': 'medium',
                    'description': f"深度依赖链: {deep_dep.get('service')} (深度: {deep_dep.get('depth')})",
                    'source': deep_dep.get('service', ''),
                    'details': deep_dep
                })
        
        # 高耦合模块问题
        for module in unified_data['coupling_analysis']['high_coupling_modules']:
            total_coupling = module.get('total_coupling', 0)
            if total_coupling >= 15:
                issues['high'].append({
                    'type': 'high_coupling',
                    'severity': 'high',
                    'description': f"高耦合模块: {module.get('module')} (总耦合度: {total_coupling})",
                    'source': module.get('module', ''),
                    'details': module
                })
            else:
                issues['medium'].append({
                    'type': 'high_coupling',
                    'severity': 'medium',
                    'description': f"高耦合模块: {module.get('module')} (总耦合度: {total_coupling})",
                    'source': module.get('module', ''),
                    'details': module
                })
        
        # 问题模块
        for module in unified_data['coupling_analysis']['problematic_modules']:
            issues['medium'].append({
                'type': 'problematic_module',
                'severity': 'medium',
                'description': f"问题模块: {module.get('module')} - {', '.join(module.get('issues', []))}",
                'source': module.get('module', ''),
                'details': module
            })
        
        # 高扇入/扇出问题
        for service in unified_data['dependency_analysis']['high_fan_in_services']:
            issues['medium'].append({
                'type': 'high_fan_in',
                'severity': 'medium',
                'description': f"高扇入服务: {service.get('service')} (扇入数: {service.get('fan_in')})",
                'source': service.get('service', ''),
                'details': service
            })
        
        for service in unified_data['dependency_analysis']['high_fan_out_services']:
            issues['medium'].append({
                'type': 'high_fan_out',
                'severity': 'medium',
                'description': f"高扇出服务: {service.get('service')} (扇出数: {service.get('fan_out')})",
                'source': service.get('service', ''),
                'details': service
            })
        
        return issues
    
    def _generate_recommendations(self, unified_data: Dict, classified_issues: Dict) -> List[Dict]:
        """生成改进建议"""
        print("生成改进建议...")
        
        recommendations = []
        
        # 基于分层架构问题的建议
        if classified_issues['critical'] or classified_issues['high']:
            recommendations.append({
                'priority': 'high',
                'category': 'architecture',
                'title': '修复架构违规',
                'description': '修复分层架构违规和循环依赖问题',
                'details': [
                    '重构违反分层原则的代码',
                    '消除循环依赖',
                    '确保上层模块不依赖下层模块'
                ],
                'estimated_effort': 'medium'
            })
        
        # 基于耦合度问题的建议
        high_coupling_count = len([i for i in classified_issues['high'] if i['type'] == 'high_coupling'])
        if high_coupling_count > 0:
            recommendations.append({
                'priority': 'high',
                'category': 'coupling',
                'title': '降低模块耦合度',
                'description': '重构高耦合模块，降低模块间依赖',
                'details': [
                    '使用接口隔离原则',
                    '引入中间层或适配器',
                    '拆分职责过重的模块'
                ],
                'estimated_effort': 'high'
            })
        
        # 基于依赖问题的建议
        if unified_data['dependency_analysis']['summary'].get('deep_dependencies_count', 0) > 0:
            recommendations.append({
                'priority': 'medium',
                'category': 'dependency',
                'title': '简化依赖链',
                'description': '减少深度依赖链，降低系统复杂度',
                'details': [
                    '合并相关服务',
                    '使用门面模式',
                    '异步初始化'
                ],
                'estimated_effort': 'medium'
            })
        
        # 基于扇入/扇出问题的建议
        high_fan_count = (
            unified_data['dependency_analysis']['summary'].get('high_fan_in_count', 0) +
            unified_data['dependency_analysis']['summary'].get('high_fan_out_count', 0)
        )
        if high_fan_count > 0:
            recommendations.append({
                'priority': 'medium',
                'category': 'dependency',
                'title': '优化服务依赖',
                'description': '优化高扇入/扇出服务的依赖关系',
                'details': [
                    '保护高扇入服务的接口稳定性',
                    '拆分高扇出服务的职责',
                    '使用依赖注入最佳实践'
                ],
                'estimated_effort': 'medium'
            })
        
        # 通用架构改进建议
        recommendations.extend([
            {
                'priority': 'low',
                'category': 'documentation',
                'title': '完善架构文档',
                'description': '创建和维护系统架构文档',
                'details': [
                    '绘制架构图',
                    '文档化各层职责',
                    '记录设计决策'
                ],
                'estimated_effort': 'low'
            },
            {
                'priority': 'low',
                'category': 'testing',
                'title': '增加架构测试',
                'description': '添加架构约束测试',
                'details': [
                    '测试分层约束',
                    '测试依赖关系',
                    '测试接口稳定性'
                ],
                'estimated_effort': 'medium'
            }
        ])
        
        return recommendations
    
    def _calculate_scores(self, unified_data: Dict, classified_issues: Dict) -> Dict:
        """计算架构评分"""
        print("计算架构评分...")
        
        # 基础分数
        base_score = 100
        
        # 扣分项
        deductions = 0
        
        # 分层架构违规扣分
        layer_violations = unified_data['layer_analysis']['summary']
        deductions += layer_violations.get('critical_violations', 0) * 10
        deductions += layer_violations.get('high_violations', 0) * 5
        deductions += layer_violations.get('medium_violations', 0) * 2
        deductions += layer_violations.get('low_violations', 0) * 1
        
        # 循环依赖扣分
        circular_deps = unified_data['dependency_analysis']['summary'].get('circular_dependencies_count', 0)
        deductions += circular_deps * 15
        
        # 高耦合模块扣分
        high_coupling = unified_data['coupling_analysis']['summary'].get('high_coupling_modules', 0)
        deductions += high_coupling * 3
        
        # 问题模块扣分
        problematic_modules = unified_data['coupling_analysis']['summary'].get('problematic_modules', 0)
        deductions += problematic_modules * 2
        
        # 深度依赖扣分
        deep_deps = unified_data['dependency_analysis']['summary'].get('deep_dependencies_count', 0)
        deductions += deep_deps * 2
        
        # 高扇入/扇出扣分
        high_fan = (
            unified_data['dependency_analysis']['summary'].get('high_fan_in_count', 0) +
            unified_data['dependency_analysis']['summary'].get('high_fan_out_count', 0)
        )
        deductions += high_fan * 1
        
        # 计算最终分数
        final_score = max(0, base_score - deductions)
        
        # 评分等级
        if final_score >= 90:
            grade = 'A'
            assessment = '优秀'
        elif final_score >= 80:
            grade = 'B'
            assessment = '良好'
        elif final_score >= 70:
            grade = 'C'
            assessment = '一般'
        elif final_score >= 60:
            grade = 'D'
            assessment = '及格'
        else:
            grade = 'F'
            assessment = '不及格'
        
        scores = {
            'base_score': base_score,
            'deductions': deductions,
            'final_score': final_score,
            'grade': grade,
            'assessment': assessment,
            'breakdown': {
                'layer_architecture': {
                    'score': max(0, 30 - (layer_violations.get('critical_violations', 0) * 10 +
                                         layer_violations.get('high_violations', 0) * 5 +
                                         layer_violations.get('medium_violations', 0) * 2 +
                                         layer_violations.get('low_violations', 0) * 1)),
                    'max_score': 30
                },
                'coupling': {
                    'score': max(0, 25 - (high_coupling * 3 + problematic_modules * 2)),
                    'max_score': 25
                },
                'dependency_management': {
                    'score': max(0, 25 - (circular_deps * 15 + deep_deps * 2 + high_fan * 1)),
                    'max_score': 25
                },
                'modularity': {
                    'score': max(0, 20 - (high_coupling * 2 + problematic_modules * 1)),
                    'max_score': 20
                }
            }
        }
        
        return scores
    
    def _create_comprehensive_report(self, unified_data: Dict, classified_issues: Dict, 
                                    recommendations: List[Dict], scores: Dict) -> Dict:
        """创建综合报告"""
        print("创建综合报告...")
        
        report = {
            'metadata': {
                'generated_at': datetime.now().isoformat(),
                'project': str(self.project_path),
                'report_version': '1.0'
            },
            'executive_summary': {
                'overall_score': scores['final_score'],
                'grade': scores['grade'],
                'assessment': scores['assessment'],
                'total_issues': sum(len(issues) for issues in classified_issues.values()),
                'critical_issues': len(classified_issues['critical']),
                'high_issues': len(classified_issues['high']),
                'medium_issues': len(classified_issues['medium']),
                'low_issues': len(classified_issues['low'])
            },
            'detailed_analysis': unified_data,
            'issue_classification': classified_issues,
            'recommendations': recommendations,
            'scores': scores,
            'action_plan': self._create_action_plan(classified_issues, recommendations)
        }
        
        return report
    
    def _create_action_plan(self, classified_issues: Dict, recommendations: List[Dict]) -> List[Dict]:
        """创建行动计划"""
        action_plan = []
        
        # 紧急行动（关键问题）
        if classified_issues['critical']:
            action_plan.append({
                'priority': 'urgent',
                'timeline': '立即',
                'actions': [
                    '修复所有循环依赖',
                    '解决严重的架构违规',
                    '确保系统可启动'
                ],
                'owner': '架构团队',
                'dependencies': []
            })
        
        # 高优先级行动
        if classified_issues['high']:
            action_plan.append({
                'priority': 'high',
                'timeline': '1-2周',
                'actions': [
                    '修复高优先级架构问题',
                    '降低高耦合模块的耦合度',
                    '优化关键服务依赖'
                ],
                'owner': '开发团队',
                'dependencies': ['urgent_actions']
            })
        
        # 中优先级行动
        if classified_issues['medium']:
            action_plan.append({
                'priority': 'medium',
                'timeline': '1个月',
                'actions': [
                    '修复中等优先级问题',
                    '优化模块设计',
                    '改进服务依赖管理'
                ],
                'owner': '开发团队',
                'dependencies': ['high_priority_actions']
            })
        
        # 低优先级行动
        if classified_issues['low'] or recommendations:
            action_plan.append({
                'priority': 'low',
                'timeline': '长期',
                'actions': [
                    '完善架构文档',
                    '增加架构测试',
                    '持续监控架构质量'
                ],
                'owner': '架构团队',
                'dependencies': ['medium_priority_actions']
            })
        
        return action_plan
    
    def save_reports(self, report: Dict):
        """保存报告到文件"""
        print("保存报告...")
        
        # 保存JSON报告
        json_path = self.reports_dir / 'architecture_comprehensive_report.json'
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        
        # 保存YAML报告
        yaml_path = self.reports_dir / 'architecture_comprehensive_report.yaml'
        with open(yaml_path, 'w', encoding='utf-8') as f:
            yaml.dump(report, f, default_flow_style=False, allow_unicode=True)
        
        # 保存Markdown报告
        md_path = self.reports_dir / 'architecture_comprehensive_report.md'
        self._generate_markdown_report(report, md_path)
        
        # 保存HTML报告
        html_path = self.reports_dir / 'architecture_comprehensive_report.html'
        self._generate_html_report(report, html_path)
        
        print(f"报告已保存到: {json_path}")
        print(f"报告已保存到: {yaml_path}")
        print(f"报告已保存到: {md_path}")
        print(f"报告已保存到: {html_path}")
        
        return str(json_path), str(yaml_path), str(md_path), str(html_path)
    
    def _generate_markdown_report(self, report: Dict, output_path: Path):
        """生成Markdown格式报告"""
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("# 架构评估综合报告\n\n")
            
            # 元数据
            f.write("## 报告信息\n\n")
            f.write(f"- **生成时间**: {report['metadata']['generated_at']}\n")
            f.write(f"- **项目路径**: {report['metadata']['project']}\n")
            f.write(f"- **报告版本**: {report['metadata']['report_version']}\n\n")
            
            # 执行摘要
            f.write("## 执行摘要\n\n")
            f.write(f"### 总体评分: {report['executive_summary']['overall_score']}/100 ({report['executive_summary']['grade']} - {report['executive_summary']['assessment']})\n\n")
            f.write(f"- **总问题数**: {report['executive_summary']['total_issues']}\n")
            f.write(f"- **关键问题**: {report['executive_summary']['critical_issues']}\n")
            f.write(f"- **高优先级问题**: {report['executive_summary']['high_issues']}\n")
            f.write(f"- **中优先级问题**: {report['executive_summary']['medium_issues']}\n")
            f.write(f"- **低优先级问题**: {report['executive_summary']['low_issues']}\n\n")
            
            # 评分详情
            f.write("## 评分详情\n\n")
            f.write("| 维度 | 得分 | 满分 | 百分比 |\n")
            f.write("|------|------|------|--------|\n")
            for dimension, score_info in report['scores']['breakdown'].items():
                percentage = (score_info['score'] / score_info['max_score']) * 100
                f.write(f"| {dimension.replace('_', ' ').title()} | {score_info['score']} | {score_info['max_score']} | {percentage:.1f}% |\n")
            f.write(f"| **总计** | **{report['scores']['final_score']}** | **100** | **{report['scores']['final_score']}%** |\n\n")
            
            # 问题分类
            f.write("## 问题分类\n\n")
            for severity in ['critical', 'high', 'medium', 'low']:
                issues = report['issue_classification'][severity]
                if issues:
                    f.write(f"### {severity.title()} 优先级问题 ({len(issues)}个)\n\n")
                    for i, issue in enumerate(issues, 1):
                        f.write(f"#### {i}. {issue['type'].replace('_', ' ').title()}\n")
                        f.write(f"- **描述**: {issue['description']}\n")
                        f.write(f"- **来源**: {issue['source']}\n")
                        f.write(f"- **严重程度**: {issue['severity']}\n")
                        if 'details' in issue:
                            f.write(f"- **详情**: {json.dumps(issue['details'], indent=2, ensure_ascii=False)}\n")
                        f.write("\n")
            
            # 改进建议
            f.write("## 改进建议\n\n")
            for i, rec in enumerate(report['recommendations'], 1):
                f.write(f"### {i}. {rec['title']}\n")
                f.write(f"- **优先级**: {rec['priority']}\n")
                f.write(f"- **类别**: {rec['category']}\n")
                f.write(f"- **描述**: {rec['description']}\n")
                f.write(f"- **预估工作量**: {rec['estimated_effort']}\n")
                f.write(f"- **具体行动**:\n")
                for detail in rec['details']:
                    f.write(f"  - {detail}\n")
                f.write("\n")
            
            # 行动计划
            f.write("## 行动计划\n\n")
            for action in report['action_plan']:
                f.write(f"### {action['priority'].title()} 优先级\n")
                f.write(f"- **时间线**: {action['timeline']}\n")
                f.write(f"- **负责人**: {action['owner']}\n")
                f.write(f"- **依赖**: {', '.join(action['dependencies']) if action['dependencies'] else '无'}\n")
                f.write(f"- **行动项**:\n")
                for act in action['actions']:
                    f.write(f"  - {act}\n")
                f.write("\n")
            
            # 总结
            f.write("## 总结\n\n")
            if report['executive_summary']['critical_issues'] > 0:
                f.write("⚠️ **系统存在关键架构问题，需要立即修复**\n\n")
                f.write("发现的关键问题包括循环依赖和严重的架构违规，这些问题可能导致系统不稳定、难以维护和扩展困难。\n")
            elif report['executive_summary']['high_issues'] > 0:
                f.write("⚠️ **系统存在高优先级架构问题，建议尽快修复**\n\n")
                f.write("发现的高优先级问题包括高耦合模块和架构违规，建议在近期版本中解决。\n")
            else:
                f.write("✅ **系统架构整体良好**\n\n")
                f.write("未发现关键或高优先级架构问题，系统架构设计合理。\n")
            
            f.write("\n建议按照行动计划逐步改进系统架构，重点关注关键和高优先级问题。\n")
    
    def _generate_html_report(self, report: Dict, output_path: Path):
        """生成HTML格式报告"""
        html_content = f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>架构评估报告 - {report['metadata']['project']}</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 40px; line-height: 1.6; }}
        h1, h2, h3 {{ color: #333; }}
        .summary {{ background: #f5f5f5; padding: 20px; border-radius: 5px; margin-bottom: 20px; }}
        .score {{ font-size: 2em; font-weight: bold; color: #4CAF50; }}
        .critical {{ color: #f44336; }}
        .high {{ color: #ff9800; }}
        .medium {{ color: #ffc107; }}
        .low {{ color: #8bc34a; }}
        table {{ border-collapse: collapse; width: 100%; margin-bottom: 20px; }}
        th, td {{ border: 1px solid #ddd; padding: 12px; text-align: left; }}
        th {{ background-color: #f2f2f2; }}
        tr:nth-child(even) {{ background-color: #f9f9f9; }}
        .recommendation {{ background: #e8f5e8; padding: 15px; margin: 10px 0; border-left: 4px solid #4CAF50; }}
        .action-plan {{ background: #e3f2fd; padding: 15px; margin: 10px 0; border-left: 4px solid #2196F3; }}
    </style>
</head>
<body>
    <h1>架构评估综合报告</h1>
    
    <div class="summary">
        <h2>执行摘要</h2>
        <p><strong>生成时间:</strong> {report['metadata']['generated_at']}</p>
        <p><strong>项目路径:</strong> {report['metadata']['project']}</p>
        <p><strong>总体评分:</strong> <span class="score">{report['executive_summary']['overall_score']}/100 ({report['executive_summary']['grade']})</span></p>
        <p><strong>评估结果:</strong> {report['executive_summary']['assessment']}</p>
        
        <h3>问题统计</h3>
        <p><span class="critical">关键问题: {report['executive_summary']['critical_issues']}</span> | 
           <span class="high">高优先级: {report['executive_summary']['high_issues']}</span> | 
           <span class="medium">中优先级: {report['executive_summary']['medium_issues']}</span> | 
           <span class="low">低优先级: {report['executive_summary']['low_issues']}</span></p>
        <p><strong>总问题数:</strong> {report['executive_summary']['total_issues']}</p>
    </div>
    
    <h2>评分详情</h2>
    <table>
        <tr>
            <th>维度</th>
            <th>得分</th>
            <th>满分</th>
            <th>百分比</th>
        </tr>
"""
        
        for dimension, score_info in report['scores']['breakdown'].items():
            percentage = (score_info['score'] / score_info['max_score']) * 100
            html_content += f"""
        <tr>
            <td>{dimension.replace('_', ' ').title()}</td>
            <td>{score_info['score']}</td>
            <td>{score_info['max_score']}</td>
            <td>{percentage:.1f}%</td>
        </tr>
"""
        
        html_content += f"""
        <tr>
            <td><strong>总计</strong></td>
            <td><strong>{report['scores']['final_score']}</strong></td>
            <td><strong>100</strong></td>
            <td><strong>{report['scores']['final_score']}%</strong></td>
        </tr>
    </table>
    
    <h2>问题分类</h2>
"""
        
        for severity in ['critical', 'high', 'medium', 'low']:
            issues = report['issue_classification'][severity]
            if issues:
                html_content += f"""
    <h3>{severity.title()} 优先级问题 ({len(issues)}个)</h3>
    <table>
        <tr>
            <th>#</th>
            <th>类型</th>
            <th>描述</th>
            <th>来源</th>
            <th>严重程度</th>
        </tr>
"""
                for i, issue in enumerate(issues, 1):
                    html_content += f"""
        <tr>
            <td>{i}</td>
            <td>{issue['type'].replace('_', ' ').title()}</td>
            <td>{issue['description']}</td>
            <td>{issue['source']}</td>
            <td class="{issue['severity']}">{issue['severity']}</td>
        </tr>
"""
                html_content += """
    </table>
"""
        
        html_content += """
    <h2>改进建议</h2>
"""
        
        for i, rec in enumerate(report['recommendations'], 1):
            html_content += f"""
    <div class="recommendation">
        <h3>{i}. {rec['title']}</h3>
        <p><strong>优先级:</strong> {rec['priority']} | <strong>类别:</strong> {rec['category']} | <strong>预估工作量:</strong> {rec['estimated_effort']}</p>
        <p><strong>描述:</strong> {rec['description']}</p>
        <p><strong>具体行动:</strong></p>
        <ul>
"""
            for detail in rec['details']:
                html_content += f"            <li>{detail}</li>\n"
            html_content += """
        </ul>
    </div>
"""
        
        html_content += """
    <h2>行动计划</h2>
"""
        
        for action in report['action_plan']:
            html_content += f"""
    <div class="action-plan">
        <h3>{action['priority'].title()} 优先级</h3>
        <p><strong>时间线:</strong> {action['timeline']} | <strong>负责人:</strong> {action['owner']}</p>
        <p><strong>依赖:</strong> {', '.join(action['dependencies']) if action['dependencies'] else '无'}</p>
        <p><strong>行动项:</strong></p>
        <ul>
"""
            for act in action['actions']:
                html_content += f"            <li>{act}</li>\n"
            html_content += """
        </ul>
    </div>
"""
        
        html_content += f"""
    <h2>总结</h2>
    <div class="summary">
"""
        
        if report['executive_summary']['critical_issues'] > 0:
            html_content += """
        <p style="color: #f44336; font-weight: bold;">⚠️ 系统存在关键架构问题，需要立即修复</p>
        <p>发现的关键问题包括循环依赖和严重的架构违规，这些问题可能导致系统不稳定、难以维护和扩展困难。</p>
"""
        elif report['executive_summary']['high_issues'] > 0:
            html_content += """
        <p style="color: #ff9800; font-weight: bold;">⚠️ 系统存在高优先级架构问题，建议尽快修复</p>
        <p>发现的高优先级问题包括高耦合模块和架构违规，建议在近期版本中解决。</p>
"""
        else:
            html_content += """
        <p style="color: #4CAF50; font-weight: bold;">✅ 系统架构整体良好</p>
        <p>未发现关键或高优先级架构问题，系统架构设计合理。</p>
"""
        
        html_content += """
        <p>建议按照行动计划逐步改进系统架构，重点关注关键和高优先级问题。</p>
    </div>
    
    <footer>
        <p>报告生成时间: """ + report['metadata']['generated_at'] + """</p>
        <p>架构评估工具 v1.0</p>
    </footer>
</body>
</html>
"""
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html_content)

def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='架构评估报告生成器')
    parser.add_argument('--project-path', type=str, default='.', 
                       help='项目路径 (默认: 当前目录)')
    
    args = parser.parse_args()
    
    generator = ArchitectureReportGenerator(args.project_path)
    report = generator.generate_report()
    
    # 输出摘要
    print("\n" + "="*50)
    print("架构评估报告生成完成")
    print("="*50)
    print(f"总体评分: {report['executive_summary']['overall_score']}/100 ({report['executive_summary']['grade']})")
    print(f"评估结果: {report['executive_summary']['assessment']}")
    print(f"总问题数: {report['executive_summary']['total_issues']}")
    print(f"关键问题: {report['executive_summary']['critical_issues']}")
    print(f"高优先级问题: {report['executive_summary']['high_issues']}")
    print(f"中优先级问题: {report['executive_summary']['medium_issues']}")
    print(f"低优先级问题: {report['executive_summary']['low_issues']}")
    
    # 保存报告
    json_path, yaml_path, md_path, html_path = generator.save_reports(report)
    
    print(f"\n详细报告已保存:")
    print(f"  JSON格式: {json_path}")
    print(f"  YAML格式: {yaml_path}")
    print(f"  Markdown格式: {md_path}")
    print(f"  HTML格式: {html_path}")

if __name__ == '__main__':
    main()