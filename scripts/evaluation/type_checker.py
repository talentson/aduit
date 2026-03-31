#!/usr/bin/env python3
"""
类型提示检查器
- 使用mypy执行类型检查
- 统计覆盖率
- 识别缺失项
"""

import os
import subprocess
import json
import sys
import ast
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Set
from collections import defaultdict
import re

class TypeChecker:
    """类型提示检查器"""
    
    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.type_errors = []
        self.type_coverage = {
            'total_functions': 0,
            'typed_functions': 0,
            'total_parameters': 0,
            'typed_parameters': 0,
            'total_returns': 0,
            'typed_returns': 0,
            'total_variables': 0,
            'typed_variables': 0
        }
        self.files_without_types = []
        self.missing_type_hints = []
        
    def analyze(self) -> Dict:
        """执行类型提示检查"""
        print("开始类型提示检查...")
        
        # 1. 配置mypy检查选项
        if not self._check_mypy_installed():
            print("警告: mypy未安装，尝试安装...")
            self._install_mypy()
        
        # 2. 执行类型检查
        self._run_mypy_check()
        
        # 3. 统计类型提示覆盖情况
        self._analyze_type_coverage()
        
        # 4. 识别缺失类型提示的函数
        self._identify_missing_type_hints()
        
        # 5. 输出类型检查报告
        report = self._generate_report()
        
        return report
    
    def _check_mypy_installed(self) -> bool:
        """检查mypy是否已安装"""
        try:
            result = subprocess.run(['mypy', '--version'], 
                                  capture_output=True, text=True, shell=True)
            return result.returncode == 0
        except (subprocess.CalledProcessError, FileNotFoundError):
            return False
    
    def _install_mypy(self):
        """安装mypy"""
        try:
            print("正在安装mypy...")
            subprocess.run([sys.executable, '-m', 'pip', 'install', 'mypy'], 
                         check=True, capture_output=True, text=True)
            print("mypy安装成功")
        except subprocess.CalledProcessError as e:
            print(f"警告: mypy安装失败: {e}")
            print("请手动安装: pip install mypy")
    
    def _run_mypy_check(self):
        """执行mypy检查"""
        print("执行mypy类型检查...")
        
        # 创建临时mypy配置文件
        config_content = """
[mypy]
python_version = 3.10
warn_return_any = True
warn_unused_ignores = True
disallow_untyped_defs = False
disallow_incomplete_defs = True
check_untyped_defs = True
disallow_untyped_decorators = True
no_implicit_optional = True
warn_redundant_casts = True
warn_unused_configs = True
warn_no_return = True
warn_unreachable = True
strict_equality = True
        
[mypy-pytest.*]
ignore_missing_imports = True
        
[mypy-*test*]
ignore_errors = True
"""
        
        config_path = self.project_path / 'mypy.ini'
        original_config = None
        
        # 备份原始配置
        if config_path.exists():
            with open(config_path, 'r', encoding='utf-8') as f:
                original_config = f.read()
        
        # 写入配置
        with open(config_path, 'w', encoding='utf-8') as f:
            f.write(config_content)
        
        try:
            # 执行mypy检查
            cmd = ['mypy', '--show-error-codes', '--no-error-summary', 
                   '--no-pretty', '--no-color-output', str(self.project_path)]
            result = subprocess.run(cmd, capture_output=True, text=True, shell=True)
            
            # 解析mypy输出
            self._parse_mypy_output(result.stdout, result.stderr)
                
        finally:
            # 恢复原始配置
            if original_config is not None:
                with open(config_path, 'w', encoding='utf-8') as f:
                    f.write(original_config)
            else:
                # 删除临时配置文件
                config_path.unlink(missing_ok=True)
    
    def _parse_mypy_output(self, stdout: str, stderr: str):
        """解析mypy输出"""
        print("解析mypy输出...")
        
        # mypy输出格式: filename:line:column: error: message [error-code]
        error_pattern = re.compile(r'^(.*?):(\d+):(\d+):\s*(error|warning|note):\s*(.*?)\s*\[(.*?)\]$')
        
        for line in stdout.split('\n'):
            line = line.strip()
            if not line:
                continue
                
            match = error_pattern.match(line)
            if match:
                filename, line_num, col_num, severity, message, error_code = match.groups()
                
                # 只关注错误
                if severity == 'error':
                    self.type_errors.append({
                        'filename': filename,
                        'line': int(line_num),
                        'column': int(col_num),
                        'severity': severity,
                        'message': message,
                        'error_code': error_code
                    })
        
        print(f"发现 {len(self.type_errors)} 个类型错误")
    
    def _analyze_type_coverage(self):
        """分析类型提示覆盖情况"""
        print("分析类型提示覆盖情况...")
        
        for root, dirs, files in os.walk(self.project_path):
            # 跳过隐藏目录和虚拟环境
            if any(part.startswith('.') or part == '__pycache__' for part in Path(root).parts):
                continue
                
            for file in files:
                if file.endswith('.py'):
                    file_path = Path(root) / file
                    self._analyze_file_type_coverage(file_path)
        
        # 计算覆盖率百分比
        if self.type_coverage['total_functions'] > 0:
            self.type_coverage['function_coverage'] = round(
                self.type_coverage['typed_functions'] / self.type_coverage['total_functions'] * 100, 2
            )
        else:
            self.type_coverage['function_coverage'] = 0
        
        if self.type_coverage['total_parameters'] > 0:
            self.type_coverage['parameter_coverage'] = round(
                self.type_coverage['typed_parameters'] / self.type_coverage['total_parameters'] * 100, 2
            )
        else:
            self.type_coverage['parameter_coverage'] = 0
        
        if self.type_coverage['total_returns'] > 0:
            self.type_coverage['return_coverage'] = round(
                self.type_coverage['typed_returns'] / self.type_coverage['total_returns'] * 100, 2
            )
        else:
            self.type_coverage['return_coverage'] = 0
        
        if self.type_coverage['total_variables'] > 0:
            self.type_coverage['variable_coverage'] = round(
                self.type_coverage['typed_variables'] / self.type_coverage['total_variables'] * 100, 2
            )
        else:
            self.type_coverage['variable_coverage'] = 0
        
        # 计算总体覆盖率
        total_items = (
            self.type_coverage['total_functions'] +
            self.type_coverage['total_parameters'] +
            self.type_coverage['total_returns'] +
            self.type_coverage['total_variables']
        )
        
        typed_items = (
            self.type_coverage['typed_functions'] +
            self.type_coverage['typed_parameters'] +
            self.type_coverage['typed_returns'] +
            self.type_coverage['typed_variables']
        )
        
        if total_items > 0:
            self.type_coverage['overall_coverage'] = round(typed_items / total_items * 100, 2)
        else:
            self.type_coverage['overall_coverage'] = 0
    
    def _analyze_file_type_coverage(self, file_path: Path):
        """分析单个文件的类型提示覆盖情况"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            tree = ast.parse(content)
            
            # 分析函数和方法的类型提示
            for node in ast.walk(tree):
                # 函数定义
                if isinstance(node, ast.FunctionDef):
                    self.type_coverage['total_functions'] += 1
                    
                    # 检查函数是否有返回类型注解
                    if node.returns is not None:
                        self.type_coverage['typed_returns'] += 1
                        self.type_coverage['typed_functions'] += 1
                    else:
                        self.type_coverage['total_returns'] += 1
                    
                    # 检查参数类型注解
                    for arg in node.args.args:
                        self.type_coverage['total_parameters'] += 1
                        if arg.annotation is not None:
                            self.type_coverage['typed_parameters'] += 1
                    
                    # 检查关键字参数类型注解
                    for arg in node.args.kwonlyargs:
                        self.type_coverage['total_parameters'] += 1
                        if arg.annotation is not None:
                            self.type_coverage['typed_parameters'] += 1
                    
                    # 检查变量注解
                    for stmt in node.body:
                        if isinstance(stmt, ast.AnnAssign):
                            self.type_coverage['total_variables'] += 1
                            if stmt.annotation is not None:
                                self.type_coverage['typed_variables'] += 1
                
                # 异步函数定义
                elif isinstance(node, ast.AsyncFunctionDef):
                    self.type_coverage['total_functions'] += 1
                    
                    if node.returns is not None:
                        self.type_coverage['typed_returns'] += 1
                        self.type_coverage['typed_functions'] += 1
                    else:
                        self.type_coverage['total_returns'] += 1
                    
                    for arg in node.args.args:
                        self.type_coverage['total_parameters'] += 1
                        if arg.annotation is not None:
                            self.type_coverage['typed_parameters'] += 1
                    
                    for arg in node.args.kwonlyargs:
                        self.type_coverage['total_parameters'] += 1
                        if arg.annotation is not None:
                            self.type_coverage['typed_parameters'] += 1
                
                # 类定义
                elif isinstance(node, ast.ClassDef):
                    # 检查类变量注解
                    for stmt in node.body:
                        if isinstance(stmt, ast.AnnAssign):
                            self.type_coverage['total_variables'] += 1
                            if stmt.annotation is not None:
                                self.type_coverage['typed_variables'] += 1
                
                # 模块级变量注解
                elif isinstance(node, ast.AnnAssign):
                    self.type_coverage['total_variables'] += 1
                    if node.annotation is not None:
                        self.type_coverage['typed_variables'] += 1
            
        except (SyntaxError, UnicodeDecodeError) as e:
            print(f"警告: 无法分析文件 {file_path}: {e}")
    
    def _identify_missing_type_hints(self):
        """识别缺失类型提示的函数"""
        print("识别缺失类型提示的函数...")
        
        for root, dirs, files in os.walk(self.project_path):
            # 跳过隐藏目录和虚拟环境
            if any(part.startswith('.') or part == '__pycache__' for part in Path(root).parts):
                continue
                
            for file in files:
                if file.endswith('.py'):
                    file_path = Path(root) / file
                    self._find_missing_type_hints_in_file(file_path)
    
    def _find_missing_type_hints_in_file(self, file_path: Path):
        """在单个文件中查找缺失类型提示的函数"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            tree = ast.parse(content)
            relative_path = file_path.relative_to(self.project_path)
            
            has_missing_types = False
            missing_functions = []
            
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    function_name = node.name
                    missing_items = []
                    
                    # 检查返回类型
                    if node.returns is None:
                        missing_items.append('return_type')
                    
                    # 检查参数类型
                    untyped_params = []
                    for arg in node.args.args:
                        if arg.annotation is None and arg.arg != 'self':
                            untyped_params.append(arg.arg)
                    
                    for arg in node.args.kwonlyargs:
                        if arg.annotation is None:
                            untyped_params.append(arg.arg)
                    
                    if untyped_params:
                        missing_items.append(f'parameters: {", ".join(untyped_params)}')
                    
                    if missing_items:
                        has_missing_types = True
                        missing_functions.append({
                            'function': function_name,
                            'line': node.lineno,
                            'missing_items': missing_items
                        })
            
            if has_missing_types:
                self.files_without_types.append(str(relative_path))
                self.missing_type_hints.extend([
                    {
                        'file': str(relative_path),
                        'function': func['function'],
                        'line': func['line'],
                        'missing_items': func['missing_items']
                    }
                    for func in missing_functions
                ])
                
        except (SyntaxError, UnicodeDecodeError) as e:
            print(f"警告: 无法分析文件 {file_path}: {e}")
    
    def _generate_report(self) -> Dict:
        """生成分析报告"""
        print("生成类型提示检查报告...")
        
        # 按错误类型统计
        error_stats = defaultdict(int)
        for error in self.type_errors:
            error_code = error['error_code']
            error_stats[error_code] += 1
        
        # 按文件统计错误
        errors_by_file = defaultdict(list)
        for error in self.type_errors:
            filename = error['filename']
            errors_by_file[filename].append(error)
        
        # 最常见的错误类型
        top_errors = sorted(error_stats.items(), key=lambda x: x[1], reverse=True)[:10]
        
        report = {
            'summary': {
                'total_type_errors': len(self.type_errors),
                'files_with_errors': len(errors_by_file),
                'files_without_type_hints': len(self.files_without_types),
                'functions_without_type_hints': len(self.missing_type_hints),
                'type_coverage': self.type_coverage,
                'overall_coverage_percentage': self.type_coverage.get('overall_coverage', 0)
            },
            'coverage_details': {
                'function_coverage': f"{self.type_coverage.get('function_coverage', 0)}%",
                'parameter_coverage': f"{self.type_coverage.get('parameter_coverage', 0)}%",
                'return_coverage': f"{self.type_coverage.get('return_coverage', 0)}%",
                'variable_coverage': f"{self.type_coverage.get('variable_coverage', 0)}%"
            },
            'error_statistics': dict(error_stats),
            'top_errors': [{'code': code, 'count': count} for code, count in top_errors],
            'errors_by_file': {
                file: len(errors) for file, errors in errors_by_file.items()
            },
            'missing_type_hints': self.missing_type_hints[:50],  # 只包含前50个
            'files_without_types': self.files_without_types[:20]  # 只包含前20个文件
        }
        
        return report
    
    def save_report(self, report: Dict, output_dir: str = None):
        """保存报告到文件"""
        if output_dir is None:
            output_dir = self.project_path / '.codeartsdoer' / 'specs' / 'audit-system-comprehensive-analysis' / 'reports'
        
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # 保存JSON报告
        json_path = output_dir / 'type_check_report.json'
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        
        # 保存Markdown报告
        md_path = output_dir / 'type_check_report.md'
        self._generate_markdown_report(report, md_path)
        
        # 保存缺失类型提示的CSV
        csv_path = output_dir / 'missing_type_hints.csv'
        self._generate_csv_report(report, csv_path)
        
        print(f"报告已保存到: {json_path}")
        print(f"报告已保存到: {md_path}")
        print(f"缺失类型提示已保存到: {csv_path}")
        
        return str(json_path), str(md_path), str(csv_path)
    
    def _generate_markdown_report(self, report: Dict, output_path: Path):
        """生成Markdown格式报告"""
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("# 类型提示检查报告\n\n")
            
            # 摘要
            f.write("## 摘要\n\n")
            f.write(f"- **类型错误总数**: {report['summary']['total_type_errors']}\n")
            f.write(f"- **存在错误的文件数**: {report['summary']['files_with_errors']}\n")
            f.write(f"- **缺失类型提示的文件数**: {report['summary']['files_without_type_hints']}\n")
            f.write(f"- **缺失类型提示的函数数**: {report['summary']['functions_without_type_hints']}\n")
            f.write(f"- **总体类型覆盖率**: {report['summary']['overall_coverage_percentage']}%\n\n")
            
            # 覆盖率详情
            f.write("## 类型覆盖率详情\n\n")
            f.write("| 类型 | 覆盖率 |\n")
            f.write("|------|--------|\n")
            f.write(f"| 函数类型注解 | {report['coverage_details']['function_coverage']} |\n")
            f.write(f"| 参数类型注解 | {report['coverage_details']['parameter_coverage']} |\n")
            f.write(f"| 返回类型注解 | {report['coverage_details']['return_coverage']} |\n")
            f.write(f"| 变量类型注解 | {report['coverage_details']['variable_coverage']} |\n")
            f.write("\n")
            
            # 错误统计
            if report['summary']['total_type_errors'] > 0:
                f.write("## 类型错误统计\n\n")
                
                # 按错误类型
                f.write("### 按错误类型（前10个）\n\n")
                f.write("| 错误代码 | 数量 | 描述 |\n")
                f.write("|----------|------|------|\n")
                for error in report['top_errors']:
                    description = self._get_error_description(error['code'])
                    f.write(f"| {error['code']} | {error['count']} | {description} |\n")
                f.write("\n")
                
                # 按文件
                f.write("### 按文件（错误最多的前10个）\n\n")
                f.write("| 文件 | 错误数 |\n")
                f.write("|------|--------|\n")
                sorted_files = sorted(report['errors_by_file'].items(), key=lambda x: x[1], reverse=True)
                for file, count in sorted_files[:10]:
                    f.write(f"| {file} | {count} |\n")
                f.write("\n")
            
            # 缺失类型提示
            if report['missing_type_hints']:
                f.write("## 缺失类型提示（前20个）\n\n")
                f.write("| 文件 | 函数 | 行号 | 缺失项 |\n")
                f.write("|------|------|------|--------|\n")
                for hint in report['missing_type_hints'][:20]:
                    missing_str = ', '.join(hint['missing_items'])
                    f.write(f"| {hint['file']} | {hint['function']} | {hint['line']} | {missing_str} |\n")
                f.write("\n")
            
            # 改进建议
            f.write("## 改进建议\n\n")
            
            coverage = report['summary']['overall_coverage_percentage']
            if coverage < 50:
                f.write("⚠️ **类型提示覆盖率很低，需要立即改进**\n\n")
                f.write("当前类型提示覆盖率严重不足，会影响代码的可读性、可维护性和IDE支持。\n")
            elif coverage < 80:
                f.write("⚠️ **类型提示覆盖率一般，建议改进**\n\n")
                f.write("类型提示覆盖率有待提高，建议逐步添加缺失的类型注解。\n")
            else:
                f.write("✅ **类型提示覆盖率良好**\n\n")
                f.write("类型提示覆盖率较高，代码质量良好。\n")
            
            # 针对常见错误的建议
            if report['top_errors']:
                f.write("### 常见类型错误及解决方案\n\n")
                for error in report['top_errors'][:5]:
                    code = error['code']
                    count = error['count']
                    description = self._get_error_description(code)
                    solution = self._get_error_solution(code)
                    f.write(f"#### {code} ({count}次)\n")
                    f.write(f"- **描述**: {description}\n")
                    f.write(f"- **解决方案**: {solution}\n\n")
            
            f.write("### 通用建议\n\n")
            f.write("1. **逐步添加类型提示**: 从公共API开始，逐步向内添加类型注解\n")
            f.write("2. **使用类型别名**: 对于复杂类型，使用TypeAlias或NewType创建类型别名\n")
            f.write("3. **使用泛型**: 对于通用容器和函数，使用泛型类型\n")
            f.write("4. **配置mypy严格模式**: 在团队中启用更严格的类型检查\n")
            f.write("5. **使用类型存根文件**: 为第三方库创建类型存根文件\n")
            f.write("6. **代码审查**: 在代码审查中检查类型注解的完整性\n")
            f.write("7. **自动化检查**: 在CI/CD流水线中添加mypy检查\n")
    
    def _get_error_description(self, error_code: str) -> str:
        """获取错误代码的描述"""
        descriptions = {
            'attr-defined': '访问未定义的属性',
            'name-defined': '使用未定义的名称',
            'no-untyped-def': '函数缺少类型注解',
            'return-value': '返回值类型不匹配',
            'arg-type': '参数类型不匹配',
            'var-annotated': '变量缺少类型注解',
            'union-attr': '访问联合类型的属性',
            'index': '索引操作类型错误',
            'operator': '操作符类型错误',
            'misc': '其他类型错误',
            'import': '导入错误',
            'type-arg': '类型参数错误',
            'call-arg': '调用参数错误',
            'assignment': '赋值类型错误',
            'return': '返回语句类型错误',
            'override': '重写方法类型错误',
            'abstract': '抽象方法实现错误',
        }
        return descriptions.get(error_code, '未知类型错误')
    
    def _get_error_solution(self, error_code: str) -> str:
        """获取错误代码的解决方案"""
        solutions = {
            'attr-defined': '添加属性定义或使用hasattr检查',
            'name-defined': '导入缺失的模块或定义变量',
            'no-untyped-def': '为函数添加参数和返回类型注解',
            'return-value': '检查返回值类型是否与注解匹配',
            'arg-type': '检查参数类型是否与注解匹配',
            'var-annotated': '为变量添加类型注解',
            'union-attr': '使用类型保护或isinstance检查',
            'index': '确保索引操作的类型正确',
            'operator': '确保操作符两边的类型兼容',
            'misc': '检查代码逻辑和类型注解',
            'import': '检查导入语句和模块路径',
            'type-arg': '为泛型提供正确的类型参数',
            'call-arg': '检查函数调用参数类型',
            'assignment': '确保赋值两边的类型兼容',
            'return': '确保返回值的类型与注解匹配',
            'override': '确保重写方法的签名与父类匹配',
            'abstract': '实现所有抽象方法',
        }
        return solutions.get(error_code, '检查代码逻辑和类型注解')
    
    def _generate_csv_report(self, report: Dict, output_path: Path):
        """生成CSV格式的缺失类型提示报告"""
        import csv
        
        with open(output_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['文件', '函数', '行号', '缺失项'])
            
            for hint in report.get('missing_type_hints', []):
                missing_str = '; '.join(hint['missing_items'])
                writer.writerow([hint['file'], hint['function'], hint['line'], missing_str])

