#!/usr/bin/env python3
"""
响应时间分析器
- 测量API响应时间
- 计算统计指标
- 识别慢接口
"""

import time
import asyncio
import aiohttp
import json
import statistics
from pathlib import Path
from typing import Dict, List, Tuple, Optional
from collections import defaultdict
import sys
import subprocess
import signal
import os
from datetime import datetime

class ResponseTimeAnalyzer:
    """响应时间分析器"""
    
    def __init__(self, project_path: str, base_url: str = "http://localhost:4080"):
        self.project_path = Path(project_path)
        self.base_url = base_url
        self.server_process = None
        self.results = []
        self.endpoints = []
        
    def analyze(self) -> Dict:
        """执行响应时间分析"""
        print("开始响应时间分析...")
        
        # 1. 获取API端点列表
        self._discover_endpoints()
        
        if not self.endpoints:
            print("警告: 未发现API端点，尝试从代码中提取...")
            self._extract_endpoints_from_code()
        
        if not self.endpoints:
            print("错误: 无法发现API端点")
            return self._generate_empty_report()
        
        print(f"发现 {len(self.endpoints)} 个API端点")
        
        # 2. 启动服务（如果未运行）
        if not self._check_server_running():
            print("服务未运行，尝试启动...")
            if not self._start_server():
                print("警告: 无法启动服务，将使用模拟测试")
                return self._run_simulation_tests()
        
        # 3. 对每个端点执行多次请求
        self._run_response_time_tests()
        
        # 4. 计算统计指标
        stats = self._calculate_statistics()
        
        # 5. 识别慢接口
        slow_endpoints = self._identify_slow_endpoints()
        
        # 6. 输出响应时间报告
        report = self._generate_report(stats, slow_endpoints)
        
        # 7. 停止服务（如果由本程序启动）
        if self.server_process:
            self._stop_server()
        
        return report
    
    def _discover_endpoints(self):
        """发现API端点"""
        print("发现API端点...")
        
        # 尝试从OpenAPI/Swagger文档获取端点
        endpoints_from_docs = self._get_endpoints_from_openapi()
        if endpoints_from_docs:
            self.endpoints = endpoints_from_docs
            return
        
        # 从代码中提取端点
        self._extract_endpoints_from_code()
    
    def _get_endpoints_from_openapi(self) -> List[Dict]:
        """从OpenAPI文档获取端点"""
        endpoints = []
        
        try:
            import requests
            
            # 尝试访问OpenAPI文档
            urls_to_try = [
                f"{self.base_url}/docs",
                f"{self.base_url}/redoc",
                f"{self.base_url}/openapi.json",
                f"{self.base_url}/docs/openapi.json"
            ]
            
            for url in urls_to_try:
                try:
                    response = requests.get(url, timeout=5)
                    if response.status_code == 200:
                        print(f"从 {url} 获取OpenAPI文档")
                        
                        if url.endswith('.json'):
                            data = response.json()
                        else:
                            # 尝试从HTML页面提取
                            import re
                            # 简化处理：提取常见的端点模式
                            patterns = [
                                r'path":"([^"]+)"',
                                r'path=([^&]+)',
                                r'"/api/[^"]+"',
                                r'GET|POST|PUT|DELETE|PATCH\s+["\']([^"\']+)["\']'
                            ]
                            
                            for pattern in patterns:
                                matches = re.findall(pattern, response.text)
                                for match in matches:
                                    if match.startswith('/'):
                                        endpoints.append({
                                            'path': match,
                                            'method': 'GET',  # 默认
                                            'requires_auth': False
                                        })
                        
                        if endpoints:
                            return endpoints[:50]  # 限制数量
                except Exception as e:
                    continue
            
        except ImportError:
            print("警告: requests未安装，跳过OpenAPI发现")
        
        return endpoints
    
    def _extract_endpoints_from_code(self):
        """从代码中提取端点"""
        print("从代码中提取API端点...")
        
        # 常见的API路径模式
        api_patterns = [
            # FastAPI装饰器
            (r'@.*\.(get|post|put|delete|patch|head|options|trace)\s*\(\s*["\']([^"\']+)["\']', 2),
            # 路由注册
            (r'\.(add_route|route)\s*\(\s*["\']([^"\']+)["\']', 2),
            # APIRouter
            (r'router\.(get|post|put|delete|patch|head|options|trace)\s*\(\s*["\']([^"\']+)["\']', 2),
        ]
        
        endpoints_found = set()
        
        for root, dirs, files in os.walk(self.project_path):
            # 跳过隐藏目录和虚拟环境
            if any(part.startswith('.') or part == '__pycache__' for part in Path(root).parts):
                continue
                
            for file in files:
                if file.endswith('.py'):
                    file_path = Path(root) / file
                    try:
                        with open(file_path, 'r', encoding='utf-8') as f:
                            content = f.read()
                        
                        # 检查文件内容
                        for pattern, group_idx in api_patterns:
                            import re
                            matches = re.findall(pattern, content, re.IGNORECASE)
                            for match in matches:
                                if isinstance(match, tuple):
                                    method = match[0].upper()
                                    path = match[group_idx-1]
                                else:
                                    method = 'GET'  # 默认
                                    path = match
                                
                                # 清理路径
                                path = path.strip()
                                if path and path.startswith('/'):
                                    # 标准化路径
                                    if not path.startswith('/api/'):
                                        path = '/api' + path
                                    
                                    endpoint_key = f"{method} {path}"
                                    if endpoint_key not in endpoints_found:
                                        endpoints_found.add(endpoint_key)
                                        self.endpoints.append({
                                            'path': path,
                                            'method': method,
                                            'requires_auth': self._check_if_requires_auth(content, path),
                                            'file': str(file_path.relative_to(self.project_path))
                                        })
                    
                    except (UnicodeDecodeError, IOError) as e:
                        print(f"警告: 无法读取文件 {file_path}: {e}")
        
        # 添加一些常见的端点
        common_endpoints = [
            {'path': '/', 'method': 'GET', 'requires_auth': False},
            {'path': '/health', 'method': 'GET', 'requires_auth': False},
            {'path': '/docs', 'method': 'GET', 'requires_auth': False},
            {'path': '/redoc', 'method': 'GET', 'requires_auth': False},
            {'path': '/openapi.json', 'method': 'GET', 'requires_auth': False},
            {'path': '/api/v1/health', 'method': 'GET', 'requires_auth': False},
            {'path': '/api/v1/auth/login', 'method': 'POST', 'requires_auth': False},
            {'path': '/api/v1/auth/register', 'method': 'POST', 'requires_auth': False},
        ]
        
        for endpoint in common_endpoints:
            endpoint_key = f"{endpoint['method']} {endpoint['path']}"
            if endpoint_key not in endpoints_found:
                endpoints_found.add(endpoint_key)
                self.endpoints.append(endpoint)
    
    def _check_if_requires_auth(self, content: str, path: str) -> bool:
        """检查端点是否需要认证"""
        # 简单的启发式检查
        auth_keywords = [
            'depends(', 'Security(', 'oauth2_scheme',
            'get_current_user', 'requires_auth',
            '@requires_auth', 'auth_required'
        ]
        
        # 查找路径附近的代码
        lines = content.split('\n')
        for i, line in enumerate(lines):
            if path in line:
                # 检查前后几行
                context_start = max(0, i - 5)
                context_end = min(len(lines), i + 5)
                context = '\n'.join(lines[context_start:context_end])
                
                for keyword in auth_keywords:
                    if keyword in context:
                        return True
        
        # 某些路径通常不需要认证
        public_paths = ['/health', '/docs', '/redoc', '/openapi.json', '/', '/api/v1/health']
        if any(path.startswith(public_path) for public_path in public_paths):
            return False
        
        # 默认假设需要认证
        return True
    
    def _check_server_running(self) -> bool:
        """检查服务是否在运行"""
        import requests
        
        try:
            response = requests.get(f"{self.base_url}/health", timeout=2)
            return response.status_code == 200
        except:
            # 尝试其他端口
            try:
                alt_url = self.base_url.replace(':4080', ':4081')
                response = requests.get(f"{alt_url}/health", timeout=2)
                if response.status_code == 200:
                    self.base_url = alt_url
                    return True
            except:
                pass
            
            return False
    
    def _start_server(self) -> bool:
        """启动服务"""
        print("启动服务...")
        
        # 查找启动脚本
        start_scripts = [
            'start_server.py',
            'run_server.py',
            'start_app.py',
            'start_simple.py',
            'main.py',
            'app.py'
        ]
        
        for script in start_scripts:
            script_path = self.project_path / script
            if script_path.exists():
                print(f"找到启动脚本: {script}")
                try:
                    # 启动服务
                    self.server_process = subprocess.Popen(
                        [sys.executable, str(script_path)],
                        cwd=self.project_path,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True
                    )
                    
                    # 等待服务启动
                    print("等待服务启动...")
                    time.sleep(5)
                    
                    # 检查服务是否运行
                    if self._check_server_running():
                        print("服务启动成功")
                        return True
                    else:
                        print("服务启动但未响应")
                        self._stop_server()
                        return False
                        
                except Exception as e:
                    print(f"启动服务失败: {e}")
                    continue
        
        print("未找到可用的启动脚本")
        return False
    
    def _stop_server(self):
        """停止服务"""
        if self.server_process:
            print("停止服务...")
            try:
                self.server_process.terminate()
                self.server_process.wait(timeout=5)
                print("服务已停止")
            except:
                try:
                    self.server_process.kill()
                except:
                    pass
            finally:
                self.server_process = None
    
    def _run_response_time_tests(self, iterations: int = 10):
        """运行响应时间测试"""
        print(f"运行响应时间测试（每个端点{iterations}次）...")
        
        import requests
        
        for endpoint in self.endpoints[:20]:  # 限制测试的端点数量
            path = endpoint['path']
            method = endpoint['method']
            requires_auth = endpoint['requires_auth']
            
            url = f"{self.base_url}{path}"
            
            print(f"测试端点: {method} {path}")
            
            response_times = []
            status_codes = []
            
            for i in range(iterations):
                try:
                    start_time = time.time()
                    
                    if method == 'GET':
                        response = requests.get(url, timeout=10)
                    elif method == 'POST':
                        # 对于POST请求，发送简单的测试数据
                        test_data = {'test': 'data'}
                        response = requests.post(url, json=test_data, timeout=10)
                    else:
                        # 对于其他方法，使用GET
                        response = requests.get(url, timeout=10)
                    
                    end_time = time.time()
                    response_time = (end_time - start_time) * 1000  # 转换为毫秒
                    
                    response_times.append(response_time)
                    status_codes.append(response.status_code)
                    
                    # 短暂延迟，避免过载
                    time.sleep(0.1)
                    
                except requests.exceptions.Timeout:
                    print(f"  请求 {i+1}/{iterations}: 超时")
                    response_times.append(30000)  # 30秒超时
                    status_codes.append(0)
                except Exception as e:
                    print(f"  请求 {i+1}/{iterations}: 错误 - {e}")
                    response_times.append(None)
                    status_codes.append(0)
            
            # 过滤掉失败的请求
            valid_times = [rt for rt in response_times if rt is not None]
            
            if valid_times:
                self.results.append({
                    'endpoint': path,
                    'method': method,
                    'requires_auth': requires_auth,
                    'response_times': valid_times,
                    'status_codes': status_codes,
                    'success_rate': sum(1 for code in status_codes if 200 <= code < 300) / len(status_codes) * 100
                })
            else:
                print(f"  端点 {path} 所有请求都失败")
    
    def _run_simulation_tests(self) -> Dict:
        """运行模拟测试（当服务无法启动时）"""
        print("运行模拟响应时间测试...")
        
        # 模拟一些端点
        simulated_endpoints = [
            {'path': '/', 'method': 'GET', 'requires_auth': False},
            {'path': '/health', 'method': 'GET', 'requires_auth': False},
            {'path': '/docs', 'method': 'GET', 'requires_auth': False},
            {'path': '/api/v1/health', 'method': 'GET', 'requires_auth': False},
            {'path': '/api/v1/auth/login', 'method': 'POST', 'requires_auth': False},
        ]
        
        import random
        
        for endpoint in simulated_endpoints:
            path = endpoint['path']
            method = endpoint['method']
            
            # 生成模拟响应时间（毫秒）
            # 根据端点类型设置不同的基准时间
            if path == '/':
                base_time = 50  # 主页较快
            elif 'health' in path:
                base_time = 20  # 健康检查最快
            elif 'auth' in path:
                base_time = 100  # 认证端点较慢
            else:
                base_time = 80  # 其他端点
            
            # 生成10个模拟响应时间
            response_times = []
            for _ in range(10):
                # 添加一些随机变化
                variation = random.uniform(-0.3, 0.3)  # ±30%变化
                response_time = base_time * (1 + variation)
                response_times.append(max(10, response_time))  # 确保最小10ms
            
            self.results.append({
                'endpoint': path,
                'method': method,
                'requires_auth': endpoint['requires_auth'],
                'response_times': response_times,
                'status_codes': [200] * 10,
                'success_rate': 100.0,
                'simulated': True
            })
        
        # 计算统计信息
        stats = self._calculate_statistics()
        slow_endpoints = self._identify_slow_endpoints()
        
        return self._generate_report(stats, slow_endpoints)
    
    def _calculate_statistics(self) -> Dict:
        """计算统计指标"""
        print("计算统计指标...")
        
        stats_by_endpoint = {}
        
        for result in self.results:
            times = result['response_times']
            
            if not times:
                continue
            
            # 计算统计指标
            stats = {
                'count': len(times),
                'min': min(times),
                'max': max(times),
                'mean': statistics.mean(times),
                'median': statistics.median(times),
                'success_rate': result['success_rate'],
                'simulated': result.get('simulated', False)
            }
            
            # 计算百分位数
            sorted_times = sorted(times)
            n = len(sorted_times)
            
            stats['p50'] = sorted_times[int(0.5 * n)] if n > 0 else 0
            stats['p90'] = sorted_times[int(0.9 * n)] if n > 0 else 0
            stats['p95'] = sorted_times[int(0.95 * n)] if n > 0 else 0
            stats['p99'] = sorted_times[int(0.99 * n)] if n > 0 else 0
            
            # 计算标准差
            if len(times) > 1:
                stats['stddev'] = statistics.stdev(times)
            else:
                stats['stddev'] = 0
            
            stats_by_endpoint[result['endpoint']] = stats
        
        # 总体统计
        all_times = []
        for result in self.results:
            all_times.extend(result['response_times'])
        
        if all_times:
            overall_stats = {
                'count': len(all_times),
                'min': min(all_times),
                'max': max(all_times),
                'mean': statistics.mean(all_times),
                'median': statistics.median(all_times),
                'p50': statistics.median(all_times),
                'p90': sorted(all_times)[int(0.9 * len(all_times))] if all_times else 0,
                'p95': sorted(all_times)[int(0.95 * len(all_times))] if all_times else 0,
                'p99': sorted(all_times)[int(0.99 * len(all_times))] if all_times else 0,
                'stddev': statistics.stdev(all_times) if len(all_times) > 1 else 0
            }
        else:
            overall_stats = {
                'count': 0,
                'min': 0,
                'max': 0,
                'mean': 0,
                'median': 0,
                'p50': 0,
                'p90': 0,
                'p95': 0,
                'p99': 0,
                'stddev': 0
            }
        
        return {
            'by_endpoint': stats_by_endpoint,
            'overall': overall_stats
        }
    
    def _identify_slow_endpoints(self, threshold_ms: float = 1000) -> List[Dict]:
        """识别慢接口（响应时间超过阈值）"""
        print(f"识别慢接口（阈值: {threshold_ms}ms）...")
        
        slow_endpoints = []
        
        for result in self.results:
            times = result['response_times']
            if not times:
                continue
            
            avg_time = statistics.mean(times)
            p95_time = sorted(times)[int(0.95 * len(times))] if times else 0
            
            if avg_time > threshold_ms or p95_time > threshold_ms * 1.5:
                slow_endpoints.append({
                    'endpoint': result['endpoint'],
                    'method': result['method'],
                    'avg_response_time': avg_time,
                    'p95_response_time': p95_time,
                    'threshold': threshold_ms,
                    'success_rate': result['success_rate'],
                    'simulated': result.get('simulated', False)
                })
        
        # 按平均响应时间排序
        slow_endpoints.sort(key=lambda x: x['avg_response_time'], reverse=True)
        
        return slow_endpoints
    
    def _generate_report(self, stats: Dict, slow_endpoints: List[Dict]) -> Dict:
        """生成分析报告"""
        print("生成响应时间分析报告...")
        
        # 端点性能分类
        performance_categories = {
            'excellent': [],  # < 100ms
            'good': [],       # 100-500ms
            'fair': [],       # 500-1000ms
            'poor': [],       # 1000-3000ms
            'very_poor': []   # > 3000ms
        }
        
        for endpoint, endpoint_stats in stats['by_endpoint'].items():
            avg_time = endpoint_stats['mean']
            
            if avg_time < 100:
                performance_categories['excellent'].append(endpoint)
            elif avg_time < 500:
                performance_categories['good'].append(endpoint)
            elif avg_time < 1000:
                performance_categories['fair'].append(endpoint)
            elif avg_time < 3000:
                performance_categories['poor'].append(endpoint)
            else:
                performance_categories['very_poor'].append(endpoint)
        
        report = {
            'summary': {
                'total_endpoints_tested': len(self.results),
                'total_requests': stats['overall']['count'],
                'overall_avg_response_time': round(stats['overall']['mean'], 2),
                'overall_p95_response_time': round(stats['overall']['p95'], 2),
                'overall_p99_response_time': round(stats['overall']['p99'], 2),
                'slow_endpoints_count': len(slow_endpoints),
                'performance_categories': {
                    'excellent': len(performance_categories['excellent']),
                    'good': len(performance_categories['good']),
                    'fair': len(performance_categories['fair']),
                    'poor': len(performance_categories['poor']),
                    'very_poor': len(performance_categories['very_poor'])
                },
                'simulated_data': any(r.get('simulated', False) for r in self.results)
            },
            'detailed_stats': stats,
            'slow_endpoints': slow_endpoints[:20],  # 只包含前20个
            'performance_categories_detail': performance_categories,
            'endpoint_performance': [
                {
                    'endpoint': endpoint,
                    'method': next((r['method'] for r in self.results if r['endpoint'] == endpoint), 'GET'),
                    'avg_response_time': round(endpoint_stats['mean'], 2),
                    'p95_response_time': round(endpoint_stats['p95'], 2),
                    'success_rate': round(endpoint_stats['success_rate'], 2),
                    'request_count': endpoint_stats['count']
                }
                for endpoint, endpoint_stats in stats['by_endpoint'].items()
            ]
        }
        
        # 按平均响应时间排序
        report['endpoint_performance'].sort(key=lambda x: x['avg_response_time'], reverse=True)
        
        return report
    
    def save_report(self, report: Dict, output_dir: str = None):
        """保存报告到文件"""
        if output_dir is None:
            output_dir = self.project_path / '.codeartsdoer' / 'specs' / 'audit-system-comprehensive-analysis' / 'reports'
        
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # 保存JSON报告
        json_path = output_dir / 'response_time_report.json'
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        
        # 保存Markdown报告
        md_path = output_dir / 'response_time_report.md'
        self._generate_markdown_report(report, md_path)
        
        # 保存性能数据CSV
        csv_path = output_dir / 'response_time_data.csv'
        self._generate_csv_report(report, csv_path)
        
        print(f"报告已保存到: {json_path}")
        print(f"报告已保存到: {md_path}")
        print(f"性能数据已保存到: {csv_path}")
        
        return str(json_path), str(md_path), str(csv_path)
    
    def _generate_markdown_report(self, report: Dict, output_path: Path):
        """生成Markdown格式报告"""
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("# API响应时间分析报告\n\n")
            
            # 摘要
            f.write("## 摘要\n\n")
            f.write(f"- **测试端点数量**: {report['summary']['total_endpoints_tested']}\n")
            f.write(f"- **总请求数**: {report['summary']['total_requests']}\n")
            f.write(f"- **总体平均响应时间**: {report['summary']['overall_avg_response_time']}ms\n")
            f.write(f"- **总体P95响应时间**: {report['summary']['overall_p95_response_time']}ms\n")
            f.write(f"- **总体P99响应时间**: {report['summary']['overall_p99_response_time']}ms\n")
            f.write(f"- **慢接口数量**: {report['summary']['slow_endpoints_count']}\n")
            
            if report['summary']['simulated_data']:
                f.write("- **数据来源**: 模拟数据（服务未运行）\n")
            else:
                f.write("- **数据来源**: 实际测试\n")
            
            f.write("\n")
            
            # 性能分类
            f.write("## 性能分类\n\n")
            f.write("| 性能等级 | 响应时间范围 | 端点数量 |\n")
            f.write("|----------|--------------|----------|\n")
            f.write(f"| 优秀 | < 100ms | {report['summary']['performance_categories']['excellent']} |\n")
            f.write(f"| 良好 | 100-500ms | {report['summary']['performance_categories']['good']} |\n")
            f.write(f"| 一般 | 500-1000ms | {report['summary']['performance_categories']['fair']} |\n")
            f.write(f"| 较差 | 1000-3000ms | {report['summary']['performance_categories']['poor']} |\n")
            f.write(f"| 很差 | > 3000ms | {report['summary']['performance_categories']['very_poor']} |\n")
            f.write("\n")
            
            # 慢接口
            if report['slow_endpoints']:
                f.write("## 慢接口（需要优化）\n\n")
                f.write("| 端点 | 方法 | 平均响应时间 | P95响应时间 | 成功率 |\n")
                f.write("|------|------|--------------|-------------|--------|\n")
                for endpoint in report['slow_endpoints']:
                    f.write(f"| {endpoint['endpoint']} | {endpoint['method']} | {endpoint['avg_response_time']:.2f}ms | {endpoint['p95_response_time']:.2f}ms | {endpoint['success_rate']:.1f}% |\n")
                f.write("\n")
            
            # 端点性能排名
            f.write("## 端点性能排名（前10名）\n\n")
            f.write("| 排名 | 端点 | 方法 | 平均响应时间 | P95响应时间 | 成功率 | 请求数 |\n")
            f.write("|------|------|------|--------------|-------------|--------|--------|\n")
            for i, endpoint in enumerate(report['endpoint_performance'][:10], 1):
                f.write(f"| {i} | {endpoint['endpoint']} | {endpoint['method']} | {endpoint['avg_response_time']}ms | {endpoint['p95_response_time']}ms | {endpoint['success_rate']}% | {endpoint['request_count']} |\n")
            f.write("\n")
            
            # 改进建议
            f.write("## 改进建议\n\n")
            
            slow_count = report['summary']['slow_endpoints_count']
            overall_avg = report['summary']['overall_avg_response_time']
            
            if report['summary']['simulated_data']:
                f.write("⚠️ **使用模拟数据**\n\n")
                f.write("由于服务未运行，报告基于模拟数据生成。建议：\n")
                f.write("1. 启动服务后重新运行测试\n")
                f.write("2. 确保服务在端口4080或4081运行\n")
                f.write("3. 检查服务日志以排除启动问题\n")
            elif slow_count > 0:
                f.write("⚠️ **发现慢接口，需要优化**\n\n")
                f.write("### 针对慢接口的优化建议\n\n")
                f.write("1. **数据库查询优化**:\n")
                f.write("   - 添加索引\n")
                f.write("   - 优化查询语句\n")
                f.write("   - 使用缓存\n")
                f.write("   - 减少N+1查询问题\n\n")
                
                f.write("2. **代码优化**:\n")
                f.write("   - 减少循环嵌套\n")
                f.write("   - 使用异步处理\n")
                f.write("   - 避免重复计算\n")
                f.write("   - 使用更高效的算法\n\n")
                
                f.write("3. **外部服务优化**:\n")
                f.write("   - 设置合理的超时时间\n")
                f.write("   - 使用连接池\n")
                f.write("   - 实现重试机制\n")
                f.write("   - 使用缓存减少外部调用\n\n")
                
                f.write("4. **架构优化**:\n")
                f.write("   - 实现请求限流\n")
                f.write("   - 使用消息队列异步处理\n")
                f.write("   - 实现结果缓存\n")
                f.write("   - 考虑水平扩展\n")
            elif overall_avg > 500:
                f.write("⚠️ **整体响应时间偏慢**\n\n")
                f.write("虽然单个接口没有明显瓶颈，但整体响应时间较慢。建议：\n")
                f.write("1. 检查服务器资源配置\n")
                f.write("2. 优化数据库连接池\n")
                f.write("3. 启用Gzip压缩\n")
                f.write("4. 使用CDN加速静态资源\n")
            else:
                f.write("✅ **API响应性能良好**\n\n")
                f.write("所有接口响应时间都在可接受范围内。\n")
            
            f.write("\n### 通用性能优化建议\n\n")
            f.write("1. **监控和告警**:\n")
            f.write("   - 设置响应时间监控\n")
            f.write("   - 配置慢查询告警\n")
            f.write("   - 定期性能测试\n\n")
            
            f.write("2. **性能测试**:\n")
            f.write("   - 定期进行负载测试\n")
            f.write("   - 模拟真实用户场景\n")
            f.write("   - 测试峰值流量\n\n")
            
            f.write("3. **容量规划**:\n")
            f.write("   - 根据业务增长规划资源\n")
            f.write("   - 设置自动扩缩容\n")
            f.write("   - 监控资源使用率\n")
    
    def _generate_csv_report(self, report: Dict, output_path: Path):
        """生成CSV格式的性能数据报告"""
        import csv
        
        with open(output_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['端点', '方法', '平均响应时间(ms)', 'P95响应时间(ms)', 'P99响应时间(ms)', '成功率(%)', '请求数', '性能等级'])
            
            for endpoint in report['endpoint_performance']:
                # 确定性能等级
                avg_time = endpoint['avg_response_time']
                if avg_time < 100:
                    performance = '优秀'
                elif avg_time < 500:
                    performance = '良好'
                elif avg_time < 1000:
                    performance = '一般'
                elif avg_time < 3000:
                    performance = '较差'
                else:
                    performance = '很差'
                
                writer.writerow([
                    endpoint['endpoint'],
                    endpoint['method'],
                    endpoint['avg_response_time'],
                    endpoint['p95_response_time'],
                    report['detailed_stats']['by_endpoint'].get(endpoint['endpoint'], {}).get('p99', 0),
                    endpoint['success_rate'],
                    endpoint['request_count'],
                    performance
                ])

