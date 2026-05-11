"""
动态配置管理系统

提供运行时配置管理、热更新和多环境支持功能，
支持通过API或配置文件动态修改系统参数而无需重启服务。
"""

import hashlib
import json
from app.core.logger import logger
import os
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import yaml
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

# logger migrated to app.core.logger
@dataclass
class ConfigSchema:
    """配置模式定义"""

    name: str
    type: type
    default: Any
    description: str = ""
    required: bool = False
    validator: Optional[Callable[[Any], bool]] = None


class ConfigValidationError(Exception):
    """配置验证异常"""

    pass


class ConfigWatcher(FileSystemEventHandler):
    """配置文件监听器"""

    def __init__(self, config_manager):
        self.config_manager = config_manager

    def on_modified(self, event):
        """文件修改事件处理"""
        if event.src_path == str(self.config_manager.config_file):
            logger.info(f"检测到配置文件变更: {event.src_path}")
            try:
                self.config_manager.reload_config()
            except Exception as e:
                logger.error(f"重新加载配置失败: {e}")


class DynamicConfigManager:
    """动态配置管理器"""

    def __init__(
        self, config_file: Optional[str] = None, config_schema: Optional[List[ConfigSchema]] = None
    ):
        self.config_file = Path(config_file) if config_file else None
        self.config_schema = config_schema or []
        self.config_data = {}
        self.default_config = self._get_default_config()
        self._lock = threading.RLock()
        self._watcher = None
        self._observer = None
        self._callbacks = {}
        self._config_hash = None

        # 初始化配置
        self._load_initial_config()
        self._validate_config()
        self._start_watching()

    def _get_default_config(self) -> Dict[str, Any]:
        """获取默认配置"""
        defaults = {}
        for schema in self.config_schema:
            defaults[schema.name] = schema.default
        return defaults

    def _load_initial_config(self):
        """加载初始配置"""
        if self.config_file and self.config_file.exists():
            self._load_from_file()
        else:
            self.config_data = self.default_config.copy()
            logger.info("使用默认配置")

    def _load_from_file(self):
        """从文件加载配置"""
        try:
            with open(self.config_file, "r", encoding="utf-8") as f:
                if self.config_file.suffix.lower() in [".yml", ".yaml"]:
                    self.config_data = yaml.safe_load(f) or {}
                elif self.config_file.suffix.lower() == ".json":
                    self.config_data = json.load(f)
                else:
                    raise ValueError(f"不支持的配置文件格式: {self.config_file.suffix}")

            logger.info(f"从文件加载配置: {self.config_file}")
        except Exception as e:
            logger.error(f"加载配置文件失败: {e}")
            self.config_data = self.default_config.copy()

    def _validate_config(self):
        """验证配置"""
        if not self.config_schema:
            return

        errors = []
        for schema in self.config_schema:
            value = self.config_data.get(schema.name, schema.default)

            # 类型检查
            if not isinstance(value, schema.type):
                if schema.required:
                    errors.append(
                        f"必需配置项 '{schema.name}' 类型错误: 期望 {schema.type.__name__}, 实际 {type(value).__name__}"
                    )
                else:
                    # 尝试类型转换
                    try:
                        if schema.type == bool and isinstance(value, str):
                            value = value.lower() in ("true", "1", "yes", "on")
                        else:
                            value = schema.type(value)
                        self.config_data[schema.name] = value
                    except (ValueError, TypeError):
                        errors.append(f"配置项 '{schema.name}' 类型转换失败")

            # 自定义验证器
            if schema.validator and not schema.validator(value):
                errors.append(f"配置项 '{schema.name}' 验证失败")

        if errors:
            raise ConfigValidationError("配置验证失败:\n" + "\n".join(errors))

    def _start_watching(self):
        """启动文件监听"""
        if not self.config_file:
            return

        try:
            self._watcher = ConfigWatcher(self)
            self._observer = Observer()
            self._observer.schedule(self._watcher, str(self.config_file.parent), recursive=False)
            self._observer.start()
            logger.info(f"开始监听配置文件: {self.config_file}")
        except Exception as e:
            logger.warning(f"启动配置文件监听失败: {e}")

    def get(self, key: str, default: Any = None) -> Any:
        """获取配置值"""
        with self._lock:
            # 支持点分隔的嵌套键访问
            keys = key.split(".")
            value = self.config_data

            try:
                for k in keys:
                    value = value[k]
                return value
            except (KeyError, TypeError):
                return default

    def set(self, key: str, value: Any, persist: bool = True) -> bool:
        """设置配置值"""
        with self._lock:
            old_value = self.get(key)

            # 验证新值
            if not self._validate_single(key, value):
                return False

            # 更新配置
            keys = key.split(".")
            config_ref = self.config_data

            for k in keys[:-1]:
                if k not in config_ref:
                    config_ref[k] = {}
                config_ref = config_ref[k]

            config_ref[keys[-1]] = value

            # 持久化到文件
            if persist and self.config_file:
                self._save_to_file()

            # 触发回调
            self._trigger_callbacks(key, old_value, value)

            logger.info(f"配置更新: {key} = {value}")
            return True

    def _validate_single(self, key: str, value: Any) -> bool:
        """验证单个配置项"""
        schema = next((s for s in self.config_schema if s.name == key), None)
        if not schema:
            return True  # 没有模式定义的配置项不做验证

        # 类型检查
        if not isinstance(value, schema.type):
            try:
                if schema.type == bool and isinstance(value, str):
                    value = value.lower() in ("true", "1", "yes", "on")
                else:
                    value = schema.type(value)
            except (ValueError, TypeError):
                logger.error(f"配置项 '{key}' 类型转换失败")
                return False

        # 自定义验证器
        if schema.validator and not schema.validator(value):
            logger.error(f"配置项 '{key}' 验证失败")
            return False

        return True

    def _save_to_file(self):
        """保存配置到文件"""
        if not self.config_file:
            return

        try:
            # 创建备份
            backup_file = self.config_file.with_suffix(self.config_file.suffix + ".backup")
            if self.config_file.exists():
                self.config_file.rename(backup_file)

            # 写入新配置
            with open(self.config_file, "w", encoding="utf-8") as f:
                if self.config_file.suffix.lower() in [".yml", ".yaml"]:
                    yaml.dump(
                        self.config_data, f, default_flow_style=False, allow_unicode=True, indent=2
                    )
                else:
                    json.dump(self.config_data, f, ensure_ascii=False, indent=2)

            # 删除备份文件
            if backup_file.exists():
                backup_file.unlink()

            logger.info(f"配置已保存到文件: {self.config_file}")
        except Exception as e:
            logger.error(f"保存配置文件失败: {e}")

    def reload_config(self):
        """重新加载配置"""
        with self._lock:
            old_config = self.config_data.copy()
            self._load_from_file()
            self._validate_config()

            # 检查变更
            if self._has_changes(old_config):
                logger.info("配置已重新加载并生效")
                self._notify_config_change(old_config)

    def _has_changes(self, old_config: Dict) -> bool:
        """检查配置是否有变更"""
        new_hash = hashlib.md5(str(sorted(self.config_data.items())).encode()).hexdigest()
        old_hash = self._config_hash

        self._config_hash = new_hash
        return old_hash != new_hash

    def _notify_config_change(self, old_config: Dict):
        """通知配置变更"""
        # 比较变更的键
        changed_keys = []
        all_keys = set(old_config.keys()) | set(self.config_data.keys())

        for key in all_keys:
            if old_config.get(key) != self.config_data.get(key):
                changed_keys.append(key)

        # 触发相关回调
        for key in changed_keys:
            self._trigger_callbacks(key, old_config.get(key), self.config_data.get(key))

    def register_callback(self, key: str, callback: Callable[[str, Any, Any], None]):
        """注册配置变更回调"""
        if key not in self._callbacks:
            self._callbacks[key] = []
        self._callbacks[key].append(callback)
        logger.info(f"注册配置变更回调: {key}")

    def _trigger_callbacks(self, key: str, old_value: Any, new_value: Any):
        """触发回调函数"""
        callbacks = self._callbacks.get(key, [])
        for callback in callbacks:
            try:
                callback(key, old_value, new_value)
            except Exception as e:
                logger.error(f"配置变更回调执行失败 {key}: {e}")

    def get_all(self) -> Dict[str, Any]:
        """获取所有配置"""
        with self._lock:
            return self.config_data.copy()

    def reset_to_default(self, key: Optional[str] = None):
        """重置为默认配置"""
        with self._lock:
            if key:
                if key in self.default_config:
                    self.set(key, self.default_config[key])
            else:
                # 重置所有配置
                for k, v in self.default_config.items():
                    self.config_data[k] = v
                if self.config_file:
                    self._save_to_file()

    def get_schema_info(self) -> List[Dict[str, Any]]:
        """获取配置模式信息"""
        return [
            {
                "name": schema.name,
                "type": schema.type.__name__,
                "default": schema.default,
                "description": schema.description,
                "required": schema.required,
            }
            for schema in self.config_schema
        ]


