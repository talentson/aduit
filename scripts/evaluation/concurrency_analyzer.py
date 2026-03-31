#!/usr/bin/env python3
"""
并发性能分析器
- 测试并发请求处理能力
- 分析并发性能瓶颈
- 评估系统扩展性
"""

import os
import time
import json
import asyncio
import threading
import concurrent.futures
import multiprocessing
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Any, Callable
from collections import defaultdict, deque
from datetime import datetime
import statistics
import random
import queue
import signal
import platform

class ConcurrencyAnalyzer:
    """并发性能分析器"""
    
    def __init__(self, project_path: str, base_url: str = "http://localhost:4080"):
        self.project_path = Path(project_path)
        self.base_url = base_url
        self.results = {}
        self.endpoints = []
        self.test_data = {}
        
    def analyze(self) -> Dict:
        """执行并发性能分析"""
        print("开始并发性能分析...")
        
        # 1. 发现API端点
        self._discover_endpoints()
        
        # 2. 准备测试数据
        self._prepare_test_data()
        
        # 3. 执行并发测试
        concurrency_results = self._run_concurrency_tests()
        
        # 4. 分析并发性能瓶颈
        bottleneck_analysis = self._analyze_bottlenecks(concurrency_results)
        
        # 5. 评估系统扩展性
        scalability_assessment = self._assess_scalability(concurrency_results)
        
        # 6. 生成并发性能报告
        report = self._generate_report(concurrency_results, bottleneck_analysis, scalability_assessment)
        
        return report
    
    def _discover_endpoints(self):
        """发现API端点"""
        print("发现API端点...")
        
        # 尝试从OpenAPI/Swagger文档发现端点
        openapi_paths = [
            self.project_path / 'openapi.json',
            self.project_path / 'swagger.json',
            self.project_path / 'docs' / 'openapi.json',
            self.project_path / 'api' / 'openapi.json'
        ]
        
        for path in openapi_paths:
            if path.exists():
                try:
                    with open(path, 'r', encoding='utf-8') as f:
                        openapi_spec = json.load(f)
                    
                    if 'paths' in openapi_spec:
                        for path_str, methods in openapi_spec['paths'].items():
                            for method, details in methods.items():
                                self.endpoints.append({
                                    'path': path_str,
                                    'method': method.upper(),
                                    'summary': details.get('summary', ''),
                                    'description': details.get('description', ''),
                                    'requires_auth': 'security' in details or 'authorization' in str(details)
                                })
                    print(f"从 {path} 发现 {len(self.endpoints)} 个端点")
                    return
                except Exception as e:
                    print(f"解析 {path} 失败: {e}")
        
        # 如果找不到OpenAPI文档，使用默认端点
        print("未找到OpenAPI文档，使用默认端点")
        self.endpoints = [
            {'path': '/health', 'method': 'GET', 'summary': '健康检查', 'description': '服务健康检查端点', 'requires_auth': False},
            {'path': '/docs', 'method': 'GET', 'summary': 'API文档', 'description': 'Swagger UI文档', 'requires_auth': False},
            {'path': '/redoc', 'method': 'GET', 'summary': 'API文档', 'description': 'ReDoc文档', 'requires_auth': False},
            {'path': '/api/v1/audits', 'method': 'GET', 'summary': '获取审计列表', 'description': '获取审计记录列表', 'requires_auth': True},
            {'path': '/api/v1/audits', 'method': 'POST', 'summary': '创建审计', 'description': '创建新的审计记录', 'requires_auth': True},
            {'path': '/api/v1/audits/{id}', 'method': 'GET', 'summary': '获取审计详情', 'description': '获取特定审计记录详情', 'requires_auth': True},
            {'path': '/api/v1/audits/{id}', 'method': 'PUT', 'summary': '更新审计', 'description': '更新审计记录', 'requires_auth': True},
            {'path': '/api/v1/audits/{id}', 'method': 'DELETE', 'summary': '删除审计', 'description': '删除审计记录', 'requires_auth': True},
            {'path': '/api/v1/users', 'method': 'GET', 'summary': '获取用户列表', 'description': '获取用户列表', 'requires_auth': True},
            {'path': '/api/v1/users', 'method': 'POST', 'summary': '创建用户', 'description': '创建新用户', 'requires_auth': True},
            {'path': '/api/v1/ai/models', 'method': 'GET', 'summary': '获取AI模型', 'description': '获取可用AI模型列表', 'requires_auth': True},
            {'path': '/api/v1/ai/analyze', 'method': 'POST', 'summary': 'AI分析', 'description': '使用AI分析文本', 'requires_auth': True},
            {'path': '/api/v1/reports', 'method': 'GET', 'summary': '获取报告', 'description': '获取审计报告', 'requires_auth': True},
            {'path': '/api/v1/reports/{id}', 'method': 'GET', 'summary': '获取报告详情', 'description': '获取特定报告详情', 'requires_auth': True},
            {'path': '/api/v1/reports/{id}/export', 'method': 'GET', 'summary': '导出报告', 'description': '导出报告为PDF/Excel', 'requires_auth': True}
        ]
    
    def _prepare_test_data(self):
        """准备测试数据"""
        print("准备测试数据...")
        
        self.test_data = {
            'audit_create': {
                'title': '测试审计',
                'description': '这是一个测试审计记录',
                'priority': 'medium',
                'status': 'pending',
                'assigned_to': 'test_user',
                'due_date': '2024-12-31',
                'tags': ['test', 'automation']
            },
            'user_create': {
                'username': 'test_user_' + str(random.randint(1000, 9999)),
                'email': f'test{random.randint(1000, 9999)}@example.com',
                'password': 'TestPassword123!',
                'role': 'auditor',
                'department': 'IT'
            },
            'ai_analyze': {
                'text': '这是一段需要分析的测试文本。请分析其中的关键信息并提取重要实体。',
                'model': 'gpt-3.5-turbo',
                'parameters': {
                    'max_tokens': 100,
                    'temperature': 0.7
                }
            },
            'report_generate': {
                'audit_id': 'test_audit_001',
                'template': 'standard',
                'format': 'pdf',
                'sections': ['summary', 'findings', 'recommendations']
            }
        }
    
    def _run_concurrency_tests(self) -> Dict:
        """运行并发测试"""
        print("运行并发性能测试...")
        
        results = {}
        
        # 测试不同并发级别
        concurrency_levels = [1, 5, 10, 20, 50, 100]
        
        for level in concurrency_levels:
            print(f"\n测试并发级别: {level}")
            
            # 测试简单端点（健康检查）
            simple_results = self._test_simple_endpoints(level)
            
            # 测试复杂端点（需要认证的API）
            complex_results = self._test_complex_endpoints(level)
            
            # 测试混合负载
            mixed_results = self._test_mixed_workload(level)
            
            # 测试数据库操作
            db_results = self._test_database_operations(level)
            
            # 测试AI处理
            ai_results = self._test_ai_processing(level)
            
            results[level] = {
                'simple_endpoints': simple_results,
                'complex_endpoints': complex_results,
                'mixed_workload': mixed_results,
                'database_operations': db_results,
                'ai_processing': ai_results,
                'summary': self._summarize_level_results(simple_results, complex_results, mixed_results, db_results, ai_results)
            }
        
        return results
    
    def _test_simple_endpoints(self, concurrency_level: int) -> Dict:
        """测试简单端点（无认证）"""
        print(f"  测试简单端点 (并发数: {concurrency_level})...")
        
        endpoints_to_test = [
            {'path': '/health', 'method': 'GET'},
            {'path': '/docs', 'method': 'GET'},
            {'path': '/redoc', 'method': 'GET'}
        ]
        
        return self._run_concurrent_requests(endpoints_to_test, concurrency_level, use_auth=False)
    
    def _test_complex_endpoints(self, concurrency_level: int) -> Dict:
        """测试复杂端点（需要认证）"""
        print(f"  测试复杂端点 (并发数: {concurrency_level})...")
        
        endpoints_to_test = [
            {'path': '/api/v1/audits', 'method': 'GET'},
            {'path': '/api/v1/audits', 'method': 'POST', 'data': self.test_data['audit_create']},
            {'path': '/api/v1/users', 'method': 'GET'},
            {'path': '/api/v1/ai/models', 'method': 'GET'},
            {'path': '/api/v1/reports', 'method': 'GET'}
        ]
        
        return self._run_concurrent_requests(endpoints_to_test, concurrency_level, use_auth=True)
    
    def _test_mixed_workload(self, concurrency_level: int) -> Dict:
        """测试混合工作负载"""
        print(f"  测试混合工作负载 (并发数: {concurrency_level})...")
        
        # 混合不同类型的请求
        endpoints = [
            {'path': '/health', 'method': 'GET', 'weight': 0.3},  # 30% 健康检查
            {'path': '/api/v1/audits', 'method': 'GET', 'weight': 0.2},  # 20% 获取审计列表
            {'path': '/api/v1/audits', 'method': 'POST', 'data': self.test_data['audit_create'], 'weight': 0.2},  # 20% 创建审计
            {'path': '/api/v1/ai/models', 'method': 'GET', 'weight': 0.15},  # 15% 获取AI模型
            {'path': '/api/v1/ai/analyze', 'method': 'POST', 'data': self.test_data['ai_analyze'], 'weight': 0.15}  # 15% AI分析
        ]
        
        return self._run_weighted_concurrent_requests(endpoints, concurrency_level, total_requests=concurrency_level * 10)
    
    def _test_database_operations(self, concurrency_level: int) -> Dict:
        """测试数据库操作并发性能"""
        print(f"  测试数据库操作 (并发数: {concurrency_level})...")
        
        try:
            import sqlite3
            import tempfile
            
            # 创建临时数据库
            with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as tmp:
                db_path = tmp.name
            
            # 准备数据库
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            
            # 创建测试表
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS test_concurrency (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    thread_id INTEGER,
                    operation TEXT,
                    data TEXT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # 创建索引
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_thread_id ON test_concurrency(thread_id)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_operation ON test_concurrency(operation)')
            
            conn.commit()
            
            # 定义数据库操作
            def db_insert(thread_id):
                try:
                    cursor = conn.cursor()
                    cursor.execute(
                        'INSERT INTO test_concurrency (thread_id, operation, data) VALUES (?, ?, ?)',
                        (thread_id, 'insert', f'data_{thread_id}_{random.randint(1, 1000)}')
                    )
                    conn.commit()
                    return True
                except Exception as e:
                    return False
            
            def db_select(thread_id):
                try:
                    cursor = conn.cursor()
                    cursor.execute('SELECT * FROM test_concurrency WHERE thread_id = ? LIMIT 10', (thread_id,))
                    cursor.fetchall()
                    return True
                except Exception as e:
                    return False
            
            def db_update(thread_id):
                try:
                    cursor = conn.cursor()
                    cursor.execute(
                        'UPDATE test_concurrency SET data = ? WHERE thread_id = ? AND operation = ? LIMIT 1',
                        (f'updated_{thread_id}_{random.randint(1, 1000)}', thread_id, 'insert')
                    )
                    conn.commit()
                    return True
                except Exception as e:
                    return False
            
            def db_delete(thread_id):
                try:
                    cursor = conn.cursor()
                    cursor.execute('DELETE FROM test_concurrency WHERE thread_id = ? AND operation = ? LIMIT 1', (thread_id, 'insert'))
                    conn.commit()
                    return True
                except Exception as e:
                    return False
            
            # 运行并发测试
            operations = [db_insert, db_select, db_update, db_delete]
            weights = [0.4, 0.3, 0.2, 0.1]  # 40%插入, 30%查询, 20%更新, 10%删除
            
            results = self._run_concurrent_operations(operations, weights, concurrency_level, total_operations=concurrency_level * 20)
            
            # 清理
            conn.close()
            os.unlink(db_path)
            
            return results
            
        except Exception as e:
            print(f"    数据库测试失败: {e}")
            return {
                'success_rate': 0,
                'avg_response_time_ms': 0,
                'throughput_ops_per_sec': 0,
                'error_rate': 1.0,
                'errors': [str(e)]
            }
    
    def _test_ai_processing(self, concurrency_level: int) -> Dict:
        """测试AI处理并发性能"""
        print(f"  测试AI处理 (并发数: {concurrency_level})...")
        
        try:
            # 模拟AI处理函数
            def ai_process_simple(text):
                # 模拟简单的文本处理
                time.sleep(0.01)  # 10ms延迟
                return {'tokens': len(text.split()), 'processed': True}
            
            def ai_process_complex(text):
                # 模拟复杂的AI处理
                time.sleep(0.05)  # 50ms延迟
                # 模拟一些计算
                words = text.split()
                word_count = len(words)
                char_count = sum(len(word) for word in words)
                avg_word_length = char_count / word_count if word_count > 0 else 0
                return {
                    'word_count': word_count,
                    'char_count': char_count,
                    'avg_word_length': avg_word_length,
                    'processed': True
                }
            
            def ai_batch_process(texts):
                # 模拟批量处理
                time.sleep(0.02 * len(texts))  # 每个文本20ms
                results = []
                for text in texts:
                    results.append({
                        'text': text[:50] + '...' if len(text) > 50 else text,
                        'length': len(text),
                        'processed': True
                    })
                return results
            
            # 准备测试文本
            test_texts = [
                "这是一段测试文本，用于评估AI处理的并发性能。",
                "并发性能测试对于高负载系统非常重要。",
                "AI模型需要能够处理多个并发请求。",
                "系统应该能够水平扩展以处理更多请求。",
                "性能测试可以帮助识别瓶颈和优化机会。",
                "良好的并发设计可以提高系统吞吐量。",
                "异步处理和线程池是常见的并发模式。",
                "资源管理和内存使用也需要考虑。",
                "监控和日志记录对于调试并发问题很重要。",
                "压力测试可以揭示系统的极限容量。"
            ]
            
            # 定义操作
            def operation_simple(thread_id):
                text = random.choice(test_texts)
                return ai_process_simple(text)
            
            def operation_complex(thread_id):
                text = random.choice(test_texts) * 3  # 更长的文本
                return ai_process_complex(text)
            
            def operation_batch(thread_id):
                batch_size = random.randint(2, 5)
                batch_texts = random.choices(test_texts, k=batch_size)
                return ai_batch_process(batch_texts)
            
            operations = [operation_simple, operation_complex, operation_batch]
            weights = [0.5, 0.3, 0.2]  # 50%简单, 30%复杂, 20%批量
            
            results = self._run_concurrent_operations(operations, weights, concurrency_level, total_operations=concurrency_level * 15)
            
            return results
            
        except Exception as e:
            print(f"    AI处理测试失败: {e}")
            return {
                'success_rate': 0,
                'avg_response_time_ms': 0,
                'throughput_ops_per_sec': 0,
                'error_rate': 1.0,
                'errors': [str(e)]
            }
    
    def _run_concurrent_requests(self, endpoints: List[Dict], concurrency_level: int, use_auth: bool = False) -> Dict:
        """运行并发HTTP请求测试"""
        import requests
        import threading
        from concurrent.futures import ThreadPoolExecutor, as_completed
        
        results = {
            'total_requests': 0,
            'successful_requests': 0,
            'failed_requests': 0,
            'response_times': [],
            'status_codes': defaultdict(int),
            'errors': [],
            'start_time': time.time(),
            'end_time': 0
        }
        
        def make_request(endpoint):
            try:
                url = f"{self.base_url}{endpoint['path']}"
                method = endpoint['method']
                
                start_time = time.time()
                
                if method == 'GET':
                    response = requests.get(url, timeout=10)
                elif method == 'POST':
                    data = endpoint.get('data', {})
                    response = requests.post(url, json=data, timeout=10)
                elif method == 'PUT':
                    data = endpoint.get('data', {})
                    response = requests.put(url, json=data, timeout=10)
                elif method == 'DELETE':
                    response = requests.delete(url, timeout=10)
                else:
                    response = requests.get(url, timeout=10)
                
                end_time = time.time()
                response_time = (end_time - start_time) * 1000  # 转换为毫秒
                
                results['response_times'].append(response_time)
                results['status_codes'][response.status_code] += 1
                
                if 200 <= response.status_code < 300:
                    results['successful_requests'] += 1
                else:
                    results['failed_requests'] += 1
                    results['errors'].append(f"{method} {url}: {response.status_code}")
                
                return response_time
                
            except requests.exceptions.Timeout:
                results['failed_requests'] += 1
                results['errors'].append(f"{method} {url}: 超时")
                return None
            except Exception as e:
                results['failed_requests'] += 1
                results['errors'].append(f"{method} {url}: {str(e)}")
                return None
        
        # 准备请求列表
        requests_list = []
        for _ in range(concurrency_level * 5):  # 每个并发级别发送5倍请求
            endpoint = random.choice(endpoints)
            requests_list.append(endpoint)
        
        results['total_requests'] = len(requests_list)
        
        # 使用线程池执行并发请求
        with ThreadPoolExecutor(max_workers=concurrency_level) as executor:
            futures = [executor.submit(make_request, req) for req in requests_list]
            
            for future in as_completed(futures):
                try:
                    future.result(timeout=15)
                except Exception as e:
                    results['failed_requests'] += 1
                    results['errors'].append(f"Future error: {str(e)}")
        
        results['end_time'] = time.time()
        results['duration'] = results['end_time'] - results['start_time']
        
        # 计算统计信息
        if results['response_times']:
            results['avg_response_time_ms'] = sum(results['response_times']) / len(results['response_times'])
            results['min_response_time_ms'] = min(results['response_times'])
            results['max_response_time_ms'] = max(results['response_times'])
            results['p50_response_time_ms'] = statistics.median(results['response_times'])
            results['p95_response_time_ms'] = sorted(results['response_times'])[int(len(results['response_times']) * 0.95)]
            results['p99_response_time_ms'] = sorted(results['response_times'])[int(len(results['response_times']) * 0.99)]
        else:
            results['avg_response_time_ms'] = 0
            results['min_response_time_ms'] = 0
            results['max_response_time_ms'] = 0
            results['p50_response_time_ms'] = 0
            results['p95_response_time_ms'] = 0
            results['p99_response_time_ms'] = 0
        
        results['success_rate'] = results['successful_requests'] / results['total_requests'] if results['total_requests'] > 0 else 0
        results['error_rate'] = results['failed_requests'] / results['total_requests'] if results['total_requests'] > 0 else 0
        results['throughput_requests_per_sec'] = results['total_requests'] / results['duration'] if results['duration'] > 0 else 0
        
        return results
    
    def _run_weighted_concurrent_requests(self, endpoints: List[Dict], concurrency_level: int, total_requests: int) -> Dict:
        """运行加权并发请求测试"""
        import requests
        from concurrent.futures import ThreadPoolExecutor, as_completed
        
        results = {
            'total_requests': total_requests,
            'successful_requests': 0,
            'failed_requests': 0,
            'response_times': [],
            'status_codes': defaultdict(int),
            'errors': [],
            'start_time': time.time(),
            'end_time': 0,
            'endpoint_stats': defaultdict(lambda: {'count': 0, 'success': 0, 'fail': 0, 'total_time': 0})
        }
        
        # 根据权重选择端点
        weights = [endpoint.get('weight', 1.0) for endpoint in endpoints]
        total_weight = sum(weights)
        normalized_weights = [w / total_weight for w in weights]
        
        # 生成请求列表
        requests_list = []
        for _ in range(total_requests):
            endpoint = random.choices(endpoints, weights=normalized_weights)[0]
            requests_list.append(endpoint)
        
        def make_request(endpoint):
            endpoint_key = f"{endpoint['method']} {endpoint['path']}"
            results['endpoint_stats'][endpoint_key]['count'] += 1
            
            try:
                url = f"{self.base_url}{endpoint['path']}"
                method = endpoint['method']
                
                start_time = time.time()
                
                if method == 'GET':
                    response = requests.get(url, timeout=10)
                elif method == 'POST':
                    data = endpoint.get('data', {})
                    response = requests.post(url, json=data, timeout=10)
                elif method == 'PUT':
                    data = endpoint.get('data', {})
                    response = requests.put(url, json=data, timeout=10)
                elif method == 'DELETE':
                    response = requests.delete(url, timeout=10)
                else:
                    response = requests.get(url, timeout=10)
                
                end_time = time.time()
                response_time = (end_time - start_time) * 1000
                
                results['response_times'].append(response_time)
                results['status_codes'][response.status_code] += 1
                results['endpoint_stats'][endpoint_key]['total_time'] += response_time
                
                if 200 <= response.status_code < 300:
                    results['successful_requests'] += 1
                    results['endpoint_stats'][endpoint_key]['success'] += 1
                else:
                    results['failed_requests'] += 1
                    results['endpoint_stats'][endpoint_key]['fail'] += 1
                    results['errors'].append(f"{method} {url}: {response.status_code}")
                
                return response_time
                
            except requests.exceptions.Timeout:
                results['failed_requests'] += 1
                results['endpoint_stats'][endpoint_key]['fail'] += 1
                results['errors'].append(f"{method} {url}: 超时")
                return None
            except Exception as e:
                results['failed_requests'] += 1
                results['endpoint_stats'][endpoint_key]['fail'] += 1
                results['errors'].append(f"{method} {url}: {str(e)}")
                return None
        
        # 使用线程池执行并发请求
        with ThreadPoolExecutor(max_workers=concurrency_level) as executor:
            futures = [executor.submit(make_request, req) for req in requests_list]
            
            for future in as_completed(futures):
                try:
                    future.result(timeout=15)
                except Exception as e:
                    results['failed_requests'] += 1
                    results['errors'].append(f"Future error: {str(e)}")
        
        results['end_time'] = time.time()
        results['duration'] = results['end_time'] - results['start_time']
        
        # 计算统计信息
        if results['response_times']:
            results['avg_response_time_ms'] = sum(results['response_times']) / len(results['response_times'])
            results['min_response_time_ms'] = min(results['response_times'])
            results['max_response_time_ms'] = max(results['response_times'])
            results['p50_response_time_ms'] = statistics.median(results['response_times'])
            results['p95_response_time_ms'] = sorted(results['response_times'])[int(len(results['response_times']) * 0.95)]
            results['p99_response_time_ms'] = sorted(results['response_times'])[int(len(results['response_times']) * 0.99)]
        else:
            results['avg_response_time_ms'] = 0
            results['min_response_time_ms'] = 0
            results['max_response_time_ms'] = 0
            results['p50_response_time_ms'] = 0
            results['p95_response_time_ms'] = 0
            results['p99_response_time_ms'] = 0
        
        # 计算端点统计
        for endpoint_key, stats in results['endpoint_stats'].items():
            if stats['count'] > 0:
                stats['avg_response_time_ms'] = stats['total_time'] / stats['count'] if stats['count'] > 0 else 0
                stats['success_rate'] = stats['success'] / stats['count'] if stats['count'] > 0 else 0
        
        results['success_rate'] = results['successful_requests'] / results['total_requests'] if results['total_requests'] > 0 else 0
        results['error_rate'] = results['failed_requests'] / results['total_requests'] if results['total_requests'] > 0 else 0
        results['throughput_requests_per_sec'] = results['total_requests'] / results['duration'] if results['duration'] > 0 else 0
        
        return results
    
    def _run_concurrent_operations(self, operations: List[Callable], weights: List[float], concurrency_level: int, total_operations: int) -> Dict:
        """运行并发操作测试"""
        from concurrent.futures import ThreadPoolExecutor, as_completed
        
        results = {
            'total_operations': total_operations,
            'successful_operations': 0,
            'failed_operations': 0,
            'response_times': [],
            'errors': [],
            'operation_stats': defaultdict(lambda: {'count': 0, 'success': 0, 'fail': 0, 'total_time': 0}),
            'start_time': time.time(),
            'end_time': 0
        }
        
        # 生成操作列表
        operation_list = []
        for _ in range(total_operations):
            operation = random.choices(operations, weights=weights)[0]
            operation_list.append(operation)
        
        def execute_operation(op_func, op_id):
            operation_name = op_func.__name__
            results['operation_stats'][operation_name]['count'] += 1
            
            try:
                start_time = time.time()
                result = op_func(op_id)
                end_time = time.time()
                response_time = (end_time - start_time) * 1000
                
                results['response_times'].append(response_time)
                results['successful_operations'] += 1
                results['operation_stats'][operation_name]['success'] += 1
                results['operation_stats'][operation_name]['total_time'] += response_time
                
                return response_time
                
            except Exception as e:
                results['failed_operations'] += 1
                results['operation_stats'][operation_name]['fail'] += 1
                results['errors'].append(f"{operation_name}: {str(e)}")
                return None
        
        # 使用线程池执行并发操作
        with ThreadPoolExecutor(max_workers=concurrency_level) as executor:
            futures = []
            for i, op_func in enumerate(operation_list):
                future = executor.submit(execute_operation, op_func, i)
                futures.append(future)
            
            for future in as_completed(futures):
                try:
                    future.result(timeout=30)
                except Exception as e:
                    results['failed_operations'] += 1
                    results['errors'].append(f"Future error: {str(e)}")
        
        results['end_time'] = time.time()
        results['duration'] = results['end_time'] - results['start_time']
        
        # 计算统计信息
        if results['response_times']:
            results['avg_response_time_ms'] = sum(results['response_times']) / len(results['response_times'])
            results['min_response_time_ms'] = min(results['response_times'])
            results['max_response_time_ms'] = max(results['response_times'])
            results['p50_response_time_ms'] = statistics.median(results['response_times'])
            results['p95_response_time_ms'] = sorted(results['response_times'])[int(len(results['response_times']) * 0.95)]
            results['p99_response_time_ms'] = sorted(results['response_times'])[int(len(results['response_times']) * 0.99)]
        else:
            results['avg_response_time_ms'] = 0
            results['min_response_time_ms'] = 0
            results['max_response_time_ms'] = 0
            results['p50_response_time_ms'] = 0
            results['p95_response_time_ms'] = 0
            results['p99_response_time_ms'] = 0
        
        # 计算操作统计
        for op_name, stats in results['operation_stats'].items():
            if stats['count'] > 0:
                stats['avg_response_time_ms'] = stats['total_time'] / stats['count'] if stats['count'] > 0 else 0
                stats['success_rate'] = stats['success'] / stats['count'] if stats['count'] > 0 else 0
        
        results['success_rate'] = results['successful_operations'] / results['total_operations'] if results['total_operations'] > 0 else 0
        results['error_rate'] = results['failed_operations'] / results['total_operations'] if results['total_operations'] > 0 else 0
        results['throughput_ops_per_sec'] = results['total_operations'] / results['duration'] if results['duration'] > 0 else 0
        
        return results
    
    def _summarize_level_results(self, *results_list) -> Dict:
        """汇总级别结果"""
        summary = {
            'total_requests': 0,
            'successful_requests': 0,
            'failed_requests': 0,
            'avg_response_time_ms': 0,
            'throughput_requests_per_sec': 0,
            'success_rate': 0,
            'error_rate': 0
        }
        
        valid_results = [r for r in results_list if r and 'total_requests' in r]
        
        if not valid_results:
            return summary
        
        for result in valid_results:
            summary['total_requests'] += result.get('total_requests', 0)
            summary['successful_requests'] += result.get('successful_requests', 0)
            summary['failed_requests'] += result.get('failed_requests', 0)
        
        # 计算加权平均响应时间
        total_weighted_time = 0
        total_requests_for_time = 0
        
        for result in valid_results:
            avg_time = result.get('avg_response_time_ms', 0)
            requests = result.get('total_requests', 0)
            if avg_time > 0 and requests > 0:
                total_weighted_time += avg_time * requests
                total_requests_for_time += requests
        
        if total_requests_for_time > 0:
            summary['avg_response_time_ms'] = total_weighted_time / total_requests_for_time
        
        # 计算总吞吐量
        total_duration = 0
        total_throughput = 0
        
        for result in valid_results:
            throughput = result.get('throughput_requests_per_sec', 0)
            if throughput > 0:
                total_throughput += throughput
        
        summary['throughput_requests_per_sec'] = total_throughput
        
        # 计算成功率
        if summary['total_requests'] > 0:
            summary['success_rate'] = summary['successful_requests'] / summary['total_requests']
            summary['error_rate'] = summary['failed_requests'] / summary['total_requests']
        
        return summary
    
    def _analyze_bottlenecks(self, concurrency_results: Dict) -> Dict:
        """分析并发性能瓶颈"""
        print("分析并发性能瓶颈...")
        
        bottlenecks = {
            'cpu_bound': False,
            'memory_bound': False,
            'io_bound': False,
            'network_bound': False,
            'database_bound': False,
            'api_bound': False,
            'bottleneck_points': [],
            'recommendations': []
        }
        
        # 分析每个并发级别的性能
        for level, results in concurrency_results.items():
            if not isinstance(level, int):
                continue
            
            summary = results.get('summary', {})
            avg_response_time = summary.get('avg_response_time_ms', 0)
            throughput = summary.get('throughput_requests_per_sec', 0)
            success_rate = summary.get('success_rate', 0)
            
            # 检测瓶颈点
            bottleneck_detected = False
            
            # 响应时间分析
            if avg_response_time > 1000:  # 超过1秒
                bottlenecks['api_bound'] = True
                bottlenecks['bottleneck_points'].append({
                    'concurrency_level': level,
                    'type': 'high_latency',
                    'metric': 'response_time',
                    'value': avg_response_time,
                    'threshold': 1000,
                    'description': f'并发级别 {level} 时平均响应时间过高: {avg_response_time:.1f}ms'
                })
                bottleneck_detected = True
            
            # 吞吐量分析
            if level > 1 and throughput < level * 10:  # 每个并发线程应至少处理10个请求/秒
                bottlenecks['io_bound'] = True
                bottlenecks['bottleneck_points'].append({
                    'concurrency_level': level,
                    'type': 'low_throughput',
                    'metric': 'throughput',
                    'value': throughput,
                    'threshold': level * 10,
                    'description': f'并发级别 {level} 时吞吐量过低: {throughput:.1f} 请求/秒'
                })
                bottleneck_detected = True
            
            # 成功率分析
            if success_rate < 0.95:  # 成功率低于95%
                bottlenecks['network_bound'] = True
                bottlenecks['bottleneck_points'].append({
                    'concurrency_level': level,
                    'type': 'low_success_rate',
                    'metric': 'success_rate',
                    'value': success_rate,
                    'threshold': 0.95,
                    'description': f'并发级别 {level} 时成功率过低: {success_rate:.2%}'
                })
                bottleneck_detected = True
            
            # 分析不同类型操作的性能
            for test_type, test_results in results.items():
                if test_type == 'summary':
                    continue
                
                if isinstance(test_results, dict) and 'avg_response_time_ms' in test_results:
                    test_avg_time = test_results['avg_response_time_ms']
                    test_success_rate = test_results.get('success_rate', 1.0)
                    
                    # 数据库操作瓶颈
                    if test_type == 'database_operations' and test_avg_time > 500:  # 超过500ms
                        bottlenecks['database_bound'] = True
                        bottlenecks['bottleneck_points'].append({
                            'concurrency_level': level,
                            'type': 'database_bottleneck',
                            'test_type': test_type,
                            'metric': 'response_time',
                            'value': test_avg_time,
                            'threshold': 500,
                            'description': f'并发级别 {level} 时数据库操作响应时间过高: {test_avg_time:.1f}ms'
                        })
                    
                    # AI处理瓶颈
                    if test_type == 'ai_processing' and test_avg_time > 1000:  # 超过1秒
                        bottlenecks['cpu_bound'] = True
                        bottlenecks['bottleneck_points'].append({
                            'concurrency_level': level,
                            'type': 'ai_processing_bottleneck',
                            'test_type': test_type,
                            'metric': 'response_time',
                            'value': test_avg_time,
                            'threshold': 1000,
                            'description': f'并发级别 {level} 时AI处理响应时间过高: {test_avg_time:.1f}ms'
                        })
        
        # 生成改进建议
        if bottlenecks['cpu_bound']:
            bottlenecks['recommendations'].append({
                'priority': 'high',
                'category': 'cpu',
                'description': 'CPU成为瓶颈，建议优化计算密集型操作',
                'suggestions': [
                    '使用异步处理减少CPU等待时间',
                    '优化算法复杂度',
                    '使用缓存减少重复计算',
                    '考虑使用更高效的库或框架'
                ]
            })
        
        if bottlenecks['memory_bound']:
            bottlenecks['recommendations'].append({
                'priority': 'high',
                'category': 'memory',
                'description': '内存成为瓶颈，建议优化内存使用',
                'suggestions': [
                    '使用内存池减少分配开销',
                    '及时释放不再使用的对象',
                    '使用生成器替代列表',
                    '优化数据结构减少内存占用'
                ]
            })
        
        if bottlenecks['io_bound']:
            bottlenecks['recommendations'].append({
                'priority': 'medium',
                'category': 'io',
                'description': 'IO成为瓶颈，建议优化IO操作',
                'suggestions': [
                    '使用异步IO操作',
                    '批量处理减少IO次数',
                    '使用缓存减少磁盘访问',
                    '优化数据库查询'
                ]
            })
        
        if bottlenecks['network_bound']:
            bottlenecks['recommendations'].append({
                'priority': 'medium',
                'category': 'network',
                'description': '网络成为瓶颈，建议优化网络通信',
                'suggestions': [
                    '使用连接池减少连接建立开销',
                    '压缩传输数据',
                    '使用更高效的序列化格式',
                    '优化API设计减少请求次数'
                ]
            })
        
        if bottlenecks['database_bound']:
            bottlenecks['recommendations'].append({
                'priority': 'high',
                'category': 'database',
                'description': '数据库成为瓶颈，建议优化数据库操作',
                'suggestions': [
                    '添加数据库索引',
                    '优化查询语句',
                    '使用数据库连接池',
                    '考虑读写分离',
                    '使用缓存减少数据库访问'
                ]
            })
        
        if bottlenecks['api_bound']:
            bottlenecks['recommendations'].append({
                'priority': 'high',
                'category': 'api',
                'description': 'API响应时间过长，建议优化API性能',
                'suggestions': [
                    '优化业务逻辑',
                    '减少不必要的计算',
                    '使用缓存',
                    '异步处理耗时操作',
                    '考虑API网关限流'
                ]
            })
        
        # 如果没有检测到瓶颈，添加一般性建议
        if not bottlenecks['bottleneck_points']:
            bottlenecks['recommendations'].append({
                'priority': 'low',
                'category': 'general',
                'description': '系统并发性能良好，建议持续监控',
                'suggestions': [
                    '定期进行性能测试',
                    '监控系统资源使用情况',
                    '设置性能告警阈值',
                    '制定容量规划'
                ]
            })
        
        return bottlenecks
    
    def _assess_scalability(self, concurrency_results: Dict) -> Dict:
        """评估系统扩展性"""
        print("评估系统扩展性...")
        
        scalability = {
            'linear_scalability': True,
            'scalability_factor': 0.0,
            'max_concurrent_users': 0,
            'recommended_concurrency': 0,
            'scalability_issues': [],
            'scalability_metrics': {}
        }
        
        # 提取性能数据
        levels = []
        throughputs = []
        response_times = []
        success_rates = []
        
        for level, results in sorted(concurrency_results.items()):
            if not isinstance(level, int):
                continue
            
            summary = results.get('summary', {})
            throughput = summary.get('throughput_requests_per_sec', 0)
            avg_response_time = summary.get('avg_response_time_ms', 0)
            success_rate = summary.get('success_rate', 0)
            
            levels.append(level)
            throughputs.append(throughput)
            response_times.append(avg_response_time)
            success_rates.append(success_rate)
        
        if len(levels) < 2:
            return scalability
        
        # 计算扩展性因子（吞吐量增长与并发级别增长的比例）
        scalability_factors = []
        for i in range(1, len(levels)):
            if levels[i-1] > 0 and throughputs[i-1] > 0:
                concurrency_growth = levels[i] / levels[i-1]
                throughput_growth = throughputs[i] / throughputs[i-1] if throughputs[i] > 0 else 0
                scalability_factor = throughput_growth / concurrency_growth if concurrency_growth > 0 else 0
                scalability_factors.append(scalability_factor)
        
        if scalability_factors:
            avg_scalability_factor = sum(scalability_factors) / len(scalability_factors)
            scalability['scalability_factor'] = avg_scalability_factor
            
            # 判断线性扩展性
            scalability['linear_scalability'] = avg_scalability_factor > 0.7  # 扩展因子大于0.7认为线性扩展良好
        
        # 分析响应时间增长
        response_time_growths = []
        for i in range(1, len(levels)):
            if response_times[i-1] > 0:
                growth = response_times[i] / response_times[i-1]
                response_time_growths.append(growth)
        
        # 分析成功率下降
        success_rate_drops = []
        for i in range(1, len(levels)):
            drop = success_rates[i-1] - success_rates[i]
            success_rate_drops.append(drop)
        
        # 检测扩展性问题
        for i in range(1, len(levels)):
            level = levels[i]
            
            # 响应时间显著增加
            if i < len(response_time_growths) and response_time_growths[i-1] > 2.0:  # 响应时间增加超过2倍
                scalability['scalability_issues'].append({
                    'concurrency_level': level,
                    'issue': 'response_time_degradation',
                    'severity': 'high',
                    'description': f'并发级别从 {levels[i-1]} 增加到 {level} 时，响应时间增长 {response_time_growths[i-1]:.1f}倍'
                })
            
            # 吞吐量增长不足
            if i < len(scalability_factors) and scalability_factors[i-1] < 0.5:  # 扩展因子小于0.5
                scalability['scalability_issues'].append({
                    'concurrency_level': level,
                    'issue': 'poor_throughput_scaling',
                    'severity': 'medium',
                    'description': f'并发级别从 {levels[i-1]} 增加到 {level} 时，吞吐量扩展因子仅为 {scalability_factors[i-1]:.2f}'
                })
            
            # 成功率显著下降
            if i < len(success_rate_drops) and success_rate_drops[i-1] > 0.1:  # 成功率下降超过10%
                scalability['scalability_issues'].append({
                    'concurrency_level': level,
                    'issue': 'success_rate_decline',
                    'severity': 'high',
                    'description': f'并发级别从 {levels[i-1]} 增加到 {level} 时，成功率下降 {success_rate_drops[i-1]:.1%}'
                })
        
        # 估算最大并发用户数（基于响应时间阈值）
        response_time_threshold = 2000  # 2秒响应时间阈值
        max_concurrent = levels[0]
        
        for i, response_time in enumerate(response_times):
            if response_time <= response_time_threshold:
                max_concurrent = levels[i]
            else:
                break
        
        scalability['max_concurrent_users'] = max_concurrent
        
        # 推荐并发级别（基于最佳性能点）
        if throughputs:
            # 找到吞吐量开始下降的点
            max_throughput_idx = throughputs.index(max(throughputs))
            recommended_level = levels[max_throughput_idx]
            
            # 如果响应时间在可接受范围内，使用该级别
            if response_times[max_throughput_idx] <= 1000:  # 1秒内
                scalability['recommended_concurrency'] = recommended_level
            else:
                # 否则找到响应时间可接受的最大并发级别
                for i, response_time in enumerate(response_times):
                    if response_time <= 1000:
                        scalability['recommended_concurrency'] = levels[i]
                    else:
                        break
        
        # 计算扩展性指标
        scalability['scalability_metrics'] = {
            'concurrency_levels': levels,
            'throughputs': throughputs,
            'response_times': response_times,
            'success_rates': success_rates,
            'scalability_factors': scalability_factors,
            'response_time_growths': response_time_growths,
            'success_rate_drops': success_rate_drops
        }
        
        return scalability
    
    def _generate_report(self, concurrency_results: Dict, bottleneck_analysis: Dict, scalability_assessment: Dict) -> Dict:
        """生成并发性能报告"""
        print("生成并发性能报告...")
        
        # 计算总体统计
        total_requests = 0
        total_success = 0
        total_failures = 0
        all_response_times = []
        
        for level, results in concurrency_results.items():
            if not isinstance(level, int):
                continue
            
            for test_type, test_results in results.items():
                if test_type == 'summary':
                    continue
                
                if isinstance(test_results, dict):
                    total_requests += test_results.get('total_requests', 0)
                    total_success += test_results.get('successful_requests', test_results.get('successful_operations', 0))
                    total_failures += test_results.get('failed_requests', test_results.get('failed_operations', 0))
                    
                    response_times = test_results.get('response_times', [])
                    all_response_times.extend(response_times)
        
        # 计算总体性能指标
        overall_success_rate = total_success / total_requests if total_requests > 0 else 0
        overall_error_rate = total_failures / total_requests if total_requests > 0 else 0
        
        if all_response_times:
            overall_avg_response_time = sum(all_response_times) / len(all_response_times)
            overall_min_response_time = min(all_response_times)
            overall_max_response_time = max(all_response_times)
            overall_p50_response_time = statistics.median(all_response_times)
            overall_p95_response_time = sorted(all_response_times)[int(len(all_response_times) * 0.95)]
            overall_p99_response_time = sorted(all_response_times)[int(len(all_response_times) * 0.99)]
        else:
            overall_avg_response_time = 0
            overall_min_response_time = 0
            overall_max_response_time = 0
            overall_p50_response_time = 0
            overall_p95_response_time = 0
            overall_p99_response_time = 0
        
        # 生成报告
        report = {
            'summary': {
                'total_requests': total_requests,
                'successful_requests': total_success,
                'failed_requests': total_failures,
                'success_rate': overall_success_rate,
                'error_rate': overall_error_rate,
                'avg_response_time_ms': overall_avg_response_time,
                'min_response_time_ms': overall_min_response_time,
                'max_response_time_ms': overall_max_response_time,
                'p50_response_time_ms': overall_p50_response_time,
                'p95_response_time_ms': overall_p95_response_time,
                'p99_response_time_ms': overall_p99_response_time,
                'tested_concurrency_levels': sorted([l for l in concurrency_results.keys() if isinstance(l, int)]),
                'bottlenecks_detected': len(bottleneck_analysis.get('bottleneck_points', [])) > 0,
                'scalability_assessment': '良好' if scalability_assessment.get('linear_scalability', False) else '需要改进'
            },
            'concurrency_results': concurrency_results,
            'bottleneck_analysis': bottleneck_analysis,
            'scalability_assessment': scalability_assessment,
            'recommendations': self._generate_recommendations(bottleneck_analysis, scalability_assessment)
        }
        
        return report
    
    def _generate_recommendations(self, bottleneck_analysis: Dict, scalability_assessment: Dict) -> List[Dict]:
        """生成改进建议"""
        recommendations = []
        
        # 添加瓶颈分析建议
        for rec in bottleneck_analysis.get('recommendations', []):
            recommendations.append({
                'category': rec['category'],
                'priority': rec['priority'],
                'description': rec['description'],
                'suggestions': rec['suggestions']
            })
        
        # 添加扩展性建议
        if not scalability_assessment.get('linear_scalability', False):
            recommendations.append({
                'category': 'scalability',
                'priority': 'high',
                'description': '系统扩展性不足，需要优化',
                'suggestions': [
                    '优化资源锁竞争',
                    '使用无锁数据结构',
                    '优化数据库连接池',
                    '考虑水平扩展',
                    '使用负载均衡'
                ]
            })
        
        if scalability_assessment.get('scalability_issues', []):
            for issue in scalability_assessment['scalability_issues']:
                if issue['issue'] == 'response_time_degradation':
                    recommendations.append({
                        'category': 'performance',
                        'priority': issue['severity'],
                        'description': issue['description'],
                        'suggestions': [
                            '优化慢查询',
                            '增加缓存',
                            '使用异步处理',
                            '优化算法复杂度'
                        ]
                    })
                elif issue['issue'] == 'poor_throughput_scaling':
                    recommendations.append({
                        'category': 'throughput',
                        'priority': issue['severity'],
                        'description': issue['description'],
                        'suggestions': [
                            '优化IO操作',
                            '使用批处理',
                            '增加并发处理能力',
                            '优化资源分配'
                        ]
                    })
                elif issue['issue'] == 'success_rate_decline':
                    recommendations.append({
                        'category': 'reliability',
                        'priority': issue['severity'],
                        'description': issue['description'],
                        'suggestions': [
                            '增加错误重试机制',
                            '优化资源管理',
                            '实施熔断机制',
                            '增加系统监控'
                        ]
                    })
        
        # 添加通用建议
        recommendations.append({
            'category': 'monitoring',
            'priority': 'medium',
            'description': '持续监控和优化',
            'suggestions': [
                '建立性能监控系统',
                '设置性能告警阈值',
                '定期进行压力测试',
                '建立性能基线',
                '实施容量规划'
            ]
        })
        
        return recommendations
    
    def save_report(self, report: Dict, output_dir: str = None):
        """保存报告到文件"""
        if output_dir is None:
            output_dir = self.project_path / '.codeartsdoer' / 'specs' / 'audit-system-comprehensive-analysis' / 'reports'
        
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # 保存JSON报告
        json_path = output_dir / 'concurrency_analysis_report.json'
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        
        # 保存Markdown报告
        md_path = output_dir / 'concurrency_analysis_report.md'
        self._generate_markdown_report(report, md_path)
        
        print(f"报告已保存到: {json_path}")
        print(f"报告已保存到: {md_path}")
        
        return str(json_path), str(md_path)
    
    def _generate_markdown_report(self, report: Dict, output_path: Path):
        """生成Markdown格式报告"""
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("# 并发性能分析报告\n\n")
            
            # 摘要
            f.write("## 摘要\n\n")
            summary = report['summary']
            f.write(f"- **总请求数**: {summary['total_requests']}\n")
            f.write(f"- **成功请求数**: {summary['successful_requests']}\n")
            f.write(f"- **失败请求数**: {summary['failed_requests']}\n")
            f.write(f"- **成功率**: {summary['success_rate']:.2%}\n")
            f.write(f"- **错误率**: {summary['error_rate']:.2%}\n")
            f.write(f"- **平均响应时间**: {summary['avg_response_time_ms']:.1f}ms\n")
            f.write(f"- **P95响应时间**: {summary['p95_response_time_ms']:.1f}ms\n")
            f.write(f"- **P99响应时间**: {summary['p99_response_time_ms']:.1f}ms\n")
            f.write(f"- **测试的并发级别**: {', '.join(map(str, summary['tested_concurrency_levels']))}\n")
            f.write(f"- **瓶颈检测**: {'是' if summary['bottlenecks_detected'] else '否'}\n")
            f.write(f"- **扩展性评估**: {summary['scalability_assessment']}\n\n")
            
            # 并发级别性能
            f.write("## 并发级别性能\n\n")
            f.write("| 并发级别 | 吞吐量(请求/秒) | 平均响应时间(ms) | 成功率 | 错误率 |\n")
            f.write("|----------|-----------------|------------------|--------|--------|\n")
            
            for level in sorted(report['concurrency_results'].keys()):
                if not isinstance(level, int):
                    continue
                
                results = report['concurrency_results'][level]
                summary = results.get('summary', {})
                
                throughput = summary.get('throughput_requests_per_sec', 0)
                avg_response_time = summary.get('avg_response_time_ms', 0)
                success_rate = summary.get('success_rate', 0)
                error_rate = summary.get('error_rate', 0)
                
                f.write(f"| {level} | {throughput:.1f} | {avg_response_time:.1f} | {success_rate:.2%} | {error_rate:.2%} |\n")
            f.write("\n")
            
            # 瓶颈分析
            f.write("## 瓶颈分析\n\n")
            bottlenecks = report['bottleneck_analysis']
            
            if bottlenecks['bottleneck_points']:
                f.write("### 检测到的瓶颈点\n\n")
                for point in bottlenecks['bottleneck_points']:
                    f.write(f"- **{point['type']}**: {point['description']}\n")
                f.write("\n")
                
                f.write("### 瓶颈类型\n\n")
                bottleneck_types = []
                if bottlenecks['cpu_bound']:
                    bottleneck_types.append("CPU瓶颈")
                if bottlenecks['memory_bound']:
                    bottleneck_types.append("内存瓶颈")
                if bottlenecks['io_bound']:
                    bottleneck_types.append("IO瓶颈")
                if bottlenecks['network_bound']:
                    bottleneck_types.append("网络瓶颈")
                if bottlenecks['database_bound']:
                    bottleneck_types.append("数据库瓶颈")
                if bottlenecks['api_bound']:
                    bottleneck_types.append("API瓶颈")
                
                if bottleneck_types:
                    f.write(", ".join(bottleneck_types) + "\n\n")
                else:
                    f.write("未检测到明显瓶颈\n\n")
            else:
                f.write("未检测到明显性能瓶颈\n\n")
            
            # 扩展性评估
            f.write("## 扩展性评估\n\n")
            scalability = report['scalability_assessment']
            
            f.write(f"- **线性扩展性**: {'良好' if scalability['linear_scalability'] else '需要改进'}\n")
            f.write(f"- **扩展因子**: {scalability['scalability_factor']:.2f}\n")
            f.write(f"- **最大并发用户数**: {scalability['max_concurrent_users']}\n")
            f.write(f"- **推荐并发级别**: {scalability['recommended_concurrency']}\n\n")
            
            if scalability['scalability_issues']:
                f.write("### 扩展性问题\n\n")
                for issue in scalability['scalability_issues']:
                    f.write(f"- **{issue['issue']}** (严重度: {issue['severity']}): {issue['description']}\n")
                f.write("\n")
            
            # 改进建议
            f.write("## 改进建议\n\n")
            recommendations = report['recommendations']
            
            # 按优先级分组
            high_priority = [r for r in recommendations if r['priority'] == 'high']
            medium_priority = [r for r in recommendations if r['priority'] == 'medium']
            low_priority = [r for r in recommendations if r['priority'] == 'low']
            
            if high_priority:
                f.write("### 高优先级建议\n\n")
                for rec in high_priority:
                    f.write(f"**{rec['category']}**: {rec['description']}\n")
                    f.write("建议措施:\n")
                    for suggestion in rec['suggestions']:
                        f.write(f"- {suggestion}\n")
                    f.write("\n")
            
            if medium_priority:
                f.write("### 中优先级建议\n\n")
                for rec in medium_priority:
                    f.write(f"**{rec['category']}**: {rec['description']}\n")
                    f.write("建议措施:\n")
                    for suggestion in rec['suggestions']:
                        f.write(f"- {suggestion}\n")
                    f.write("\n")
            
            if low_priority:
                f.write("### 低优先级建议\n\n")
                for rec in low_priority:
                    f.write(f"**{rec['category']}**: {rec['description']}\n")
                    f.write("建议措施:\n")
                    for suggestion in rec['suggestions']:
                        f.write(f"- {suggestion}\n")
                    f.write("\n")
            
            # 详细测试结果
            f.write("## 详细测试结果\n\n")
            f.write("### 简单端点测试\n\n")
            self._write_test_results(f, report, 'simple_endpoints')
            
            f.write("### 复杂端点测试\n\n")
            self._write_test_results(f, report, 'complex_endpoints')
            
            f.write("### 混合工作负载测试\n\n")
            self._write_test_results(f, report, 'mixed_workload')
            
            f.write("### 数据库操作测试\n\n")
            self._write_test_results(f, report, 'database_operations')
            
            f.write("### AI处理测试\n\n")
            self._write_test_results(f, report, 'ai_processing')
            
            # 结论
            f.write("## 结论\n\n")
            if summary['bottlenecks_detected']:
                f.write("系统存在性能瓶颈，需要优化。建议优先处理高优先级改进建议。\n")
            else:
                f.write("系统并发性能良好，未检测到明显瓶颈。\n")
            
            if scalability['linear_scalability']:
                f.write("系统具有良好的线性扩展性。\n")
            else:
                f.write("系统扩展性需要改进，建议优化资源竞争和锁机制。\n")
            
            f.write(f"\n推荐的最大并发用户数: **{scalability['max_concurrent_users']}**\n")
            f.write(f"推荐的并发级别: **{scalability['recommended_concurrency']}**\n")
    
    def _write_test_results(self, f, report: Dict, test_type: str):
        """写入测试结果到Markdown文件"""
        f.write("| 并发级别 | 总请求数 | 成功数 | 失败数 | 成功率 | 平均响应时间(ms) | 吞吐量(请求/秒) |\n")
        f.write("|----------|----------|--------|--------|--------|------------------|-----------------|\n")
        
        for level in sorted(report['concurrency_results'].keys()):
            if not isinstance(level, int):
                continue
            
            results = report['concurrency_results'][level]
            test_results = results.get(test_type, {})
            
            if test_results:
                total = test_results.get('total_requests', test_results.get('total_operations', 0))
                success = test_results.get('successful_requests', test_results.get('successful_operations', 0))
                fail = test_results.get('failed_requests', test_results.get('failed_operations', 0))
                success_rate = success / total if total > 0 else 0
                avg_time = test_results.get('avg_response_time_ms', 0)
                throughput = test_results.get('throughput_requests_per_sec', test_results.get('throughput_ops_per_sec', 0))
                
                f.write(f"| {level} | {total} | {success} | {fail} | {success_rate:.2%} | {avg_time:.1f} | {throughput:.1f} |\n")
        
        f.write("\n")

def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='并发性能分析器')
    parser.add_argument('--project-path', type=str, default='.', 
                       help='项目路径 (默认: 当前目录)')
    parser.add_argument('--output-dir', type=str, 
                       help='输出目录 (默认: .codeartsdoer/specs/audit-system-comprehensive-analysis/reports)')
    parser.add_argument('--base-url', type=str, default='http://localhost:4080',
                       help='API基础URL (默认: http://localhost:4080)')
    parser.add_argument('--max-concurrency', type=int, default=100,
                       help='最大并发级别 (默认: 100)')
    
    args = parser.parse_args()
    
    analyzer = ConcurrencyAnalyzer(args.project_path, args.base_url)
    report = analyzer.analyze()
    
    # 输出摘要
    print("\n" + "="*50)
    print("并发性能分析完成")
    print("="*50)
    
    summary = report['summary']
    print(f"总请求数: {summary['total_requests']}")
    print(f"成功率: {summary['success_rate']:.2%}")
    print(f"平均响应时间: {summary['avg_response_time_ms']:.1f}ms")
    print(f"P95响应时间: {summary['p95_response_time_ms']:.1f}ms")
    print(f"P99响应时间: {summary['p99_response_time_ms']:.1f}ms")
    
    bottlenecks = report['bottleneck_analysis']
    if bottlenecks['bottleneck_points']:
        print(f"检测到瓶颈: {len(bottlenecks['bottleneck_points'])} 个")
    else:
        print("未检测到明显瓶颈")
    
    scalability = report['scalability_assessment']
    print(f"扩展性评估: {'良好' if scalability['linear_scalability'] else '需要改进'}")
    print(f"最大并发用户数: {scalability['max_concurrent_users']}")
    print(f"推荐并发级别: {scalability['recommended_concurrency']}")
    
    # 保存报告
    json_path, md_path = analyzer.save_report(report, args.output_dir)
    
    print(f"\n详细报告已保存:")
    print(f"  JSON格式: {json_path}")
    print(f"  Markdown格式: {md_path}")

if __name__ == '__main__':
    main()