def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='类型提示检查器')
    parser.add_argument('--project-path', type=str, default='.', 
                       help='项目路径 (默认: 当前目录)')
    parser.add_argument('--output-dir', type=str, 
                       help='输出目录 (默认: .codeartsdoer/specs/audit-system-comprehensive-analysis/reports)')
    
    args = parser.parse_args()
    
    checker = TypeChecker(args.project_path)
    report = checker.analyze()
    
    # 输出摘要
    print("\n" + "="*50)
    print("类型提示检查完成")
    print("="*50)
    print(f"类型错误总数: {report['summary']['total_type_errors']}")
    print(f"存在错误的文件数: {report['summary']['files_with_errors']}")
    print(f"缺失类型提示的文件数: {report['summary']['files_without_type_hints']}")
    print(f"缺失类型提示的函数数: {report['summary']['functions_without_type_hints']}")
    print(f"总体类型覆盖率: {report['summary']['overall_coverage_percentage']}%")
    
    print("\n类型覆盖率详情:")
    print(f"  函数类型注解: {report['coverage_details']['function_coverage']}")
    print(f"  参数类型注解: {report['coverage_details']['parameter_coverage']}")
    print(f"  返回类型注解: {report['coverage_details']['return_coverage']}")
    print(f"  变量类型注解: {report['coverage_details']['variable_coverage']}")
    
    if report['top_errors']:
        print("\n常见类型错误:")
        for error in report['top_errors'][:5]:
            print(f"  {error['code']}: {error['count']}次 - {checker._get_error_description(error['code'])}")
    
    # 保存报告
    json_path, md_path, csv_path = checker.save_report(report, args.output_dir)
    
    print(f"\n详细报告已保存:")
    print(f"  JSON格式: {json_path}")
    print(f"  Markdown格式: {md_path}")
    print(f"  CSV格式: {csv_path}")

if __name__ == '__main__':
    main()