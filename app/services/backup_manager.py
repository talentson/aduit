"""
数据备份与灾难恢复模块
提供自动备份、增量备份、灾难恢复等功能
"""

import os
import shutil
import json
import time
import threading
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.logger import logger


class BackupType(Enum):
    """备份类型"""
    FULL = "full"           # 全量备份
    INCREMENTAL = "incremental"  # 增量备份
    DIFFERENTIAL = "differential"  # 差量备份


class BackupStatus(Enum):
    """备份状态"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class BackupConfig:
    """备份配置"""
    # 存储路径
    backup_dir: str = "./backups"
    
    # 备份策略
    backup_type: BackupType = BackupType.INCREMENTAL
    retention_days: int = 30         # 保留天数
    max_backups: int = 10            # 最大备份数
    
    # 调度配置
    schedule_enabled: bool = True
    schedule_cron: str = "0 2 * * *"  # 每天凌晨2点
    
    # 压缩配置
    compress: bool = True
    compression_level: int = 6
    
    # 加密配置
    encrypt: bool = False
    encryption_key: str = ""


@dataclass
class BackupInfo:
    """备份信息"""
    backup_id: str
    backup_type: BackupType
    status: BackupStatus
    file_path: str
    size_bytes: int
    created_at: str
    completed_at: Optional[str] = None
    error: Optional[str] = None


class BackupManager:
    """备份管理器"""
    
    def __init__(self, config: BackupConfig = None):
        self.config = config or BackupConfig()
        self._backup_dir = Path(self.config.backup_dir)
        self._backup_dir.mkdir(parents=True, exist_ok=True)
        
        # 元数据存储
        self._metadata_file = self._backup_dir / "backup_metadata.json"
        self._metadata: Dict[str, BackupInfo] = {}
        self._load_metadata()
        
        # 备份调度器
        self._scheduler_running = False
        self._scheduler_thread: Optional[threading.Thread] = None
    
    def _load_metadata(self):
        """加载元数据"""
        if self._metadata_file.exists():
            try:
                with open(self._metadata_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for k, v in data.items():
                        self._metadata[k] = BackupInfo(**v)
            except Exception as e:
                logger.warning(f"加载备份元数据失败: {e}")
    
    def _save_metadata(self):
        """保存元数据"""
        try:
            data = {k: v.__dict__ for k, v in self._metadata.items()}
            with open(self._metadata_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"保存备份元数据失败: {e}")
    
    def create_backup(
        self,
        data_sources: List[str],
        backup_type: BackupType = None,
        name: str = None
    ) -> str:
        """
        创建备份
        
        Args:
            data_sources: 数据源路径列表
            backup_type: 备份类型
            name: 备份名称
        
        Returns:
            备份ID
        """
        import uuid
        
        backup_id = str(uuid.uuid4())[:8]
        backup_type = backup_type or self.config.backup_type
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        name = name or f"backup_{timestamp}"
        
        backup_info = BackupInfo(
            backup_id=backup_id,
            backup_type=backup_type,
            status=BackupStatus.RUNNING,
            file_path=str(self._backup_dir / f"{name}.tar.gz"),
            size_bytes=0,
            created_at=datetime.now().isoformat()
        )
        
        self._metadata[backup_id] = backup_info
        self._save_metadata()
        
        # 执行备份
        try:
            self._execute_backup(backup_id, data_sources)
            backup_info.status = BackupStatus.COMPLETED
            backup_info.completed_at = datetime.now().isoformat()
            
            # 计算备份大小
            if Path(backup_info.file_path).exists():
                backup_info.size_bytes = Path(backup_info.file_path).stat().st_size
            
            logger.info(f"备份完成: {backup_id}")
            
        except Exception as e:
            backup_info.status = BackupStatus.FAILED
            backup_info.error = str(e)
            logger.error(f"备份失败: {backup_id}, 错误: {e}")
        
        self._save_metadata()
        
        # 清理旧备份
        self._cleanup_old_backups()
        
        return backup_id
    
    def _execute_backup(self, backup_id: str, data_sources: List[str]):
        """执行备份"""
        import tarfile
        
        backup_info = self._metadata[backup_id]
        
        # 创建临时目录
        temp_dir = self._backup_dir / "temp" / backup_id
        temp_dir.mkdir(parents=True, exist_ok=True)
        
        try:
            # 复制数据源
            for source in data_sources:
                source_path = Path(source)
                if source_path.exists():
                    dest = temp_dir / source_path.name
                    if source_path.is_dir():
                        shutil.copytree(source_path, dest, dirs_exist_ok=True)
                    else:
                        shutil.copy2(source_path, dest)
            
            # 创建归档
            mode = "w:gz" if self.config.compress else "w"
            with tarfile.open(backup_info.file_path, mode) as tar:
                tar.add(temp_dir, arcname="data")
            
        finally:
            # 清理临时目录
            shutil.rmtree(temp_dir.parent, ignore_errors=True)
    
    def restore_backup(self, backup_id: str, restore_path: str) -> bool:
        """
        恢复备份
        
        Args:
            backup_id: 备份ID
            restore_path: 恢复目标路径
        
        Returns:
            是否成功
        """
        backup_info = self._metadata.get(backup_id)
        
        if backup_info is None:
            logger.error(f"备份不存在: {backup_id}")
            return False
        
        if backup_info.status != BackupStatus.COMPLETED:
            logger.error(f"备份状态不正确: {backup_info.status}")
            return False
        
        try:
            import tarfile
            
            restore_path = Path(restore_path)
            restore_path.mkdir(parents=True, exist_ok=True)
            
            with tarfile.open(backup_info.file_path, "r:gz") as tar:
                tar.extractall(restore_path)
            
            logger.info(f"备份恢复完成: {backup_id}")
            return True
            
        except Exception as e:
            logger.error(f"备份恢复失败: {e}")
            return False
    
    def list_backups(
        self,
        status: BackupStatus = None,
        backup_type: BackupType = None
    ) -> List[BackupInfo]:
        """列出备份"""
        results = list(self._metadata.values())
        
        if status:
            results = [b for b in results if b.status == status]
        
        if backup_type:
            results = [b for b in results if b.backup_type == backup_type]
        
        return sorted(results, key=lambda b: b.created_at, reverse=True)
    
    def delete_backup(self, backup_id: str) -> bool:
        """删除备份"""
        backup_info = self._metadata.get(backup_id)
        
        if backup_info is None:
            return False
        
        # 删除文件
        file_path = Path(backup_info.file_path)
        if file_path.exists():
            file_path.unlink()
        
        # 删除元数据
        del self._metadata[backup_id]
        self._save_metadata()
        
        return True
    
    def _cleanup_old_backups(self):
        """清理旧备份"""
        # 按保留天数清理
        cutoff_date = datetime.now() - timedelta(days=self.config.retention_days)
        
        to_delete = []
        for backup_id, info in self._metadata.items():
            created = datetime.fromisoformat(info.created_at)
            if created < cutoff_date:
                to_delete.append(backup_id)
        
        for backup_id in to_delete:
            self.delete_backup(backup_id)
        
        # 按最大数量清理
        all_backups = self.list_backups(status=BackupStatus.COMPLETED)
        
        if len(all_backups) > self.config.max_backups:
            for backup in all_backups[self.config.max_backups:]:
                self.delete_backup(backup.backup_id)
    
    def start_scheduler(self):
        """启动备份调度器"""
        if self._scheduler_running:
            return
        
        if not self.config.schedule_enabled:
            logger.info("备份调度未启用")
            return
        
        self._scheduler_running = True
        self._scheduler_thread = threading.Thread(target=self._scheduler_loop, daemon=True)
        self._scheduler_thread.start()
        
        logger.info("备份调度器已启动")
    
    def stop_scheduler(self):
        """停止备份调度器"""
        self._scheduler_running = False
        if self._scheduler_thread:
            self._scheduler_thread.join(timeout=5)
    
    def _scheduler_loop(self):
        """调度器循环"""
        while self._scheduler_running:
            now = datetime.now()
            
            # 检查是否应该执行备份
            if now.hour == 2 and now.minute == 0:  # 凌晨2点
                logger.info("触发定时备份")
                # 获取数据源并执行备份
                # 这里需要根据实际情况配置数据源
                default_sources = ["./data", "./knowledge"]
                existing_sources = [s for s in default_sources if Path(s).exists()]
                
                if existing_sources:
                    self.create_backup(existing_sources)
            
            # 每小时检查一次
            time.sleep(3600)
    
    def get_backup_info(self, backup_id: str) -> Optional[BackupInfo]:
        """获取备份信息"""
        return self._metadata.get(backup_id)


# 全局备份管理器
backup_manager = BackupManager()


# 便捷函数
def create_backup(data_sources: List[str], backup_type: BackupType = None) -> str:
    """创建备份"""
    return backup_manager.create_backup(data_sources, backup_type)


def restore_backup(backup_id: str, restore_path: str) -> bool:
    """恢复备份"""
    return backup_manager.restore_backup(backup_id, restore_path)


def list_backups(status: BackupStatus = None) -> List[BackupInfo]:
    """列出备份"""
    return backup_manager.list_backups(status)