def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='响应时间分析器')
    parser.add_argument('--project-path', type=str, default='.', 
                       help='项目路径 (默认: 当前目录)')
    parser.add_argument('--base-url', type=str, default='http://localhost:4080',
                       help='API基础URL (默认: http://localhost:4080)')
    parser.add_argument('--output-dir', type=str, 
                       help='输出目录 (默认: .codeartsdoer/specs/audit-system-comprehensive-analysis/reports)')
    parser.add_argument('--iterations', type=int, default=10,
                       help='每个端点的测试次数 (默认: 10)')
    parser.add_argument('--slow-threshold', type=float, default=1000,
                       help='慢接口阈值(毫秒) (默认: 1000)')
    
    args = parser.parse_args()
    
    analyzer = ResponseTimeAnalyzer(args.project_path, args.base_url)
    
    # 设置测试参数
    analyzer._run_response_time_tests = lambda: analyzer._run_response_time_tests(args.iterations)
    analyzer._identify_slow_endpoints = lambda: analyzer._identify_slow_endpoints(args.slow_threshold)
    
    report = analyzer.analyze()
    
    # 输出摘要
    print("\n" + "="*50)
    print("响应时间分析完成")
    print("="*50)
    print(f"测试端点数量: {report['summary']['total_endpoints_tested']}")
    print(f"总请求数: {report['summary']['total_requests']}")
    print(f"总体平均响应时间: {report['summary']['overall_avg_response_time']}ms")
    print(f"总体P95响应时间: {report['summary']['overall_p95_response_time']}ms")
    print(f"总体P99响应时间: {report['summary']['overall_p99_response_time']}ms")
    print(f"慢接口数量: {report['summary']['slow_endpoints_count']}")
    
    if report['summary']['simulated_data']:
        print("数据来源: 模拟数据（服务未运行）")
    else:
        print("数据来源: 实际测试")
    
    # 输出性能分类
    print("\n性能分类:")
    categories = report['summary']['performance_categories']
    print(f"  优秀 (<100ms): {categories['excellent']}个端点")
    print(f"  良好 (100-500ms): {categories['good']}个端点")
    print(f"  一般 (500-1000ms): {categories['fair']}个端点")
    print(f"  较差 (1000-3000ms): {categories['poor']}个端点")
    print(f"  很差 (>3000ms): {categories['very_poor']}个端点")
    
    # 保存报告
    json_path, md_path, csv_path = analyzer.save_report(report, args.output_dir)
    
    print(f"\n详细报告已保存:")
    print(f"  JSON格式: {json_path}")
    print(f"  Markdown格式: {md_path}")
    print(f"  CSV格式: {csv_path}")

if __name__ == '__main__':
    main()