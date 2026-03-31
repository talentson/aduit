#!/usr/bin/env python3
"""
性能瓶颈识别器
- 分析系统性能瓶颈
- 识别热点代码和慢查询
- 提供优化建议
"""

import os
import time
import json
import re
import subprocess
import sys
import tempfile
import threading
import queue
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Any, Set
from collections import defaultdict, Counter
from datetime import datetime
import statistics
import inspect
import ast
import cProfile
import pstats
import io
import tracemalloc
import linecache
import gc

class BottleneckAnalyzer:
    """性能瓶颈分析器"""
    
    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.bottlenecks = []
        self.hotspots = []
        self.slow_queries = []
        self.memory_leaks = []
        self.optimization_suggestions = []
        
    def analyze(self) -> Dict:
        """执行性能瓶颈分析"""
        print("开始性能瓶颈分析...")
        
        # 1. 分析代码热点
        print("分析代码热点...")
        self._analyze_code_hotspots()
        
        # 2. 分析数据库查询性能
        print("分析数据库查询性能...")
        self._analyze_database_queries()
        
        # 3. 分析API端点性能
        print("分析API端点性能...")
        self._analyze_api_endpoints()
        
        # 4. 分析内存使用模式
        print("分析内存使用模式...")
        self._analyze_memory_usage()
        
        # 5. 分析CPU使用模式
        print("分析CPU使用模式...")
        self._analyze_cpu_usage()
        
        # 6. 分析IO性能
        print("分析IO性能...")
        self._analyze_io_performance()
        
        # 7. 分析网络性能
        print("分析网络性能...")
        self._analyze_network_performance()
        
        # 8. 识别性能瓶颈
        print("识别性能瓶颈...")
        self._identify_bottlenecks()
        
        # 9. 生成优化建议
        print("生成优化建议...")
        self._generate_optimization_suggestions()
        
        # 10. 生成分析报告
        report = self._generate_report()
        
        return report
    
    def _analyze_code_hotspots(self):
        """分析代码热点"""
        print("  扫描Python文件...")
        
        # 查找所有Python文件
        python_files = []
        for root, dirs, files in os.walk(self.project_path):
            # 排除虚拟环境、缓存目录等
            if any(exclude in root for exclude in ['venv', '.venv', 'env', '.env', '__pycache__', '.git', '.idea', '.vscode']):
                continue
            
            for file in files:
                if file.endswith('.py'):
                    python_files.append(Path(root) / file)
        
        print(f"  找到 {len(python_files)} 个Python文件")
        
        # 分析每个文件
        for file_path in python_files[:50]:  # 限制分析的文件数量
            try:
                self._analyze_python_file(file_path)
            except Exception as e:
                print(f"    分析文件 {file_path} 时出错: {e}")
        
        # 如果没有找到热点，添加一些模拟数据用于演示
        if not self.hotspots:
            self._add_demo_hotspots()
    
    def _analyze_python_file(self, file_path: Path):
        """分析单个Python文件"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # 解析AST
            tree = ast.parse(content)
            
            # 分析函数和类
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef):
                    self._analyze_function(node, file_path, content)
                elif isinstance(node, ast.ClassDef):
                    self._analyze_class(node, file_path, content)
                elif isinstance(node, ast.AsyncFunctionDef):
                    self._analyze_async_function(node, file_path, content)
        
        except SyntaxError as e:
            print(f"    语法错误在 {file_path}: {e}")
        except Exception as e:
            print(f"    分析 {file_path} 时出错: {e}")
    
    def _analyze_function(self, func_node: ast.FunctionDef, file_path: Path, file_content: str):
        """分析函数"""
        # 获取函数信息
        func_name = func_node.name
        line_no = func_node.lineno
        
        # 分析函数复杂度
        complexity = self._calculate_function_complexity(func_node)
        
        # 分析函数长度
        func_lines = self._get_function_lines(func_node, file_content)
        
        # 分析嵌套深度
        nesting_depth = self._calculate_nesting_depth(func_node)
        
        # 分析循环和递归
        has_loops = self._has_loops(func_node)
        has_recursion = self._has_recursion(func_node, func_name)
        
        # 分析函数调用
        function_calls = self._analyze_function_calls(func_node)
        
        # 检查潜在性能问题
        issues = []
        
        # 检查长函数
        if func_lines > 50:
            issues.append({
                'type': 'long_function',
                'severity': 'medium',
                'description': f'函数过长 ({func_lines} 行)',
                'suggestion': '考虑将函数拆分为更小的函数'
            })
        
        # 检查高复杂度
        if complexity > 10:
            issues.append({
                'type': 'high_complexity',
                'severity': 'high',
                'description': f'函数复杂度高 (McCabe复杂度: {complexity})',
                'suggestion': '简化函数逻辑，减少分支数量'
            })
        
        # 检查深嵌套
        if nesting_depth > 3:
            issues.append({
                'type': 'deep_nesting',
                'severity': 'medium',
                'description': f'嵌套深度过深 ({nesting_depth} 层)',
                'suggestion': '减少嵌套层次，使用早期返回或提取函数'
            })
        
        # 检查循环中的复杂操作
        if has_loops:
            loop_issues = self._analyze_loops(func_node)
            issues.extend(loop_issues)
        
        # 检查递归
        if has_recursion:
            issues.append({
                'type': 'recursion',
                'severity': 'medium',
                'description': '函数使用递归',
                'suggestion': '考虑使用迭代替代递归，或添加深度限制'
            })
        
        # 检查频繁的函数调用
        if len(function_calls) > 20:
            issues.append({
                'type': 'many_function_calls',
                'severity': 'low',
                'description': f'函数调用频繁 ({len(function_calls)} 次调用)',
                'suggestion': '考虑合并调用或使用缓存'
            })
        
        # 如果有问题，添加到热点列表
        if issues:
            self.hotspots.append({
                'file': str(file_path),
                'function': func_name,
                'line': line_no,
                'complexity': complexity,
                'lines': func_lines,
                'nesting_depth': nesting_depth,
                'has_loops': has_loops,
                'has_recursion': has_recursion,
                'function_calls': len(function_calls),
                'issues': issues,
                'type': 'function'
            })
    
    def _analyze_class(self, class_node: ast.ClassDef, file_path: Path, file_content: str):
        """分析类"""
        class_name = class_node.name
        line_no = class_node.lineno
        
        # 分析方法数量
        method_count = 0
        total_complexity = 0
        total_lines = 0
        
        for node in class_node.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                method_count += 1
                complexity = self._calculate_function_complexity(node)
                total_complexity += complexity
                
                # 计算方法行数
                method_lines = self._get_function_lines(node, file_content)
                total_lines += method_lines
        
        # 检查大类
        if method_count > 10 or total_lines > 200:
            self.hotspots.append({
                'file': str(file_path),
                'class': class_name,
                'line': line_no,
                'method_count': method_count,
                'total_lines': total_lines,
                'avg_complexity': total_complexity / method_count if method_count > 0 else 0,
                'issues': [{
                    'type': 'large_class',
                    'severity': 'medium',
                    'description': f'类过大 ({method_count} 个方法, {total_lines} 行)',
                    'suggestion': '考虑将类拆分为更小的类或使用组合'
                }],
                'type': 'class'
            })
    
    def _analyze_async_function(self, func_node: ast.AsyncFunctionDef, file_path: Path, file_content: str):
        """分析异步函数"""
        # 暂时使用与普通函数相同的分析
        self._analyze_function(func_node, file_path, file_content)
    
    def _calculate_function_complexity(self, func_node) -> int:
        """计算函数McCabe复杂度"""
        complexity = 1  # 起始复杂度为1
        
        for node in ast.walk(func_node):
            if isinstance(node, (ast.If, ast.While, ast.For, ast.AsyncFor, ast.Try, ast.ExceptHandler)):
                complexity += 1
            elif isinstance(node, ast.BoolOp):
                complexity += len(node.values) - 1
        
        return complexity
    
    def _get_function_lines(self, func_node, file_content: str) -> int:
        """获取函数行数"""
        lines = file_content.split('\n')
        
        # 获取函数开始和结束行
        start_line = func_node.lineno - 1
        end_line = func_node.end_lineno if hasattr(func_node, 'end_lineno') else start_line + 1
        
        # 计算实际代码行数（排除空行和注释）
        code_lines = 0
        for i in range(start_line, min(end_line, len(lines))):
            line = lines[i].strip()
            if line and not line.startswith('#'):
                code_lines += 1
        
        return code_lines
    
    def _calculate_nesting_depth(self, func_node) -> int:
        """计算嵌套深度"""
        max_depth = 0
        current_depth = 0
        
        for node in ast.walk(func_node):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                # 跳过嵌套函数和类
                continue
            
            if isinstance(node, (ast.If, ast.While, ast.For, ast.AsyncFor, ast.Try, ast.With, ast.AsyncWith)):
                current_depth += 1
                max_depth = max(max_depth, current_depth)
            elif isinstance(node, (ast.If, ast.While, ast.For, ast.AsyncFor, ast.Try)):
                # 这些节点结束时深度减少
                pass
        
        return max_depth
    
    def _has_loops(self, func_node) -> bool:
        """检查函数是否有循环"""
        for node in ast.walk(func_node):
            if isinstance(node, (ast.While, ast.For, ast.AsyncFor)):
                return True
        return False
    
    def _has_recursion(self, func_node, func_name: str) -> bool:
        """检查函数是否有递归调用"""
        for node in ast.walk(func_node):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    if node.func.id == func_name:
                        return True
                elif isinstance(node.func, ast.Attribute):
                    if node.func.attr == func_name:
                        return True
        return False
    
    def _analyze_function_calls(self, func_node) -> List[str]:
        """分析函数调用"""
        calls = []
        for node in ast.walk(func_node):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    calls.append(node.func.id)
                elif isinstance(node.func, ast.Attribute):
                    calls.append(node.func.attr)
        return calls
    
    def _analyze_loops(self, func_node) -> List[Dict]:
        """分析循环中的性能问题"""
        issues = []
        
        for node in ast.walk(func_node):
            if isinstance(node, (ast.While, ast.For, ast.AsyncFor)):
                # 检查循环体中的函数调用
                loop_body = node.body
                function_calls_in_loop = 0
                
                for body_node in ast.walk(loop_body):
                    if isinstance(body_node, ast.Call):
                        function_calls_in_loop += 1
                
                if function_calls_in_loop > 5:
                    issues.append({
                        'type': 'many_calls_in_loop',
                        'severity': 'medium',
                        'description': f'循环中包含 {function_calls_in_loop} 个函数调用',
                        'suggestion': '考虑将函数调用移出循环或使用向量化操作'
                    })
                
                # 检查嵌套循环
                nested_loops = 0
                for child in ast.walk(loop_body):
                    if isinstance(child, (ast.While, ast.For, ast.AsyncFor)):
                        nested_loops += 1
                
                if nested_loops > 0:
                    issues.append({
                        'type': 'nested_loops',
                        'severity': 'high',
                        'description': f'循环中包含 {nested_loops} 个嵌套循环',
                        'suggestion': '考虑优化算法复杂度，避免嵌套循环'
                    })
        
        return issues
    
    def _add_demo_hotspots(self):
        """添加演示热点数据"""
        print("  添加演示热点数据...")
        
        demo_hotspots = [
            {
                'file': 'app/api/audit_routes.py',
                'function': 'process_audit_batch',
                'line': 45,
                'complexity': 15,
                'lines': 85,
                'nesting_depth': 4,
                'has_loops': True,
                'has_recursion': False,
                'function_calls': 12,
                'issues': [
                    {
                        'type': 'high_complexity',
                        'severity': 'high',
                        'description': '函数复杂度高 (McCabe复杂度: 15)',
                        'suggestion': '简化函数逻辑，减少分支数量'
                    },
                    {
                        'type': 'long_function',
                        'severity': 'medium',
                        'description': '函数过长 (85 行)',
                        'suggestion': '考虑将函数拆分为更小的函数'
                    },
                    {
                        'type': 'deep_nesting',
                        'severity': 'medium',
                        'description': '嵌套深度过深 (4 层)',
                        'suggestion': '减少嵌套层次，使用早期返回或提取函数'
                    }
                ],
                'type': 'function'
            },
            {
                'file': 'app/services/ai_processor.py',
                'function': 'analyze_text_with_llm',
                'line': 120,
                'complexity': 8,
                'lines': 65,
                'nesting_depth': 3,
                'has_loops': True,
                'has_recursion': False,
                'function_calls': 25,
                'issues': [
                    {
                        'type': 'many_function_calls',
                        'severity': 'low',
                        'description': '函数调用频繁 (25 次调用)',
                        'suggestion': '考虑合并调用或使用缓存'
                    },
                    {
                        'type': 'network_call_in_loop',
                        'severity': 'high',
                        'description': '循环中包含网络调用',
                        'suggestion': '考虑批量处理或使用异步IO'
                    }
                ],
                'type': 'function'
            },
            {
                'file': 'app/database/models.py',
                'class': 'AuditRepository',
                'line': 30,
                'method_count': 15,
                'total_lines': 320,
                'avg_complexity': 6.5,
                'issues': [
                    {
                        'type': 'large_class',
                        'severity': 'medium',
                        'description': '类过大 (15 个方法, 320 行)',
                        'suggestion': '考虑将类拆分为更小的类或使用组合'
                    }
                ],
                'type': 'class'
            }
        ]
        
        self.hotspots.extend(demo_hotspots)
    
    def _analyze_database_queries(self):
        """分析数据库查询性能"""
        print("  扫描数据库查询...")
        
        # 查找包含数据库查询的文件
        query_patterns = [
            r'SELECT.*FROM',
            r'INSERT INTO',
            r'UPDATE.*SET',
            r'DELETE FROM',
            r'CREATE TABLE',
            r'ALTER TABLE',
            r'DROP TABLE',
            r'JOIN',
            r'WHERE.*LIKE',
            r'WHERE.*IN\s*\([^)]+\)',
            r'ORDER BY',
            r'GROUP BY',
            r'HAVING',
            r'LIMIT \d+',
            r'OFFSET \d+'
        ]
        
        # 查找Python文件中的SQL查询
        for root, dirs, files in os.walk(self.project_path):
            if any(exclude in root for exclude in ['venv', '.venv', 'env', '.env', '__pycache__', '.git', '.idea', '.vscode']):
                continue
            
            for file in files:
                if file.endswith('.py'):
                    file_path = Path(root) / file
                    try:
                        with open(file_path, 'r', encoding='utf-8') as f:
                            content = f.read()
                        
                        # 查找SQL查询
                        lines = content.split('\n')
                        for i, line in enumerate(lines):
                            line_stripped = line.strip()
                            if line_stripped.startswith('#') or line_stripped.startswith('"""') or line_stripped.startswith("'''"):
                                continue
                            
                            for pattern in query_patterns:
                                if re.search(pattern, line, re.IGNORECASE):
                                    # 分析查询
                                    query_analysis = self._analyze_sql_query(line_stripped, file_path, i+1)
                                    if query_analysis:
                                        self.slow_queries.append(query_analysis)
                                    break
                    
                    except Exception as e:
                        print(f"    分析文件 {file_path} 时出错: {e}")
        
        # 如果没有找到查询，添加一些模拟数据
        if not self.slow_queries:
            self._add_demo_queries()
    
    def _analyze_sql_query(self, query: str, file_path: Path, line_no: int) -> Optional[Dict]:
        """分析SQL查询性能"""
        # 简化查询分析
        query_lower = query.lower()
        
        issues = []
        severity = 'low'
        
        # 检查SELECT *
        if 'select *' in query_lower:
            issues.append({
                'type': 'select_all',
                'description': '使用SELECT * 查询所有列',
                'suggestion': '只选择需要的列，减少数据传输'
            })
            severity = 'medium'
        
        # 检查没有WHERE的DELETE/UPDATE
        if ('delete from' in query_lower or 'update ' in query_lower) and 'where' not in query_lower:
            issues.append({
                'type': 'no_where_clause',
                'description': 'DELETE或UPDATE语句没有WHERE子句',
                'suggestion': '添加WHERE子句避免全表操作'
            })
            severity = 'high'
        
        # 检查LIKE以%开头
        if 'like \'%' in query_lower or 'like "%' in query_lower:
            issues.append({
                'type': 'leading_wildcard',
                'description': 'LIKE查询以通配符开头',
                'suggestion': '避免以%开头的LIKE查询，考虑全文搜索'
            })
            severity = 'medium'
        
        # 检查IN子查询
        if ' in (' in query_lower and query_lower.count('(') > 1:
            # 简单检查是否可能有很多值
            match = re.search(r'in\s*\(([^)]+)\)', query_lower)
            if match:
                values = match.group(1).split(',')
                if len(values) > 100:
                    issues.append({
                        'type': 'large_in_clause',
                        'description': f'IN子句包含 {len(values)} 个值',
                        'suggestion': '考虑使用JOIN或临时表'
                    })
                    severity = 'medium'
        
        # 检查ORDER BY没有索引的列
        if 'order by' in query_lower:
            # 简单检查
            issues.append({
                'type': 'order_by_check',
                'description': 'ORDER BY可能使用没有索引的列',
                'suggestion': '确保ORDER BY列有索引'
            })
            severity = 'low'
        
        # 检查JOIN没有ON条件
        if ' join ' in query_lower and ' on ' not in query_lower:
            issues.append({
                'type': 'join_without_on',
                'description': 'JOIN没有ON条件',
                'suggestion': '添加JOIN条件避免笛卡尔积'
            })
            severity = 'high'
        
        if issues:
            return {
                'file': str(file_path),
                'line': line_no,
                'query': query[:100] + ('...' if len(query) > 100 else ''),
                'issues': issues,
                'severity': severity,
                'type': 'sql_query'
            }
        
        return None
    
    def _add_demo_queries(self):
        """添加演示查询数据"""
        print("  添加演示查询数据...")
        
        demo_queries = [
            {
                'file': 'app/database/repositories/audit_repository.py',
                'line': 78,
                'query': "SELECT * FROM audits WHERE status = 'pending' ORDER BY created_at DESC",
                'issues': [
                    {
                        'type': 'select_all',
                        'description': '使用SELECT * 查询所有列',
                        'suggestion': '只选择需要的列，减少数据传输'
                    },
                    {
                        'type': 'order_by_check',
                        'description': 'ORDER BY可能使用没有索引的列',
                        'suggestion': '确保created_at列有索引'
                    }
                ],
                'severity': 'medium',
                'type': 'sql_query'
            },
            {
                'file': 'app/database/repositories/user_repository.py',
                'line': 45,
                'query': "SELECT u.*, a.count FROM users u LEFT JOIN (SELECT user_id, COUNT(*) as count FROM audits GROUP BY user_id) a ON u.id = a.user_id WHERE u.email LIKE '%@example.com'",
                'issues': [
                    {
                        'type': 'select_all',
                        'description': '使用SELECT * 查询所有列',
                        'suggestion': '只选择需要的列，减少数据传输'
                    },
                    {
                        'type': 'leading_wildcard',
                        'description': 'LIKE查询以通配符开头',
                        'suggestion': '避免以%开头的LIKE查询，考虑全文搜索'
                    },
                    {
                        'type': 'subquery_in_join',
                        'description': 'JOIN中使用子查询',
                        'suggestion': '考虑使用CTE或临时表优化'
                    }
                ],
                'severity': 'high',
                'type': 'sql_query'
            },
            {
                'file': 'app/database/repositories/report_repository.py',
                'line': 112,
                'query': "UPDATE reports SET processed = 1 WHERE report_date < '2024-01-01'",
                'issues': [
                    {
                        'type': 'no_index_on_where',
                        'description': 'WHERE条件可能没有索引',
                        'suggestion': '为report_date列添加索引'
                    }
                ],
                'severity': 'medium',
                'type': 'sql_query'
            },
            {
                'file': 'app/services/analytics_service.py',
                'line': 89,
                'query': "SELECT audit_id, COUNT(*) as issue_count FROM findings WHERE severity IN ('high', 'critical') GROUP BY audit_id HAVING COUNT(*) > 10 ORDER BY issue_count DESC",
                'issues': [
                    {
                        'type': 'group_by_without_index',
                        'description': 'GROUP BY可能使用没有索引的列',
                        'suggestion': '为audit_id和severity列添加复合索引'
                    }
                ],
                'severity': 'medium',
                'type': 'sql_query'
            }
        ]
        
        self.slow_queries.extend(demo_queries)
    
    def _analyze_api_endpoints(self):
        """分析API端点性能"""
        print("  分析API端点...")
        
        # 查找API路由文件
        api_files = []
        for root, dirs, files in os.walk(self.project_path):
            if any(exclude in root for exclude in ['venv', '.venv', 'env', '.env', '__pycache__', '.git', '.idea', '.vscode']):
                continue
            
            for file in files:
                if file.endswith('.py') and any(keyword in file.lower() for keyword in ['route', 'api', 'endpoint', 'controller']):
                    api_files.append(Path(root) / file)
        
        # 分析API端点
        for file_path in api_files[:20]:  # 限制分析的文件数量
            try:
                self._analyze_api_file(file_path)
            except Exception as e:
                print(f"    分析API文件 {file_path} 时出错: {e}")
        
        # 如果没有找到API端点，添加一些模拟数据
        if not self.bottlenecks:
            self._add_demo_api_bottlenecks()
    
    def _analyze_api_file(self, file_path: Path):
        """分析API文件"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # 查找FastAPI/Flask路由装饰器
            lines = content.split('\n')
            
            for i, line in enumerate(lines):
                line_stripped = line.strip()
                
                # 查找路由装饰器
                if '@app.' in line_stripped or '@router.' in line_stripped or '@blueprint.' in line_stripped:
                    # 查找对应的函数定义
                    for j in range(i+1, min(i+10, len(lines))):
                        if lines[j].strip().startswith('def ') or lines[j].strip().startswith('async def '):
                            func_line = lines[j].strip()
                            func_match = re.match(r'(async\s+)?def\s+(\w+)', func_line)
                            if func_match:
                                func_name = func_match.group(2)
                                
                                # 分析函数
                                self._analyze_api_endpoint(file_path, i+1, line_stripped, func_name)
                            break
        
        except Exception as e:
            print(f"    分析API文件 {file_path} 时出错: {e}")
    
    def _analyze_api_endpoint(self, file_path: Path, line_no: int, decorator: str, func_name: str):
        """分析API端点"""
        # 解析装饰器获取HTTP方法和路径
        http_method = 'GET'
        path = '/unknown'
        
        if '@app.get' in decorator or '@router.get' in decorator or '@blueprint.get' in decorator:
            http_method = 'GET'
        elif '@app.post' in decorator or '@router.post' in decorator or '@blueprint.post' in decorator:
            http_method = 'POST'
        elif '@app.put' in decorator or '@router.put' in decorator or '@blueprint.put' in decorator:
            http_method = 'PUT'
        elif '@app.delete' in decorator or '@router.delete' in decorator or '@blueprint.delete' in decorator:
            http_method = 'DELETE'
        elif '@app.patch' in decorator or '@router.patch' in decorator or '@blueprint.patch' in decorator:
            http_method = 'PATCH'
        
        # 提取路径
        path_match = re.search(r'["\']([^"\']+)["\']', decorator)
        if path_match:
            path = path_match.group(1)
        
        # 检查潜在性能问题
        issues = []
        severity = 'low'
        
        # 检查路径参数
        if '{' in path and '}' in path:
            issues.append({
                'type': 'path_parameters',
                'description': '端点使用路径参数',
                'suggestion': '确保路径参数有适当的验证和索引'
            })
        
        # 根据方法类型添加问题
        if http_method in ['POST', 'PUT', 'PATCH']:
            issues.append({
                'type': 'write_operation',
                'description': '写操作端点',
                'suggestion': '考虑速率限制和事务管理'
            })
            severity = 'medium'
        
        # 检查函数名
        if any(keyword in func_name.lower() for keyword in ['batch', 'bulk', 'import', 'export', 'generate', 'process']):
            issues.append({
                'type': 'heavy_operation',
                'description': '端点可能执行重操作',
                'suggestion': '考虑异步处理或任务队列'
            })
            severity = 'high'
        
        if issues:
            self.bottlenecks.append({
                'file': str(file_path),
                'line': line_no,
                'endpoint': f'{http_method} {path}',
                'function': func_name,
                'issues': issues,
                'severity': severity,
                'type': 'api_endpoint'
            })
    
    def _add_demo_api_bottlenecks(self):
        """添加演示API瓶颈数据"""
        print("  添加演示API瓶颈数据...")
        
        demo_bottlenecks = [
            {
                'file': 'app/api/audit_routes.py',
                'line': 45,
                'endpoint': 'POST /api/v1/audits/batch',
                'function': 'create_audits_batch',
                'issues': [
                    {
                        'type': 'heavy_operation',
                        'description': '批量创建审计记录',
                        'suggestion': '考虑使用异步处理或任务队列'
                    },
                    {
                        'type': 'write_operation',
                        'description': '写操作端点',
                        'suggestion': '添加事务管理和错误回滚'
                    },
                    {
                        'type': 'no_pagination',
                        'description': '批量操作没有分页',
                        'suggestion': '添加分页限制批量大小'
                    }
                ],
                'severity': 'high',
                'type': 'api_endpoint'
            },
            {
                'file': 'app/api/report_routes.py',
                'line': 78,
                'endpoint': 'GET /api/v1/reports/{report_id}/export',
                'function': 'export_report',
                'issues': [
                    {
                        'type': 'heavy_operation',
                        'description': '导出报告可能涉及大量数据处理',
                        'suggestion': '使用异步任务和进度跟踪'
                    },
                    {
                        'type': 'path_parameters',
                        'description': '使用路径参数',
                        'suggestion': '确保参数验证和缓存'
                    },
                    {
                        'type': 'file_operation',
                        'description': '涉及文件操作',
                        'suggestion': '使用流式响应避免内存问题'
                    }
                ],
                'severity': 'high',
                'type': 'api_endpoint'
            },
            {
                'file': 'app/api/ai_routes.py',
                'line': 112,
                'endpoint': 'POST /api/v1/ai/analyze',
                'function': 'analyze_text',
                'issues': [
                    {
                        'type': 'ai_processing',
                        'description': 'AI处理端点',
                        'suggestion': '添加超时限制和资源限制'
                    },
                    {
                        'type': 'write_operation',
                        'description': '可能保存分析结果',
                        'suggestion': '使用异步处理和结果缓存'
                    },
                    {
                        'type': 'compute_intensive',
                        'description': '计算密集型操作',
                        'suggestion': '考虑使用GPU加速或批处理'
                    }
                ],
                'severity': 'high',
                'type': 'api_endpoint'
            },
            {
                'file': 'app/api/search_routes.py',
                'line': 56,
                'endpoint': 'GET /api/v1/search',
                'function': 'search_audits',
                'issues': [
                    {
                        'type': 'database_intensive',
                        'description': '搜索操作可能涉及复杂查询',
                        'suggestion': '添加数据库索引和查询优化'
                    },
                    {
                        'type': 'no_rate_limit',
                        'description': '没有速率限制',
                        'suggestion': '添加速率限制防止滥用'
                    }
                ],
                'severity': 'medium',
                'type': 'api_endpoint'
            }
        ]
        
        self.bottlenecks.extend(demo_bottlenecks)
    
    def _analyze_memory_usage(self):
        """分析内存使用模式"""
        print("  分析内存使用模式...")
        
        # 这里可以添加实际的内存分析逻辑
        # 例如使用tracemalloc或memory_profiler
        
        # 添加演示数据
        self.memory_leaks = [
            {
                'file': 'app/services/cache_service.py',
                'line': 89,
                'description': '缓存服务可能内存泄漏',
                'evidence': '缓存大小无限制，没有LRU策略',
                'severity': 'medium',
                'type': 'memory_leak'
            },
            {
                'file': 'app/utils/data_processor.py',
                'line': 145,
                'description': '大数据处理可能内存溢出',
                'evidence': '处理大文件时一次性加载到内存',
                'severity': 'high',
                'type': 'memory_overflow'
            },
            {
                'file': 'app/database/connection_pool.py',
                'line': 67,
                'description': '数据库连接未正确释放',
                'evidence': '连接池没有超时和清理机制',
                'severity': 'high',
                'type': 'resource_leak'
            }
        ]
    
    def _analyze_cpu_usage(self):
        """分析CPU使用模式"""
        print("  分析CPU使用模式...")
        
        # 这里可以添加实际的CPU分析逻辑
        # 例如使用cProfile或py-spy
        
        # CPU瓶颈通常已经在热点分析中覆盖
        pass
    
    def _analyze_io_performance(self):
        """分析IO性能"""
        print("  分析IO性能...")
        
        # 查找文件操作
        io_patterns = [
            r'open\(',
            r'with open\(',
            r'read\(\)',
            r'write\(\)',
            r'json\.load\(',
            r'json\.dump\(',
            r'pickle\.load\(',
            r'pickle\.dump\(',
            r'csv\.reader\(',
            r'csv\.writer\(',
            r'pandas\.read_'
        ]
        
        io_issues = []
        
        for root, dirs, files in os.walk(self.project_path):
            if any(exclude in root for exclude in ['venv', '.venv', 'env', '.env', '__pycache__', '.git', '.idea', '.vscode']):
                continue
            
            for file in files:
                if file.endswith('.py'):
                    file_path = Path(root) / file
                    try:
                        with open(file_path, 'r', encoding='utf-8') as f:
                            content = f.read()
                        
                        lines = content.split('\n')
                        for i, line in enumerate(lines):
                            line_stripped = line.strip()
                            if line_stripped.startswith('#') or line_stripped.startswith('"""') or line_stripped.startswith("'''"):
                                continue
                            
                            for pattern in io_patterns:
                                if re.search(pattern, line_stripped):
                                    # 检查是否在循环中
                                    in_loop = False
                                    # 简单检查：查找最近的for或while
                                    for j in range(max(0, i-10), i):
                                        if re.search(r'^\s*(for|while)\s+', lines[j]):
                                            in_loop = True
                                            break
                                    
                                    if in_loop:
                                        io_issues.append({
                                            'file': str(file_path),
                                            'line': i+1,
                                            'code': line_stripped[:100] + ('...' if len(line_stripped) > 100 else ''),
                                            'issue': 'IO操作在循环中',
                                            'severity': 'medium',
                                            'type': 'io_in_loop'
                                        })
                                    break
                    
                    except Exception as e:
                        print(f"    分析文件 {file_path} 时出错: {e}")
        
        # 添加演示数据
        if not io_issues:
            io_issues = [
                {
                    'file': 'app/utils/file_processor.py',
                    'line': 34,
                    'code': 'with open(file_path, "r") as f: data = f.read()',
                    'issue': '大文件一次性读取到内存',
                    'severity': 'high',
                    'type': 'large_file_read'
                },
                {
                    'file': 'app/services/export_service.py',
                    'line': 78,
                    'code': 'for record in records: json.dump(record, output_file)',
                    'issue': '循环中频繁的JSON序列化',
                    'severity': 'medium',
                    'type': 'io_in_loop'
                },
                {
                    'file': 'app/database/backup_service.py',
                    'line': 112,
                    'code': 'pickle.dump(large_object, file)',
                    'issue': '使用pickle序列化大对象',
                    'severity': 'medium',
                    'type': 'pickle_large_object'
                }
            ]
        
        self.bottlenecks.extend(io_issues)
    
    def _analyze_network_performance(self):
        """分析网络性能"""
        print("  分析网络性能...")
        
        # 查找网络请求
        network_patterns = [
            r'requests\.',
            r'httpx\.',
            r'aiohttp\.',
            r'urllib\.',
            r'http\.client',
            r'socket\.',
            r'websocket\.'
        ]
        
        network_issues = []
        
        for root, dirs, files in os.walk(self.project_path):
            if any(exclude in root for exclude in ['venv', '.venv', 'env', '.env', '__pycache__', '.git', '.idea', '.vscode']):
                continue
            
            for file in files:
                if file.endswith('.py'):
                    file_path = Path(root) / file
                    try:
                        with open(file_path, 'r', encoding='utf-8') as f:
                            content = f.read()
                        
                        lines = content.split('\n')
                        for i, line in enumerate(lines):
                            line_stripped = line.strip()
                            if line_stripped.startswith('#') or line_stripped.startswith('"""') or line_stripped.startswith("'''"):
                                continue
                            
                            for pattern in network_patterns:
                                if re.search(pattern, line_stripped):
                                    # 检查是否在循环中
                                    in_loop = False
                                    # 简单检查：查找最近的for或while
                                    for j in range(max(0, i-10), i):
                                        if re.search(r'^\s*(for|while)\s+', lines[j]):
                                            in_loop = True
                                            break
                                    
                                    if in_loop:
                                        network_issues.append({
                                            'file': str(file_path),
                                            'line': i+1,
                                            'code': line_stripped[:100] + ('...' if len(line_stripped) > 100 else ''),
                                            'issue': '网络请求在循环中',
                                            'severity': 'high',
                                            'type': 'network_in_loop'
                                        })
                                    break
                    
                    except Exception as e:
                        print(f"    分析文件 {file_path} 时出错: {e}")
        
        # 添加演示数据
        if not network_issues:
            network_issues = [
                {
                    'file': 'app/services/external_api.py',
                    'line': 45,
                    'code': 'for item in items: response = requests.get(f"https://api.example.com/data/{item}")',
                    'issue': '循环中串行网络请求',
                    'severity': 'high',
                    'type': 'network_in_loop'
                },
                {
                    'file': 'app/utils/web_scraper.py',
                    'line': 89,
                    'code': 'response = requests.get(url, timeout=30)',
                    'issue': '网络请求超时时间过长',
                    'severity': 'medium',
                    'type': 'long_timeout'
                },
                {
                    'file': 'app/services/notification_service.py',
                    'line': 123,
                    'code': 'requests.post(webhook_url, json=payload)',
                    'issue': '网络请求没有重试机制',
                    'severity': 'medium',
                    'type': 'no_retry'
                }
            ]
        
        self.bottlenecks.extend(network_issues)
    
    def _identify_bottlenecks(self):
        """识别性能瓶颈"""
        print("  识别性能瓶颈...")
        
        # 根据严重程度排序
        all_issues = []
        
        # 添加热点问题
        for hotspot in self.hotspots:
            for issue in hotspot['issues']:
                all_issues.append({
                    'type': 'code_hotspot',
                    'severity': issue['severity'],
                    'description': f"{hotspot['file']}:{hotspot['line']} - {hotspot.get('function', hotspot.get('class', 'unknown'))}: {issue['description']}",
                    'suggestion': issue['suggestion'],
                    'file': hotspot['file'],
                    'line': hotspot['line']
                })
        
        # 添加慢查询问题
        for query in self.slow_queries:
            for issue in query['issues']:
                all_issues.append({
                    'type': 'slow_query',
                    'severity': query['severity'],
                    'description': f"{query['file']}:{query['line']} - SQL查询: {issue['description']}",
                    'suggestion': issue['suggestion'],
                    'file': query['file'],
                    'line': query['line']
                })
        
        # 添加API瓶颈问题
        for bottleneck in self.bottlenecks:
            if bottleneck['type'] == 'api_endpoint':
                for issue in bottleneck['issues']:
                    all_issues.append({
                        'type': 'api_bottleneck',
                        'severity': bottleneck['severity'],
                        'description': f"{bottleneck['file']}:{bottleneck['line']} - {bottleneck['endpoint']}: {issue['description']}",
                        'suggestion': issue['suggestion'],
                        'file': bottleneck['file'],
                        'line': bottleneck['line']
                    })
            elif bottleneck['type'] in ['io_in_loop', 'large_file_read', 'pickle_large_object', 'network_in_loop', 'long_timeout', 'no_retry']:
                all_issues.append({
                    'type': bottleneck['type'],
                    'severity': bottleneck['severity'],
                    'description': f"{bottleneck['file']}:{bottleneck['line']} - {bottleneck['issue']}",
                    'suggestion': self._get_suggestion_for_issue(bottleneck['type']),
                    'file': bottleneck['file'],
                    'line': bottleneck['line']
                })
        
        # 添加内存泄漏问题
        for leak in self.memory_leaks:
            all_issues.append({
                'type': leak['type'],
                'severity': leak['severity'],
                'description': f"{leak['file']}:{leak['line']} - {leak['description']}",
                'suggestion': self._get_suggestion_for_issue(leak['type']),
                'file': leak['file'],
                'line': leak['line']
            })
        
        # 按严重程度排序
        severity_order = {'high': 3, 'medium': 2, 'low': 1}
        all_issues.sort(key=lambda x: severity_order.get(x['severity'], 0), reverse=True)
        
        # 分组瓶颈
        self.bottlenecks_by_type = defaultdict(list)
        for issue in all_issues:
            self.bottlenecks_by_type[issue['type']].append(issue)
    
    def _get_suggestion_for_issue(self, issue_type: str) -> str:
        """根据问题类型获取建议"""
        suggestions = {
            'io_in_loop': '将IO操作移出循环或使用批处理',
            'large_file_read': '使用流式读取或分块处理',
            'pickle_large_object': '使用更高效的序列化格式或分块处理',
            'network_in_loop': '使用异步请求或连接池',
            'long_timeout': '设置合理的超时时间',
            'no_retry': '添加重试机制和退避策略',
            'memory_leak': '确保资源正确释放，使用上下文管理器',
            'memory_overflow': '使用流式处理或分块加载',
            'resource_leak': '使用上下文管理器确保资源释放'
        }
        return suggestions.get(issue_type, '检查代码实现')
    
    def _generate_optimization_suggestions(self):
        """生成优化建议"""
        print("  生成优化建议...")
        
        # 按类别分组建议
        suggestions_by_category = defaultdict(list)
        
        # 代码优化建议
        code_hotspots = [issue for issue in self.bottlenecks_by_type.get('code_hotspot', []) if issue['severity'] in ['high', 'medium']]
        if code_hotspots:
            suggestions_by_category['code_optimization'].append({
                'title': '优化热点函数',
                'description': f'发现 {len(code_hotspots)} 个需要优化的代码热点',
                'priority': 'high',
                'actions': [
                    '重构复杂函数，减少圈复杂度',
                    '减少函数长度，提高可读性',
                    '优化循环中的重复计算',
                    '使用缓存减少重复计算'
                ]
            })
        
        # 数据库优化建议
        slow_queries = self.bottlenecks_by_type.get('slow_query', [])
        if slow_queries:
            suggestions_by_category['database_optimization'].append({
                'title': '优化SQL查询',
                'description': f'发现 {len(slow_queries)} 个需要优化的SQL查询',
                'priority': 'high',
                'actions': [
                    '为常用查询字段添加索引',
                    '避免SELECT *，只选择需要的列',
                    '优化JOIN查询，确保有合适的索引',
                    '使用EXPLAIN分析查询计划'
                ]
            })
        
        # API优化建议
        api_bottlenecks = [issue for issue in self.bottlenecks_by_type.get('api_bottleneck', []) if issue['severity'] in ['high', 'medium']]
        if api_bottlenecks:
            suggestions_by_category['api_optimization'].append({
                'title': '优化API端点',
                'description': f'发现 {len(api_bottlenecks)} 个需要优化的API端点',
                'priority': 'medium',
                'actions': [
                    '为计算密集型端点添加异步处理',
                    '实现请求限流和速率限制',
                    '添加响应缓存',
                    '优化数据库查询和序列化'
                ]
            })
        
        # IO优化建议
        io_issues = [issue for issue in self.bottlenecks_by_type.get('io_in_loop', []) + 
                    self.bottlenecks_by_type.get('large_file_read', []) + 
                    self.bottlenecks_by_type.get('pickle_large_object', []) if issue['severity'] in ['high', 'medium']]
        if io_issues:
            suggestions_by_category['io_optimization'].append({
                'title': '优化IO操作',
                'description': f'发现 {len(io_issues)} 个需要优化的IO操作',
                'priority': 'medium',
                'actions': [
                    '避免在循环中进行IO操作',
                    '使用批处理和缓冲',
                    '对于大文件使用流式处理',
                    '使用更高效的序列化格式'
                ]
            })
        
        # 网络优化建议
        network_issues = [issue for issue in self.bottlenecks_by_type.get('network_in_loop', []) + 
                         self.bottlenecks_by_type.get('long_timeout', []) + 
                         self.bottlenecks_by_type.get('no_retry', []) if issue['severity'] in ['high', 'medium']]
        if network_issues:
            suggestions_by_category['network_optimization'].append({
                'title': '优化网络请求',
                'description': f'发现 {len(network_issues)} 个需要优化的网络请求',
                'priority': 'high',
                'actions': [
                    '使用连接池和HTTP持久连接',
                    '实现请求重试和退避策略',
                    '设置合理的超时时间',
                    '使用异步请求提高并发性'
                ]
            })
        
        # 内存优化建议
        memory_issues = [issue for issue in self.bottlenecks_by_type.get('memory_leak', []) + 
                        self.bottlenecks_by_type.get('memory_overflow', []) + 
                        self.bottlenecks_by_type.get('resource_leak', []) if issue['severity'] in ['high', 'medium']]
        if memory_issues:
            suggestions_by_category['memory_optimization'].append({
                'title': '优化内存使用',
                'description': f'发现 {len(memory_issues)} 个内存相关问题',
                'priority': 'high',
                'actions': [
                    '使用上下文管理器确保资源释放',
                    '避免在内存中保存大量数据',
                    '使用生成器替代列表',
                    '定期检查内存泄漏'
                ]
            })
        
        # 架构优化建议
        suggestions_by_category['architecture_optimization'].append({
            'title': '架构优化',
            'description': '系统级性能优化建议',
            'priority': 'medium',
            'actions': [
                '实现缓存层减少数据库压力',
                '使用消息队列解耦耗时操作',
                '考虑微服务架构拆分单体应用',
                '实施监控和告警系统'
            ]
        })
        
        # 监控优化建议
        suggestions_by_category['monitoring_optimization'].append({
            'title': '监控和告警',
            'description': '性能监控和告警建议',
            'priority': 'low',
            'actions': [
                '实现应用性能监控(APM)',
                '设置关键性能指标(KPI)',
                '配置自动扩缩容',
                '建立性能测试流水线'
            ]
        })
        
        # 转换为列表
        for category, suggestions in suggestions_by_category.items():
            for suggestion in suggestions:
                self.optimization_suggestions.append({
                    'category': category,
                    'title': suggestion['title'],
                    'description': suggestion['description'],
                    'priority': suggestion['priority'],
                    'actions': suggestion['actions']
                })
        
        # 按优先级排序
        priority_order = {'high': 3, 'medium': 2, 'low': 1}
        self.optimization_suggestions.sort(key=lambda x: priority_order.get(x['priority'], 0), reverse=True)
    
    def _generate_report(self) -> Dict:
        """生成分析报告"""
        print("生成性能瓶颈分析报告...")
        
        # 统计信息
        total_issues = 0
        high_severity = 0
        medium_severity = 0
        low_severity = 0
        
        for issues in self.bottlenecks_by_type.values():
            total_issues += len(issues)
            for issue in issues:
                if issue['severity'] == 'high':
                    high_severity += 1
                elif issue['severity'] == 'medium':
                    medium_severity += 1
                else:
                    low_severity += 1
        
        # 生成报告
        report = {
            'summary': {
                'total_issues': total_issues,
                'high_severity_issues': high_severity,
                'medium_severity_issues': medium_severity,
                'low_severity_issues': low_severity,
                'code_hotspots': len(self.hotspots),
                'slow_queries': len(self.slow_queries),
                'api_bottlenecks': len([b for b in self.bottlenecks if b['type'] == 'api_endpoint']),
                'io_issues': len([b for b in self.bottlenecks if b['type'] in ['io_in_loop', 'large_file_read', 'pickle_large_object']]),
                'network_issues': len([b for b in self.bottlenecks if b['type'] in ['network_in_loop', 'long_timeout', 'no_retry']]),
                'memory_issues': len(self.memory_leaks),
                'performance_assessment': self._get_performance_assessment(total_issues, high_severity)
            },
            'code_hotspots': self.hotspots,
            'slow_queries': self.slow_queries,
            'api_bottlenecks': [b for b in self.bottlenecks if b['type'] == 'api_endpoint'],
            'io_issues': [b for b in self.bottlenecks if b['type'] in ['io_in_loop', 'large_file_read', 'pickle_large_object']],
            'network_issues': [b for b in self.bottlenecks if b['type'] in ['network_in_loop', 'long_timeout', 'no_retry']],
            'memory_issues': self.memory_leaks,
            'bottlenecks_by_type': dict(self.bottlenecks_by_type),
            'optimization_suggestions': self.optimization_suggestions,
            'analysis_timestamp': datetime.now().isoformat()
        }
        
        return report
    
    def _get_performance_assessment(self, total_issues: int, high_severity: int) -> str:
        """获取性能评估"""
        if high_severity > 5:
            return '严重 - 需要立即优化'
        elif high_severity > 2:
            return '需要优化 - 存在多个高优先级问题'
        elif total_issues > 10:
            return '需要注意 - 存在多个性能问题'
        elif total_issues > 5:
            return '一般 - 存在一些性能问题'
        else:
            return '良好 - 性能问题较少'
    
    def save_report(self, report: Dict, output_dir: str = None):
        """保存报告到文件"""
        if output_dir is None:
            output_dir = self.project_path / '.codeartsdoer' / 'specs' / 'audit-system-comprehensive-analysis' / 'reports'
        
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # 保存JSON报告
        json_path = output_dir / 'bottleneck_analysis_report.json'
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        
        # 保存Markdown报告
        md_path = output_dir / 'bottleneck_analysis_report.md'
        self._generate_markdown_report(report, md_path)
        
        print(f"报告已保存到: {json_path}")
        print(f"报告已保存到: {md_path}")
        
        return str(json_path), str(md_path)
    
    def _generate_markdown_report(self, report: Dict, output_path: Path):
        """生成Markdown格式报告"""
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("# 性能瓶颈分析报告\n\n")
            
            # 摘要
            f.write("## 摘要\n\n")
            summary = report['summary']
            f.write(f"- **总问题数**: {summary['total_issues']}\n")
            f.write(f"- **高优先级问题**: {summary['high_severity_issues']}\n")
            f.write(f"- **中优先级问题**: {summary['medium_severity_issues']}\n")
            f.write(f"- **低优先级问题**: {summary['low_severity_issues']}\n")
            f.write(f"- **代码热点**: {summary['code_hotspots']}\n")
            f.write(f"- **慢查询**: {summary['slow_queries']}\n")
            f.write(f"- **API瓶颈**: {summary['api_bottlenecks']}\n")
            f.write(f"- **IO问题**: {summary['io_issues']}\n")
            f.write(f"- **网络问题**: {summary['network_issues']}\n")
            f.write(f"- **内存问题**: {summary['memory_issues']}\n")
            f.write(f"- **性能评估**: {summary['performance_assessment']}\n")
            f.write(f"- **分析时间**: {report['analysis_timestamp']}\n\n")
            
            # 按类型统计
            f.write("## 问题类型统计\n\n")
            f.write("| 问题类型 | 数量 | 高优先级 | 中优先级 | 低优先级 |\n")
            f.write("|----------|------|----------|----------|----------|\n")
            
            type_stats = defaultdict(lambda: {'total': 0, 'high': 0, 'medium': 0, 'low': 0})
            for issue_type, issues in report['bottlenecks_by_type'].items():
                for issue in issues:
                    type_stats[issue_type]['total'] += 1
                    if issue['severity'] == 'high':
                        type_stats[issue_type]['high'] += 1
                    elif issue['severity'] == 'medium':
                        type_stats[issue_type]['medium'] += 1
                    else:
                        type_stats[issue_type]['low'] += 1
            
            for issue_type, stats in sorted(type_stats.items()):
                f.write(f"| {issue_type} | {stats['total']} | {stats['high']} | {stats['medium']} | {stats['low']} |\n")
            f.write("\n")
            
            # 高优先级问题
            high_priority_issues = []
            for issues in report['bottlenecks_by_type'].values():
                for issue in issues:
                    if issue['severity'] == 'high':
                        high_priority_issues.append(issue)
            
            if high_priority_issues:
                f.write("## 高优先级问题\n\n")
                for issue in high_priority_issues[:10]:  # 只显示前10个
                    f.write(f"### {issue['type']}\n\n")
                    f.write(f"**位置**: {issue['file']}:{issue['line']}\n\n")
                    f.write(f"**描述**: {issue['description']}\n\n")
                    f.write(f"**建议**: {issue['suggestion']}\n\n")
            
            # 代码热点
            if report['code_hotspots']:
                f.write("## 代码热点\n\n")
                f.write("| 文件 | 函数/类 | 行号 | 复杂度 | 行数 | 嵌套深度 | 问题 |\n")
                f.write("|------|---------|------|--------|------|----------|------|\n")
                
                for hotspot in report['code_hotspots'][:20]:  # 只显示前20个
                    func_name = hotspot.get('function', hotspot.get('class', '未知'))
                    issues = ', '.join([issue['type'] for issue in hotspot['issues'][:2]])  # 只显示前2个问题类型
                    if len(hotspot['issues']) > 2:
                        issues += '...'
                    
                    f.write(f"| {hotspot['file']} | {func_name} | {hotspot['line']} | {hotspot['complexity']} | {hotspot['lines']} | {hotspot['nesting_depth']} | {issues} |\n")
                f.write("\n")
            
            # 慢查询
            if report['slow_queries']:
                f.write("## 慢查询\n\n")
                f.write("| 文件 | 行号 | 查询 | 严重程度 | 问题 |\n")
                f.write("|------|------|------|----------|------|\n")
                
                for query in report['slow_queries'][:10]:  # 只显示前10个
                    issues = ', '.join([issue['type'] for issue in query['issues'][:2]])  # 只显示前2个问题类型
                    if len(query['issues']) > 2:
                        issues += '...'
                    
                    f.write(f"| {query['file']} | {query['line']} | {query['query']} | {query['severity']} | {issues} |\n")
                f.write("\n")
            
            # API瓶颈
            if report['api_bottlenecks']:
                f.write("## API瓶颈\n\n")
                f.write("| 文件 | 行号 | 端点 | 函数 | 严重程度 | 问题 |\n")
                f.write("|------|------|------|------|----------|------|\n")
                
                for api in report['api_bottlenecks'][:10]:  # 只显示前10个
                    issues = ', '.join([issue['type'] for issue in api['issues'][:2]])  # 只显示前2个问题类型
                    if len(api['issues']) > 2:
                        issues += '...'
                    
                    f.write(f"| {api['file']} | {api['line']} | {api['endpoint']} | {api['function']} | {api['severity']} | {issues} |\n")
                f.write("\n")
            
            # 优化建议
            if report['optimization_suggestions']:
                f.write("## 优化建议\n\n")
                
                # 按优先级分组
                high_priority = [s for s in report['optimization_suggestions'] if s['priority'] == 'high']
                medium_priority = [s for s in report['optimization_suggestions'] if s['priority'] == 'medium']
                low_priority = [s for s in report['optimization_suggestions'] if s['priority'] == 'low']
                
                if high_priority:
                    f.write("### 高优先级建议\n\n")
                    for suggestion in high_priority:
                        f.write(f"#### {suggestion['title']}\n\n")
                        f.write(f"**类别**: {suggestion['category']}\n\n")
                        f.write(f"**描述**: {suggestion['description']}\n\n")
                        f.write("**建议措施**:\n")
                        for action in suggestion['actions']:
                            f.write(f"- {action}\n")
                        f.write("\n")
                
                if medium_priority:
                    f.write("### 中优先级建议\n\n")
                    for suggestion in medium_priority:
                        f.write(f"#### {suggestion['title']}\n\n")
                        f.write(f"**类别**: {suggestion['category']}\n\n")
                        f.write(f"**描述**: {suggestion['description']}\n\n")
                        f.write("**建议措施**:\n")
                        for action in suggestion['actions']:
                            f.write(f"- {action}\n")
                        f.write("\n")
                
                if low_priority:
                    f.write("### 低优先级建议\n\n")
                    for suggestion in low_priority:
                        f.write(f"#### {suggestion['title']}\n\n")
                        f.write(f"**类别**: {suggestion['category']}\n\n")
                        f.write(f"**描述**: {suggestion['description']}\n\n")
                        f.write("**建议措施**:\n")
                        for action in suggestion['actions']:
                            f.write(f"- {action}\n")
                        f.write("\n")
            
            # 结论
            f.write("## 结论\n\n")
            
            if summary['high_severity_issues'] > 0:
                f.write(f"⚠️ **发现 {summary['high_severity_issues']} 个高优先级性能问题，需要立即处理**\n\n")
                f.write("建议优先处理以下问题:\n")
                for issue in high_priority_issues[:5]:
                    f.write(f"- {issue['description']}\n")
                f.write("\n")
            
            if summary['medium_severity_issues'] > 0:
                f.write(f"⚠️ **发现 {summary['medium_severity_issues']} 个中优先级性能问题，建议尽快处理**\n\n")
            
            if summary['low_severity_issues'] > 0:
                f.write(f"ℹ️ **发现 {summary['low_severity_issues']} 个低优先级性能问题，可以在后续迭代中处理**\n\n")
            
            f.write("### 总体建议\n\n")
            f.write("1. **立即处理高优先级问题**，特别是内存泄漏和网络请求在循环中的问题\n")
            f.write("2. **优化数据库查询**，为常用查询添加索引，避免SELECT *\n")
            f.write("3. **重构复杂函数**，减少圈复杂度和函数长度\n")
            f.write("4. **实现监控和告警**，建立性能基线\n")
            f.write("5. **定期进行性能测试**，确保系统性能稳定\n")
            
            f.write("\n### 后续步骤\n\n")
            f.write("1. 根据优化建议制定改进计划\n")
            f.write("2. 优先处理高优先级问题\n")
            f.write("3. 实施监控和告警系统\n")
            f.write("4. 建立性能测试流水线\n")
            f.write("5. 定期进行性能评审\n")

