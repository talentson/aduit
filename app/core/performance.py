"""
前端性能优化工具
提供资源压缩、缓存策略和性能监控
"""

import gzip
import hashlib
import json
import os
import time
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.core.logger import logger


class AssetOptimizer:
    """资源优化器
    
    处理CSS、JS等静态资源的压缩和优化
    """
    
    def __init__(self, static_dir: str = "app/static"):
        self.static_dir = Path(static_dir)
        self.compressed_cache: Dict[str, bytes] = {}
    
    def compress_css(self, content: str) -> str:
        """压缩CSS
        
        - 移除注释
        - 移除空白字符
        - 合并相邻的空白
        """
        import re
        
        # 移除注释
        content = re.sub(r'/\*.*?\*/', '', content, flags=re.DOTALL)
        
        # 移除多余空白
        content = re.sub(r'\s+', ' ', content)
        
        # 移除不必要的空格
        content = re.sub(r'\s*([{};:,>+~])\s*', r'\1', content)
        content = re.sub(r';}', '}', content)
        
        return content.strip()
    
    def compress_js(self, content: str) -> str:
        """压缩JS（简单压缩）
        
        注意：生产环境建议使用专业工具如terser
        """
        import re
        
        # 移除单行注释
        content = re.sub(r'//.*$', '', content, flags=re.MULTILINE)
        
        # 移除多行注释
        content = re.sub(r'/\*.*?\*/', '', content, flags=re.DOTALL)
        
        # 移除多余空白
        content = re.sub(r'\n\s*\n', '\n', content)
        
        return content.strip()
    
    def get_compressed_asset(self, file_path: str, content_type: str = "auto") -> Tuple[bytes, str, int]:
        """获取压缩后的资源
        
        Args:
            file_path: 文件路径
            content_type: 内容类型
            
        Returns:
            (压缩内容, ETag, 原始大小)
        """
        full_path = self.static_dir / file_path
        
        if not full_path.exists():
            raise FileNotFoundError(f"Asset not found: {file_path}")
        
        # 读取原始内容
        with open(full_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        original_size = len(content.encode('utf-8'))
        
        # 根据类型压缩
        if content_type == "auto":
            ext = full_path.suffix.lower()
            if ext == '.css':
                content = self.compress_css(content)
            elif ext == '.js':
                content = self.compress_js(content)
        elif content_type == 'css':
            content = self.compress_css(content)
        elif content_type == 'js':
            content = self.compress_js(content)
        
        # Gzip压缩
        compressed = gzip.compress(content.encode('utf-8'))
        
        # 生成ETag
        etag = hashlib.md5(content.encode('utf-8')).hexdigest()
        
        return compressed, etag, original_size
    
    def get_asset_hash(self, file_path: str) -> str:
        """获取资源文件哈希（用于缓存破坏）"""
        full_path = self.static_dir / file_path
        
        if not full_path.exists():
            return ""
        
        with open(full_path, 'rb') as f:
            return hashlib.md5(f.read()).hexdigest()[:8]


class CacheStrategy:
    """缓存策略管理"""
    
    # 缓存策略配置
    STRATEGIES = {
        'static': {
            'max_age': 31536000,  # 1年
            'immutable': True,
            'public': True
        },
        'css_js': {
            'max_age': 86400 * 30,  # 30天
            'immutable': False,
            'public': True
        },
        'images': {
            'max_age': 86400 * 7,  # 7天
            'immutable': False,
            'public': True
        },
        'api': {
            'max_age': 0,
            'immutable': False,
            'public': False,
            'no_store': True
        },
        'html': {
            'max_age': 0,
            'immutable': False,
            'public': False,
            'no_cache': True
        }
    }
    
    @classmethod
    def get_cache_header(cls, strategy: str) -> str:
        """获取缓存头"""
        config = cls.STRATEGIES.get(strategy, cls.STRATEGIES['api'])
        
        parts = []
        
        if config.get('public'):
            parts.append('public')
        else:
            parts.append('private')
        
        if config.get('no_store'):
            parts.append('no-store')
        elif config.get('no_cache'):
            parts.append('no-cache')
        
        if config.get('max_age'):
            parts.append(f"max-age={config['max_age']}")
        
        if config.get('immutable'):
            parts.append('immutable')
        
        return ', '.join(parts)
    
    @classmethod
    def get_strategy_for_file(cls, file_path: str) -> str:
        """根据文件类型获取缓存策略"""
        ext = Path(file_path).suffix.lower()
        
        if ext in ['.css', '.js']:
            return 'css_js'
        elif ext in ['.jpg', '.jpeg', '.png', '.gif', '.svg', '.webp', '.ico']:
            return 'images'
        elif ext in ['.woff', '.woff2', '.ttf', '.eot']:
            return 'static'
        elif ext in ['.html', '.htm']:
            return 'html'
        else:
            return 'api'


class PerformanceMonitor:
    """性能监控器"""
    
    def __init__(self):
        self.metrics: Dict[str, List[float]] = {}
        self.start_times: Dict[str, float] = {}
    
    def start_timer(self, name: str):
        """开始计时"""
        self.start_times[name] = time.time()
    
    def end_timer(self, name: str) -> float:
        """结束计时并记录"""
        if name not in self.start_times:
            return 0.0
        
        elapsed = time.time() - self.start_times[name]
        del self.start_times[name]
        
        if name not in self.metrics:
            self.metrics[name] = []
        
        self.metrics[name].append(elapsed)
        
        return elapsed
    
    def get_stats(self, name: str) -> Dict[str, float]:
        """获取统计信息"""
        if name not in self.metrics or not self.metrics[name]:
            return {}
        
        values = self.metrics[name]
        
        return {
            'count': len(values),
            'total': sum(values),
            'avg': sum(values) / len(values),
            'min': min(values),
            'max': max(values),
            'last': values[-1]
        }
    
    def get_all_stats(self) -> Dict[str, Dict[str, float]]:
        """获取所有统计信息"""
        return {name: self.get_stats(name) for name in self.metrics}


class LazyLoader:
    """懒加载管理器"""
    
    def __init__(self):
        self.loaded_modules: set = set()
        self.module_paths: Dict[str, str] = {}
    
    def register(self, module_name: str, module_path: str):
        """注册模块"""
        self.module_paths[module_name] = module_path
    
    def is_loaded(self, module_name: str) -> bool:
        """检查模块是否已加载"""
        return module_name in self.loaded_modules
    
    def mark_loaded(self, module_name: str):
        """标记模块已加载"""
        self.loaded_modules.add(module_name)


class BundleManager:
    """资源包管理器"""
    
    def __init__(self, static_dir: str = "app/static"):
        self.static_dir = Path(static_dir)
        self.bundles: Dict[str, List[str]] = {}
    
    def define_bundle(self, name: str, files: List[str]):
        """定义资源包"""
        self.bundles[name] = files
    
    def get_bundle_content(self, name: str, compress: bool = True) -> Tuple[str, str]:
        """获取资源包内容
        
        Returns:
            (内容, 内容类型)
        """
        if name not in self.bundles:
            raise ValueError(f"Bundle not found: {name}")
        
        files = self.bundles[name]
        contents = []
        content_type = 'text/plain'
        
        for file_path in files:
            full_path = self.static_dir / file_path
            
            if not full_path.exists():
                logger.warning(f"Bundle file not found: {file_path}")
                continue
            
            with open(full_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # 确定内容类型
            ext = full_path.suffix.lower()
            if ext == '.css':
                content_type = 'text/css'
            elif ext == '.js':
                content_type = 'application/javascript'
            
            contents.append(f"/* {file_path} */\n{content}")
        
        combined = '\n\n'.join(contents)
        
        return combined, content_type
    
    def get_bundle_hash(self, name: str) -> str:
        """获取资源包哈希"""
        content, _ = self.get_bundle_content(name, compress=False)
        return hashlib.md5(content.encode('utf-8')).hexdigest()[:8]


# 预定义的资源包
DEFAULT_BUNDLES = {
    'vendor_css': [
        'css/vendor/normalize.css',
        'css/vendor/fontawesome.css',
    ],
    'app_css': [
        'css/responsive.css',
        'css/components.css',
        'css/main.css',
    ],
    'vendor_js': [
        'js/vendor/vue.min.js',
        'js/vendor/axios.min.js',
    ],
    'app_js': [
        'js/utils.js',
        'js/components.js',
        'js/app.js',
    ]
}


# 全局实例
asset_optimizer = AssetOptimizer()
performance_monitor = PerformanceMonitor()
lazy_loader = LazyLoader()
bundle_manager = BundleManager()

# 注册默认资源包
for name, files in DEFAULT_BUNDLES.items():
    bundle_manager.define_bundle(name, files)
