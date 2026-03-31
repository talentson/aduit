#!/usr/bin/env python3
"""
测试覆盖率分析器
- 执行pytest --cov
- 解析coverage数据
- 计算模块覆盖率
- 识别测试盲区
"""

import os
import subprocess
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Tuple, Optional
from collections import defaultdict
import re

class CoverageAnalyzer:
    """测试覆盖率分析器"""
    
    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.coverage_data = {}
        self.module_coverage = {}
        self.low_coverage_modules = []
        self.untested_modules = []
        
    def analyze(self) -> Dict:
        """执行测试覆盖率分析"""
        print("开始测试覆盖率分析...")
        
        # 1. 执行pytest with coverage
        coverage_file = self._run_pytest_with_coverage()
        
        if not coverage_file:
            print("警告: 无法生成覆盖率报告，尝试使用备选方法...")
            return self._generate_empty_report()
        
        # 2. 解析coverage报告
        self._parse_coverage_report(coverage_file)
        
        # 3. 计算各模块覆盖率
        self._calculate_module_coverage()
        
        # 4. 识别覆盖率低于阈值的模块
        self._identify_low_coverage_modules()
        
        # 5. 输出覆盖率报告
        report = self._generate_report()
        
        return report
    
    def _run_pytest_with_coverage(self) -> Optional[Path]:
        """执行pytest with coverage"""
        print("执行pytest覆盖率测试...")
        
        # 检查pytest和pytest-cov是否安装
        if not self._check_pytest_installed():
            print("警告: pytest未安装，尝试安装...")
            self._install_pytest()
        
        # 创建临时目录用于覆盖率报告
        temp_dir = self.project_path / '.coverage_reports'
        temp_dir.mkdir(exist_ok=True)
        
        # 覆盖率报告文件路径
        json_report = temp_dir / 'coverage.json'
        xml_report = temp_dir / 'coverage.xml'
        html_report = temp_dir / 'htmlcov'
        
        try:
            # 执行pytest with coverage
            cmd = [
                sys.executable, '-m', 'pytest',
                '--cov=' + str(self.project_path),
                '--cov-report=term-missing',
                '--cov-report=json:' + str(json_report),
                '--cov-report=xml:' + str(xml_report),
                '--cov-report=html:' + str(html_report),
                '--cov-fail-under=0',  # 不设置最低覆盖率要求
                '-v'
            ]
            
            print(f"执行命令: {' '.join(cmd)}")
            result = subprocess.run(cmd, cwd=self.project_path, 
                                  capture_output=True, text=True, shell=True)
            
            if result.returncode != 0:
                print(f"警告: pytest执行失败: {result.stderr}")
                # 尝试不使用详细输出
                cmd_simple = [
                    sys.executable, '-m', 'pytest',
                    '--cov=' + str(self.project_path),
                    '--cov-report=json:' + str(json_report),
                    '--quiet'
                ]
                result = subprocess.run(cmd_simple, cwd=self.project_path,
                                      capture_output=True, text=True, shell=True)
            
            # 检查覆盖率报告文件
            if json_report.exists():
                return json_report
            elif xml_report.exists():
                return xml_report
            else:
                print("警告: 未生成覆盖率报告文件")
                return None
                
        except Exception as e:
            print(f"错误: 执行pytest失败: {e}")
            return None
    
    def _check_pytest_installed(self) -> bool:
        """检查pytest是否已安装"""
        try:
            result = subprocess.run([sys.executable, '-m', 'pytest', '--version'], 
                                  capture_output=True, text=True, shell=True)
            return result.returncode == 0
        except (subprocess.CalledProcessError, FileNotFoundError):
            return False
    
    def _install_pytest(self):
        """安装pytest和pytest-cov"""
        try:
            print("正在安装pytest和pytest-cov...")
            subprocess.run([sys.executable, '-m', 'pip', 'install', 'pytest', 'pytest-cov'], 
                         check=True, capture_output=True, text=True)
            print("pytest安装成功")
        except subprocess.CalledProcessError as e:
            print(f"警告: pytest安装失败: {e}")
            print("请手动安装: pip install pytest pytest-cov")
    
    def _parse_coverage_report(self, coverage_file: Path):
        """解析覆盖率报告"""
        print(f"解析覆盖率报告: {coverage_file}")
        
        if coverage_file.suffix == '.json':
            self._parse_json_coverage(coverage_file)
        elif coverage_file.suffix == '.xml':
            self._parse_xml_coverage(coverage_file)
        else:
            print(f"警告: 不支持的覆盖率报告格式: {coverage_file.suffix}")
    
    def _parse_json_coverage(self, json_file: Path):
        """解析JSON格式的覆盖率报告"""
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # 提取文件覆盖率数据
            files = data.get('files', {})
            for file_path, file_data in files.items():
                # 转换为相对路径
                rel_path = self._make_relative_path(file_path)
                
                self.coverage_data[rel_path] = {
                    'statements': file_data.get('summary', {}).get('num_statements', 0),
                    'covered': file_data.get('summary', {}).get('covered_statements', 0),
                    'missing': file_data.get('summary', {}).get('missing_statements', 0),
                    'excluded': file_data.get('summary', {}).get('excluded_lines', 0),
                    'percent': file_data.get('summary', {}).get('percent_covered', 0),
                    'missing_lines': file_data.get('missing_lines', []),
                    'executed_lines': file_data.get('executed_lines', [])
                }
            
            print(f"解析了 {len(self.coverage_data)} 个文件的覆盖率数据")
            
        except (json.JSONDecodeError, IOError) as e:
            print(f"错误: 解析JSON覆盖率报告失败: {e}")
    
    def _parse_xml_coverage(self, xml_file: Path):
        """解析XML格式的覆盖率报告"""
        try:
            tree = ET.parse(xml_file)
            root = tree.getroot()
            
            # 命名空间处理
            namespaces = {'ns': 'http://cobertura.sourceforge.net/xml/coverage-04'}
            
            for class_elem in root.findall('.//ns:class', namespaces):
                filename = class_elem.get('filename', '')
                if not filename:
                    continue
                
                # 转换为相对路径
                rel_path = self._make_relative_path(filename)
                
                # 提取覆盖率数据
                lines = class_elem.find('ns:lines', namespaces)
                if lines is not None:
                    line_hits = {}
                    for line in lines.findall('ns:line', namespaces):
                        number = line.get('number')
                        hits = line.get('hits')
                        if number and hits:
                            line_hits[int(number)] = int(hits)
                    
                    # 计算统计信息
                    total_lines = len(line_hits)
                    covered_lines = sum(1 for hits in line_hits.values() if hits > 0)
                    missing_lines = [line_num for line_num, hits in line_hits.items() if hits == 0]
                    
                    if total_lines > 0:
                        percent = (covered_lines / total_lines) * 100
                    else:
                        percent = 0
                    
                    self.coverage_data[rel_path] = {
                        'statements': total_lines,
                        'covered': covered_lines,
                        'missing': total_lines - covered_lines,
                        'excluded': 0,
                        'percent': percent,
                        'missing_lines': missing_lines,
                        'executed_lines': [line_num for line_num, hits in line_hits.items() if hits > 0]
                    }
            
            print(f"解析了 {len(self.coverage_data)} 个文件的覆盖率数据")
            
        except ET.ParseError as e:
            print(f"错误: 解析XML覆盖率报告失败: {e}")
    
    def _make_relative_path(self, file_path: str) -> str:
        """将绝对路径转换为相对路径"""
        try:
            abs_path = Path(file_path)
            if abs_path.is_absolute():
                rel_path = abs_path.relative_to(self.project_path)
                return str(rel_path)
            else:
                return file_path
        except ValueError:
            # 如果无法转换为相对路径，返回原始路径
            return file_path
    
    def _calculate_module_coverage(self):
        """计算各模块覆盖率"""
        print("计算模块覆盖率...")
        
        for file_path, coverage in self.coverage_data.items():
            # 提取模块名
            module_name = self._extract_module_name(file_path)
            
            if module_name not in self.module_coverage:
                self.module_coverage[module_name] = {
                    'files': [],
                    'total_statements': 0,
                    'total_covered': 0,
                    'total_missing': 0,
                    'file_count': 0
                }
            
            self.module_coverage[module_name]['files'].append({
                'path': file_path,
                'coverage': coverage['percent'],
                'statements': coverage['statements'],
                'covered': coverage['covered'],
                'missing': coverage['missing']
            })
            
            self.module_coverage[module_name]['total_statements'] += coverage['statements']
            self.module_coverage[module_name]['total_covered'] += coverage['covered']
            self.module_coverage[module_name]['total_missing'] += coverage['missing']
            self.module_coverage[module_name]['file_count'] += 1
        
        # 计算每个模块的平均覆盖率
        for module_name, data in self.module_coverage.items():
            if data['total_statements'] > 0:
                data['coverage_percent'] = (data['total_covered'] / data['total_statements']) * 100
            else:
                data['coverage_percent'] = 0
    
    def _extract_module_name(self, file_path: str) -> str:
        """从文件路径提取模块名"""
        path = Path(file_path)
        
        # 移除扩展名
        stem = path.stem
        
        # 如果是__init__.py，使用父目录名
        if stem == '__init__':
            if path.parent.name:
                return path.parent.name
            else:
                return 'root'
        
        # 否则使用文件名作为模块名
        return stem
    
    def _identify_low_coverage_modules(self, threshold: float = 80.0):
        """识别覆盖率低于阈值的模块"""
        print(f"识别覆盖率低于{threshold}%的模块...")
        
        for module_name, data in self.module_coverage.items():
            coverage = data['coverage_percent']
            
            if coverage < threshold:
                self.low_coverage_modules.append({
                    'module': module_name,
                    'coverage': round(coverage, 2),
                    'file_count': data['file_count'],
                    'total_statements': data['total_statements'],
                    'total_covered': data['total_covered'],
                    'files': data['files']
                })
        
        # 按覆盖率排序
        self.low_coverage_modules.sort(key=lambda x: x['coverage'])
        
        # 识别完全未测试的模块
        self._identify_untested_modules()
    
    def _identify_untested_modules(self):
        """识别完全未测试的模块"""
        print("识别完全未测试的模块...")
        
        # 获取所有Python文件
        all_python_files = set()
        for root, dirs, files in os.walk(self.project_path):
            # 跳过隐藏目录和虚拟环境
            if any(part.startswith('.') or part == '__pycache__' for part in Path(root).parts):
                continue
                
            for file in files:
                if file.endswith('.py'):
                    file_path = Path(root) / file
                    rel_path = file_path.relative_to(self.project_path)
                    all_python_files.add(str(rel_path))
        
        # 找出未在覆盖率报告中的文件
        covered_files = set(self.coverage_data.keys())
        untested_files = all_python_files - covered_files
        
        # 按模块分组
        untested_by_module = defaultdict(list)
        for file_path in untested_files:
            module_name = self._extract_module_name(file_path)
            untested_by_module[module_name].append(file_path)
        
        # 转换为列表
        for module_name, files in untested_by_module.items():
            self.untested_modules.append({
                'module': module_name,
                'file_count': len(files),
                'files': files
            })
        
        # 按文件数量排序
        self.untested_modules.sort(key=lambda x: x['file_count'], reverse=True)
    
    def _generate_report(self) -> Dict:
        """生成分析报告"""
        print("生成测试覆盖率报告...")
        
        # 计算总体统计
        total_statements = sum(data['total_statements'] for data in self.module_coverage.values())
        total_covered = sum(data['total_covered'] for data in self.module_coverage.values())
        total_files = sum(data['file_count'] for data in self.module_coverage.values())
        
        if total_statements > 0:
            overall_coverage = (total_covered / total_statements) * 100
        else:
            overall_coverage = 0
        
        # 按覆盖率排序模块
        sorted_modules = sorted(
            self.module_coverage.items(),
            key=lambda x: x[1]['coverage_percent']
        )
        
        # 覆盖率分布
        coverage_distribution = {
            '0-20%': 0,
            '20-40%': 0,
            '40-60%': 0,
            '60-80%': 0,
            '80-100%': 0
        }
        
        for module_name, data in self.module_coverage.items():
            coverage = data['coverage_percent']
            if coverage < 20:
                coverage_distribution['0-20%'] += 1
            elif coverage < 40:
                coverage_distribution['20-40%'] += 1
            elif coverage < 60:
                coverage_distribution['40-60%'] += 1
            elif coverage < 80:
                coverage_distribution['60-80%'] += 1
            else:
                coverage_distribution['80-100%'] += 1
        
        report = {
            'summary': {
                'total_modules': len(self.module_coverage),
                'total_files': total_files,
                'total_statements': total_statements,
                'covered_statements': total_covered,
                'overall_coverage': round(overall_coverage, 2),
                'low_coverage_modules': len(self.low_coverage_modules),
                'untested_modules': len(self.untested_modules),
                'coverage_distribution': coverage_distribution
            },
            'module_coverage': {
                module_name: {
                    'coverage_percent': round(data['coverage_percent'], 2),
                    'file_count': data['file_count'],
                    'total_statements': data['total_statements'],
                    'total_covered': data['total_covered'],
                    'files': data['files']
                }
                for module_name, data in sorted_modules
            },
            'low_coverage_modules': self.low_coverage_modules[:20],  # 只包含前20个
            'untested_modules': self.untested_modules[:20],  # 只包含前20个
            'top_covered_modules': [
                {
                    'module': module_name,
                    'coverage': round(data['coverage_percent'], 2),
                    'file_count': data['file_count']
                }
                for module_name, data in sorted(self.module_coverage.items(), 
                                              key=lambda x: x[1]['coverage_percent'], 
                                              reverse=True)[:10]
            ],
            'bottom_covered_modules': [
                {
                    'module': module_name,
                    'coverage': round(data['coverage_percent'], 2),
                    'file_count': data['file_count']
                }
                for module_name, data in sorted(self.module_coverage.items(),
                                              key=lambda x: x[1]['coverage_percent'])[:10]
            ]
        }
        
        return report
    
    def _generate_empty_report(self) -> Dict:
        """生成空报告（当无法执行测试时）"""
        print("生成空覆盖率报告...")
        
        # 扫描项目中的Python文件
        python_files = []
        for root, dirs, files in os.walk(self.project_path):
            # 跳过隐藏目录和虚拟环境
            if any(part.startswith('.') or part == '__pycache__' for part in Path(root).parts):
                continue
                
            for file in files:
                if file.endswith('.py'):
                    file_path = Path(root) / file
                    rel_path = file_path.relative_to(self.project_path)
                    python_files.append(str(rel_path))
        
        # 按模块分组
        modules = defaultdict(list)
        for file_path in python_files:
            module_name = self._extract_module_name(file_path)
            modules[module_name].append(file_path)
        
        # 所有模块都标记为未测试
        for module_name, files in modules.items():
            self.untested_modules.append({
                'module': module_name,
                'file_count': len(files),
                'files': files
            })
        
        return {
            'summary': {
                'total_modules': len(modules),
                'total_files': len(python_files),
                'total_statements': 0,
                'covered_statements': 0,
                'overall_coverage': 0,
                'low_coverage_modules': 0,
                'untested_modules': len(modules),
                'coverage_distribution': {
                    '0-20%': len(modules),
                    '20-40%': 0,
                    '40-60%': 0,
                    '60-80%': 0,
                    '80-100%': 0
                },
                'note': '无法执行测试，所有模块标记为未测试'
            },
            'module_coverage': {},
            'low_coverage_modules': [],
            'untested_modules': self.untested_modules[:20],
            'top_covered_modules': [],
            'bottom_covered_modules': []
        }
    
    def save_report(self, report: Dict, output_dir: str = None):
        """保存报告到文件"""
        if output_dir is None:
            output_dir = self.project_path / '.codeartsdoer' / 'specs' / 'audit-system-comprehensive-analysis' / 'reports'
        
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # 保存JSON报告
        json_path = output_dir / 'coverage_analysis_report.json'
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        
        # 保存Markdown报告
        md_path = output_dir / 'coverage_analysis_report.md'
        self._generate_markdown_report(report, md_path)
        
        # 保存低覆盖率模块CSV
        csv_path = output_dir / 'low_coverage_modules.csv'
        self._generate_csv_report(report, csv_path)
        
        print(f"报告已保存到: {json_path}")
        print(f"报告已保存到: {md_path}")
        print(f"低覆盖率模块已保存到: {csv_path}")
        
        return str(json_path), str(md_path), str(csv_path)
    
    def _generate_markdown_report(self, report: Dict, output_path: Path):
        """生成Markdown格式报告"""
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("# 测试覆盖率分析报告\n\n")
            
            # 摘要
            f.write("## 摘要\n\n")
            f.write(f"- **分析模块总数**: {report['summary']['total_modules']}\n")
            f.write(f"- **分析文件总数**: {report['summary']['total_files']}\n")
            f.write(f"- **总代码行数**: {report['summary']['total_statements']}\n")
            f.write(f"- **已覆盖行数**: {report['summary']['covered_statements']}\n")
            f.write(f"- **总体覆盖率**: {report['summary']['overall_coverage']}%\n")
            f.write(f"- **低覆盖率模块数**: {report['summary']['low_coverage_modules']}\n")
            f.write(f"- **未测试模块数**: {report['summary']['untested_modules']}\n")
            
            if 'note' in report['summary']:
                f.write(f"- **备注**: {report['summary']['note']}\n")
            
            f.write("\n")
            
            # 覆盖率分布
            f.write("## 覆盖率分布\n\n")
            f.write("| 覆盖率范围 | 模块数 |\n")
            f.write("|------------|--------|\n")
            for range_name, count in report['summary']['coverage_distribution'].items():
                f.write(f"| {range_name} | {count} |\n")
            f.write("\n")
            
            # 高覆盖率模块
            if report['top_covered_modules']:
                f.write("## 高覆盖率模块（前10名）\n\n")
                f.write("| 模块 | 覆盖率 | 文件数 |\n")
                f.write("|------|--------|--------|\n")
                for module in report['top_covered_modules']:
                    f.write(f"| {module['module']} | {module['coverage']}% | {module['file_count']} |\n")
                f.write("\n")
            
            # 低覆盖率模块
            if report['low_coverage_modules']:
                f.write("## 低覆盖率模块（覆盖率 < 80%）\n\n")
                f.write("| 模块 | 覆盖率 | 文件数 | 总行数 | 已覆盖行数 |\n")
                f.write("|------|--------|--------|--------|------------|\n")
                for module in report['low_coverage_modules'][:20]:
                    f.write(f"| {module['module']} | {module['coverage']}% | {module['file_count']} | {module['total_statements']} | {module['total_covered']} |\n")
                f.write("\n")
            
            # 未测试模块
            if report['untested_modules']:
                f.write("## 未测试模块\n\n")
                f.write("| 模块 | 文件数 | 示例文件 |\n")
                f.write("|------|--------|----------|\n")
                for module in report['untested_modules'][:20]:
                    sample_files = ', '.join(module['files'][:3])
                    if len(module['files']) > 3:
                        sample_files += f" 等 {len(module['files'])} 个文件"
                    f.write(f"| {module['module']} | {module['file_count']} | {sample_files} |\n")
                f.write("\n")
            
            # 改进建议
            f.write("## 改进建议\n\n")
            
            coverage = report['summary']['overall_coverage']
            if coverage == 0:
                f.write("⚠️ **未发现测试覆盖率数据**\n\n")
                f.write("可能的原因：\n")
                f.write("1. 项目中没有测试文件\n")
                f.write("2. 测试框架未正确配置\n")
                f.write("3. 覆盖率工具安装或配置有问题\n\n")
                f.write("建议：\n")
                f.write("1. 添加测试文件到项目\n")
                f.write("2. 配置pytest和pytest-cov\n")
                f.write("3. 运行测试并生成覆盖率报告\n")
            elif coverage < 50:
                f.write("⚠️ **测试覆盖率很低，需要立即改进**\n\n")
                f.write("当前测试覆盖率严重不足，会影响代码质量和可维护性。\n")
            elif coverage < 80:
                f.write("⚠️ **测试覆盖率一般，建议改进**\n\n")
                f.write("测试覆盖率有待提高，建议增加测试用例。\n")
            else:
                f.write("✅ **测试覆盖率良好**\n\n")
                f.write("测试覆盖率较高，代码质量良好。\n")
            
            if report['summary']['low_coverage_modules'] > 0:
                f.write("### 针对低覆盖率模块的建议\n\n")
                f.write("1. **优先测试关键模块**: 从业务核心模块开始增加测试\n")
                f.write("2. **增加边界条件测试**: 测试各种边界情况和异常情况\n")
                f.write("3. **使用测试驱动开发**: 先写测试，再实现功能\n")
                f.write("4. **添加集成测试**: 测试模块间的交互\n")
                f.write("5. **使用Mock和Stub**: 隔离外部依赖进行单元测试\n\n")
            
            if report['summary']['untested_modules'] > 0:
                f.write("### 针对未测试模块的建议\n\n")
                f.write("1. **创建测试文件**: 为每个未测试模块创建测试文件\n")
                f.write("2. **添加基础测试**: 至少添加一些基础的功能测试\n")
                f.write("3. **逐步增加覆盖率**: 每次修改代码时添加相应的测试\n")
                f.write("4. **设置覆盖率目标**: 为团队设置合理的覆盖率目标\n")
                f.write("5. **代码审查要求**: 在代码审查中要求测试覆盖率\n")
            
            f.write("### 通用测试建议\n\n")
            f.write("1. **单元测试**: 为每个函数和类添加单元测试\n")
            f.write("2. **集成测试**: 测试模块间的集成和交互\n")
            f.write("3. **端到端测试**: 测试完整的业务流程\n")
            f.write("4. **性能测试**: 测试关键路径的性能\n")
            f.write("5. **安全测试**: 测试安全相关的功能\n")
            f.write("6. **持续集成**: 在CI/CD流水线中运行测试\n")
            f.write("7. **测试报告**: 定期生成和查看测试报告\n")
    
    def _generate_csv_report(self, report: Dict, output_path: Path):
        """生成CSV格式的低覆盖率模块报告"""
        import csv
        
        with open(output_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['模块', '覆盖率(%)', '文件数', '总行数', '已覆盖行数', '未覆盖行数'])
            
            for module in report.get('low_coverage_modules', []):
                uncovered = module['total_statements'] - module['total_covered']
                writer.writerow([
                    module['module'],
                    module['coverage'],
                    module['file_count'],
                    module['total_statements'],
                    module['total_covered'],
                    uncovered
                ])

