#!/usr/bin/env python3
"""
分层架构分析器
- 识别API层、服务层、AI层、数据层、基础设施层
- 检查层间调用规则
- 输出违规报告
"""

import os
import ast
import sys
from pathlib import Path
from typing import Dict, List, Set, Tuple
import json

class LayerAnalyzer:
    """分层架构分析器"""
    
    # 定义层映射
    LAYER_MAPPING = {
        'api': 'api_layer',
        'services': 'service_layer', 
        'ai': 'ai_layer',
        'database': 'data_layer',
        'core': 'infrastructure_layer',
        'utils': 'infrastructure_layer',
        'config': 'infrastructure_layer',
        'models': 'data_layer',
        'schemas': 'data_layer',
        'middleware': 'infrastructure_layer',
        'auth': 'infrastructure_layer',
        'exceptions': 'infrastructure_layer',
    }
    
    # 允许的层间调用规则
    ALLOWED_CALLS = {
        'api_layer': ['service_layer', 'ai_layer', 'data_layer', 'infrastructure_layer'],
        'service_layer': ['ai_layer', 'data_layer', 'infrastructure_layer'],
        'ai_layer': ['data_layer', 'infrastructure_layer'],
        'data_layer': ['infrastructure_layer'],
        'infrastructure_layer': []  # 基础设施层不应调用其他层
    }
    
    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.violations = []
        self.layer_files = {}
        self.import_graph = {}
        
    def analyze(self) -> Dict:
        """执行分层架构分析"""
        print("开始分层架构分析...")
        
        # 1. 扫描项目目录结构，识别各层目录
        self._scan_project_structure()
        
        # 2. 分析各层Python文件的import语句
        self._analyze_imports()
        
        # 3. 检查是否存在跨层直接调用
        self._check_layer_calls()
        
        # 4. 检查是否存在反向依赖
        self._check_reverse_dependencies()
        
        # 5. 输出分层违规清单
        report = self._generate_report()
        
        return report
    
    def _scan_project_structure(self):
        """扫描项目目录结构，识别各层目录"""
        print("扫描项目目录结构...")
        
        for root, dirs, files in os.walk(self.project_path):
            # 跳过隐藏目录和虚拟环境
            if any(part.startswith('.') or part == '__pycache__' for part in Path(root).parts):
                continue
                
            for file in files:
                if file.endswith('.py'):
                    file_path = Path(root) / file
                    relative_path = file_path.relative_to(self.project_path)
                    
                    # 确定文件所属层
                    layer = self._determine_layer(relative_path)
                    if layer:
                        if layer not in self.layer_files:
                            self.layer_files[layer] = []
                        self.layer_files[layer].append(str(relative_path))
        
        print(f"发现 {sum(len(files) for files in self.layer_files.values())} 个Python文件")
        for layer, files in self.layer_files.items():
            print(f"  {layer}: {len(files)} 个文件")
    
    def _determine_layer(self, file_path: Path) -> str:
        """根据文件路径确定所属层"""
        parts = file_path.parts
        
        # 检查路径中的关键字
        for part in parts:
            if part in self.LAYER_MAPPING:
                return self.LAYER_MAPPING[part]
        
        # 默认归类为基础设施层
        return 'infrastructure_layer'
    
    def _analyze_imports(self):
        """分析各层Python文件的import语句"""
        print("分析import语句...")
        
        for layer, files in self.layer_files.items():
            for file in files:
                file_path = self.project_path / file
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        content = f.read()
                    
                    # 解析Python文件
                    tree = ast.parse(content)
                    
                    # 提取import语句
                    imports = self._extract_imports(tree, file)
                    
                    if file not in self.import_graph:
                        self.import_graph[file] = {'layer': layer, 'imports': []}
                    
                    self.import_graph[file]['imports'].extend(imports)
                    
                except (SyntaxError, UnicodeDecodeError) as e:
                    print(f"警告: 无法解析文件 {file}: {e}")
    
    def _extract_imports(self, tree: ast.AST, source_file: str) -> List[Dict]:
        """从AST树中提取import语句"""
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
        
        return imports
    
    def _check_layer_calls(self):
        """检查层间调用规则"""
        print("检查层间调用规则...")
        
        for source_file, source_info in self.import_graph.items():
            source_layer = source_info['layer']
            
            for imp in source_info['imports']:
                # 解析导入的模块属于哪一层
                target_layer = self._get_import_layer(imp['module'], source_file)
                
                if target_layer and target_layer != source_layer:
                    # 检查是否允许调用
                    if target_layer not in self.ALLOWED_CALLS.get(source_layer, []):
                        self.violations.append({
                            'type': 'layer_violation',
                            'severity': 'high',
                            'source_file': source_file,
                            'source_layer': source_layer,
                            'target_module': imp['module'],
                            'target_layer': target_layer,
                            'line': imp['line'],
                            'description': f"{source_layer} 不允许调用 {target_layer}"
                        })
    
    def _get_import_layer(self, module_name: str, source_file: str) -> str:
        """确定导入模块所属的层"""
        # 尝试从项目文件中查找
        for file_path, file_info in self.import_graph.items():
            # 检查模块名是否匹配文件路径
            if module_name.replace('.', '/') in file_path or \
               module_name.replace('.', '/') + '.py' in file_path:
                return file_info['layer']
        
        # 检查是否是标准库或第三方库
        if '.' in module_name:
            first_part = module_name.split('.')[0]
            if first_part in self.LAYER_MAPPING:
                return self.LAYER_MAPPING[first_part]
        
        # 无法确定层
        return None
    
    def _check_reverse_dependencies(self):
        """检查反向依赖（下层依赖上层）"""
        print("检查反向依赖...")
        
        # 构建层依赖图
        layer_deps = {}
        for layer in self.LAYER_MAPPING.values():
            layer_deps[layer] = set()
        
        for source_file, source_info in self.import_graph.items():
            source_layer = source_info['layer']
            
            for imp in source_info['imports']:
                target_layer = self._get_import_layer(imp['module'], source_file)
                if target_layer and target_layer != source_layer:
                    layer_deps[source_layer].add(target_layer)
        
        # 检查反向依赖
        layer_hierarchy = ['api_layer', 'service_layer', 'ai_layer', 'data_layer', 'infrastructure_layer']
        
        for i, higher_layer in enumerate(layer_hierarchy):
            for lower_layer in layer_hierarchy[i+1:]:
                if lower_layer in layer_deps.get(higher_layer, set()):
                    self.violations.append({
                        'type': 'reverse_dependency',
                        'severity': 'critical',
                        'source_layer': higher_layer,
                        'target_layer': lower_layer,
                        'description': f"上层 {higher_layer} 依赖了下层 {lower_layer}，违反了分层架构原则"
                    })
    
    def _generate_report(self) -> Dict:
        """生成分析报告"""
        print("生成分析报告...")
        
        # 统计信息
        total_files = sum(len(files) for files in self.layer_files.values())
        total_violations = len(self.violations)
        
        # 按严重程度分类
        critical_violations = [v for v in self.violations if v['severity'] == 'critical']
        high_violations = [v for v in self.violations if v['severity'] == 'high']
        medium_violations = [v for v in self.violations if v['severity'] == 'medium']
        low_violations = [v for v in self.violations if v['severity'] == 'low']
        
        report = {
            'summary': {
                'total_files_analyzed': total_files,
                'total_violations': total_violations,
                'critical_violations': len(critical_violations),
                'high_violations': len(high_violations),
                'medium_violations': len(medium_violations),
                'low_violations': len(low_violations),
                'compliance_rate': round((1 - total_violations / max(total_files, 1)) * 100, 2) if total_files > 0 else 100
            },
            'layer_statistics': {
                layer: len(files) for layer, files in self.layer_files.items()
            },
            'violations': self.violations,
            'layer_files': self.layer_files,
            'import_graph': self.import_graph
        }
        
        return report
    
    def save_report(self, report: Dict, output_dir: str = None):
        """保存报告到文件"""
        if output_dir is None:
            output_dir = self.project_path / '.codeartsdoer' / 'specs' / 'audit-system-comprehensive-analysis' / 'reports'
        
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # 保存JSON报告
        json_path = output_dir / 'layer_analysis_report.json'
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        
        # 保存Markdown报告
        md_path = output_dir / 'layer_analysis_report.md'
        self._generate_markdown_report(report, md_path)
        
        print(f"报告已保存到: {json_path}")
        print(f"报告已保存到: {md_path}")
        
        return str(json_path), str(md_path)
    
    def _generate_markdown_report(self, report: Dict, output_path: Path):
        """生成Markdown格式报告"""
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("# 分层架构分析报告\n\n")
            
            # 摘要
            f.write("## 摘要\n\n")
            f.write(f"- **分析文件总数**: {report['summary']['total_files_analyzed']}\n")
            f.write(f"- **违规总数**: {report['summary']['total_violations']}\n")
            f.write(f"- **严重违规**: {report['summary']['critical_violations']}\n")
            f.write(f"- **高优先级违规**: {report['summary']['high_violations']}\n")
            f.write(f"- **合规率**: {report['summary']['compliance_rate']}%\n\n")
            
            # 层统计
            f.write("## 层统计\n\n")
            for layer, count in report['layer_statistics'].items():
                f.write(f"- **{layer}**: {count} 个文件\n")
            f.write("\n")
            
            # 违规详情
            if report['violations']:
                f.write("## 违规详情\n\n")
                
                # 按类型分组
                violations_by_type = {}
                for violation in report['violations']:
                    v_type = violation['type']
                    if v_type not in violations_by_type:
                        violations_by_type[v_type] = []
                    violations_by_type[v_type].append(violation)
                
                for v_type, violations in violations_by_type.items():
                    f.write(f"### {v_type.replace('_', ' ').title()}\n\n")
                    for i, violation in enumerate(violations, 1):
                        f.write(f"#### 违规 {i}\n")
                        f.write(f"- **严重程度**: {violation['severity']}\n")
                        if 'source_file' in violation:
                            f.write(f"- **源文件**: {violation['source_file']}\n")
                        if 'source_layer' in violation:
                            f.write(f"- **源层**: {violation['source_layer']}\n")
                        if 'target_module' in violation:
                            f.write(f"- **目标模块**: {violation['target_module']}\n")
                        if 'target_layer' in violation:
                            f.write(f"- **目标层**: {violation['target_layer']}\n")
                        if 'line' in violation:
                            f.write(f"- **行号**: {violation['line']}\n")
                        f.write(f"- **描述**: {violation['description']}\n\n")
            
            # 改进建议
            f.write("## 改进建议\n\n")
            if report['summary']['critical_violations'] > 0:
                f.write("1. **立即修复反向依赖问题**：上层模块不应依赖下层模块，这违反了分层架构的基本原则。\n")
            if report['summary']['high_violations'] > 0:
                f.write("2. **修复层间调用违规**：确保各层之间的调用符合架构规范。\n")
            f.write("3. **重构高耦合模块**：考虑将紧密耦合的模块解耦。\n")
            f.write("4. **添加架构文档**：明确各层的职责和调用规则。\n")
            f.write("5. **实施代码审查**：在代码审查中检查架构违规。\n")

def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='分层架构分析器')
    parser.add_argument('--project-path', type=str, default='.', 
                       help='项目路径 (默认: 当前目录)')
    parser.add_argument('--output-dir', type=str, 
                       help='输出目录 (默认: .codeartsdoer/specs/audit-system-comprehensive-analysis/reports)')
    
    args = parser.parse_args()
    
    analyzer = LayerAnalyzer(args.project_path)
    report = analyzer.analyze()
    
    # 输出摘要
    print("\n" + "="*50)
    print("分层架构分析完成")
    print("="*50)
    print(f"分析文件总数: {report['summary']['total_files_analyzed']}")
    print(f"违规总数: {report['summary']['total_violations']}")
    print(f"严重违规: {report['summary']['critical_violations']}")
    print(f"高优先级违规: {report['summary']['high_violations']}")
    print(f"合规率: {report['summary']['compliance_rate']}%")
    
    # 保存报告
    json_path, md_path = analyzer.save_report(report, args.output_dir)
    
    print(f"\n详细报告已保存:")
    print(f"  JSON格式: {json_path}")
    print(f"  Markdown格式: {md_path}")

if __name__ == '__main__':
    main()