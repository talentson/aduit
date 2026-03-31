#!/usr/bin/env python3
"""
代码规范检查器
- 使用ruff执行PEP8检查
- 统计违规类型和数量
- 计算符合率
"""

import os
import subprocess
import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple, Optional
from collections import defaultdict
import tempfile

class StyleChecker:
    """代码规范检查器"""
    
    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.violations = []
        self.violation_stats = defaultdict(int)
        self.total_files = 0
        self.total_lines = 0
        
    def analyze(self) -> Dict:
        """执行代码规范检查"""
        print("开始代码规范检查...")
        
        # 1. 安装并配置ruff检查工具
        if not self._check_ruff_installed():
            print("警告: ruff未安装，尝试安装...")
            self._install_ruff()
        
        # 2. 执行代码规范检查
        self._run_ruff_check()
        
        # 3. 统计违规数量和类型
        self._analyze_violations()
        
        # 4. 计算规范符合率
        compliance_rate = self._calculate_compliance_rate()
        
        # 5. 输出违规清单
        report = self._generate_report(compliance_rate)
        
        return report
    
    def _check_ruff_installed(self) -> bool:
        """检查ruff是否已安装"""
        try:
            result = subprocess.run(['ruff', '--version'], 
                                  capture_output=True, text=True, shell=True)
            return result.returncode == 0
        except (subprocess.CalledProcessError, FileNotFoundError):
            return False
    
    def _install_ruff(self):
        """安装ruff"""
        try:
            print("正在安装ruff...")
            subprocess.run([sys.executable, '-m', 'pip', 'install', 'ruff'], 
                         check=True, capture_output=True, text=True)
            print("ruff安装成功")
        except subprocess.CalledProcessError as e:
            print(f"警告: ruff安装失败: {e}")
            print("请手动安装: pip install ruff")
    
    def _run_ruff_check(self):
        """执行ruff检查"""
        print("执行ruff代码规范检查...")
        
        # 创建临时配置文件
        config_content = """
[tool.ruff]
line-length = 88
target-version = "py310"

[tool.ruff.lint]
select = [
    "E",  # pycodestyle errors
    "W",  # pycodestyle warnings
    "F",  # pyflakes
    "I",  # isort
    "B",  # flake8-bugbear
    "C4", # flake8-comprehensions
    "UP", # pyupgrade
]

[tool.ruff.lint.isort]
known-first-party = ["app"]
"""
        
        config_path = self.project_path / 'pyproject.toml'
        original_config = None
        
        # 备份原始配置
        if config_path.exists():
            with open(config_path, 'r', encoding='utf-8') as f:
                original_config = f.read()
        
        # 添加ruff配置
        with open(config_path, 'a', encoding='utf-8') as f:
            f.write('\n' + config_content)
        
        try:
            # 执行ruff检查
            cmd = ['ruff', 'check', '--output-format', 'json', str(self.project_path)]
            result = subprocess.run(cmd, capture_output=True, text=True, shell=True)
            
            if result.returncode == 0 or result.returncode == 1:
                # ruff返回0表示无错误，1表示有错误
                if result.stdout:
                    try:
                        violations_data = json.loads(result.stdout)
                        self.violations = violations_data
                    except json.JSONDecodeError:
                        print(f"警告: 无法解析ruff输出: {result.stdout[:200]}")
                else:
                    print("ruff检查完成，未发现违规")
            else:
                print(f"警告: ruff检查失败: {result.stderr}")
                
        finally:
            # 恢复原始配置
            if original_config is not None:
                with open(config_path, 'w', encoding='utf-8') as f:
                    f.write(original_config)
            else:
                # 删除添加的配置
                with open(config_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                # 移除我们添加的配置部分
                if '[tool.ruff]' in content:
                    lines = content.split('\n')
                    new_lines = []
                    in_ruff_section = False
                    for line in lines:
                        if line.strip() == '[tool.ruff]':
                            in_ruff_section = True
                        elif in_ruff_section and line.strip() and line[0] == '[':
                            in_ruff_section = False
                            new_lines.append(line)
                        elif not in_ruff_section:
                            new_lines.append(line)
                    with open(config_path, 'w', encoding='utf-8') as f:
                        f.write('\n'.join(new_lines))
    
    def _analyze_violations(self):
        """分析违规数据"""
        print("分析违规数据...")
        
        if not self.violations:
            return
        
        # 统计违规类型
        for violation in self.violations:
            code = violation.get('code', '')
            if code:
                # 提取违规类型前缀（如E, W, F等）
                violation_type = code.split('.')[0] if '.' in code else code
                self.violation_stats[violation_type] += 1
        
        # 统计文件数量
        files_with_violations = set()
        for violation in self.violations:
            filename = violation.get('filename', '')
            if filename:
                files_with_violations.add(filename)
        
        self.total_files = len(files_with_violations)
        
        # 统计总行数（估算）
        self._count_total_lines()
    
    def _count_total_lines(self):
        """统计项目总代码行数"""
        total_lines = 0
        for root, dirs, files in os.walk(self.project_path):
            # 跳过隐藏目录和虚拟环境
            if any(part.startswith('.') or part == '__pycache__' for part in Path(root).parts):
                continue
                
            for file in files:
                if file.endswith('.py'):
                    file_path = Path(root) / file
                    try:
                        with open(file_path, 'r', encoding='utf-8') as f:
                            lines = f.readlines()
                            total_lines += len(lines)
                    except (UnicodeDecodeError, IOError):
                        continue
        
        self.total_lines = total_lines
    
    def _calculate_compliance_rate(self) -> float:
        """计算规范符合率"""
        if not self.violations:
            return 100.0
        
        # 基于违规数量计算符合率
        total_violations = len(self.violations)
        
        # 简单的符合率计算：违规越少，符合率越高
        # 假设每1000行代码允许有10个违规
        expected_violations_per_1000_lines = 10
        expected_violations = max(1, self.total_lines / 1000 * expected_violations_per_1000_lines)
        
        compliance_rate = max(0, 100 - (total_violations / expected_violations * 100))
        return min(100.0, compliance_rate)
    
    def _generate_report(self, compliance_rate: float) -> Dict:
        """生成分析报告"""
        print("生成代码规范检查报告...")
        
        # 按文件分组违规
        violations_by_file = defaultdict(list)
        for violation in self.violations:
            filename = violation.get('filename', 'unknown')
            violations_by_file[filename].append(violation)
        
        # 按严重程度分类
        severity_mapping = {
            'E': 'error',      # pycodestyle errors
            'W': 'warning',    # pycodestyle warnings
            'F': 'error',      # pyflakes
            'B': 'warning',    # bugbear
            'C': 'convention', # complexity/convention
            'I': 'style',      # import order
            'UP': 'style',     # pyupgrade
        }
        
        violations_by_severity = defaultdict(list)
        for violation in self.violations:
            code = violation.get('code', '')
            severity = 'unknown'
            if code:
                prefix = code.split('.')[0] if '.' in code else code
                severity = severity_mapping.get(prefix, 'unknown')
            violations_by_severity[severity].append(violation)
        
        report = {
            'summary': {
                'total_files_analyzed': self._count_python_files(),
                'files_with_violations': self.total_files,
                'total_violations': len(self.violations),
                'compliance_rate': round(compliance_rate, 2),
                'total_lines_of_code': self.total_lines,
                'violations_per_1000_lines': round(len(self.violations) / max(1, self.total_lines / 1000), 2)
            },
            'violation_statistics': dict(self.violation_stats),
            'violations_by_severity': {
                severity: len(violations) for severity, violations in violations_by_severity.items()
            },
            'violations_by_file': {
                file: len(violations) for file, violations in violations_by_file.items()
            },
            'detailed_violations': self.violations[:100],  # 只包含前100个详细违规
            'top_violation_types': self._get_top_violation_types()
        }
        
        return report
    
    def _count_python_files(self) -> int:
        """统计Python文件数量"""
        count = 0
        for root, dirs, files in os.walk(self.project_path):
            # 跳过隐藏目录和虚拟环境
            if any(part.startswith('.') or part == '__pycache__' for part in Path(root).parts):
                continue
                
            for file in files:
                if file.endswith('.py'):
                    count += 1
        return count
    
    def _get_top_violation_types(self, limit: int = 10) -> List[Dict]:
        """获取最常见的违规类型"""
        sorted_types = sorted(self.violation_stats.items(), key=lambda x: x[1], reverse=True)
        
        top_types = []
        for code, count in sorted_types[:limit]:
            # 获取违规描述
            description = self._get_violation_description(code)
            top_types.append({
                'code': code,
                'count': count,
                'percentage': round(count / max(1, len(self.violations)) * 100, 2),
                'description': description
            })
        
        return top_types
    
    def _get_violation_description(self, code: str) -> str:
        """获取违规代码的描述"""
        descriptions = {
            'E': 'PEP8错误',
            'W': 'PEP8警告',
            'F': '代码逻辑错误',
            'B': '潜在bug',
            'C': '代码复杂度问题',
            'I': '导入顺序问题',
            'UP': 'Python版本升级建议',
            'E501': '行过长',
            'E302': '期望2个空行',
            'E305': '期望2个空行在类或函数定义后',
            'E203': '冒号前空格',
            'W291': '行尾空白字符',
            'W293': '空白行包含空白字符',
            'F401': '未使用的导入',
            'F841': '未使用的变量',
            'B006': '可变默认参数',
            'B007': '未使用的循环控制变量',
            'C901': '函数过于复杂',
        }
        
        return descriptions.get(code, '未知违规类型')
    
    def save_report(self, report: Dict, output_dir: str = None):
        """保存报告到文件"""
        if output_dir is None:
            output_dir = self.project_path / '.codeartsdoer' / 'specs' / 'audit-system-comprehensive-analysis' / 'reports'
        
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # 保存JSON报告
        json_path = output_dir / 'style_check_report.json'
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        
        # 保存Markdown报告
        md_path = output_dir / 'style_check_report.md'
        self._generate_markdown_report(report, md_path)
        
        # 保存违规详情CSV
        csv_path = output_dir / 'style_violations.csv'
        self._generate_csv_report(report, csv_path)
        
        print(f"报告已保存到: {json_path}")
        print(f"报告已保存到: {md_path}")
        print(f"违规详情已保存到: {csv_path}")
        
        return str(json_path), str(md_path), str(csv_path)
    
    def _generate_markdown_report(self, report: Dict, output_path: Path):
        """生成Markdown格式报告"""
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("# 代码规范检查报告\n\n")
            
            # 摘要
            f.write("## 摘要\n\n")
            f.write(f"- **分析文件总数**: {report['summary']['total_files_analyzed']}\n")
            f.write(f"- **存在违规的文件数**: {report['summary']['files_with_violations']}\n")
            f.write(f"- **总违规数**: {report['summary']['total_violations']}\n")
            f.write(f"- **代码行数**: {report['summary']['total_lines_of_code']}\n")
            f.write(f"- **每千行违规数**: {report['summary']['violations_per_1000_lines']}\n")
            f.write(f"- **规范符合率**: {report['summary']['compliance_rate']}%\n\n")
            
            # 违规统计
            f.write("## 违规统计\n\n")
            
            # 按严重程度
            f.write("### 按严重程度\n\n")
            f.write("| 严重程度 | 数量 | 百分比 |\n")
            f.write("|----------|------|--------|\n")
            total_violations = report['summary']['total_violations']
            for severity, count in report['violations_by_severity'].items():
                percentage = round(count / total_violations * 100, 2) if total_violations > 0 else 0
                f.write(f"| {severity} | {count} | {percentage}% |\n")
            f.write("\n")
            
            # 按类型
            f.write("### 按违规类型\n\n")
            f.write("| 类型 | 数量 | 百分比 | 描述 |\n")
            f.write("|------|------|--------|------|\n")
            for violation_type in report['top_violation_types']:
                f.write(f"| {violation_type['code']} | {violation_type['count']} | {violation_type['percentage']}% | {violation_type['description']} |\n")
            f.write("\n")
            
            # 按文件
            f.write("### 按文件（前10个）\n\n")
            f.write("| 文件 | 违规数 |\n")
            f.write("|------|--------|\n")
            sorted_files = sorted(report['violations_by_file'].items(), key=lambda x: x[1], reverse=True)
            for file, count in sorted_files[:10]:
                f.write(f"| {file} | {count} |\n")
            f.write("\n")
            
            # 详细违规（前20个）
            if report['detailed_violations']:
                f.write("## 详细违规（前20个）\n\n")
                f.write("| 文件 | 行号 | 列号 | 代码 | 消息 |\n")
                f.write("|------|------|------|------|------|\n")
                for violation in report['detailed_violations'][:20]:
                    filename = violation.get('filename', 'unknown')
                    line = violation.get('location', {}).get('row', '?')
                    col = violation.get('location', {}).get('column', '?')
                    code = violation.get('code', '?')
                    message = violation.get('message', '')
                    f.write(f"| {filename} | {line} | {col} | {code} | {message} |\n")
                f.write("\n")
            
            # 改进建议
            f.write("## 改进建议\n\n")
            
            if report['summary']['compliance_rate'] < 80:
                f.write("⚠️ **代码规范符合率较低，需要立即改进**\n\n")
            elif report['summary']['compliance_rate'] < 90:
                f.write("⚠️ **代码规范符合率一般，建议改进**\n\n")
            else:
                f.write("✅ **代码规范符合率良好**\n\n")
            
            # 针对常见问题的建议
            common_issues = []
            for violation_type in report['top_violation_types'][:5]:
                code = violation_type['code']
                if code == 'E501':
                    common_issues.append("**行过长问题**: 将长行拆分为多行，每行不超过88字符")
                elif code == 'E302' or code == 'E305':
                    common_issues.append("**空行问题**: 确保函数和类定义之间有适当的空行")
                elif code == 'F401':
                    common_issues.append("**未使用的导入**: 删除未使用的import语句")
                elif code == 'F841':
                    common_issues.append("**未使用的变量**: 删除未使用的变量或添加下划线前缀")
                elif code == 'W291' or code == 'W293':
                    common_issues.append("**空白字符问题**: 删除行尾的空白字符")
                elif code == 'B006':
                    common_issues.append("**可变默认参数**: 避免使用可变对象作为函数默认参数")
            
            if common_issues:
                f.write("### 常见问题及解决方案\n\n")
                for issue in common_issues:
                    f.write(f"- {issue}\n")
                f.write("\n")
            
            f.write("### 通用建议\n\n")
            f.write("1. **使用代码格式化工具**: 配置并定期运行ruff format或black\n")
            f.write("2. **配置预提交钩子**: 在git commit前自动检查代码规范\n")
            f.write("3. **团队代码规范培训**: 确保所有开发人员了解并遵守规范\n")
            f.write("4. **代码审查**: 在代码审查中检查规范符合性\n")
            f.write("5. **持续集成**: 在CI/CD流水线中添加代码规范检查\n")
    
    def _generate_csv_report(self, report: Dict, output_path: Path):
        """生成CSV格式的违规详情"""
        import csv
        
        with open(output_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['文件', '行号', '列号', '违规代码', '消息', '严重程度'])
            
            for violation in report.get('detailed_violations', []):
                filename = violation.get('filename', 'unknown')
                line = violation.get('location', {}).get('row', '')
                col = violation.get('location', {}).get('column', '')
                code = violation.get('code', '')
                message = violation.get('message', '')
                
                # 确定严重程度
                severity = 'unknown'
                if code:
                    prefix = code.split('.')[0] if '.' in code else code
                    severity_mapping = {
                        'E': 'error',
                        'W': 'warning',
                        'F': 'error',
                        'B': 'warning',
                        'C': 'convention',
                        'I': 'style',
                        'UP': 'style',
                    }
                    severity = severity_mapping.get(prefix, 'unknown')
                
                writer.writerow([filename, line, col, code, message, severity])

def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='代码规范检查器')
    parser.add_argument('--project-path', type=str, default='.', 
                       help='项目路径 (默认: 当前目录)')
    parser.add_argument('--output-dir', type=str, 
                       help='输出目录 (默认: .codeartsdoer/specs/audit-system-comprehensive-analysis/reports)')
    
    args = parser.parse_args()
    
    checker = StyleChecker(args.project_path)
    report = checker.analyze()
    
    # 输出摘要
    print("\n" + "="*50)
    print("代码规范检查完成")
    print("="*50)
    print(f"分析文件总数: {report['summary']['total_files_analyzed']}")
    print(f"存在违规的文件数: {report['summary']['files_with_violations']}")
    print(f"总违规数: {report['summary']['total_violations']}")
    print(f"代码行数: {report['summary']['total_lines_of_code']}")
    print(f"每千行违规数: {report['summary']['violations_per_1000_lines']}")
    print(f"规范符合率: {report['summary']['compliance_rate']}%")
    
    # 输出常见违规类型
    print("\n常见违规类型:")
    for violation_type in report['top_violation_types'][:5]:
        print(f"  {violation_type['code']}: {violation_type['count']}次 ({violation_type['percentage']}%) - {violation_type['description']}")
    
    # 保存报告
    json_path, md_path, csv_path = checker.save_report(report, args.output_dir)
    
    print(f"\n详细报告已保存:")
    print(f"  JSON格式: {json_path}")
    print(f"  Markdown格式: {md_path}")
    print(f"  CSV格式: {csv_path}")

if __name__ == '__main__':
    main()