def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='测试覆盖率分析器')
    parser.add_argument('--project-path', type=str, default='.', 
                       help='项目路径 (默认: 当前目录)')
    parser.add_argument('--output-dir', type=str, 
                       help='输出目录 (默认: .codeartsdoer/specs/audit-system-comprehensive-analysis/reports)')
    parser.add_argument('--coverage-threshold', type=float, default=80.0,
                       help='低覆盖率阈值 (默认: 80%%)')
    
    args = parser.parse_args()
    
    analyzer = CoverageAnalyzer(args.project_path)
    analyzer._identify_low_coverage_modules(args.coverage_threshold)  # 设置阈值
    report = analyzer.analyze()
    
    # 输出摘要
    print("\n" + "="*50)
    print("测试覆盖率分析完成")
    print("="*50)
    print(f"分析模块总数: {report['summary']['total_modules']}")
    print(f"分析文件总数: {report['summary']['total_files']}")
    print(f"总代码行数: {report['summary']['total_statements']}")
    print(f"已覆盖行数: {report['summary']['covered_statements']}")
    print(f"总体覆盖率: {report['summary']['overall_coverage']}%")
    print(f"低覆盖率模块数: {report['summary']['low_coverage_modules']}")
    print(f"未测试模块数: {report['summary']['untested_modules']}")
    
    if 'note' in report['summary']:
        print(f"备注: {report['summary']['note']}")
    
    # 输出覆盖率分布
    print("\n覆盖率分布:")
    for range_name, count in report['summary']['coverage_distribution'].items():
        print(f"  {range_name}: {count}个模块")
    
    # 保存报告
    json_path, md_path, csv_path = analyzer.save_report(report, args.output_dir)
    
    print(f"\n详细报告已保存:")
    print(f"  JSON格式: {json_path}")
    print(f"  Markdown格式: {md_path}")
    print(f"  CSV格式: {csv_path}")

if __name__ == '__main__':
    main()