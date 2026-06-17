#!/usr/bin/env python3
"""
代码安全扫描器
- 扫描代码中的安全漏洞
- 检查常见安全反模式
- 识别敏感信息泄露
"""

import os
import re
import json
import ast
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Tuple, Optional, Any, Set
from collections import defaultdict
import hashlib
import base64
from datetime import datetime

class CodeSecurityScanner:
    """代码安全扫描器"""
    
    def __init__(self, project_path: str):
        self.project_path = Path(project_path)
        self.security_issues = []
        self.sensitive_data = []
        self.hardcoded_secrets = []
        self.insecure_functions = []
        self.sql_injections = []
        self.xss_vulnerabilities = []
        self.path_traversals = []
        self.command_injections = []
        self.file_issues = []
        
    def analyze(self) -> Dict:
        """执行代码安全分析"""
        print("开始代码安全扫描...")
        
        # 1. 扫描Python文件
        print("扫描Python文件...")
        python_files = self._find_python_files()
        for file_path in python_files:
            self._analyze_python_file(file_path)
        
        # 2. 扫描配置文件
        print("扫描配置文件...")
        config_files = self._find_config_files()
        for file_path in config_files:
            self._analyze_config_file(file_path)
        
        # 3. 扫描前端文件
        print("扫描前端文件...")
        frontend_files = self._find_frontend_files()
        for file_path in frontend_files:
            self._analyze_frontend_file(file_path)
        
        # 4. 扫描敏感文件
        print("扫描敏感文件...")
        self._scan_sensitive_files()
        
        # 5. 检查文件权限
        print("检查文件权限...")
        self._check_file_permissions()
        
        # 6. 生成安全报告
        report = self._generate_report()
        
        return report
    
    def _find_python_files(self) -> List[Path]:
        """查找Python文件"""
        python_files = []
        
        for root, dirs, files in os.walk(self.project_path):
            # 排除某些目录
            if any(exclude in root for exclude in ['venv', '.venv', 'env', '.env', '__pycache__', '.git', '.idea', '.vscode', 'node_modules', 'dist', 'build', 'tests', 'test']):
                continue
            
            for file in files:
                if file.endswith('.py'):
                    python_files.append(Path(root) / file)
        
        return python_files
    
    def _find_config_files(self) -> List[Path]:
        """查找配置文件"""
        config_files = []
        config_patterns = [
            '*.yml', '*.yaml', '*.json', '*.toml', '*.ini', '*.cfg', '*.conf',
            '.env', '.env.*', 'config.*', 'settings.*', 'configuration.*'
        ]
        
        for root, dirs, files in os.walk(self.project_path):
            # 排除某些目录
            if any(exclude in root for exclude in ['venv', '.venv', 'env', '.env', '__pycache__', '.git', '.idea', '.vscode', 'node_modules', 'dist', 'build']):
                continue
            
            for file in files:
                file_lower = file.lower()
                if any(file_lower.endswith(pattern.lstrip('*')) for pattern in config_patterns):
                    config_files.append(Path(root) / file)
                elif file.startswith('.env') or file.startswith('config') or file.startswith('settings'):
                    config_files.append(Path(root) / file)
        
        return config_files
    
    def _find_frontend_files(self) -> List[Path]:
        """查找前端文件"""
        frontend_files = []
        frontend_patterns = [
            '*.html', '*.htm', '*.js', '*.jsx', '*.ts', '*.tsx', '*.vue',
            '*.css', '*.scss', '*.sass', '*.less'
        ]
        
        for root, dirs, files in os.walk(self.project_path):
            # 排除某些目录
            if any(exclude in root for exclude in ['venv', '.venv', 'env', '.env', '__pycache__', '.git', '.idea', '.vscode', 'node_modules', 'dist', 'build']):
                continue
            
            for file in files:
                if any(file.endswith(pattern.lstrip('*')) for pattern in frontend_patterns):
                    frontend_files.append(Path(root) / file)
        
        return frontend_files
    
    def _analyze_python_file(self, file_path: Path):
        """分析Python文件"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # 解析AST
            try:
                tree = ast.parse(content)
                self._analyze_python_ast(tree, file_path, content)
            except SyntaxError as e:
                print(f"  语法错误在 {file_path}: {e}")
                # 即使有语法错误，也进行简单的文本分析
                pass
            
            # 文本分析
            self._analyze_python_text(content, file_path)
            
        except Exception as e:
            print(f"  分析Python文件 {file_path} 时出错: {e}")
    
    def _analyze_python_ast(self, tree: ast.AST, file_path: Path, content: str):
        """分析Python AST"""
        # 检查危险函数调用
        dangerous_functions = {
            'eval': '代码执行漏洞',
            'exec': '代码执行漏洞',
            'compile': '代码执行漏洞',
            '__import__': '动态导入漏洞',
            'os.system': '命令注入漏洞',
            'os.popen': '命令注入漏洞',
            'subprocess.call': '命令注入漏洞',
            'subprocess.Popen': '命令注入漏洞',
            'pickle.loads': '反序列化漏洞',
            'pickle.load': '反序列化漏洞',
            'marshal.loads': '反序列化漏洞',
            'marshal.load': '反序列化漏洞',
            'yaml.load': '反序列化漏洞',
            'yaml.load_all': '反序列化漏洞',
            'json.loads': '潜在反序列化漏洞（如果使用object_hook）',
            'sqlite3.connect': 'SQL注入漏洞（如果使用用户输入）',
            'flask.render_template_string': '模板注入漏洞',
            'django.template.Template': '模板注入漏洞',
            'jinja2.Template': '模板注入漏洞'
        }
        
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                # 获取函数名
                func_name = ''
                if isinstance(node.func, ast.Name):
                    func_name = node.func.id
                elif isinstance(node.func, ast.Attribute):
                    func_name = f"{self._get_attr_chain(node.func)}"
                
                # 检查危险函数
                for dangerous_func, description in dangerous_functions.items():
                    if dangerous_func in func_name:
                        # 获取行号
                        line_no = node.lineno
                        line_content = content.split('\n')[line_no-1] if line_no <= len(content.split('\n')) else ''
                        
                        self.insecure_functions.append({
                            'file': str(file_path),
                            'line': line_no,
                            'function': func_name,
                            'description': description,
                            'severity': 'high' if '执行' in description or '注入' in description else 'medium',
                            'code_snippet': line_content.strip()[:100]
                        })
                
                # 检查SQL注入
                if 'execute' in func_name or 'executemany' in func_name:
                    # 检查参数中是否有字符串格式化
                    for arg in node.args:
                        if isinstance(arg, ast.BinOp) and isinstance(arg.op, ast.Mod):
                            # 字符串格式化操作
                            line_no = node.lineno
                            line_content = content.split('\n')[line_no-1] if line_no <= len(content.split('\n')) else ''
                            
                            self.sql_injections.append({
                                'file': str(file_path),
                                'line': line_no,
                                'description': '潜在的SQL注入漏洞（使用字符串格式化）',
                                'severity': 'high',
                                'code_snippet': line_content.strip()[:100]
                            })
                        elif isinstance(arg, ast.JoinedStr):
                            # f-string
                            line_no = node.lineno
                            line_content = content.split('\n')[line_no-1] if line_no <= len(content.split('\n')) else ''
                            
                            self.sql_injections.append({
                                'file': str(file_path),
                                'line': line_no,
                                'description': '潜在的SQL注入漏洞（使用f-string）',
                                'severity': 'high',
                                'code_snippet': line_content.strip()[:100]
                            })
        
        # 检查硬编码密钥
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        var_name = target.id.lower()
                        # 检查变量名是否包含敏感关键词
                        sensitive_keywords = ['key', 'secret', 'password', 'token', 'api_key', 'apikey', 
                                            'auth', 'credential', 'private', 'cert', 'pem', 'jwt']
                        
                        if any(keyword in var_name for keyword in sensitive_keywords):
                            if isinstance(node.value, ast.Str):
                                value = node.value.s
                                if len(value) > 5:  # 避免误报短字符串
                                    line_no = node.lineno
                                    line_content = content.split('\n')[line_no-1] if line_no <= len(content.split('\n')) else ''
                                    
                                    self.hardcoded_secrets.append({
                                        'file': str(file_path),
                                        'line': line_no,
                                        'variable': target.id,
                                        'value_preview': value[:20] + '...' if len(value) > 20 else value,
                                        'description': '硬编码的敏感信息',
                                        'severity': 'high',
                                        'code_snippet': line_content.strip()[:100]
                                    })
    
    def _get_attr_chain(self, node: ast.Attribute) -> str:
        """获取属性链"""
        if isinstance(node.value, ast.Name):
            return f"{node.value.id}.{node.attr}"
        elif isinstance(node.value, ast.Attribute):
            return f"{self._get_attr_chain(node.value)}.{node.attr}"
        else:
            return node.attr
    
    def _analyze_python_text(self, content: str, file_path: Path):
        """分析Python文本内容"""
        lines = content.split('\n')
        
        for i, line in enumerate(lines):
            line_no = i + 1
            line_lower = line.lower()
            
            # 检查硬编码密码
            password_patterns = [
                r'password\s*=\s*[\'"][^\'"]+[\'"]',
                r'passwd\s*=\s*[\'"][^\'"]+[\'"]',
                r'pwd\s*=\s*[\'"][^\'"]+[\'"]',
                r'secret\s*=\s*[\'"][^\'"]+[\'"]',
                r'api[_-]?key\s*=\s*[\'"][^\'"]+[\'"]',
                r'token\s*=\s*[\'"][^\'"]+[\'"]',
                r'jwt[_-]?secret\s*=\s*[\'"][^\'"]+[\'"]',
                r'private[_-]?key\s*=\s*[\'"][^\'"]+[\'"]'
            ]
            
            for pattern in password_patterns:
                if re.search(pattern, line_lower):
                    self.hardcoded_secrets.append({
                        'file': str(file_path),
                        'line': line_no,
                        'variable': '未知',
                        'value_preview': '...',
                        'description': '硬编码的密码或密钥',
                        'severity': 'high',
                        'code_snippet': line.strip()[:100]
                    })
                    break
            
            # 检查调试代码
            debug_patterns = [
                r'print\s*\([^)]*password[^)]*\)',
                r'print\s*\([^)]*secret[^)]*\)',
                r'print\s*\([^)]*key[^)]*\)',
                r'debug\s*=\s*True',
                r'debug\s*:\s*True',
                r'logging\.(debug|info)\([^)]*password[^)]*\)',
                r'logging\.(debug|info)\([^)]*secret[^)]*\)'
            ]
            
            for pattern in debug_patterns:
                if re.search(pattern, line_lower):
                    self.security_issues.append({
                        'file': str(file_path),
                        'line': line_no,
                        'type': 'debug_code',
                        'description': '调试代码中可能包含敏感信息',
                        'severity': 'medium',
                        'code_snippet': line.strip()[:100]
                    })
                    break
            
            # 检查不安全的反序列化
            if 'pickle.load' in line or 'pickle.loads' in line:
                if 'unsafe' not in line_lower and 'allow_pickle' not in line_lower:
                    self.security_issues.append({
                        'file': str(file_path),
                        'line': line_no,
                        'type': 'insecure_deserialization',
                        'description': '不安全的反序列化操作',
                        'severity': 'high',
                        'code_snippet': line.strip()[:100]
                    })
            
            # 检查不安全的随机数
            if 'random.random()' in line or 'random.randint' in line:
                if 'cryptography' not in line_lower and 'secrets' not in line_lower:
                    self.security_issues.append({
                        'file': str(file_path),
                        'line': line_no,
                        'type': 'insecure_random',
                        'description': '使用不安全的随机数生成器',
                        'severity': 'medium',
                        'code_snippet': line.strip()[:100]
                    })
            
            # 检查路径遍历
            path_traversal_patterns = [
                r'open\s*\([^)]*\.\./',
                r'open\s*\([^)]*\.\.\\',
                r'os\.path\.join\s*\([^)]*\.\.',
                r'Path\s*\([^)]*\.\.'
            ]
            
            for pattern in path_traversal_patterns:
                if re.search(pattern, line):
                    self.path_traversals.append({
                        'file': str(file_path),
                        'line': line_no,
                        'description': '潜在的路径遍历漏洞',
                        'severity': 'high',
                        'code_snippet': line.strip()[:100]
                    })
                    break
            
            # 检查命令注入
            command_injection_patterns = [
                r'os\.system\s*\(',
                r'os\.popen\s*\(',
                r'subprocess\.(call|Popen|run)\s*\([^)]*shell\s*=\s*True',
                r'subprocess\.(call|Popen|run)\s*\([^)]*stdin\s*=\s*subprocess\.PIPE',
                r'eval\s*\(',
                r'exec\s*\('
            ]
            
            for pattern in command_injection_patterns:
                if re.search(pattern, line):
                    self.command_injections.append({
                        'file': str(file_path),
                        'line': line_no,
                        'description': '潜在的命令注入漏洞',
                        'severity': 'high',
                        'code_snippet': line.strip()[:100]
                    })
                    break
    
    def _analyze_config_file(self, file_path: Path):
        """分析配置文件"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            lines = content.split('\n')
            
            for i, line in enumerate(lines):
                line_no = i + 1
                line_lower = line.lower()
                
                # 检查硬编码凭证
                credential_patterns = [
                    r'password\s*[=:]\s*[\'"][^\'"]+[\'"]',
                    r'passwd\s*[=:]\s*[\'"][^\'"]+[\'"]',
                    r'pwd\s*[=:]\s*[\'"][^\'"]+[\'"]',
                    r'secret\s*[=:]\s*[\'"][^\'"]+[\'"]',
                    r'api[_-]?key\s*[=:]\s*[\'"][^\'"]+[\'"]',
                    r'token\s*[=:]\s*[\'"][^\'"]+[\'"]',
                    r'jwt[_-]?secret\s*[=:]\s*[\'"][^\'"]+[\'"]',
                    r'private[_-]?key\s*[=:]\s*[\'"][^\'"]+[\'"]',
                    r'access[_-]?key\s*[=:]\s*[\'"][^\'"]+[\'"]',
                    r'secret[_-]?key\s*[=:]\s*[\'"][^\'"]+[\'"]',
                    r'encryption[_-]?key\s*[=:]\s*[\'"][^\'"]+[\'"]',
                    r'database[_-]?url\s*[=:]\s*[\'"][^\'"]+[\'"]',
                    r'connection[_-]?string\s*[=:]\s*[\'"][^\'"]+[\'"]'
                ]
                
                for pattern in credential_patterns:
                    if re.search(pattern, line_lower):
                        # 提取值
                        match = re.search(r'[\'"]([^\'"]+)[\'"]', line)
                        value = match.group(1) if match else '...'
                        
                        self.hardcoded_secrets.append({
                            'file': str(file_path),
                            'line': line_no,
                            'variable': '配置项',
                            'value_preview': value[:20] + '...' if len(value) > 20 else value,
                            'description': '配置文件中的硬编码凭证',
                            'severity': 'high',
                            'code_snippet': line.strip()[:100]
                        })
                        break
                
                # 检查不安全的配置
                insecure_patterns = [
                    r'debug\s*[=:]\s*true',
                    r'debug\s*[=:]\s*1',
                    r'debug\s*[=:]\s*yes',
                    r'debug\s*[=:]\s*on',
                    r'testing\s*[=:]\s*true',
                    r'development\s*[=:]\s*true',
                    r'secure\s*[=:]\s*false',
                    r'https\s*[=:]\s*false',
                    r'ssl\s*[=:]\s*false',
                    r'cors\s*[=:]\s*\*',
                    r'access-control-allow-origin\s*[=:]\s*\*'
                ]
                
                for pattern in insecure_patterns:
                    if re.search(pattern, line_lower):
                        self.security_issues.append({
                            'file': str(file_path),
                            'line': line_no,
                            'type': 'insecure_config',
                            'description': '不安全的配置项',
                            'severity': 'medium',
                            'code_snippet': line.strip()[:100]
                        })
                        break
        
        except Exception as e:
            print(f"  分析配置文件 {file_path} 时出错: {e}")
    
    def _analyze_frontend_file(self, file_path: Path):
        """分析前端文件"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            lines = content.split('\n')
            
            for i, line in enumerate(lines):
                line_no = i + 1
                line_lower = line.lower()
                
                # 检查XSS漏洞
                xss_patterns = [
                    r'innerHTML\s*=',
                    r'outerHTML\s*=',
                    r'document\.write\(',
                    r'eval\s*\(',
                    r'setTimeout\s*\([^)]*\)',
                    r'setInterval\s*\([^)]*\)',
                    r'\.html\s*\(',
                    r'\.append\s*\([^)]*\)',
                    r'location\.href\s*=',
                    r'location\.assign\s*\(',
                    r'location\.replace\s*\('
                ]
                
                for pattern in xss_patterns:
                    if re.search(pattern, line):
                        self.xss_vulnerabilities.append({
                            'file': str(file_path),
                            'line': line_no,
                            'description': '潜在的XSS漏洞',
                            'severity': 'high',
                            'code_snippet': line.strip()[:100]
                        })
                        break
                
                # 检查硬编码API密钥
                api_key_patterns = [
                    r'api[_-]?key\s*[:=]\s*[\'"][^\'"]+[\'"]',
                    r'token\s*[:=]\s*[\'"][^\'"]+[\'"]',
                    r'secret\s*[:=]\s*[\'"][^\'"]+[\'"]',
                    r'password\s*[:=]\s*[\'"][^\'"]+[\'"]',
                    r'authorization\s*:\s*[\'"]Bearer\s+[^\'"]+[\'"]',
                    r'authorization\s*:\s*[\'"]Basic\s+[^\'"]+[\'"]'
                ]
                
                for pattern in api_key_patterns:
                    if re.search(pattern, line):
                        # 提取值
                        match = re.search(r'[\'"]([^\'"]+)[\'"]', line)
                        value = match.group(1) if match else '...'
                        
                        self.hardcoded_secrets.append({
                            'file': str(file_path),
                            'line': line_no,
                            'variable': '前端密钥',
                            'value_preview': value[:20] + '...' if len(value) > 20 else value,
                            'description': '前端代码中的硬编码密钥',
                            'severity': 'high',
                            'code_snippet': line.strip()[:100]
                        })
                        break
                
                # 检查不安全的CORS配置
                cors_patterns = [
                    r'Access-Control-Allow-Origin\s*:\s*\*',
                    r'access-control-allow-origin\s*:\s*\*',
                    r'cors\s*\(\s*{\s*origin\s*:\s*\*',
                    r'cors\s*\(\s*{\s*origin\s*:\s*true'
                ]
                
                for pattern in cors_patterns:
                    if re.search(pattern, line):
                        self.security_issues.append({
                            'file': str(file_path),
                            'line': line_no,
                            'type': 'insecure_cors',
                            'description': '不安全的CORS配置',
                            'severity': 'medium',
                            'code_snippet': line.strip()[:100]
                        })
                        break
        
        except Exception as e:
            print(f"  分析前端文件 {file_path} 时出错: {e}")
    
    def _scan_sensitive_files(self):
        """扫描敏感文件"""
        sensitive_patterns = [
            '*.pem', '*.key', '*.crt', '*.cer', '*.pfx', '*.p12',
            '*.env', '.env*', 'config.*', 'secrets.*', 'credentials.*',
            '*.sql', '*.db', '*.sqlite', '*.sqlite3',
            '*.log', '*.bak', '*.backup', '*.tmp', '*.temp',
            'id_rsa', 'id_dsa', 'known_hosts', 'authorized_keys'
        ]
        
        for root, dirs, files in os.walk(self.project_path):
            # 排除某些目录
            if any(exclude in root for exclude in ['venv', '.venv', 'env', '.env', '__pycache__', '.git', '.idea', '.vscode', 'node_modules', 'dist', 'build']):
                continue
            
            for file in files:
                file_lower = file.lower()
                
                # 检查敏感文件扩展名
                is_sensitive = False
                for pattern in sensitive_patterns:
                    if pattern.startswith('*.'):
                        ext = pattern[1:]  # 去掉*.
                        if file_lower.endswith(ext):
                            is_sensitive = True
                            break
                    elif file_lower == pattern or file_lower.startswith(pattern):
                        is_sensitive = True
                        break
                
                if is_sensitive:
                    file_path = Path(root) / file
                    try:
                        # 检查文件大小
                        file_size = file_path.stat().st_size
                        
                        # 检查文件内容（前1KB）
                        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                            content_preview = f.read(1024)
                        
                        # 检查是否包含敏感信息
                        sensitive_content = False
                        sensitive_keywords = ['password', 'secret', 'key', 'token', 'credential', 'private', 'database']
                        
                        content_lower = content_preview.lower()
                        for keyword in sensitive_keywords:
                            if keyword in content_lower:
                                sensitive_content = True
                                break
                        
                        self.file_issues.append({
                            'file': str(file_path),
                            'type': 'sensitive_file',
                            'description': '敏感文件',
                            'severity': 'high' if sensitive_content else 'medium',
                            'size_bytes': file_size,
                            'sensitive_content': sensitive_content,
                            'content_preview': content_preview[:100] + '...' if len(content_preview) > 100 else content_preview
                        })
                    
                    except Exception as e:
                        print(f"  检查敏感文件 {file_path} 时出错: {e}")
    
    def _check_file_permissions(self):
        """检查文件权限"""
        import stat
        
        # 检查关键文件权限
        critical_files = [
            self.project_path / 'app' / 'config' / 'settings.py',
            self.project_path / '.env',
            self.project_path / 'docker-compose.yml',
            self.project_path / 'Dockerfile',
            self.project_path / 'requirements.txt',
            self.project_path / 'package.json'
        ]
        
        for file_path in critical_files:
            if file_path.exists():
                try:
                    mode = file_path.stat().st_mode
                    
                    # 检查权限
                    world_readable = bool(mode & stat.S_IROTH)
                    world_writable = bool(mode & stat.S_IWOTH)
                    world_executable = bool(mode & stat.S_IXOTH)
                    
                    if world_writable:
                        self.file_issues.append({
                            'file': str(file_path),
                            'type': 'insecure_permission',
                            'description': '文件全局可写',
                            'severity': 'high',
                            'permission': oct(mode)[-3:],
                            'issue': 'world_writable'
                        })
                    elif world_readable:
                        self.file_issues.append({
                            'file': str(file_path),
                            'type': 'insecure_permission',
                            'description': '敏感文件全局可读',
                            'severity': 'medium',
                            'permission': oct(mode)[-3:],
                            'issue': 'world_readable'
                        })
                
                except Exception as e:
                    print(f"  检查文件权限 {file_path} 时出错: {e}")
    
    def _generate_report(self) -> Dict:
        """生成安全报告"""
        print("生成代码安全报告...")
        
        # 统计信息
        total_issues = len(self.security_issues)
        total_secrets = len(self.hardcoded_secrets)
        total_insecure_funcs = len(self.insecure_functions)
        total_sql_injections = len(self.sql_injections)
        total_xss = len(self.xss_vulnerabilities)
        total_path_traversals = len(self.path_traversals)
        total_command_injections = len(self.command_injections)
        total_file_issues = len(self.file_issues)
        
        # 按严重程度统计
        high_severity = 0
        medium_severity = 0
        low_severity = 0
        
        all_issues = (self.security_issues + self.hardcoded_secrets + self.insecure_functions + 
                     self.sql_injections + self.xss_vulnerabilities + self.path_traversals + 
                     self.command_injections + self.file_issues)
        
        for issue in all_issues:
            if issue['severity'] == 'high':
                high_severity += 1
            elif issue['severity'] == 'medium':
                medium_severity += 1
            else:
                low_severity += 1
        
        # 安全评估
        security_assessment = '安全'
        if high_severity > 5:
            security_assessment = '严重 - 需要立即修复'
        elif high_severity > 0:
            security_assessment = '高风险 - 需要尽快修复'
        elif medium_severity > 10:
            security_assessment = '中风险 - 需要关注'
        elif total_issues > 20:
            security_assessment = '低风险 - 建议改进'
        
        # 生成报告
        report = {
            'summary': {
                'total_issues': total_issues + total_secrets + total_insecure_funcs + total_sql_injections + total_xss + total_path_traversals + total_command_injections + total_file_issues,
                'security_issues': total_issues,
                'hardcoded_secrets': total_secrets,
                'insecure_functions': total_insecure_funcs,
                'sql_injections': total_sql_injections,
                'xss_vulnerabilities': total_xss,
                'path_traversals': total_path_traversals,
                'command_injections': total_command_injections,
                'file_issues': total_file_issues,
                'high_severity_issues': high_severity,
                'medium_severity_issues': medium_severity,
                'low_severity_issues': low_severity,
                'security_assessment': security_assessment
            },
            'security_issues': self.security_issues,
            'hardcoded_secrets': self.hardcoded_secrets,
            'insecure_functions': self.insecure_functions,
            'sql_injections': self.sql_injections,
            'xss_vulnerabilities': self.xss_vulnerabilities,
            'path_traversals': self.path_traversals,
            'command_injections': self.command_injections,
            'file_issues': self.file_issues,
            'recommendations': self._generate_recommendations(),
            'scan_timestamp': datetime.now().isoformat()
        }
        
        return report
    
    def _generate_recommendations(self) -> List[Dict]:
        """生成修复建议"""
        recommendations = []
        
        # 硬编码密钥建议
        if self.hardcoded_secrets:
            high_severity_secrets = [s for s in self.hardcoded_secrets if s['severity'] == 'high']
            
            if high_severity_secrets:
                recommendations.append({
                    'priority': 'critical',
                    'category': 'secrets',
                    'title': '立即移除硬编码密钥',
                    'description': f'发现 {len(high_severity_secrets)} 个硬编码的敏感信息',
                    'actions': [
                        '立即从代码中移除硬编码的密码、密钥和令牌',
                        '使用环境变量或密钥管理服务',
                        '轮换已泄露的密钥',
                        '更新相关文档和配置'
                    ]
                })
            
            all_secrets = len(self.hardcoded_secrets)
            if all_secrets > 0:
                recommendations.append({
                    'priority': 'high',
                    'category': 'secrets',
                    'title': '实施密钥管理策略',
                    'description': f'共发现 {all_secrets} 个硬编码敏感信息',
                    'actions': [
                        '建立密钥管理规范',
                        '使用密钥管理工具（如HashiCorp Vault、AWS Secrets Manager）',
                        '实施密钥轮换策略',
                        '定期扫描代码中的硬编码密钥'
                    ]
                })
        
        # SQL注入建议
        if self.sql_injections:
            recommendations.append({
                'priority': 'high',
                'category': 'injection',
                'title': '修复SQL注入漏洞',
                'description': f'发现 {len(self.sql_injections)} 个潜在的SQL注入漏洞',
                'actions': [
                    '使用参数化查询或预编译语句',
                    '使用ORM框架的安全查询方法',
                    '验证和清理用户输入',
                    '实施最小权限原则'
                ]
            })
        
        # XSS建议
        if self.xss_vulnerabilities:
            recommendations.append({
                'priority': 'high',
                'category': 'xss',
                'title': '修复XSS漏洞',
                'description': f'发现 {len(self.xss_vulnerabilities)} 个潜在的XSS漏洞',
                'actions': [
                    '对用户输入进行HTML编码',
                    '使用安全的模板引擎',
                    '实施内容安全策略（CSP）',
                    '避免使用innerHTML和document.write'
                ]
            })
        
        # 命令注入建议
        if self.command_injections:
            recommendations.append({
                'priority': 'high',
                'category': 'injection',
                'title': '修复命令注入漏洞',
                'description': f'发现 {len(self.command_injections)} 个潜在的命令注入漏洞',
                'actions': [
                    '避免使用shell=True',
                    '使用subprocess.run()并传递参数列表',
                    '验证和清理用户输入',
                    '使用白名单验证命令参数'
                ]
            })
        
        # 路径遍历建议
        if self.path_traversals:
            recommendations.append({
                'priority': 'high',
                'category': 'path_traversal',
                'title': '修复路径遍历漏洞',
                'description': f'发现 {len(self.path_traversals)} 个潜在的路径遍历漏洞',
                'actions': [
                    '验证文件路径，禁止目录遍历字符（../）',
                    '使用白名单验证文件路径',
                    '将文件操作限制在特定目录',
                    '使用安全的文件API'
                ]
            })
        
        # 不安全函数建议
        if self.insecure_functions:
            high_severity_funcs = [f for f in self.insecure_functions if f['severity'] == 'high']
            
            if high_severity_funcs:
                recommendations.append({
                    'priority': 'high',
                    'category': 'code_security',
                    'title': '替换不安全函数',
                    'description': f'发现 {len(high_severity_funcs)} 个高风险的不安全函数调用',
                    'actions': [
                        '避免使用eval()和exec()',
                        '使用安全的反序列化方法',
                        '替换os.system()为subprocess.run()',
                        '使用安全的模板渲染方法'
                    ]
                })
        
        # 文件权限建议
        if self.file_issues:
            high_severity_files = [f for f in self.file_issues if f['severity'] == 'high']
            
            if high_severity_files:
                recommendations.append({
                    'priority': 'high',
                    'category': 'file_security',
                    'title': '修复文件权限问题',
                    'description': f'发现 {len(high_severity_files)} 个高风险的文件权限问题',
                    'actions': [
                        '限制敏感文件的访问权限',
                        '避免配置文件全局可写',
                        '使用适当的文件所有权',
                        '定期审计文件权限'
                    ]
                })
        
        # 通用安全建议
        recommendations.append({
            'priority': 'medium',
            'category': 'general',
            'title': '实施安全开发实践',
            'description': '建立安全开发生命周期',
            'actions': [
                '实施代码审查和安全测试',
                '使用静态代码分析工具',
                '定期进行安全培训',
                '建立安全编码规范',
                '实施持续安全监控'
            ]
        })
        
        recommendations.append({
            'priority': 'low',
            'category': 'monitoring',
            'title': '建立安全监控',
            'description': '实施安全监控和响应机制',
            'actions': [
                '实施日志记录和监控',
                '设置安全告警',
                '定期进行安全审计',
                '建立安全事件响应流程',
                '进行渗透测试和漏洞评估'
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
        json_path = output_dir / 'code_security_report.json'
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        
        # 保存Markdown报告
        md_path = output_dir / 'code_security_report.md'
        self._generate_markdown_report(report, md_path)
        
        print(f"报告已保存到: {json_path}")
        print(f"报告已保存到: {md_path}")
        
        return str(json_path), str(md_path)
    
    def _generate_markdown_report(self, report: Dict, output_path: Path):
        """生成Markdown格式报告"""
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write("# 代码安全扫描报告\n\n")
            
            # 摘要
            f.write("## 摘要\n\n")
            summary = report['summary']
            f.write(f"- **总问题数**: {summary['total_issues']}\n")
            f.write(f"- **安全漏洞**: {summary['security_issues']}\n")
            f.write(f"- **硬编码密钥**: {summary['hardcoded_secrets']}\n")
            f.write(f"- **不安全函数**: {summary['insecure_functions']}\n")
            f.write(f"- **SQL注入**: {summary['sql_injections']}\n")
            f.write(f"- **XSS漏洞**: {summary['xss_vulnerabilities']}\n")
            f.write(f"- **路径遍历**: {summary['path_traversals']}\n")
            f.write(f"- **命令注入**: {summary['command_injections']}\n")
            f.write(f"- **文件问题**: {summary['file_issues']}\n")
            f.write(f"- **高优先级问题**: {summary['high_severity_issues']}\n")
            f.write(f"- **中优先级问题**: {summary['medium_severity_issues']}\n")
            f.write(f"- **低优先级问题**: {summary['low_severity_issues']}\n")