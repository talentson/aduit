#!/usr/bin/env python3
"""
资源消耗分析器
- 使用psutil监控资源
- 计算使用曲线
- 检测GPU使用
"""

import os
import time
import json
import psutil
import threading
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Tuple, Optional
from collections import defaultdict
from datetime import datetime, timedelta
import signal
import platform

class ResourceAnalyzer:
    """资源消耗分析器"""
    
    def __init__(self, project_path: str, duration: int = 60, interval: float = 1.0):
        self.project_path = Path(project_path)
        self.duration = duration  # 监控时长（秒）
        self.interval = interval  # 采样间隔（秒）
        self.monitoring = False
        self.metrics = []
        self.server_process = None
        self.test_scenarios = []
        
    def analyze(self) -> Dict:
        """执行资源消耗分析"""
        print("开始资源消耗分析...")
        
        # 1. 启动资源监控
        if not self._check_psutil_installed():
            print("警告: psutil未安装，尝试安装...")
            self._install_psutil()
        
        # 2. 定义测试场景
        self._define_test_scenarios()
        
        # 3. 执行典型操作负载
        results = self._execute_test_scenarios()
        
        # 4. 记录资源使用曲线
        resource_data = self._monitor_resources()
        
        # 5. 计算平均和峰值使用量
        stats = self._calculate_resource_stats(resource_data)
        
        # 6. 检测GPU使用情况（如可用）
        gpu_info = self._detect_gpu_usage()
        
        # 7. 输出资源消耗报告
        report = self._generate_report(stats, gpu_info, results)
        
        return report
    
    def _check_psutil_installed(self) -> bool:
        """检查psutil是否已安装"""
        try:
            import psutil
            return True
        except ImportError:
            return False
    
    def _install_psutil(self):
        """安装psutil"""
        try:
            print("正在安装psutil...")
            subprocess.run([sys.executable, '-m', 'pip', 'install', 'psutil'], 
                         check=True, capture_output=True, text=True)
            print("psutil安装成功")
            import psutil  # 重新导入
        except subprocess.CalledProcessError as e:
            print(f"警告: psutil安装失败: {e}")
            print("请手动安装: pip install psutil")
            sys.exit(1)
    
    def _define_test_scenarios(self):
        """定义测试场景"""
        print("定义测试场景...")
        
        # 基于项目类型的测试场景
        self.test_scenarios = [
            {
                'name': '空闲状态',
                'description': '系统空闲时的资源使用',
                'duration': 10,
                'operations': []
            },
            {
                'name': 'API请求',
                'description': '模拟API请求负载',
                'duration': 30,
                'operations': [
                    self._simulate_api_requests,
                    self._simulate_database_queries,
                    self._simulate_file_operations
                ]
            },
            {
                'name': 'AI处理',
                'description': '模拟AI模型推理',
                'duration': 30,
                'operations': [
                    self._simulate_ai_processing,
                    self._simulate_vector_search,
                    self._simulate_text_processing
                ]
            },
            {
                'name': '混合负载',
                'description': '混合工作负载',
                'duration': 30,
                'operations': [
                    self._simulate_api_requests,
                    self._simulate_ai_processing,
                    self._simulate_database_queries,
                    self._simulate_file_operations
                ]
            },
            {
                'name': '峰值负载',
                'description': '高并发请求',
                'duration': 20,
                'operations': [
                    self._simulate_high_concurrency,
                    self._simulate_memory_intensive_operations,
                    self._simulate_cpu_intensive_operations
                ]
            }
        ]
    
    def _simulate_api_requests(self):
        """模拟API请求"""
        print("  模拟API请求...")
        # 模拟HTTP请求
        import requests
        try:
            # 尝试访问本地服务
            urls = [
                'http://localhost:4080/health',
                'http://localhost:4080/docs',
                'http://localhost:4081/health'
            ]
            for url in urls:
                try:
                    response = requests.get(url, timeout=2)
                    if response.status_code == 200:
                        print(f"    成功访问 {url}")
                except:
                    pass
        except ImportError:
            # 如果没有requests，模拟CPU工作
            for _ in range(1000000):
                _ = 2 ** 10
    
    def _simulate_database_queries(self):
        """模拟数据库查询"""
        print("  模拟数据库查询...")
        # 模拟数据库操作
        import sqlite3
        import tempfile
        
        try:
            # 创建临时数据库
            with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as tmp:
                db_path = tmp.name
            
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            
            # 创建测试表
            cursor.execute('''
                CREATE TABLE test_data (
                    id INTEGER PRIMARY KEY,
                    name TEXT,
                    value REAL,
                    timestamp DATETIME
                )
            ''')
            
            # 插入测试数据
            for i in range(1000):
                cursor.execute(
                    'INSERT INTO test_data (name, value, timestamp) VALUES (?, ?, ?)',
                    (f'item_{i}', i * 1.5, datetime.now().isoformat())
                )
            
            # 执行查询
            for _ in range(100):
                cursor.execute('SELECT * FROM test_data WHERE value > ? ORDER BY value DESC LIMIT 10', (500,))
                cursor.fetchall()
                
                cursor.execute('SELECT COUNT(*), AVG(value), MAX(value), MIN(value) FROM test_data')
                cursor.fetchall()
            
            conn.commit()
            conn.close()
            
            # 清理
            os.unlink(db_path)
            
        except Exception as e:
            print(f"    数据库模拟失败: {e}")
            # 回退到CPU模拟
            for _ in range(500000):
                _ = 3 ** 8
    
    def _simulate_file_operations(self):
        """模拟文件操作"""
        print("  模拟文件操作...")
        import tempfile
        import hashlib
        
        try:
            # 创建临时文件并读写
            with tempfile.NamedTemporaryFile(mode='w+', delete=False) as tmp:
                tmp_path = tmp.name
                
                # 写入数据
                for i in range(1000):
                    tmp.write(f"Line {i}: " + "x" * 100 + "\n")
                
                tmp.flush()
                
                # 读取数据
                with open(tmp_path, 'r') as f:
                    content = f.read()
                
                # 计算哈希
                hash_obj = hashlib.md5(content.encode())
                _ = hash_obj.hexdigest()
            
            # 清理
            os.unlink(tmp_path)
            
        except Exception as e:
            print(f"    文件操作模拟失败: {e}")
            # 回退到内存操作
            data = ["x" * 1000 for _ in range(1000)]
            _ = "".join(data)
    
    def _simulate_ai_processing(self):
        """模拟AI处理"""
        print("  模拟AI处理...")
        try:
            # 模拟神经网络计算
            import numpy as np
            
            # 创建随机数据
            data = np.random.randn(1000, 100)
            weights = np.random.randn(100, 50)
            
            # 模拟矩阵乘法（类似神经网络前向传播）
            for _ in range(10):
                result = np.dot(data, weights)
                result = np.tanh(result)  # 激活函数
                result = np.dot(result, np.random.randn(50, 10))
                result = np.softmax(result, axis=1)
            
            print(f"    AI处理完成，结果形状: {result.shape}")
            
        except ImportError:
            print("    numpy未安装，使用简单计算模拟")
            # 回退到CPU密集型计算
            for _ in range(2000000):
                _ = sum(i ** 2 for i in range(1000))
    
    def _simulate_vector_search(self):
        """模拟向量搜索"""
        print("  模拟向量搜索...")
        try:
            import numpy as np
            
            # 创建向量数据库模拟
            num_vectors = 10000
            vector_dim = 768  # 典型BERT向量维度
            
            # 生成随机向量
            vectors = np.random.randn(num_vectors, vector_dim).astype(np.float32)
            
            # 归一化
            norms = np.linalg.norm(vectors, axis=1, keepdims=True)
            vectors = vectors / norms
            
            # 生成查询向量
            query = np.random.randn(vector_dim).astype(np.float32)
            query = query / np.linalg.norm(query)
            
            # 计算相似度（余弦相似度）
            similarities = np.dot(vectors, query)
            
            # 找到最相似的10个向量
            top_k = 10
            top_indices = np.argsort(similarities)[-top_k:][::-1]
            
            print(f"    向量搜索完成，找到 {top_k} 个最相似向量")
            
        except ImportError:
            print("    numpy未安装，使用简单搜索模拟")
            # 回退到简单搜索
            data = [i ** 0.5 for i in range(100000)]
            query = 500
            closest = min(data, key=lambda x: abs(x - query))
    
    def _simulate_text_processing(self):
        """模拟文本处理"""
        print("  模拟文本处理...")
        import re
        import random
        import string
        
        # 生成随机文本
        text = ''.join(random.choices(string.ascii_letters + string.digits + ' ', k=10000))
        
        # 文本处理操作
        operations = [
            lambda t: t.lower(),
            lambda t: t.upper(),
            lambda t: re.sub(r'\s+', ' ', t),
            lambda t: re.findall(r'\b\w+\b', t),
            lambda t: len(t.split()),
            lambda t: sum(1 for c in t if c.isalpha()),
            lambda t: ''.join(sorted(t)),
            lambda t: t.replace('a', 'A').replace('e', 'E').replace('i', 'I').replace('o', 'O').replace('u', 'U')
        ]
        
        # 执行处理操作
        for i, op in enumerate(operations):
            result = op(text)
            if i == 0:
                text = result  # 更新文本用于后续操作
        
        print("    文本处理完成")
    
    def _simulate_high_concurrency(self):
        """模拟高并发"""
        print("  模拟高并发...")
        import threading
        import queue
        
        def worker(q, results, worker_id):
            """工作线程"""
            try:
                # 模拟工作负载
                total = 0
                for i in range(10000):
                    total += i ** 0.5
                results[worker_id] = total
                q.task_done()
            except Exception as e:
                results[worker_id] = str(e)
                q.task_done()
        
        # 创建线程池
        num_threads = 20
        q = queue.Queue()
        results = {}
        threads = []
        
        for i in range(num_threads):
            t = threading.Thread(target=worker, args=(q, results, i))
            t.daemon = True
            threads.append(t)
            q.put(i)
        
        # 启动所有线程
        for t in threads:
            t.start()
        
        # 等待所有任务完成
        q.join()
        
        print(f"    高并发模拟完成，{num_threads}个线程")
    
    def _simulate_memory_intensive_operations(self):
        """模拟内存密集型操作"""
        print("  模拟内存密集型操作...")
        
        # 创建大对象
        large_list = []
        for i in range(100000):
            large_list.append({
                'id': i,
                'data': 'x' * 100,
                'value': i * 1.5,
                'timestamp': datetime.now().isoformat()
            })
        
        # 操作大对象
        filtered = [item for item in large_list if item['value'] > 50000]
        sorted_list = sorted(large_list, key=lambda x: x['value'], reverse=True)
        
        # 清理
        del large_list
        del filtered
        del sorted_list
        
        print("    内存密集型操作完成")
    
    def _simulate_cpu_intensive_operations(self):
        """模拟CPU密集型操作"""
        print("  模拟CPU密集型操作...")
        
        # 计算密集型任务
        def is_prime(n):
            if n < 2:
                return False
            for i in range(2, int(n ** 0.5) + 1):
                if n % i == 0:
                    return False
            return True
        
        # 查找质数
        primes = []
        for i in range(2, 10000):
            if is_prime(i):
                primes.append(i)
        
        # 排序和搜索
        sorted_primes = sorted(primes)
        binary_search_count = 0
        for target in [2, 9973, 5000, 7919]:
            low, high = 0, len(sorted_primes) - 1
            while low <= high:
                mid = (low + high) // 2
                if sorted_primes[mid] == target:
                    binary_search_count += 1
                    break
                elif sorted_primes[mid] < target:
                    low = mid + 1
                else:
                    high = mid - 1
        
        print(f"    CPU密集型操作完成，找到 {len(primes)} 个质数")
    
    def _execute_test_scenarios(self) -> List[Dict]:
        """执行测试场景"""
        print("执行测试场景...")
        
        results = []
        
        for scenario in self.test_scenarios:
            print(f"\n执行场景: {scenario['name']}")
            print(f"描述: {scenario['description']}")
            print(f"时长: {scenario['duration']}秒")
            
            # 开始监控
            monitor_thread = threading.Thread(target=self._monitor_scenario, 
                                            args=(scenario['duration'], scenario['name']))
            monitor_thread.daemon = True
            monitor_thread.start()
            
            # 执行操作
            start_time = time.time()
            
            for operation in scenario['operations']:
                try:
                    operation()
                except Exception as e:
                    print(f"  操作执行失败: {e}")
            
            # 等待监控完成
            monitor_thread.join(timeout=scenario['duration'] + 5)
            
            elapsed = time.time() - start_time
            
            # 收集该场景的指标
            scenario_metrics = [m for m in self.metrics if m.get('scenario') == scenario['name']]
            
            if scenario_metrics:
                # 计算场景统计
                cpu_usage = [m['cpu_percent'] for m in scenario_metrics]
                memory_usage = [m['memory_mb'] for m in scenario_metrics]
                
                scenario_result = {
                    'name': scenario['name'],
                    'duration': elapsed,
                    'expected_duration': scenario['duration'],
                    'cpu_avg': sum(cpu_usage) / len(cpu_usage) if cpu_usage else 0,
                    'cpu_max': max(cpu_usage) if cpu_usage else 0,
                    'memory_avg': sum(memory_usage) / len(memory_usage) if memory_usage else 0,
                    'memory_max': max(memory_usage) if memory_usage else 0,
                    'metric_count': len(scenario_metrics),
                    'operations': [op.__name__ for op in scenario['operations']]
                }
                
                results.append(scenario_result)
                print(f"  完成，CPU平均使用率: {scenario_result['cpu_avg']:.1f}%，内存峰值: {scenario_result['memory_max']:.1f}MB")
            else:
                print(f"  完成，但未收集到指标")
        
        return results
    
    def _monitor_scenario(self, duration: int, scenario_name: str):
        """监控单个场景的资源使用"""
        start_time = time.time()
        
        while time.time() - start_time < duration:
            try:
                metrics = self._collect_resource_metrics()
                metrics['scenario'] = scenario_name
                metrics['timestamp'] = time.time()
                self.metrics.append(metrics)
            except Exception as e:
                print(f"  监控错误: {e}")
            
            time.sleep(self.interval)
    
    def _collect_resource_metrics(self) -> Dict:
        """收集资源指标"""
        try:
            # CPU使用率
            cpu_percent = psutil.cpu_percent(interval=0.1)
            
            # 内存使用
            memory = psutil.virtual_memory()
            memory_mb = memory.used / (1024 * 1024)  # 转换为MB
            
            # 磁盘IO
            disk_io = psutil.disk_io_counters()
            disk_read_mb = disk_io.read_bytes / (1024 * 1024) if disk_io else 0
            disk_write_mb = disk_io.write_bytes / (1024 * 1024) if disk_io else 0
            
            # 网络IO
            net_io = psutil.net_io_counters()
            net_sent_mb = net_io.bytes_sent / (1024 * 1024) if net_io else 0
            net_recv_mb = net_io.bytes_recv / (1024 * 1024) if net_io else 0
            
            # 进程信息（如果可能）
            process = None
            process_cpu = 0
            process_memory_mb = 0
            process_threads = 0
            
            try:
                # 尝试找到Python进程
                for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
                    try:
                        cmdline = proc.info['cmdline']
                        if cmdline and 'python' in ' '.join(cmdline).lower() and 'audit' in ' '.join(cmdline).lower():
                            process = proc
                            break
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        continue
                
                if process:
                    with process.oneshot():
                        process_cpu = process.cpu_percent()
                        process_memory = process.memory_info()
                        process_memory_mb = process_memory.rss / (1024 * 1024)
                        process_threads = process.num_threads()
            except:
                pass
            
            return {
                'cpu_percent': cpu_percent,
                'memory_mb': memory_mb,
                'memory_percent': memory.percent,
                'disk_read_mb': disk_read_mb,
                'disk_write_mb': disk_write_mb,
                'net_sent_mb': net_sent_mb,
                'net_recv_mb': net_recv_mb,
                'process_cpu': process_cpu,
                'process_memory_mb': process_memory_mb,
                'process_threads': process_threads
            }
            
        except Exception as e:
            print(f"收集资源指标错误: {e}")
            return {
                'cpu_percent': 0,
                'memory_mb': 0,
                'memory_percent': 0,
                'disk_read_mb': 0,
                'disk_write_mb': 0,
                'net_sent_mb': 0,
                'net_recv_mb': 0,
                'process_cpu': 0,
                'process_memory_mb': 0,
                'process_threads': 0
            }
    
    def _monitor_resources(self) -> List[Dict]:
        """监控资源使用曲线"""
        print("监控资源使用曲线...")
        
        # 如果已经有指标数据，直接返回
        if self.metrics:
            return self.metrics
        
        # 否则进行基础监控
        print("进行基础资源监控...")
        metrics = []
        start_time = time.time()
        
        while time.time() - start_time < self.duration:
            try:
                metric = self._collect_resource_metrics()
                metric['timestamp'] = time.time()
                metrics.append(metric)
            except Exception as e:
                print(f"监控错误: {e}")
            
            time.sleep(self.interval)
        
        return metrics
    
    def _calculate_resource_stats(self, resource_data: List[Dict]) -> Dict:
        """计算资源统计信息"""
        print("计算资源统计信息...")
        
        if not resource_data:
            return {
                'cpu': {'avg': 0, 'max': 0, 'min': 0, 'std': 0},
                'memory': {'avg_mb': 0, 'max_mb': 0, 'min_mb': 0, 'std_mb': 0},
                'disk': {'read_avg_mb': 0, 'write_avg_mb': 0, 'total_mb': 0},
                'network': {'sent_avg_mb': 0, 'recv_avg_mb': 0, 'total_mb': 0},
                'process': {'cpu_avg': 0, 'memory_avg_mb': 0, 'threads_avg': 0}
            }
        
        # CPU统计
        cpu_values = [m['cpu_percent'] for m in resource_data]
        cpu_avg = sum(cpu_values) / len(cpu_values)
        cpu_max = max(cpu_values)
        cpu_min = min(cpu_values)
        cpu_std = (sum((x - cpu_avg) ** 2 for x in cpu_values) / len(cpu_values)) ** 0.5
        
        # 内存统计
        memory_values = [m['memory_mb'] for m in resource_data]
        memory_avg = sum(memory_values) / len(memory_values)
        memory_max = max(memory_values)
        memory_min = min(memory_values)
        memory_std = (sum((x - memory_avg) ** 2 for x in memory_values) / len(memory_values)) ** 0.5
        
        # 磁盘统计
        disk_read_values = [m['disk_read_mb'] for m in resource_data]
        disk_write_values = [m['disk_write_mb'] for m in resource_data]
        disk_read_avg = sum(disk_read_values) / len(disk_read_values) if disk_read_values else 0
        disk_write_avg = sum(disk_write_values) / len(disk_write_values) if disk_write_values else 0
        disk_total = sum(disk_read_values) + sum(disk_write_values)
        
        # 网络统计
        net_sent_values = [m['net_sent_mb'] for m in resource_data]
        net_recv_values = [m['net_recv_mb'] for m in resource_data]
        net_sent_avg = sum(net_sent_values) / len(net_sent_values) if net_sent_values else 0
        net_recv_avg = sum(net_recv_values) / len(net_recv_values) if net_recv_values else 0
        net_total = sum(net_sent_values) + sum(net_recv_values)
        
        # 进程统计
        process_cpu_values = [m['process_cpu'] for m in resource_data if m['process_cpu'] > 0]
        process_memory_values = [m['process_memory_mb'] for m in resource_data if m['process_memory_mb'] > 0]
        process_threads_values = [m['process_threads'] for m in resource_data if m['process_threads'] > 0]
        
        process_cpu_avg = sum(process_cpu_values) / len(process_cpu_values) if process_cpu_values else 0
        process_memory_avg = sum(process_memory_values) / len(process_memory_values) if process_memory_values else 0
        process_threads_avg = sum(process_threads_values) / len(process_threads_values) if process_threads_values else 0
        
        return {
            'cpu': {
                'avg': round(cpu_avg, 2),
                'max': round(cpu_max, 2),
                'min': round(cpu_min, 2),
                'std': round(cpu_std, 2),
                'unit': 'percent'
            },
            'memory': {
                'avg_mb': round(memory_avg, 2),
                'max_mb': round(memory_max, 2),
                'min_mb': round(memory_min, 2),
                'std_mb': round(memory_std, 2),
                'unit': 'MB'
            },
            'disk': {
                'read_avg_mb': round(disk_read_avg, 2),
                'write_avg_mb': round(disk_write_avg, 2),
                'total_mb': round(disk_total, 2),
                'unit': 'MB'
            },
            'network': {
                'sent_avg_mb': round(net_sent_avg, 2),
                'recv_avg_mb': round(net_recv_avg, 2),
                'total_mb': round(net_total, 2),
                'unit': 'MB'
            },
            'process': {
                'cpu_avg': round(process_cpu_avg, 2),
                'memory_avg_mb': round(process_memory_avg, 2),
                'threads_avg': round(process_threads_avg, 2),
                'unit_cpu': 'percent',
                'unit_memory': 'MB'
            }
        }
    
    def _detect_gpu_usage(self) -> Dict:
        """检测GPU使用情况"""
        print("检测GPU使用情况...")
        
        gpu_info = {
            'available': False,
            'type': 'unknown',
            'memory_total_mb': 0,
            'memory_used_mb': 0,
            'memory_free_mb': 0,
            'utilization': 0,
            'temperature': 0
        }
        
        try:
            # 尝试检测NVIDIA GPU
            try:
                import pynvml
                pynvml.nvmlInit()
                
                device_count = pynvml.nvmlDeviceGetCount()
                if device_count > 0:
                    gpu_info['available'] = True
                    gpu_info['type'] = 'nvidia'
                    gpu_info['device_count'] = device_count
                    
                    devices = []
                    for i in range(device_count):
                        handle = pynvml.nvmlDeviceGetHandleByIndex(i)
                        name = pynvml.nvmlDeviceGetName(handle)
                        memory_info = pynvml.nvmlDeviceGetMemoryInfo(handle)
                        utilization = pynvml.nvmlDeviceGetUtilizationRates(handle)
                        
                        try:
                            temperature = pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU)
                        except:
                            temperature = 0
                        
                        devices.append({
                            'index': i,
                            'name': name.decode('utf-8') if isinstance(name, bytes) else name,
                            'memory_total_mb': memory_info.total / (1024 * 1024),
                            'memory_used_mb': memory_info.used / (1024 * 1024),
                            'memory_free_mb': memory_info.free / (1024 * 1024),
                            'gpu_utilization': utilization.gpu,
                            'memory_utilization': utilization.memory,
                            'temperature': temperature
                        })
                    
                    gpu_info['devices'] = devices
                    
                    # 计算总体统计
                    if devices:
                        gpu_info['memory_total_mb'] = sum(d['memory_total_mb'] for d in devices)
                        gpu_info['memory_used_mb'] = sum(d['memory_used_mb'] for d in devices)
                        gpu_info['memory_free_mb'] = sum(d['memory_free_mb'] for d in devices)
                        gpu_info['utilization'] = sum(d['gpu_utilization'] for d in devices) / len(devices)
                        gpu_info['temperature'] = sum(d['temperature'] for d in devices) / len(devices)
                
                pynvml.nvmlShutdown()
                return gpu_info
                
            except ImportError:
                pass
            
            # 尝试检测AMD GPU
            try:
                import pyamdgpuinfo
                if pyamdgpuinfo.detect_gpus() > 0:
                    gpu_info['available'] = True
                    gpu_info['type'] = 'amd'
                    # AMD GPU信息获取较复杂，这里简化处理
            except ImportError:
                pass
            
            # 尝试使用通用方法
            try:
                import subprocess
                # 尝试使用nvidia-smi
                result = subprocess.run(['nvidia-smi', '--query-gpu=memory.total,memory.used,memory.free,utilization.gpu,temperature.gpu', '--format=csv,noheader,nounits'], 
                                      capture_output=True, text=True)
                if result.returncode == 0:
                    gpu_info['available'] = True
                    gpu_info['type'] = 'nvidia'
                    # 解析输出
                    lines = result.stdout.strip().split('\n')
                    if lines and lines[0]:
                        values = lines[0].split(',')
                        if len(values) >= 5:
                            gpu_info['memory_total_mb'] = float(values[0])
                            gpu_info['memory_used_mb'] = float(values[1])
                            gpu_info['memory_free_mb'] = float(values[2])
                            gpu_info['utilization'] = float(values[3])
                            gpu_info['temperature'] = float(values[4])
            except:
                pass
            
        except Exception as e:
            print(f"GPU检测失败: {e}")
        
        return gpu_info
    
    def _generate_report(self, stats: Dict, gpu_info: Dict, scenario_results: List[Dict]) -> Dict:
        """生成分析报告"""
        print("生成资源消耗报告...")
        
        # 系统信息
        system_info = {
            'platform': platform.platform(),
            'processor': platform.processor(),
            'cpu_count': psutil.cpu_count(),
            'cpu_freq': psutil.cpu_freq().current if psutil.cpu_freq() else 0,
            'total_memory_mb': psutil.virtual_memory().total / (1024 * 1024),
            'total_disk_gb': psutil.disk_usage('/').total / (1024 * 1024 * 1024) if hasattr(psutil, 'disk_usage') else 0
        }
        
        # 资源使用评估
        cpu_usage = stats['cpu']['avg']
        memory_usage = stats['memory']['avg_mb']
        total_memory = system_info['total_memory_mb']
        memory_percentage = (memory_usage / total_memory * 100) if total_memory > 0 else 0
        
        # 性能评估
        performance_assessment = "良好"
        issues = []
        
        if cpu_usage > 80:
            performance_assessment = "需要优化"
            issues.append(f"CPU使用率过高: {cpu_usage:.1f}%")
        elif cpu_usage > 60:
            performance_assessment = "注意"
            issues.append(f"CPU使用率偏高: {cpu_usage:.1f}%")
        
        if memory_percentage > 80:
            performance_assessment = "需要优化"
            issues.append(f"内存使用率过高: {memory_percentage:.1f}%")
        elif memory_percentage > 60:
            performance_assessment = "注意"
            issues.append(f"内存使用率偏高: {memory_percentage:.1f}%")
        
        if gpu_info['available'] and gpu_info['utilization'] > 80:
            performance_assessment = "需要优化"
            issues.append(f"GPU使用率过高: {gpu_info['utilization']:.1f}%")
        
        # 场景性能分析
        scenario_analysis = []
        for result in scenario_results:
            scenario_analysis.append({
                'name': result['name'],
                'duration_seconds': round(result['duration'], 2),
                'cpu_avg_percent': round(result['cpu_avg'], 2),
                'cpu_max_percent': round(result['cpu_max'], 2),
                'memory_avg_mb': round(result['memory_avg'], 2),
                'memory_max_mb': round(result['memory_max'], 2),
                'performance': '良好' if result['cpu_avg'] < 60 and result['memory_avg'] < total_memory * 0.6 else '需要关注'
            })
        
        report = {
            'summary': {
                'monitoring_duration_seconds': self.duration,
                'sampling_interval_seconds': self.interval,
                'total_samples': len(self.metrics),
                'performance_assessment': performance_assessment,
                'issues': issues,
                'system_info': system_info
            },
            'resource_statistics': stats,
            'gpu_information': gpu_info,
            'scenario_analysis': scenario_analysis,
            'resource_usage_trend': {
                'cpu_trend': [m['cpu_percent'] for m in self.metrics][:100],  # 只取前100个点
                'memory_trend': [m['memory_mb'] for m in self.metrics][:100],
                'timestamps': [m['timestamp'] for m in self.metrics][:100]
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
        json_path = output_dir / 'resource_analysis_report.json'
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        
        # 保存Markdown报告
        md_path = output_dir / 'resource_analysis_report.md'
        self._generate_markdown_report(report, md_path)
        
        # 保存原始数据CSV
        csv_path = output_dir / 'resource_metrics.csv'
        self._generate_csv_report(csv_path)
        
        print(f"报告已保存到: {json_path}")
        print(f"报告已保存到: {md_path}")
        print(f"原始数据已保存到: {csv_path}")
        
        return str(json_path), str(md_path), str(csv_path)
    
    def _generate_markdown_report(self, report: Dict, output_path: Path):
        """生成Markdown格式报告"""
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("# 资源消耗分析报告\n\n")
            
            # 摘要
            f.write("## 摘要\n\n")
            f.write(f"- **监控时长**: {report['summary']['monitoring_duration_seconds']}秒\n")
            f.write(f"- **采样间隔**: {report['summary']['sampling_interval_seconds']}秒\n")
            f.write(f"- **总样本数**: {report['summary']['total_samples']}\n")
            f.write(f"- **性能评估**: {report['summary']['performance_assessment']}\n")
            
            if report['summary']['issues']:
                f.write("- **发现的问题**:\n")
                for issue in report['summary']['issues']:
                    f.write(f"  - {issue}\n")
            f.write("\n")
            
            # 系统信息
            f.write("## 系统信息\n\n")
            f.write(f"- **平台**: {report['summary']['system_info']['platform']}\n")
            f.write(f"- **处理器**: {report['summary']['system_info']['processor']}\n")
            f.write(f"- **CPU核心数**: {report['summary']['system_info']['cpu_count']}\n")
            f.write(f"- **CPU频率**: {report['summary']['system_info']['cpu_freq']:.1f}MHz\n")
            f.write(f"- **总内存**: {report['summary']['system_info']['total_memory_mb']:.1f}MB\n")
            f.write(f"- **总磁盘**: {report['summary']['system_info']['total_disk_gb']:.1f}GB\n\n")
            
            # CPU统计
            f.write("## CPU使用情况\n\n")
            cpu = report['resource_statistics']['cpu']
            f.write(f"- **平均使用率**: {cpu['avg']}%\n")
            f.write(f"- **峰值使用率**: {cpu['max']}%\n")
            f.write(f"- **最低使用率**: {cpu['min']}%\n")
            f.write(f"- **标准差**: {cpu['std']}%\n\n")
            
            # 内存统计
            f.write("## 内存使用情况\n\n")
            memory = report['resource_statistics']['memory']
            total_memory = report['summary']['system_info']['total_memory_mb']
            memory_percentage = (memory['avg_mb'] / total_memory * 100) if total_memory > 0 else 0
            f.write(f"- **平均使用**: {memory['avg_mb']:.1f}MB ({memory_percentage:.1f}%)\n")
            f.write(f"- **峰值使用**: {memory['max_mb']:.1f}MB\n")
            f.write(f"- **最低使用**: {memory['min_mb']:.1f}MB\n")
            f.write(f"- **标准差**: {memory['std_mb']:.1f}MB\n\n")
            
            # 磁盘IO
            f.write("## 磁盘IO\n\n")
            disk = report['resource_statistics']['disk']
            f.write(f"- **平均读取速度**: {disk['read_avg_mb']:.2f}MB/s\n")
            f.write(f"- **平均写入速度**: {disk['write_avg_mb']:.2f}MB/s\n")
            f.write(f"- **总数据量**: {disk['total_mb']:.2f}MB\n\n")
            
            # 网络IO
            f.write("## 网络IO\n\n")
            network = report['resource_statistics']['network']
            f.write(f"- **平均发送速度**: {network['sent_avg_mb']:.2f}MB/s\n")
            f.write(f"- **平均接收速度**: {network['recv_avg_mb']:.2f}MB/s\n")
            f.write(f"- **总数据量**: {network['total_mb']:.2f}MB\n\n")
            
            # 进程统计
            f.write("## 进程资源使用\n\n")
            process = report['resource_statistics']['process']
            f.write(f"- **进程CPU平均使用率**: {process['cpu_avg']}%\n")
            f.write(f"- **进程内存平均使用**: {process['memory_avg_mb']:.1f}MB\n")
            f.write(f"- **进程平均线程数**: {process['threads_avg']:.1f}\n\n")
            
            # GPU信息
            if report['gpu_information']['available']:
                f.write("## GPU使用情况\n\n")
                gpu = report['gpu_information']
                f.write(f"- **GPU类型**: {gpu['type']}\n")
                f.write(f"- **GPU数量**: {gpu.get('device_count', 1)}\n")
                f.write(f"- **总显存**: {gpu['memory_total_mb']:.1f}MB\n")
                f.write(f"- **已用显存**: {gpu['memory_used_mb']:.1f}MB\n")
                f.write(f"- **可用显存**: {gpu['memory_free_mb']:.1f}MB\n")
                f.write(f"- **GPU利用率**: {gpu['utilization']:.1f}%\n")
                f.write(f"- **GPU温度**: {gpu['temperature']:.1f}°C\n\n")
                
                if 'devices' in gpu:
                    f.write("### 各GPU设备详情\n\n")
                    f.write("| 设备 | 名称 | 总显存 | 已用显存 | 可用显存 | GPU利用率 | 内存利用率 | 温度 |\n")
                    f.write("|------|------|--------|----------|----------|-----------|------------|------|\n")
                    for device in gpu['devices']:
                        f.write(f"| {device['index']} | {device['name']} | {device['memory_total_mb']:.1f}MB | {device['memory_used_mb']:.1f}MB | {device['memory_free_mb']:.1f}MB | {device['gpu_utilization']}% | {device['memory_utilization']}% | {device['temperature']}°C |\n")
                    f.write("\n")
            else:
                f.write("## GPU使用情况\n\n")
                f.write("未检测到GPU或GPU信息不可用\n\n")
            
            # 场景分析
            if report['scenario_analysis']:
                f.write("## 场景性能分析\n\n")
                f.write("| 场景 | 时长(秒) | CPU平均(%) | CPU峰值(%) | 内存平均(MB) | 内存峰值(MB) | 性能评估 |\n")
                f.write("|------|-----------|------------|------------|--------------|--------------|----------|\n")
                for scenario in report['scenario_analysis']:
                    f.write(f"| {scenario['name']} | {scenario['duration_seconds']} | {scenario['cpu_avg_percent']} | {scenario['cpu_max_percent']} | {scenario['memory_avg_mb']:.1f} | {scenario['memory_max_mb']:.1f} | {scenario['performance']} |\n")
                f.write("\n")
            
            # 改进建议
            f.write("## 改进建议\n\n")
            
            if report['summary']['performance_assessment'] == '需要优化':
                f.write("⚠️ **发现资源使用问题，需要优化**\n\n")
                
                for issue in report['summary']['issues']:
                    if 'CPU' in issue:
                        f.write("### CPU优化建议\n\n")
                        f.write("1. **代码优化**:\n")
                        f.write("   - 使用更高效的算法\n")
                        f.write("   - 减少循环嵌套\n")
                        f.write("   - 使用向量化操作\n")
                        f.write("   - 避免重复计算\n\n")
                        
                        f.write("2. **并发优化**:\n")
                        f.write("   - 使用异步IO\n")
                        f.write("   - 使用线程池/进程池\n")
                        f.write("   - 合理设置并发数\n\n")
                        
                        f.write("3. **缓存优化**:\n")
                        f.write("   - 缓存计算结果\n")
                        f.write("   - 使用内存缓存\n")
                        f.write("   - 实现查询缓存\n\n")
                    
                    elif '内存' in issue:
                        f.write("### 内存优化建议\n\n")
                        f.write("1. **内存管理**:\n")
                        f.write("   - 及时释放不再使用的对象\n")
                        f.write("   - 使用生成器替代列表\n")
                        f.write("   - 避免内存泄漏\n\n")
                        
                        f.write("2. **数据结构优化**:\n")
                        f.write("   - 使用更紧凑的数据结构\n")
                        f.write("   - 使用数组替代列表\n")
                        f.write("   - 使用内存视图\n\n")
                        
                        f.write("3. **缓存策略**:\n")
                        f.write("   - 使用LRU缓存\n")
                        f.write("   - 设置合理的缓存大小\n")
                        f.write("   - 定期清理缓存\n\n")
                    
                    elif 'GPU' in issue:
                        f.write("### GPU优化建议\n\n")
                        f.write("1. **批处理**:\n")
                        f.write("   - 合并小批量请求\n")
                        f.write("   - 使用更大的批处理大小\n\n")
                        
                        f.write("2. **模型优化**:\n")
                        f.write("   - 使用量化模型\n")
                        f.write("   - 使用模型剪枝\n")
                        f.write("   - 使用知识蒸馏\n\n")
                        
                        f.write("3. **内存优化**:\n")
                        f.write("   - 使用混合精度训练\n")
                        f.write("   - 使用梯度检查点\n")
                        f.write("   - 使用模型并行\n\n")
            
            elif report['summary']['performance_assessment'] == '注意':
                f.write("⚠️ **资源使用偏高，建议关注**\n\n")
                f.write("当前资源使用在可接受范围内，但接近阈值。建议：\n")
                f.write("1. 监控资源使用趋势\n")
                f.write("2. 优化高资源消耗的操作\n")
                f.write("3. 考虑水平扩展\n")
            else:
                f.write("✅ **资源使用良好**\n\n")
                f.write("当前资源使用在合理范围内。\n")
            
            f.write("\n### 通用优化建议\n\n")
            f.write("1. **监控告警**:\n")
            f.write("   - 设置资源使用告警阈值\n")
            f.write("   - 监控关键指标趋势\n")
            f.write("   - 定期进行性能测试\n\n")
            
            f.write("2. **容量规划**:\n")
            f.write("   - 根据业务增长规划资源\n")
            f.write("   - 设置自动扩缩容\n")
            f.write("   - 预留足够的缓冲资源\n\n")
            
            f.write("3. **性能测试**:\n")
            f.write("   - 定期进行压力测试\n")
            f.write("   - 模拟真实用户场景\n")
            f.write("   - 测试系统极限容量\n")
    
    def _generate_csv_report(self, output_path: Path):
        """生成CSV格式的原始数据报告"""
        import csv
        
        with open(output_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['timestamp', 'scenario', 'cpu_percent', 'memory_mb', 'memory_percent', 
                           'disk_read_mb', 'disk_write_mb', 'net_sent_mb', 'net_recv_mb',
                           'process_cpu', 'process_memory_mb', 'process_threads'])
            
            for metric in self.metrics:
                writer.writerow([
                    metric.get('timestamp', 0),
                    metric.get('scenario', 'baseline'),
                    metric.get('cpu_percent', 0),
                    metric.get('memory_mb', 0),
                    metric.get('memory_percent', 0),
                    metric.get('disk_read_mb', 0),
                    metric.get('disk_write_mb', 0),
                    metric.get('net_sent_mb', 0),
                    metric.get('net_recv_mb', 0),
                    metric.get('process_cpu', 0),
                    metric.get('process_memory_mb', 0),
                    metric.get('process_threads', 0)
                ])

def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description='资源消耗分析器')
    parser.add_argument('--project-path', type=str, default='.', 
                       help='项目路径 (默认: 当前目录)')
    parser.add_argument('--output-dir', type=str, 
                       help='输出目录 (默认: .codeartsdoer/specs/audit-system-comprehensive-analysis/reports)')
    parser.add_argument('--duration', type=int, default=60,
                       help='监控时长(秒) (默认: 60)')
    parser.add_argument('--interval', type=float, default=1.0,
                       help='采样间隔(秒) (默认: 1.0)')
    
    args = parser.parse_args()
    
    analyzer = ResourceAnalyzer(args.project_path, args.duration, args.interval)
    report = analyzer.analyze()
    
    # 输出摘要
    print("\n" + "="*50)
    print("资源消耗分析完成")
    print("="*50)
    print(f"监控时长: {report['summary']['monitoring_duration_seconds']}秒")
    print(f"采样间隔: {report['summary']['sampling_interval_seconds']}秒")
    print(f"总样本数: {report['summary']['total_samples']}")
    print(f"性能评估: {report['summary']['performance_assessment']}")
    
    if report['summary']['issues']:
        print("发现的问题:")
        for issue in report['summary']['issues']:
            print(f"  - {issue}")
    
    # 输出资源统计
    print("\n资源统计:")
    cpu = report['resource_statistics']['cpu']
    memory = report['resource_statistics']['memory']
    print(f"  CPU平均使用率: {cpu['avg']}% (峰值: {cpu['max']}%)")
    print(f"  内存平均使用: {memory['avg_mb']:.1f}MB (峰值: {memory['max_mb']:.1f}MB)")
    
    if report['gpu_information']['available']:
        gpu = report['gpu_information']
        print(f"  GPU利用率: {gpu['utilization']:.1f}%")
        print(f"  GPU显存使用: {gpu['memory_used_mb']:.1f}MB / {gpu['memory_total_mb']:.1f}MB")
    
    # 输出场景分析
    if report['scenario_analysis']:
        print("\n场景性能分析:")
        for scenario in report['scenario_analysis']:
            print(f"  {scenario['name']}: CPU平均{scenario['cpu_avg_percent']}%, 内存平均{scenario['memory_avg_mb']:.1f}MB")
    
    # 保存报告
    json_path, md_path, csv_path = analyzer.save_report(report, args.output_dir)
    
    print(f"\n详细报告已保存:")
    print(f"  JSON格式: {json_path}")
    print(f"  Markdown格式: {md_path}")
    print(f"  CSV格式: {csv_path}")

if __name__ == '__main__':
    main()