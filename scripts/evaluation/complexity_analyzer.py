#!/usr/bin/env python3
"""
代码复杂度分析器
- 使用radon计算圈复杂度
- 分析方法/类长度
- 识别高复杂度代码
"""

import os
import subprocess
import json
import sys
import ast
from pathlib import Path
from typing import Dict, List, Tuple, Optional
from collections import defaultdict
import re

class ComplexityAnalyzer:
    """代码复杂度分析器"""
    
    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.complexity_data = []
        self.high_complexity_functions = []
        self.long_functions = []
        self.long_classes = []
        self.functions_with_many_params = []
        
    def analyze(self) -> Dict:
        """执行代码复杂度分析"""
        print("开始代码复杂度分析...")
        
        # 1. 使用radon计算圈复杂度
        if not self._check_radon_installed():
            print("警告: radon未安装，尝试安装...")
            self._install_radon()
        
        self._run_radon_analysis()
        
        # 2. 分析方法长度
        self._analyze_function_length()
        
        # 3. 分析类长度
        self._analyze_class_length()
        
        # 4. 分析参数数量
        self._analyze_parameter_count()
        
        # 5. 识别高复杂度代码
        self._identify_high_complexity_code()
        
        # 6. 输出复杂度报告
        report = self._generate_report()
        
        return report
    
    def _check_radon_installed(self) -> bool:
        """检查radon是否已安装"""
        try:
            result = subprocess.run(['radon', '--version'], 
                                  capture_output=True, text=True, shell=True)
            return result.returncode == 0
        except (subprocess.CalledProcessError, FileNotFoundError):
            return False
    
    def _install_radon(self):
        """安装radon"""
        try:
            print("正在安装radon...")
            subprocess.run([sys.executable, '-m', 'pip', 'install', 'radon'], 
                         check=True, capture_output=True, text=True)
            print("radon安装成功")
        except subprocess.CalledProcessError as e:
            print(f"警告: radon安装失败: {e}")
            print("请手动安装: pip install radon")
    
    def _run_radon_analysis(self):
        """执行radon分析"""
        print("执行radon复杂度分析...")
        
        try:
            # 执行radon cc（圈复杂度）分析
            cmd = ['radon', 'cc', '-s', '-j', str(self.project_path)]
            result = subprocess.run(cmd, capture_output=True, text=True, shell=True)
            
            if result.returncode == 0 and result.stdout:
                try:
                    self.complexity_data = json.loads(result.stdout)
                    print(f"分析了 {len(self.complexity_data)} 个文件的圈复杂度")
                except json.JSONDecodeError as e:
                    print(f"警告: 解析radon输出失败: {e}")
                    # 尝试解析文本输出
                    self._parse_radon_text_output(result.stdout)
            else:
                print(f"警告: radon执行失败: {result.stderr}")
                # 使用备选方法
                self._analyze_complexity_manually()
                
        except Exception as e:
            print(f"错误: 执行radon失败: {e}")
            self._analyze_complexity_manually()
    
    def _parse_radon_text_output(self, output: str):
        """解析radon文本输出"""
        print("解析radon文本输出...")
        
        # radon文本输出格式:
        # filename:line:column - function_name - complexity_score
        pattern = re.compile(r'^(.*?):(\d+):(\d+)\s+-\s+(.*?)\s+-\s+(\w+)\s+\((\d+)\)$')
        
        for line in output.split('\n'):
            line = line.strip()
            if not line:
                continue
                
            match = pattern.match(line)
            if match:
                filename, line_num, col_num, function_name, rank, score = match.groups()
                
                self.complexity_data.append({
                    'filename': filename,
                    'line': int(line_num),
                    'column': int(col_num),
                    'function': function_name,
                    'rank': rank,
                    'complexity': int(score)
                })
    
    def _analyze_complexity_manually(self):
        """手动分析复杂度（备选方法）"""
        print("使用手动方法分析复杂度...")
        
        for root, dirs, files in os.walk(self.project_path):
            # 跳过隐藏目录和虚拟环境
            if any(part.startswith('.') or part == '__pycache__' for part in Path(root).parts):
                continue
                
            for file in files:
                if file.endswith('.py'):
                    file_path = Path(root) / file
                    self._analyze_file_complexity(file_path)
    
    def _analyze_file_complexity(self, file_path: Path):
        """分析单个文件的复杂度"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            tree = ast.parse(content)
            relative_path = file_path.relative_to(self.project_path)
            
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef):
                    complexity = self._calculate_function_complexity(node)
                    
                    if complexity >= 10:  # 高复杂度阈值
                        self.complexity_data.append({
                            'filename': str(relative_path),
                            'line': node.lineno,
                            'column': node.col_offset if hasattr(node, 'col_offset') else 0,
                            'function': node.name,
                            'rank': self._get_complexity_rank(complexity),
                            'complexity': complexity
                        })
                        
        except (SyntaxError, UnicodeDecodeError) as e:
            print(f"警告: 无法分析文件 {file_path}: {e}")
    
    def _calculate_function_complexity(self, node: ast.FunctionDef) -> int:
        """计算函数的圈复杂度"""
        complexity = 1  # 起点复杂度为1
        
        for child in ast.walk(node):
            # 增加复杂度的结构
            if isinstance(child, (ast.If, ast.While, ast.For, ast.AsyncFor, ast.AsyncWith)):
                complexity += 1
            elif isinstance(child, ast.Try):
                complexity += 1
            elif isinstance(child, ast.ExceptHandler):
                complexity += 1
            elif isinstance(child, ast.BoolOp):
                # 每个布尔操作符增加复杂度
                complexity += len(child.values) - 1
        
        return complexity
    
    def _get_complexity_rank(self, complexity: int) -> str:
        """根据复杂度评分获取等级"""
        if complexity <= 5:
            return 'A'
        elif complexity <= 10:
            return 'B'
        elif complexity <= 20:
            return 'C'
        elif complexity <= 30:
            return 'D'
        elif complexity <= 40:
            return 'E'
        else:
            return 'F'
    
    def _analyze_function_length(self, threshold: int = 50):
        """分析方法长度"""
        print(f"分析方法长度（阈值: {threshold}行）...")
        
        for root, dirs, files in os.walk(self.project_path):
            # 跳过隐藏目录和虚拟环境
            if any(part.startswith('.') or part == '__pycache__' for part in Path(root).parts):
                continue
                
            for file in files:
                if file.endswith('.py'):
                    file_path = Path(root) / file
                    self._analyze_file_function_length(file_path, threshold)
    
    def _analyze_file_function_length(self, file_path: Path, threshold: int):
        """分析单个文件的函数长度"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            
            tree = ast.parse(''.join(lines))
            relative_path = file_path.relative_to(self.project_path)
            
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    # 计算函数行数
                    start_line = node.lineno
                    end_line = self._get_node_end_line(node, lines)
                    length = end_line - start_line + 1
                    
                    if length > threshold:
                        self.long_functions.append({
                            'file': str(relative_path),
                            'function': node.name,
                            'line': start_line,
                            'length': length,
                            'threshold': threshold
                        })
                        
        except (SyntaxError, UnicodeDecodeError) as e:
            print(f"警告: 无法分析文件 {file_path}: {e}")
    
    def _get_node_end_line(self, node: ast.AST, lines: List[str]) -> int:
        """获取AST节点的结束行号"""
        if not hasattr(node, 'end_lineno') or node.end_lineno is None:
            # 如果没有end_lineno属性，估算结束行
            # 查找最后一个子节点的最大行号
            max_line = node.lineno
            for child in ast.walk(node):
                if hasattr(child, 'lineno') and child.lineno > max_line:
                    max_line = child.lineno
            return max_line
        return node.end_lineno
    
    def _analyze_class_length(self, threshold: int = 200):
        """分析类长度"""
        print(f"分析类长度（阈值: {threshold}行）...")
        
        for root, dirs, files in os.walk(self.project_path):
            # 跳过隐藏目录和虚拟环境
            if any(part.startswith('.') or part == '__pycache__' for part in Path(root).parts):
                continue
                
            for file in files:
                if file.endswith('.py'):
                    file_path = Path(root) / file
                    self._analyze_file_class_length(file_path, threshold)
    
    def _analyze_file_class_length(self, file_path: Path, threshold: int):
        """分析单个文件的类长度"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            
            tree = ast.parse(''.join(lines))
            relative_path = file_path.relative_to(self.project_path)
            
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    # 计算类行数
                    start_line = node.lineno
                    end_line = self._get_node_end_line(node, lines)
                    length = end_line - start_line + 1
                    
                    if length > threshold:
                        self.long_classes.append({
                            'file': str(relative_path),
                            'class': node.name,
                            'line': start_line,
                            'length': length,
                            'threshold': threshold
                        })
                        
        except (SyntaxError, UnicodeDecodeError) as e:
            print(f"警告: 无法分析文件 {file_path}: {e}")
    
    def _analyze_parameter_count(self, threshold: int = 5):
        """分析参数数量"""
        print(f"分析参数数量（阈值: {threshold}个）...")
        
        for root, dirs, files in os.walk(self.project_path):
            # 跳过隐藏目录和虚拟环境
            if any(part.startswith('.') or part == '__pycache__' for part in Path(root).parts):
                continue
                
            for file in files:
                if file.endswith('.py'):
                    file_path = Path(root) / file
                    self._analyze_file_parameter_count(file_path, threshold)
    
    def _analyze_file_parameter_count(self, file_path: Path, threshold: int):
        """分析单个文件的参数数量"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            tree = ast.parse(content)
            relative_path = file_path.relative_to(self.project_path)
            
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    # 计算参数数量
                    param_count = len(node.args.args)
                    param_count += len(node.args.kwonlyargs)
                    if node.args.vararg:
                        param_count += 1
                    if node.args.kwarg:
                        param_count += 1
                    
                    # 排除self参数
                    if node.args.args and node.args.args[0].arg == 'self':
                        param_count -= 1
                    
                    if param_count > threshold:
                        self.functions_with_many_params.append({
                            'file': str(relative_path),
                            'function': node.name,
                            'line': node.lineno,
                            'param_count': param_count,
                            'threshold': threshold
                        })
                        
        except (SyntaxError, UnicodeDecodeError) as e:
            print(f"警告: 无法分析文件 {file_path}: {e}")
    
    def _identify_high_complexity_code(self):
        """识别高复杂度代码"""
        print("识别高复杂度代码...")
        
        for item in self.complexity_data:
            complexity = item.get('complexity', 0)
            rank = item.get('rank', 'A')
            
            # 根据复杂度等级分类
            if rank in ['D', 'E', 'F'] or complexity >= 15:
                self.high_complexity_functions.append({
                    'file': item.get('filename', ''),
                    'function': item.get('function', ''),
                    'line': item.get('line', 0),
                    'complexity': complexity,
                    'rank': rank,
                    'description': self._get_complexity_description(complexity)
                })
        
        # 按复杂度排序
        self.high_complexity_functions.sort(key=lambda x: x['complexity'], reverse=True)
        self.long_functions.sort(key=lambda x: x['length'], reverse=True)
        self.long_classes.sort(key=lambda x: x['length'], reverse=True)
        self.functions_with_many_params.sort(key=lambda x: x['param_count'], reverse=True)
    
    def _get_complexity_description(self, complexity: int) -> str:
        """获取复杂度描述"""
        if complexity <= 5:
            return "简单"
        elif complexity <= 10:
            return "中等"
        elif complexity <= 15:
            return "复杂"
        elif complexity <= 20:
            return "非常复杂"
        elif complexity <= 25:
            return "极其复杂"
        else:
            return "难以维护"
    
    def _generate_report(self) -> Dict:
        """生成分析报告"""
        print("生成代码复杂度报告...")
        
        # 统计信息
        total_functions = len(self.complexity_data)
        high_complexity_count = len(self.high_complexity_functions)
        long_functions_count = len(self.long_functions)
        long_classes_count = len(self.long_classes)
        many_params_count = len(self.functions_with_many_params)
        
        # 复杂度分布
        complexity_distribution = {
            'A (1-5)': 0,
            'B (6-10)': 0,
            'C (11-20)': 0,
            'D (21-30)': 0,
            'E (31-40)': 0,
            'F (41+)': 0
        }
        
        for item in self.complexity_data:
            rank = item.get('rank', 'A')
            if rank in complexity_distribution:
                complexity_distribution[rank] += 1
        
        # 平均复杂度
        if total_functions > 0:
            avg_complexity = sum(item.get('complexity', 0) for item in self.complexity_data) / total_functions
        else:
            avg_complexity = 0
        
        # 最复杂的函数
        top_complex_functions = sorted(
            self.complexity_data,
            key=lambda x: x.get('complexity', 0),
            reverse=True
        )[:10]
        
        report = {
            'summary': {
                'total_functions_analyzed': total_functions,
                'high_complexity_functions': high_complexity_count,
                'long_functions': long_functions_count,
                'long_classes': long_classes_count,
                'functions_with_many_params': many_params_count,
                'average_complexity': round(avg_complexity, 2),
                'complexity_distribution': complexity_distribution
            },
            'high_complexity_functions': self.high_complexity_functions[:20],  # 只包含前20个
            'long_functions': self.long_functions[:20],  # 只包含前20个
            'long_classes': self.long_classes[:20],  # 只包含前20个
            'functions_with_many_params': self.functions_with_many_params[:20],  # 只包含前20个
            'top_complex_functions': [
                {
                    'file': item.get('filename', ''),
                    'function': item.get('function', ''),
                    'line': item.get('line', 0),
                    'complexity': item.get('complexity', 0),
                    'rank': item.get('rank', 'A')
                }
                for item in top_complex_functions
            ]
        }
        
        return report
    
    def save_report(self, report: Dict, output_dir: str = None):
        """保存报告到文件"""
        if output_dir is None:
            output_dir = self.project_path / '.codeartsdoer' / 'specs' / 'audit-system-comprehensive-analysis' / 'reports'
        
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # 保存JSON报告
        json_path = output_dir / 'complexity_analysis_report.json'
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        
        # 保存Markdown报告
        md_path = output_dir / 'complexity_analysis_report.md'
        self._generate_markdown_report(report, md_path)
        
        # 保存高复杂度函数CSV
        csv_path = output_dir / 'high_complexity_functions.csv'
        self._generate_csv_report(report, csv_path)
        
        print(f"报告已保存到: {json_path}")
        print(f"报告已保存到: {md_path}")
        print(f"高复杂度函数已保存到: {csv_path}")
        
        return str(json_path), str(md_path), str(csv_path)
    
    def _generate_markdown_report(self, report: Dict, output_path: Path):
        """生成Markdown格式报告"""
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("# 代码复杂度分析报告\n\n")
            
            # 摘要
            f.write("## 摘要\n\n")
            f.write(f"- **分析函数总数**: {report['summary']['total_functions_analyzed']}\n")
            f.write(f"- **高复杂度函数数**: {report['summary']['high_complexity_functions']}\n")
            f.write(f"- **过长函数数**: {report['summary']['long_functions']}\n")
            f.write(f"- **过长类数**: {report['summary']['long_classes']}\n")
            f.write(f"- **参数过多函数数**: {report['summary']['functions_with_many_params']}\n")
            f.write(f"- **平均圈复杂度**: {report['summary']['average_complexity']}\n\n")
            
            # 复杂度分布
            f.write("## 复杂度分布\n\n")
            f.write("| 等级 | 复杂度范围 | 函数数 |\n")
            f.write("|------|------------|--------|\n")
            for rank, count in report['summary']['complexity_distribution'].items():
                f.write(f"| {rank.split(' ')[0]} | {rank.split(' ')[1]} | {count} |\n")
            f.write("\n")
            
            # 最复杂的函数
            if report['top_complex_functions']:
                f.write("## 最复杂的函数（前10名）\n\n")
                f.write("| 文件 | 函数 | 行号 | 复杂度 | 等级 |\n")
                f.write("|------|------|------|--------|------|\n")
                for func in report['top_complex_functions']:
                    f.write(f"| {func['file']} | {func['function']} | {func['line']} | {func['complexity']} | {func['rank']} |\n")
                f.write("\n")
            
            # 高复杂度函数
            if report['high_complexity_functions']:
                f.write("## 高复杂度函数（需要重构）\n\n")
                f.write("| 文件 | 函数 | 行号 | 复杂度 | 等级 | 描述 |\n")
                f.write("|------|------|------|--------|------|------|\n")
                for func in report['high_complexity_functions'][:20]:
                    f.write(f"| {func['file']} | {func['function']} | {func['line']} | {func['complexity']} | {func['rank']} | {func['description']} |\n")
                f.write("\n")
            
            # 过长函数
            if report['long_functions']:
                f.write("## 过长函数（>50行）\n\n")
                f.write("| 文件 | 函数 | 行号 | 长度 | 阈值 |\n")
                f.write("|------|------|------|------|------|\n")
                for func in report['long_functions'][:20]:
                    f.write(f"| {func['file']} | {func['function']} | {func['line']} | {func['length']} | {func['threshold']} |\n")
                f.write("\n")
            
            # 过长类
            if report['long_classes']:
                f.write("## 过长类（>200行）\n\n")
                f.write("| 文件 | 类 | 行号 | 长度 | 阈值 |\n")
                f.write("|------|------|------|------|------|\n")
                for cls in report['long_classes'][:20]:
                    f.write(f"| {cls['file']} | {cls['class']} | {cls['line']} | {cls['length']} | {cls['threshold']} |\n")
                f.write("\n")
            
            # 参数过多函数
            if report['functions_with_many_params']:
                f.write("## 参数过多函数（>5个）\n\n")
                f.write("| 文件 | 函数 | 行号 | 参数数 | 阈值 |\n")
                f.write("|------|------|------|--------|------|\n")
                for func in report['functions_with_many_params'][:20]:
                    f.write(f"| {func['file']} | {func['function']} | {func['line']} | {func['param_count']} | {func['threshold']} |\n")
                f.write("\n")
            
            # 改进建议
            f.write("## 改进建议\n\n")
            
            high_complexity = report['summary']['high_complexity_functions']
            long_functions = report['summary']['long_functions']
            long_classes = report['summary']['long_classes']
            many_params = report['summary']['functions_with_many_params']
            
            if high_complexity > 0 or long_functions > 0 or long_classes > 0 or many_params > 0:
                f.write("⚠️ **发现代码复杂度问题，需要改进**\n\n")
                
                if high_complexity > 0:
                    f.write(f"### 高复杂度函数 ({high_complexity}个)\n")
                    f.write("1. **提取辅助函数**: 将复杂逻辑拆分为多个小函数\n")
                    f.write("2. **使用设计模式**: 应用策略、模板方法等模式简化逻辑\n")
                    f.write("3. **减少嵌套层次**: 使用提前返回减少嵌套深度\n")
                    f.write("4. **简化条件逻辑**: 使用多态或查找表替代复杂条件\n")
                    f.write("5. **添加注释**: 为复杂算法添加详细注释\n\n")
                
                if long_functions > 0:
                    f.write(f"### 过长函数 ({long_functions}个)\n")
                    f.write("1. **单一职责原则**: 每个函数只做一件事\n")
                    f.write("2. **提取方法**: 将相关代码提取为独立函数\n")
                    f.write("3. **使用类**: 将相关函数组织到类中\n")
                    f.write("4. **减少参数**: 使用对象参数或配置对象\n")
                    f.write("5. **函数长度限制**: 设定函数最大行数限制（如50行）\n\n")
                
                if long_classes > 0:
                    f.write(f"### 过长类 ({long_classes}个)\n")
                    f.write("1. **单一职责原则**: 每个类只负责一个功能\n")
                    f.write("2. **提取类**: 将相关功能提取为新类\n")
                    f.write("3. **使用组合**: 使用组合替代继承\n")
                    f.write("4. **接口隔离**: 将大接口拆分为多个小接口\n")
                    f.write("5. **类长度限制**: 设定类最大行数限制（如200行）\n\n")
                
                if many_params > 0:
                    f.write(f"### 参数过多函数 ({many_params}个)\n")
                    f.write("1. **使用对象参数**: 将相关参数封装为对象\n")
                    f.write("2. **使用建造者模式**: 使用建造者模式设置参数\n")
                    f.write("3. **使用默认参数**: 为可选参数提供默认值\n")
                    f.write("4. **使用关键字参数**: 使用关键字参数提高可读性\n")
                    f.write("5. **参数数量限制**: 设定函数最大参数数限制（如5个）\n\n")
            else:
                f.write("✅ **代码复杂度良好**\n\n")
                f.write("未发现明显的代码复杂度问题，代码结构良好。\n\n")
            
            f.write("### 通用代码质量建议\n\n")
            f.write("1. **保持函数短小**: 函数应该只做一件事，并且做好\n")
            f.write("2. **减少嵌套层次**: 嵌套深度不应超过3层\n")
            f.write("3. **使用有意义的命名**: 变量、函数、类名应清晰表达意图\n")
            f.write("4. **避免重复代码**: 使用函数或类封装重复逻辑\n")
            f.write("5. **编写单元测试**: 为复杂函数编写测试确保正确性\n")
            f.write("6. **定期代码审查**: 在代码审查中关注复杂度问题\n")
            f.write("7. **使用静态分析工具**: 集成复杂度检查到CI/CD流程\n")
    
    def _generate_csv_report(self, report: Dict, output_path: Path):
        """生成CSV格式的高复杂度函数报告"""
        import csv
        
        with open(output_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['文件', '函数', '行号', '复杂度', '等级', '描述'])
            
            for func in report.get('high_complexity_functions', []):
                writer.writerow([
                    func['file'],
                    func['function'],
                    func['line'],
                    func['complexity'],
                    func['rank'],
                    func['description']
                ])

