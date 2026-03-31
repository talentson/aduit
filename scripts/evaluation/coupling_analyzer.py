#!/usr/bin/env python3
"""
模块耦合度分析器
- 使用import-linter或自定义分析
- 计算Ca, Ce, I, A指标
- 生成依赖关系图
"""

import os
import ast
import json
import networkx as nx
from pathlib import Path
from typing import Dict, List, Set, Tuple, Optional
from collections import defaultdict
import matplotlib.pyplot as plt

class CouplingAnalyzer:
    """模块耦合度分析器"""
    
    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.modules = {}  # 模块信息
        self.dependency_graph = nx.DiGraph()  # 依赖图
        self.coupling_metrics = {}  # 耦合度指标
        self.high_coupling_modules = []  # 高耦合模块
        
    def analyze(self) -> Dict:
        """执行模块耦合度分析"""
        print("开始模块耦合度分析...")
        
        # 1. 提取所有Python模块
        self._extract_modules()
        
        # 2. 构建模块依赖图
        self._build_dependency_graph()
        
        # 3. 计算各模块耦合指标
        self._calculate_coupling_metrics()
        
        # 4. 识别高耦合模块
        self._identify_high_coupling_modules()
        
        # 5. 输出耦合度报告
        report = self._generate_report()
        
        return report
    
    def _extract_modules(self):
        """提取所有Python模块"""
        print("提取Python模块...")
        
        for root, dirs, files in os.walk(self.project_path):
            # 跳过隐藏目录和虚拟环境
            if any(part.startswith('.') or part == '__pycache__' for part in Path(root).parts):
                continue
                
            for file in files:
                if file.endswith('.py'):
                    file_path = Path(root) / file
                    relative_path = file_path.relative_to(self.project_path)
                    module_name = self._path_to_module_name(relative_path)
                    
                    # 解析模块信息
                    module_info = self._parse_module_info(file_path, module_name)
                    self.modules[module_name] = module_info
        
        print(f"发现 {len(self.modules)} 个Python模块")
    
    def _path_to_module_name(self, file_path: Path) -> str:
        """将文件路径转换为模块名"""
        # 移除.py扩展名，将路径分隔符替换为点
        module_name = str(file_path).replace('.py', '').replace('\\', '.').replace('/', '.')
        return module_name
    
    def _parse_module_info(self, file_path: Path, module_name: str) -> Dict:
        """解析模块信息"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            tree = ast.parse(content)
            
            # 提取import语句
            imports = []
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imports.append({
                            'module': alias.name,
                            'alias': alias.asname,
                            'type': 'import',
                            'line': node.lineno if hasattr(node, 'lineno') else 0
                        })
                elif isinstance(node, ast.ImportFrom):
                    module = node.module or ''
                    for alias in node.names:
                        imports.append({
                            'module': f"{module}.{alias.name}" if module else alias.name,
                            'alias': alias.asname,
                            'type': 'from_import',
                            'line': node.lineno if hasattr(node, 'lineno') else 0
                        })
            
            # 统计类和方法数量
            class_count = len([node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)])
            function_count = len([node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)])
            
            return {
                'path': str(file_path),
                'imports': imports,
                'class_count': class_count,
                'function_count': function_count,
                'line_count': len(content.splitlines())
            }
            
        except (SyntaxError, UnicodeDecodeError) as e:
            print(f"警告: 无法解析模块 {module_name}: {e}")
            return {
                'path': str(file_path),
                'imports': [],
                'class_count': 0,
                'function_count': 0,
                'line_count': 0
            }
    
    def _build_dependency_graph(self):
        """构建模块依赖图"""
        print("构建模块依赖图...")
        
        # 添加所有模块节点
        for module_name in self.modules:
            self.dependency_graph.add_node(module_name)
        
        # 添加依赖边
        for source_module, module_info in self.modules.items():
            for imp in module_info['imports']:
                target_module = self._resolve_import(imp['module'], source_module)
                if target_module and target_module in self.modules:
                    # 添加从源模块到目标模块的依赖边
                    self.dependency_graph.add_edge(source_module, target_module)
    
    def _resolve_import(self, import_name: str, source_module: str) -> Optional[str]:
        """解析导入语句，返回目标模块名"""
        # 处理相对导入
        if import_name.startswith('.'):
            # 计算相对导入的绝对路径
            source_parts = source_module.split('.')
            import_parts = import_name.split('.')
            
            # 计算相对层级
            dot_count = 0
            for part in import_parts:
                if part == '':
                    dot_count += 1
                else:
                    break
            
            if dot_count > 0:
                # 移除前导点
                actual_import = '.'.join(import_parts[dot_count:])
                # 构建绝对路径
                if dot_count <= len(source_parts):
                    target_parts = source_parts[:len(source_parts)-dot_count] + [actual_import]
                    return '.'.join(target_parts)
        
        # 处理绝对导入
        # 检查是否是项目内的模块
        for module_name in self.modules:
            if module_name == import_name or module_name.endswith('.' + import_name):
                return module_name
        
        # 检查是否是子模块
        if '.' in import_name:
            base_module = import_name.split('.')[0]
            for module_name in self.modules:
                if module_name == base_module or module_name.endswith('.' + base_module):
                    return module_name
        
        return None
    
    def _calculate_coupling_metrics(self):
        """计算各模块耦合指标"""
        print("计算耦合度指标...")
        
        for module_name in self.modules:
            # 入向耦合 (Afferent Coupling, Ca) - 依赖此模块的模块数
            ca = self.dependency_graph.in_degree(module_name)
            
            # 出向耦合 (Efferent Coupling, Ce) - 此模块依赖的模块数
            ce = self.dependency_graph.out_degree(module_name)
            
            # 不稳定性 (Instability, I) = Ce / (Ca + Ce)
            instability = ce / (ca + ce) if (ca + ce) > 0 else 0
            
            # 抽象性 (Abstractness, A) - 抽象类/接口比例
            # 这里简化处理：使用类数量作为抽象性指标
            class_count = self.modules[module_name]['class_count']
            total_elements = class_count + self.modules[module_name]['function_count']
            abstractness = class_count / total_elements if total_elements > 0 else 0
            
            # 距离主序列距离 (Distance from Main Sequence, D) = |A + I - 1|
            distance = abs(abstractness + instability - 1)
            
            self.coupling_metrics[module_name] = {
                'afferent_coupling': ca,
                'efferent_coupling': ce,
                'instability': round(instability, 3),
                'abstractness': round(abstractness, 3),
                'distance_from_main_sequence': round(distance, 3),
                'total_coupling': ca + ce
            }
    
    def _identify_high_coupling_modules(self):
        """识别高耦合模块"""
        print("识别高耦合模块...")
        
        # 计算平均耦合度
        total_couplings = [metrics['total_coupling'] for metrics in self.coupling_metrics.values()]
        avg_coupling = sum(total_couplings) / len(total_couplings) if total_couplings else 0
        
        # 识别高耦合模块（超过平均值的1.5倍）
        high_coupling_threshold = avg_coupling * 1.5
        
        for module_name, metrics in self.coupling_metrics.items():
            if metrics['total_coupling'] > high_coupling_threshold:
                self.high_coupling_modules.append({
                    'module': module_name,
                    'total_coupling': metrics['total_coupling'],
                    'afferent_coupling': metrics['afferent_coupling'],
                    'efferent_coupling': metrics['efferent_coupling'],
                    'instability': metrics['instability'],
                    'abstractness': metrics['abstractness'],
                    'distance': metrics['distance_from_main_sequence']
                })
        
        # 按耦合度排序
        self.high_coupling_modules.sort(key=lambda x: x['total_coupling'], reverse=True)
    
    def _generate_report(self) -> Dict:
        """生成分析报告"""
        print("生成耦合度分析报告...")
        
        # 统计信息
        total_modules = len(self.modules)
        total_dependencies = self.dependency_graph.number_of_edges()
        
        # 计算平均指标
        avg_ca = sum(m['afferent_coupling'] for m in self.coupling_metrics.values()) / total_modules
        avg_ce = sum(m['efferent_coupling'] for m in self.coupling_metrics.values()) / total_modules
        avg_i = sum(m['instability'] for m in self.coupling_metrics.values()) / total_modules
        avg_a = sum(m['abstractness'] for m in self.coupling_metrics.values()) / total_modules
        avg_d = sum(m['distance_from_main_sequence'] for m in self.coupling_metrics.values()) / total_modules
        
        # 识别问题模块
        problematic_modules = []
        for module_name, metrics in self.coupling_metrics.items():
            issues = []
            
            # 高不稳定性 (I > 0.7)
            if metrics['instability'] > 0.7:
                issues.append(f"高不稳定性 ({metrics['instability']})")
            
            # 低抽象性 (A < 0.3)
            if metrics['abstractness'] < 0.3:
                issues.append(f"低抽象性 ({metrics['abstractness']})")
            
            # 距离主序列远 (D > 0.3)
            if metrics['distance_from_main_sequence'] > 0.3:
                issues.append(f"距离主序列远 ({metrics['distance_from_main_sequence']})")
            
            # 高耦合度 (总耦合度 > 10)
            if metrics['total_coupling'] > 10:
                issues.append(f"高耦合度 ({metrics['total_coupling']})")
            
            if issues:
                problematic_modules.append({
                    'module': module_name,
                    'issues': issues,
                    'metrics': metrics
                })
        
        report = {
            'summary': {
                'total_modules_analyzed': total_modules,
                'total_dependencies': total_dependencies,
                'high_coupling_modules': len(self.high_coupling_modules),
                'problematic_modules': len(problematic_modules),
                'average_afferent_coupling': round(avg_ca, 2),
                'average_efferent_coupling': round(avg_ce, 2),
                'average_instability': round(avg_i, 3),
                'average_abstractness': round(avg_a, 3),
                'average_distance': round(avg_d, 3)
            },
            'coupling_metrics': self.coupling_metrics,
            'high_coupling_modules': self.high_coupling_modules,
            'problematic_modules': problematic_modules,
            'dependency_graph': {
                'nodes': list(self.dependency_graph.nodes()),
                'edges': list(self.dependency_graph.edges())
            }
        }
        
        return report
    
    def save_report(self, report: Dict, output_dir: str = None):
        """保存报告到文件"""
        if output_dir is None:
            output_dir = self.project_path / '.codeartsdoer' / 'specs' / 'audit-system-comprehensive-analysis' / 'reports'
        
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # 保存JSON报告
        json_path = output_dir / 'coupling_analysis_report.json'
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        
        # 保存Markdown报告
        md_path = output_dir / 'coupling_analysis_report.md'
        self._generate_markdown_report(report, md_path)
        
        # 生成依赖关系图
        graph_path = output_dir / 'dependency_graph.png'
        self._generate_dependency_graph(graph_path)
        
        print(f"报告已保存到: {json_path}")
        print(f"报告已保存到: {md_path}")
        print(f"依赖关系图已保存到: {graph_path}")
        
        return str(json_path), str(md_path), str(graph_path)
    
    def _generate_markdown_report(self, report: Dict, output_path: Path):
        """生成Markdown格式报告"""
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("# 模块耦合度分析报告\n\n")
            
            # 摘要
            f.write("## 摘要\n\n")
            f.write(f"- **分析模块总数**: {report['summary']['total_modules_analyzed']}\n")
            f.write(f"- **总依赖关系数**: {report['summary']['total_dependencies']}\n")
            f.write(f"- **高耦合模块数**: {report['summary']['high_coupling_modules']}\n")
            f.write(f"- **问题模块数**: {report['summary']['problematic_modules']}\n")
            f.write(f"- **平均入向耦合 (Ca)**: {report['summary']['average_afferent_coupling']}\n")
            f.write(f"- **平均出向耦合 (Ce)**: {report['summary']['average_efferent_coupling']}\n")
            f.write(f"- **平均不稳定性 (I)**: {report['summary']['average_instability']}\n")
            f.write(f"- **平均抽象性 (A)**: {report['summary']['average_abstractness']}\n")
            f.write(f"- **平均距离主序列 (D)**: {report['summary']['average_distance']}\n\n")
            
            # 高耦合模块
            if report['high_coupling_modules']:
                f.write("## 高耦合模块\n\n")
                f.write("| 模块 | 总耦合度 | 入向耦合 | 出向耦合 | 不稳定性 | 抽象性 | 距离 |\n")
                f.write("|------|----------|----------|----------|----------|--------|------|\n")
                
                for module in report['high_coupling_modules']:
                    f.write(f"| {module['module']} | {module['total_coupling']} | {module['afferent_coupling']} | {module['efferent_coupling']} | {module['instability']} | {module['abstractness']} | {module['distance']} |\n")
                f.write("\n")
            
            # 问题模块
            if report['problematic_modules']:
                f.write("## 问题模块\n\n")
                for module in report['problematic_modules']:
                    f.write(f"### {module['module']}\n")
                    f.write(f"- **问题**: {', '.join(module['issues'])}\n")
                    f.write(f"- **指标**: Ca={module['metrics']['afferent_coupling']}, Ce={module['metrics']['efferent_coupling']}, I={module['metrics']['instability']}, A={module['metrics']['abstractness']}, D={module['metrics']['distance_from_main_sequence']}\n\n")
            
            # 改进建议
            f.write("## 改进建议\n\n")
            if report['summary']['high_coupling_modules'] > 0:
                f.write("1. **重构高耦合模块**：考虑将高耦合模块拆分为更小的、职责单一的模块。\n")
            if report['summary']['problematic_modules'] > 0:
                f.write("2. **优化模块设计**：\n")
                f.write("   - 对于高不稳定性模块，增加抽象层或接口\n")
                f.write("   - 对于低抽象性模块，提取公共接口或抽象类\n")
                f.write("   - 对于距离主序列远的模块，重新设计模块结构\n")
            f.write("3. **减少循环依赖**：检查并消除模块间的循环依赖。\n")
            f.write("4. **应用依赖倒置原则**：高层模块不应依赖低层模块，两者都应依赖抽象。\n")
            f.write("5. **实施接口隔离原则**：创建特定于客户端的细粒度接口。\n")
    
    def _generate_dependency_graph(self, output_path: Path):
        """生成依赖关系图"""
        try:
            plt.figure(figsize=(20, 15))
            
            # 使用spring布局
            pos = nx.spring_layout(self.dependency_graph, k=2, iterations=50)
            
            # 绘制节点
            nx.draw_networkx_nodes(self.dependency_graph, pos, node_size=500, 
                                  node_color='lightblue', alpha=0.8)
            
            # 绘制边
            nx.draw_networkx_edges(self.dependency_graph, pos, edge_color='gray', 
                                  alpha=0.5, arrows=True, arrowsize=10)
            
            # 绘制标签
            nx.draw_networkx_labels(self.dependency_graph, pos, font_size=8)
            
            plt.title('模块依赖关系图', fontsize=16)
            plt.axis('off')
            plt.tight_layout()
            plt.savefig(output_path, dpi=300, bbox_inches='tight')
            plt.close()
            
        except Exception as e:
            print(f"警告: 无法生成依赖关系图: {e}")

def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='模块耦合度分析器')
    parser.add_argument('--project-path', type=str, default='.', 
                       help='项目路径 (默认: 当前目录)')
    parser.add_argument('--output-dir', type=str, 
                       help='输出目录 (默认: .codeartsdoer/specs/audit-system-comprehensive-analysis/reports)')
    
    args = parser.parse_args()
    
    analyzer = CouplingAnalyzer(args.project_path)
    report = analyzer.analyze()
    
    # 输出摘要
    print("\n" + "="*50)
    print("模块耦合度分析完成")
    print("="*50)
    print(f"分析模块总数: {report['summary']['total_modules_analyzed']}")
    print(f"总依赖关系数: {report['summary']['total_dependencies']}")
    print(f"高耦合模块数: {report['summary']['high_coupling_modules']}")
    print(f"问题模块数: {report['summary']['problematic_modules']}")
    print(f"平均入向耦合 (Ca): {report['summary']['average_afferent_coupling']}")
    print(f"平均出向耦合 (Ce): {report['summary']['average_efferent_coupling']}")
    print(f"平均不稳定性 (I): {report['summary']['average_instability']}")
    print(f"平均抽象性 (A): {report['summary']['average_abstractness']}")
    print(f"平均距离主序列 (D): {report['summary']['average_distance']}")
    
    # 保存报告
    json_path, md_path, graph_path = analyzer.save_report(report, args.output_dir)
    
    print(f"\n详细报告已保存:")
    print(f"  JSON格式: {json_path}")
    print(f"  Markdown格式: {md_path}")
    print(f"  依赖关系图: {graph_path}")

if __name__ == '__main__':
    main()