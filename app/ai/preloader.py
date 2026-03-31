"""
模型预热模块
在系统启动时预热常用模型，减少首次请求的等待时间
"""

import asyncio
import threading
import time
from typing import Any, Dict, List, Optional

from app.core.logger import logger


class ModelPreloader:
    """模型预热器
    
    在后台预热常用模型，减少首次AI请求的延迟
    """
    
    def __init__(self):
        self._preloaded_models: Dict[str, Dict[str, Any]] = {}
        self._preloading = False
        self._preload_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        
        # 预热状态
        self._status = {
            "started": False,
            "completed": False,
            "models_preloaded": [],
            "errors": [],
            "start_time": None,
            "end_time": None
        }
    
    def start_background_preload(self, models: List[str]) -> bool:
        """启动后台预热任务
        
        Args:
            models: 需要预热的模型列表
            
        Returns:
            是否成功启动
        """
        if self._preloading:
            logger.warning("预热任务已在运行中")
            return False
        
        self._stop_event.clear()
        self._preloading = True
        self._status["started"] = True
        self._status["start_time"] = time.time()
        
        # 启动后台线程
        self._preload_thread = threading.Thread(
            target=self._preload_models_thread,
            args=(models,),
            daemon=True
        )
        self._preload_thread.start()
        
        logger.info(f"模型预热任务已启动，待预热模型: {models}")
        return True
    
    def _preload_models_thread(self, models: List[str]) -> None:
        """预热模型线程函数"""
        try:
            for model in models:
                if self._stop_event.is_set():
                    logger.info("预热任务被停止")
                    break
                
                try:
                    result = self._preload_single_model(model)
                    if result:
                        self._preloaded_models[model] = {
                            "preloaded_at": time.time(),
                            "status": "ready"
                        }
                        self._status["models_preloaded"].append(model)
                        logger.info(f"模型 {model} 预热成功")
                    else:
                        self._status["errors"].append(f"模型 {model} 预热失败")
                        logger.warning(f"模型 {model} 预热失败")
                except Exception as e:
                    self._status["errors"].append(f"模型 {model} 预热异常: {str(e)}")
                    logger.error(f"模型 {model} 预热异常: {e}")
                
                # 模型之间间隔一小段时间
                time.sleep(0.5)
            
            self._status["completed"] = True
            self._status["end_time"] = time.time()
            
        finally:
            self._preloading = False
    
    def _preload_single_model(self, model: str) -> bool:
        """预热单个模型
        
        Args:
            model: 模型名称
            
        Returns:
            是否预热成功
        """
        try:
            # 根据模型类型选择预热方式
            if model.startswith("ollama"):
                return self._preload_ollama_model(model)
            elif model.startswith("openai"):
                return self._preload_openai_model(model)
            elif model.startswith("deepseek"):
                return self._preload_deepseek_model(model)
            else:
                logger.warning(f"未知模型类型: {model}")
                return False
        except Exception as e:
            logger.error(f"预热模型 {model} 时发生错误: {e}")
            return False
    
    def _preload_ollama_model(self, model: str) -> bool:
        """预热Ollama模型"""
        try:
            import requests
            
            # 提取模型名称
            model_name = model.split("-")[1] if "-" in model else "llama3"
            
            # 发送一个简单的预热请求
            response = requests.post(
                "http://localhost:11434/api/generate",
                json={
                    "model": model_name,
                    "prompt": "Hello",
                    "stream": False,
                    "options": {
                        "num_predict": 1  # 只生成1个token，快速预热
                    }
                },
                timeout=30
            )
            
            if response.status_code == 200:
                logger.info(f"Ollama模型 {model_name} 预热成功")
                return True
            else:
                logger.warning(f"Ollama模型 {model_name} 预热失败: {response.text}")
                return False
                
        except requests.exceptions.ConnectionError:
            logger.warning(f"Ollama服务未运行，跳过模型 {model} 预热")
            return False
        except Exception as e:
            logger.error(f"预热Ollama模型 {model} 失败: {e}")
            return False
    
    def _preload_openai_model(self, model: str) -> bool:
        """预热OpenAI模型"""
        # OpenAI模型不需要预热，API调用即可
        logger.info(f"OpenAI模型 {model} 无需预热")
        return True
    
    def _preload_deepseek_model(self, model: str) -> bool:
        """预热DeepSeek模型"""
        # DeepSeek模型不需要预热
        logger.info(f"DeepSeek模型 {model} 无需预热")
        return True
    
    def stop_preload(self) -> None:
        """停止预热任务"""
        if self._preloading:
            self._stop_event.set()
            if self._preload_thread:
                self._preload_thread.join(timeout=5)
            logger.info("预热任务已停止")
    
    def is_model_preloaded(self, model: str) -> bool:
        """检查模型是否已预热"""
        return model in self._preloaded_models
    
    def get_preloaded_models(self) -> List[str]:
        """获取已预热的模型列表"""
        return list(self._preloaded_models.keys())
    
    def get_status(self) -> Dict[str, Any]:
        """获取预热状态"""
        status = self._status.copy()
        status["preloading"] = self._preloading
        status["preloaded_count"] = len(self._preloaded_models)
        
        if status["start_time"] and status["end_time"]:
            status["duration"] = status["end_time"] - status["start_time"]
        
        return status
    
    def mark_model_used(self, model: str) -> None:
        """标记模型已使用（更新最后使用时间）"""
        if model in self._preloaded_models:
            self._preloaded_models[model]["last_used"] = time.time()


class ModelWarmupManager:
    """模型预热管理器
    
    管理模型预热策略和调度
    """
    
    # 默认预热模型列表
    DEFAULT_MODELS = [
        "ollama-qwen3:8b",
        "ollama-llama3",
    ]
    
    def __init__(self):
        self.preloader = ModelPreloader()
        self._warmup_config: Dict[str, Any] = {
            "enabled": True,
            "models": self.DEFAULT_MODELS,
            "delay_seconds": 5  # 启动后延迟5秒开始预热
        }
    
    def configure(self, enabled: bool = True, models: List[str] = None, delay_seconds: int = 5) -> None:
        """配置预热参数
        
        Args:
            enabled: 是否启用预热
            models: 预热模型列表
            delay_seconds: 延迟秒数
        """
        self._warmup_config["enabled"] = enabled
        if models:
            self._warmup_config["models"] = models
        self._warmup_config["delay_seconds"] = delay_seconds
    
    def schedule_warmup(self) -> bool:
        """调度预热任务
        
        Returns:
            是否成功调度
        """
        if not self._warmup_config["enabled"]:
            logger.info("模型预热已禁用")
            return False
        
        models = self._warmup_config["models"]
        delay = self._warmup_config["delay_seconds"]
        
        # 延迟启动预热
        def delayed_warmup():
            time.sleep(delay)
            self.preloader.start_background_preload(models)
        
        thread = threading.Thread(target=delayed_warmup, daemon=True)
        thread.start()
        
        logger.info(f"模型预热已调度，将在 {delay} 秒后开始")
        return True
    
    def get_status(self) -> Dict[str, Any]:
        """获取预热状态"""
        return {
            "config": self._warmup_config,
            "preloader_status": self.preloader.get_status()
        }


# 全局预热管理器实例
model_warmup_manager = ModelWarmupManager()