def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='代码复杂度分析器')
    parser.add_argument('--project-path', type=str, default='.', 
                       help='项目路径 (默认: 当前目录)')
    parser.add_argument('--output-dir', type=str, 
                       help='输出目录 (默认: .codeartsdoer/specs/audit-system-comprehensive-analysis/reports)')
    parser.add_argument('--function-length-threshold', type=int, default=50,
                       help='函数长度阈值 (默认: 50行)')
    parser.add_argument('--class-length-threshold', type=int, default=200,
                       help='类长度阈值 (默认: 200行)')
    parser.add_argument('--param-count-threshold', type=int, default=5,
                       help='参数数量阈值 (默认: 5个)')
    
    args = parser.parse_args()
    
    analyzer = ComplexityAnalyzer(args.project_path)
    
    # 设置阈值
    analyzer._analyze_function_length(args.function_length_threshold)
    analyzer._analyze_class_length(args.class_length_threshold)
    analyzer._analyze_parameter_count(args.param_count_threshold)
    
    report = analyzer.analyze()
    
    # 输出摘要
    print("\n" + "="*50)
    print("代码复杂度分析完成")
    print("="*50)
    print(f"分析函数总数: {report['summary']['total_functions_analyzed']}")
    print(f"高复杂度函数数: {report['summary']['high_complexity_functions']}")
    print(f"过长函数数: {report['summary']['long_functions']}")
    print(f"过长类数: {report['summary']['long_classes']}")
    print(f"参数过多函数数: {report['summary']['functions_with_many_params']}")
    print(f"平均圈复杂度: {report['summary']['average_complexity']}")
    
    # 输出复杂度分布
    print("\n复杂度分布:")
    for rank, count in report['summary']['complexity_distribution'].items():
        print(f"  {rank}: {count}个函数")
    
    # 保存报告
    json_path, md_path, csv_path = analyzer.save_report(report, args.output_dir)
    
    print(f"\n详细报告已保存:")
    print(f"  JSON格式: {json_path}")
    print(f"  Markdown格式: {md_path}")
    print(f"  CSV格式: {csv_path}")

if __name__ == '__main__':
    main()