# 预定义的配置模式
DEFAULT_CONFIG_SCHEMA = [
    ConfigSchema(
        name="model.name", type=str, default="bert-base-chinese", description="使用的BERT模型名称"
    ),
    ConfigSchema(
        name="model.max_length",
        type=int,
        default=512,
        description="最大序列长度",
        validator=lambda x: 128 <= x <= 1024,
    ),
    ConfigSchema(
        name="model.batch_size",
        type=int,
        default=16,
        description="批处理大小",
        validator=lambda x: 1 <= x <= 64,
    ),
    ConfigSchema(
        name="model.learning_rate",
        type=float,
        default=2e-5,
        description="学习率",
        validator=lambda x: 1e-6 <= x <= 1e-3,
    ),
    ConfigSchema(
        name="data_paths.audit_instances",
        type=str,
        default="./审计实例",
        description="审计实例文件夹路径",
    ),
    ConfigSchema(
        name="data_paths.audit_regulations",
        type=str,
        default="./审计法规",
        description="审计法规文件夹路径",
    ),
    ConfigSchema(
        name="data_paths.audit_templates",
        type=str,
        default="./审计模板",
        description="审计模板文件夹路径",
    ),
    ConfigSchema(
        name="data_paths.audit_evidence",
        type=str,
        default="./审计取证",
        description="审计取证文件夹路径",
    ),
    ConfigSchema(
        name="analysis.min_confidence",
        type=float,
        default=0.3,
        description="最小置信度阈值",
        validator=lambda x: 0 <= x <= 1,
    ),
    ConfigSchema(
        name="analysis.enable_deduplication",
        type=bool,
        default=True,
        description="是否启用问题去重",
    ),
    ConfigSchema(
        name="analysis.parallel_processing", type=bool, default=True, description="是否启用并行处理"
    ),
    ConfigSchema(
        name="logging.level",
        type=str,
        default="INFO",
        description="日志级别",
        validator=lambda x: x.upper() in ["DEBUG", "INFO", "WARNING", "ERROR"],
    ),
    ConfigSchema(
        name="api.rate_limit",
        type=int,
        default=100,
        description="API请求速率限制（每分钟）",
        validator=lambda x: x > 0,
    ),
]

# 全局配置管理器实例
config_manager = DynamicConfigManager(
    config_file=os.getenv("CONFIG_FILE", "./config/system_config.yaml"),
    config_schema=DEFAULT_CONFIG_SCHEMA,
)


# 便捷的配置访问函数
def get_config(key: str, default: Any = None) -> Any:
    """获取配置值"""
    return config_manager.get(key, default)


def set_config(key: str, value: Any, persist: bool = True) -> bool:
    """设置配置值"""
    return config_manager.set(key, value, persist)


def reload_configuration():
    """重新加载配置"""
    config_manager.reload_config()


def register_config_callback(key: str, callback: Callable[[str, Any, Any], None]):
    """注册配置变更回调"""
    config_manager.register_callback(key, callback)