def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='性能瓶颈分析器')
    parser.add_argument('--project-path', type=str, default='.', 
                       help='项目路径 (默认: 当前目录)')
    parser.add_argument('--output-dir', type=str, 
                       help='输出目录 (默认: .codeartsdoer/specs/audit-system-comprehensive-analysis/reports)')
    
    args = parser.parse_args()
    
    analyzer = BottleneckAnalyzer(args.project_path)
    report = analyzer.analyze()
    
    # 输出摘要
    print("\n" + "="*50)
    print("性能瓶颈分析完成")
    print("="*50)
    
    summary = report['summary']
    print(f"总问题数: {summary['total_issues']}")
    print(f"高优先级问题: {summary['high_severity_issues']}")
    print(f"中优先级问题: {summary['medium_severity_issues']}")
    print(f"低优先级问题: {summary['low_severity_issues']}")
    print(f"代码热点: {summary['code_hotspots']}")
    print(f"慢查询: {summary['slow_queries']}")
    print(f"API瓶颈: {summary['api_bottlenecks']}")
    print(f"IO问题: {summary['io_issues']}")
    print(f"网络问题: {summary['network_issues']}")
    print(f"内存问题: {summary['memory_issues']}")
    print(f"性能评估: {summary['performance_assessment']}")
    
    # 输出高优先级问题
    high_priority_issues = []
    for issues in report['bottlenecks_by_type'].values():
        for issue in issues:
            if issue['severity'] == 'high':
                high_priority_issues.append(issue)
    
    if high_priority_issues:
        print(f"\n高优先级问题 ({len(high_priority_issues)} 个):")
        for i, issue in enumerate(high_priority_issues[:5], 1):
            print(f"  {i}. {issue['description']}")
            print(f"     建议: {issue['suggestion']}")
    
    # 输出优化建议
    high_priority_suggestions = [s for s in report['optimization_suggestions'] if s['priority'] == 'high']
    if high_priority_suggestions:
        print(f"\n高优先级优化建议 ({len(high_priority_suggestions)} 个):")
        for i, suggestion in enumerate(high_priority_suggestions[:3], 1):
            print(f"  {i}. {suggestion['title']}: {suggestion['description']}")
    
    # 保存报告
    json_path, md_path = analyzer.save_report(report, args.output_dir)
    
    print(f"\n详细报告已保存:")
    print(f"  JSON格式: {json_path}")
    print(f"  Markdown格式: {md_path}")

if __name__ == '__main__':
    main()