#!/usr/bin/env python3
"""
服务依赖关系分析器
- 解析Container和ServiceRegistry
- 构建依赖图
- 检测循环依赖
- 计算依赖深度
"""

import os
import ast
import json
import networkx as nx
from pathlib import Path
from typing import Dict, List, Set, Tuple, Optional
from collections import defaultdict, deque
import re

class DependencyAnalyzer:
    """服务依赖关系分析器"""
    
    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.dependency_graph = nx.DiGraph()  # 依赖图
        self.service_registry = {}  # 服务注册信息
        self.circular_dependencies = []  # 循环依赖
        self.dependency_depth = {}  # 依赖深度
        self.service_files = []  # 服务相关文件
        
    def analyze(self) -> Dict:
        """执行服务依赖关系分析"""
        print("开始服务依赖关系分析...")
        
        # 1. 读取container.py中的服务注册信息
        self._find_service_files()
        
        # 2. 读取registry.py中的服务依赖声明
        self._parse_service_registry()
        
        # 3. 构建服务依赖图
        self._build_dependency_graph()
        
        # 4. 使用拓扑排序检测循环依赖
        self._detect_circular_dependencies()
        
        # 5. 计算依赖深度
        self._calculate_dependency_depth()
        
        # 6. 输出依赖分析报告
        report = self._generate_report()
        
        return report
    
    def _find_service_files(self):
        """查找服务相关文件"""
        print("查找服务相关文件...")
        
        service_patterns = [
            '**/container*.py',
            '**/registry*.py',
            '**/service*.py',
            '**/dependency*.py',
            '**/di*.py'
        ]
        
        for pattern in service_patterns:
            for file_path in self.project_path.glob(pattern):
                if file_path.is_file():
                    self.service_files.append(str(file_path.relative_to(self.project_path)))
        
        print(f"发现 {len(self.service_files)} 个服务相关文件")
        for file in self.service_files[:10]:  # 只显示前10个
            print(f"  - {file}")
        if len(self.service_files) > 10:
            print(f"  ... 还有 {len(self.service_files) - 10} 个文件")
    
    def _parse_service_registry(self):
        """解析服务注册信息"""
        print("解析服务注册信息...")
        
        for file_path in self.service_files:
            full_path = self.project_path / file_path
            try:
                with open(full_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                
                # 解析Python文件
                tree = ast.parse(content)
                
                # 查找服务注册相关代码
                self._extract_service_registrations(tree, str(file_path))
                self._extract_dependency_injections(tree, str(file_path))
                
            except (SyntaxError, UnicodeDecodeError) as e:
                print(f"警告: 无法解析文件 {file_path}: {e}")
    
    def _extract_service_registrations(self, tree: ast.AST, file_path: str):
        """提取服务注册信息"""
        for node in ast.walk(tree):
            # 查找函数调用，如 container.register() 或 registry.add()
            if isinstance(node, ast.Call):
                func_name = self._get_function_name(node.func)
                
                # 检查是否是服务注册调用
                if func_name and any(keyword in func_name.lower() for keyword in ['register', 'add', 'bind', 'singleton']):
                    # 提取服务名和实现类
                    service_info = self._extract_service_info(node, file_path)
                    if service_info:
                        service_name, implementation = service_info
                        if service_name not in self.service_registry:
                            self.service_registry[service_name] = {
                                'implementation': implementation,
                                'file': file_path,
                                'dependencies': []
                            }
    
    def _extract_dependency_injections(self, tree: ast.AST, file_path: str):
        """提取依赖注入信息"""
        for node in ast.walk(tree):
            # 查找类定义
            if isinstance(node, ast.ClassDef):
                class_name = node.name
                
                # 查找__init__方法
                for item in node.body:
                    if isinstance(item, ast.FunctionDef) and item.name == '__init__':
                        # 分析__init__参数
                        dependencies = []
                        for arg in item.args.args:
                            if arg.arg != 'self':
                                dependencies.append(arg.arg)
                        
                        # 检查是否有类型注解
                        for arg, annotation in zip(item.args.args, item.args.annotations or []):
                            if arg.arg != 'self' and annotation:
                                dep_type = self._extract_type_name(annotation)
                                if dep_type:
                                    dependencies.append(dep_type)
                        
                        if dependencies:
                            # 记录类的依赖
                            if class_name not in self.service_registry:
                                self.service_registry[class_name] = {
                                    'implementation': class_name,
                                    'file': file_path,
                                    'dependencies': dependencies
                                }
                            else:
                                self.service_registry[class_name]['dependencies'].extend(dependencies)
    
    def _get_function_name(self, node) -> Optional[str]:
        """获取函数名"""
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            return node.attr
        elif isinstance(node, ast.Call):
            return self._get_function_name(node.func)
        return None
    
    def _extract_service_info(self, node: ast.Call, file_path: str) -> Optional[Tuple[str, str]]:
        """从函数调用中提取服务信息"""
        try:
            # 检查参数
            args = node.args
            if len(args) >= 2:
                # 第一个参数可能是服务名，第二个参数可能是实现类
                service_name = self._extract_arg_value(args[0])
                implementation = self._extract_arg_value(args[1])
                
                if service_name and implementation:
                    return service_name, implementation
            
            # 检查关键字参数
            for kw in node.keywords:
                if kw.arg == 'service' or kw.arg == 'interface':
                    service_name = self._extract_arg_value(kw.value)
                elif kw.arg == 'implementation' or kw.arg == 'concrete':
                    implementation = self._extract_arg_value(kw.value)
            
            if 'service_name' in locals() and 'implementation' in locals():
                return service_name, implementation
                
        except Exception as e:
            print(f"警告: 提取服务信息失败: {e}")
        
        return None
    
    def _extract_arg_value(self, node) -> Optional[str]:
        """提取参数值"""
        if isinstance(node, ast.Constant):
            return str(node.value)
        elif isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            return node.attr
        elif isinstance(node, ast.Call):
            return self._get_function_name(node)
        return None
    
    def _extract_type_name(self, node) -> Optional[str]:
        """提取类型名"""
        if isinstance(node, ast.Name):
            return node.id
        elif isinstance(node, ast.Attribute):
            return node.attr
        elif isinstance(node, ast.Subscript):
            return self._extract_type_name(node.value)
        elif isinstance(node, ast.Constant):
            return str(node.value)
        return None
    
    def _build_dependency_graph(self):
        """构建服务依赖图"""
        print("构建服务依赖图...")
        
        # 添加所有服务节点
        for service_name in self.service_registry:
            self.dependency_graph.add_node(service_name, **self.service_registry[service_name])
        
        # 添加依赖边
        for service_name, service_info in self.service_registry.items():
            for dep in service_info.get('dependencies', []):
                # 检查依赖是否是已注册的服务
                if dep in self.service_registry:
                    self.dependency_graph.add_edge(service_name, dep)
                else:
                    # 也可能是类型名，尝试匹配
                    for other_service in self.service_registry:
                        if dep.lower() in other_service.lower() or other_service.lower() in dep.lower():
                            self.dependency_graph.add_edge(service_name, other_service)
    
    def _detect_circular_dependencies(self):
        """检测循环依赖"""
        print("检测循环依赖...")
        
        try:
            # 使用networkx的简单循环检测
            cycles = list(nx.simple_cycles(self.dependency_graph))
            
            for cycle in cycles:
                if len(cycle) > 1:  # 忽略自循环
                    self.circular_dependencies.append({
                        'services': cycle,
                        'length': len(cycle),
                        'description': f"循环依赖: {' -> '.join(cycle)} -> {cycle[0]}"
                    })
            
            print(f"发现 {len(self.circular_dependencies)} 个循环依赖")
            
        except Exception as e:
            print(f"警告: 循环依赖检测失败: {e}")
    
    def _calculate_dependency_depth(self):
        """计算依赖深度"""
        print("计算依赖深度...")
        
        # 计算每个节点的最大深度（距离最远叶子节点的距离）
        for node in self.dependency_graph.nodes():
            # 使用BFS计算最大深度
            max_depth = 0
            visited = set()
            queue = deque([(node, 0)])  # (节点, 深度)
            
            while queue:
                current, depth = queue.popleft()
                visited.add(current)
                max_depth = max(max_depth, depth)
                
                # 添加后继节点
                for successor in self.dependency_graph.successors(current):
                    if successor not in visited:
                        queue.append((successor, depth + 1))
            
            self.dependency_depth[node] = max_depth
        
        # 按深度排序
        self.dependency_depth = dict(sorted(self.dependency_depth.items(), key=lambda x: x[1], reverse=True))
    
    def _generate_report(self) -> Dict:
        """生成分析报告"""
        print("生成依赖分析报告...")
        
        # 统计信息
        total_services = len(self.service_registry)
        total_dependencies = self.dependency_graph.number_of_edges()
        
        # 计算平均依赖数
        avg_dependencies = total_dependencies / total_services if total_services > 0 else 0
        
        # 识别深度依赖链
        deep_dependencies = []
        for service, depth in self.dependency_depth.items():
            if depth >= 3:  # 深度大于等于3的依赖链
                deep_dependencies.append({
                    'service': service,
                    'depth': depth,
                    'dependencies': list(self.dependency_graph.successors(service))
                })
        
        # 识别高扇入/扇出服务
        high_fan_in = []
        high_fan_out = []
        
        for service in self.dependency_graph.nodes():
            fan_in = self.dependency_graph.in_degree(service)
            fan_out = self.dependency_graph.out_degree(service)
            
            if fan_in >= 5:  # 高扇入
                high_fan_in.append({
                    'service': service,
                    'fan_in': fan_in,
                    'dependents': list(self.dependency_graph.predecessors(service))
                })
            
            if fan_out >= 5:  # 高扇出
                high_fan_out.append({
                    'service': service,
                    'fan_out': fan_out,
                    'dependencies': list(self.dependency_graph.successors(service))
                })
        
        report = {
            'summary': {
                'total_services': total_services,
                'total_dependencies': total_dependencies,
                'average_dependencies_per_service': round(avg_dependencies, 2),
                'circular_dependencies_count': len(self.circular_dependencies),
                'deep_dependencies_count': len(deep_dependencies),
                'high_fan_in_count': len(high_fan_in),
                'high_fan_out_count': len(high_fan_out)
            },
            'service_registry': self.service_registry,
            'circular_dependencies': self.circular_dependencies,
            'dependency_depth': self.dependency_depth,
            'deep_dependencies': deep_dependencies,
            'high_fan_in_services': high_fan_in,
            'high_fan_out_services': high_fan_out,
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
        json_path = output_dir / 'dependency_analysis_report.json'
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        
        # 保存Markdown报告
        md_path = output_dir / 'dependency_analysis_report.md'
        self._generate_markdown_report(report, md_path)
        
        # 生成依赖关系图
        graph_path = output_dir / 'service_dependency_graph.png'
        self._generate_dependency_graph(graph_path)
        
        print(f"报告已保存到: {json_path}")
        print(f"报告已保存到: {md_path}")
        print(f"依赖关系图已保存到: {graph_path}")
        
        return str(json_path), str(md_path), str(graph_path)
    
    def _generate_markdown_report(self, report: Dict, output_path: Path):
        """生成Markdown格式报告"""
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("# 服务依赖关系分析报告\n\n")
            
            # 摘要
            f.write("## 摘要\n\n")
            f.write(f"- **服务总数**: {report['summary']['total_services']}\n")
            f.write(f"- **依赖关系总数**: {report['summary']['total_dependencies']}\n")
            f.write(f"- **平均每个服务的依赖数**: {report['summary']['average_dependencies_per_service']}\n")
            f.write(f"- **循环依赖数**: {report['summary']['circular_dependencies_count']}\n")
            f.write(f"- **深度依赖链数**: {report['summary']['deep_dependencies_count']}\n")
            f.write(f"- **高扇入服务数**: {report['summary']['high_fan_in_count']}\n")
            f.write(f"- **高扇出服务数**: {report['summary']['high_fan_out_count']}\n\n")
            
            # 循环依赖
            if report['circular_dependencies']:
                f.write("## 循环依赖\n\n")
                f.write("循环依赖会导致初始化顺序问题和测试困难，应尽快修复。\n\n")
                for i, cycle in enumerate(report['circular_dependencies'], 1):
                    f.write(f"### 循环依赖 {i}\n")
                    f.write(f"- **涉及服务**: {', '.join(cycle['services'])}\n")
                    f.write(f"- **长度**: {cycle['length']}\n")
                    f.write(f"- **描述**: {cycle['description']}\n\n")
            
            # 深度依赖链
            if report['deep_dependencies']:
                f.write("## 深度依赖链\n\n")
                f.write("深度依赖链会增加系统复杂度和初始化时间。\n\n")
                f.write("| 服务 | 深度 | 依赖数 |\n")
                f.write("|------|------|--------|\n")
                for dep in report['deep_dependencies']:
                    dep_count = len(dep['dependencies'])
                    f.write(f"| {dep['service']} | {dep['depth']} | {dep_count} |\n")
                f.write("\n")
            
            # 高扇入服务
            if report['high_fan_in_services']:
                f.write("## 高扇入服务\n\n")
                f.write("高扇入服务被多个其他服务依赖，修改时需要谨慎。\n\n")
                f.write("| 服务 | 扇入数 | 依赖者示例 |\n")
                f.write("|------|--------|------------|\n")
                for service in report['high_fan_in_services']:
                    dependents_sample = ', '.join(service['dependents'][:3])
                    if len(service['dependents']) > 3:
                        dependents_sample += f" 等 {len(service['dependents'])} 个"
                    f.write(f"| {service['service']} | {service['fan_in']} | {dependents_sample} |\n")
                f.write("\n")
            
            # 高扇出服务
            if report['high_fan_out_services']:
                f.write("## 高扇出服务\n\n")
                f.write("高扇出服务依赖多个其他服务，耦合度高，应考虑拆分。\n\n")
                f.write("| 服务 | 扇出数 | 依赖服务示例 |\n")
                f.write("|------|--------|--------------|\n")
                for service in report['high_fan_out_services']:
                    dependencies_sample = ', '.join(service['dependencies'][:3])
                    if len(service['dependencies']) > 3:
                        dependencies_sample += f" 等 {len(service['dependencies'])} 个"
                    f.write(f"| {service['service']} | {service['fan_out']} | {dependencies_sample} |\n")
                f.write("\n")
            
            # 改进建议
            f.write("## 改进建议\n\n")
            if report['summary']['circular_dependencies_count'] > 0:
                f.write("1. **消除循环依赖**：\n")
                f.write("   - 使用依赖注入容器管理服务生命周期\n")
                f.write("   - 引入接口或抽象类打破循环\n")
                f.write("   - 使用延迟初始化或工厂模式\n")
            
            if report['summary']['deep_dependencies_count'] > 0:
                f.write("2. **简化深度依赖链**：\n")
                f.write("   - 合并相关服务\n")
                f.write("   - 使用门面模式提供简化接口\n")
                f.write("   - 异步初始化减少启动时间\n")
            
            if report['summary']['high_fan_in_count'] > 0:
                f.write("3. **保护高扇入服务**：\n")
                f.write("   - 保持接口稳定\n")
                f.write("   - 使用版本控制\n")
                f.write("   - 提供向后兼容性\n")
            
            if report['summary']['high_fan_out_count'] > 0:
                f.write("4. **拆分高扇出服务**：\n")
                f.write("   - 按功能拆分服务\n")
                f.write("   - 使用策略模式\n")
                f.write("   - 引入中间层\n")
            
            f.write("5. **实施依赖注入最佳实践**：\n")
            f.write("   - 使用构造函数注入\n")
            f.write("   - 避免服务定位器模式\n")
            f.write("   - 使用接口而非具体实现\n")
    
    def _generate_dependency_graph(self, output_path: Path):
        """生成依赖关系图"""
        try:
            import matplotlib.pyplot as plt
            
            plt.figure(figsize=(20, 15))
            
            # 使用spring布局
            pos = nx.spring_layout(self.dependency_graph, k=2, iterations=50)
            
            # 根据节点类型设置颜色
            node_colors = []
            for node in self.dependency_graph.nodes():
                # 根据依赖深度设置颜色
                depth = self.dependency_depth.get(node, 0)
                if depth >= 3:
                    node_colors.append('red')  # 深度依赖
                elif depth >= 2:
                    node_colors.append('orange')  # 中等深度
                else:
                    node_colors.append('lightblue')  # 浅依赖
            
            # 绘制节点
            nx.draw_networkx_nodes(self.dependency_graph, pos, node_size=500, 
                                  node_color=node_colors, alpha=0.8)
            
            # 绘制边
            nx.draw_networkx_edges(self.dependency_graph, pos, edge_color='gray', 
                                  alpha=0.5, arrows=True, arrowsize=10)
            
            # 绘制标签
            nx.draw_networkx_labels(self.dependency_graph, pos, font_size=8)
            
            plt.title('服务依赖关系图', fontsize=16)
            plt.axis('off')
            plt.tight_layout()
            plt.savefig(output_path, dpi=300, bbox_inches='tight')
            plt.close()
            
        except ImportError:
            print("警告: matplotlib未安装，跳过生成依赖关系图")
        except Exception as e:
            print(f"警告: 无法生成依赖关系图: {e}")

def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='服务依赖关系分析器')
    parser.add_argument('--project-path', type=str, default='.', 
                       help='项目路径 (默认: 当前目录)')
    parser.add_argument('--output-dir', type=str, 
                       help='输出目录 (默认: .codeartsdoer/specs/audit-system-comprehensive-analysis/reports)')
    
    args = parser.parse_args()
    
    analyzer = DependencyAnalyzer(args.project_path)
    report = analyzer.analyze()
    
    # 输出摘要
    print("\n" + "="*50)
    print("服务依赖关系分析完成")
    print("="*50)
    print(f"服务总数: {report['summary']['total_services']}")
    print(f"依赖关系总数: {report['summary']['total_dependencies']}")
    print(f"平均每个服务的依赖数: {report['summary']['average_dependencies_per_service']}")
    print(f"循环依赖数: {report['summary']['circular_dependencies_count']}")
    print(f"深度依赖链数: {report['summary']['deep_dependencies_count']}")
    print(f"高扇入服务数: {report['summary']['high_fan_in_count']}")
    print(f"高扇出服务数: {report['summary']['high_fan_out_count']}")
    
    # 保存报告
    json_path, md_path, graph_path = analyzer.save_report(report, args.output_dir)
    
    print(f"\n详细报告已保存:")
    print(f"  JSON格式: {json_path}")
    print(f"  Markdown格式: {md_path}")
    if graph_path:
        print(f"  依赖关系图: {graph_path}")

if __name__ == '__main__':
    main()