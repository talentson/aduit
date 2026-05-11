"""
法规版本管理服务
支持法规版本控制、更新追踪和版本比较
"""

import json
from typing import Dict, List, Optional, Any
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field

from app.core.logger import logger


@dataclass
class RegulationVersion:
    """法规版本"""
    version_id: str
    regulation_id: str
    title: str
    content: str
    version_number: str
    effective_date: Optional[datetime] = None
    expiry_date: Optional[datetime] = None
    status: str = "active"  # active, expired, repealed
    changes: List[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)
    created_by: str = "system"
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "version_id": self.version_id,
            "regulation_id": self.regulation_id,
            "title": self.title,
            "content": self.content,
            "version_number": self.version_number,
            "effective_date": self.effective_date.isoformat() if self.effective_date else None,
            "expiry_date": self.expiry_date.isoformat() if self.expiry_date else None,
            "status": self.status,
            "changes": self.changes,
            "created_at": self.created_at.isoformat(),
            "created_by": self.created_by
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RegulationVersion":
        """从字典创建"""
        return cls(
            version_id=data["version_id"],
            regulation_id=data["regulation_id"],
            title=data["title"],
            content=data["content"],
            version_number=data["version_number"],
            effective_date=datetime.fromisoformat(data["effective_date"]) if data.get("effective_date") else None,
            expiry_date=datetime.fromisoformat(data["expiry_date"]) if data.get("expiry_date") else None,
            status=data.get("status", "active"),
            changes=data.get("changes", []),
            created_at=datetime.fromisoformat(data["created_at"]),
            created_by=data.get("created_by", "system")
        )


@dataclass
class RegulationChange:
    """法规变更记录"""
    change_id: str
    regulation_id: str
    change_type: str  # create, update, repeal, amend
    old_version_id: Optional[str] = None
    new_version_id: Optional[str] = None
    change_date: datetime = field(default_factory=datetime.now)
    description: str = ""
    reference: str = ""
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "change_id": self.change_id,
            "regulation_id": self.regulation_id,
            "change_type": self.change_type,
            "old_version_id": self.old_version_id,
            "new_version_id": self.new_version_id,
            "change_date": self.change_date.isoformat(),
            "description": self.description,
            "reference": self.reference
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RegulationChange":
        """从字典创建"""
        return cls(
            change_id=data["change_id"],
            regulation_id=data["regulation_id"],
            change_type=data["change_type"],
            old_version_id=data.get("old_version_id"),
            new_version_id=data.get("new_version_id"),
            change_date=datetime.fromisoformat(data["change_date"]),
            description=data.get("description", ""),
            reference=data.get("reference", "")
        )


class RegulationVersionService:
    """法规版本管理服务"""
    
    def __init__(self):
        self.versions: Dict[str, RegulationVersion] = {}  # version_id -> RegulationVersion
        self.regulation_versions: Dict[str, List[str]] = {}  # regulation_id -> [version_id]
        self.changes: Dict[str, RegulationChange] = {}  # change_id -> RegulationChange
        self.regulation_changes: Dict[str, List[str]] = {}  # regulation_id -> [change_id]
        self.data_path = Path("app/data/regulation_versions.json")
        self._load_data()
    
    def _load_data(self):
        """加载数据"""
        try:
            if self.data_path.exists():
                with open(self.data_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    
                    # 加载版本
                    for version_data in data.get("versions", []):
                        version = RegulationVersion.from_dict(version_data)
                        self.versions[version.version_id] = version
                        if version.regulation_id not in self.regulation_versions:
                            self.regulation_versions[version.regulation_id] = []
                        self.regulation_versions[version.regulation_id].append(version.version_id)
                    
                    # 加载变更记录
                    for change_data in data.get("changes", []):
                        change = RegulationChange.from_dict(change_data)
                        self.changes[change.change_id] = change
                        if change.regulation_id not in self.regulation_changes:
                            self.regulation_changes[change.regulation_id] = []
                        self.regulation_changes[change.regulation_id].append(change.change_id)
                
                # 对版本进行排序
                for regulation_id in self.regulation_versions:
                    self.regulation_versions[regulation_id].sort(
                        key=lambda vid: self.versions[vid].created_at,
                        reverse=True
                    )
                
                logger.info(f"加载法规版本数据成功: {len(self.versions)} 个版本")
        except Exception as e:
            logger.warning(f"加载法规版本数据失败: {e}")
    
    def _save_data(self):
        """保存数据"""
        try:
            data = {
                "versions": [v.to_dict() for v in self.versions.values()],
                "changes": [c.to_dict() for c in self.changes.values()],
                "updated_at": datetime.now().isoformat()
            }
            with open(self.data_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            logger.info("保存法规版本数据成功")
        except Exception as e:
            logger.error(f"保存法规版本数据失败: {e}")
    
    def create_version(
        self,
        regulation_id: str,
        title: str,
        content: str,
        version_number: str,
        effective_date: Optional[datetime] = None,
        expiry_date: Optional[datetime] = None,
        changes: List[str] = None,
        created_by: str = "system"
    ) -> RegulationVersion:
        """创建法规版本"""
        import uuid
        version_id = str(uuid.uuid4())[:8]
        
        # 检查是否已有版本
        existing_versions = self.regulation_versions.get(regulation_id, [])
        old_version = None
        if existing_versions:
            old_version = self.versions[existing_versions[0]]
            # 将旧版本标记为过期
            old_version.status = "expired"
        
        version = RegulationVersion(
            version_id=version_id,
            regulation_id=regulation_id,
            title=title,
            content=content,
            version_number=version_number,
            effective_date=effective_date,
            expiry_date=expiry_date,
            changes=changes or [],
            created_by=created_by
        )
        
        self.versions[version_id] = version
        if regulation_id not in self.regulation_versions:
            self.regulation_versions[regulation_id] = []
        self.regulation_versions[regulation_id].insert(0, version_id)
        
        # 创建变更记录
        change_id = str(uuid.uuid4())[:8]
        change_type = "create" if not old_version else "update"
        change = RegulationChange(
            change_id=change_id,
            regulation_id=regulation_id,
            change_type=change_type,
            old_version_id=old_version.version_id if old_version else None,
            new_version_id=version_id,
            description=f"创建版本 {version_number}" if not old_version else f"更新到版本 {version_number}",
            reference=""
        )
        
        self.changes[change_id] = change
        if regulation_id not in self.regulation_changes:
            self.regulation_changes[regulation_id] = []
        self.regulation_changes[regulation_id].append(change_id)
        
        self._save_data()
        logger.info(f"创建法规版本成功: {version_id}")
        return version
    
    def get_version(self, version_id: str) -> Optional[RegulationVersion]:
        """获取版本"""
        return self.versions.get(version_id)
    
    def get_latest_version(self, regulation_id: str) -> Optional[RegulationVersion]:
        """获取最新版本"""
        versions = self.regulation_versions.get(regulation_id, [])
        if versions:
            return self.versions[versions[0]]
        return None
    
    def get_all_versions(self, regulation_id: str) -> List[RegulationVersion]:
        """获取所有版本"""
        versions = []
        for version_id in self.regulation_versions.get(regulation_id, []):
            version = self.versions.get(version_id)
            if version:
                versions.append(version)
        return versions
    
    def compare_versions(self, version_id1: str, version_id2: str) -> Dict[str, Any]:
        """比较两个版本"""
        version1 = self.versions.get(version_id1)
        version2 = self.versions.get(version_id2)
        
        if not version1 or not version2:
            raise ValueError("版本不存在")
        
        if version1.regulation_id != version2.regulation_id:
            raise ValueError("两个版本不属于同一个法规")
        
        # 简单的文本差异分析
        import difflib
        diff = difflib.unified_diff(
            version1.content.splitlines(keepends=True),
            version2.content.splitlines(keepends=True),
            fromfile=f"v{version1.version_number}",
            tofile=f"v{version2.version_number}"
        )
        diff_text = ''.join(diff)
        
        return {
            "version1": version1.to_dict(),
            "version2": version2.to_dict(),
            "diff": diff_text,
            "changes": version2.changes
        }
    
    def repeal_regulation(self, regulation_id: str, reason: str, repealed_by: str = "system") -> bool:
        """废止法规"""
        latest_version = self.get_latest_version(regulation_id)
        if not latest_version:
            return False
        
        # 将最新版本标记为废止
        latest_version.status = "repealed"
        
        # 创建废止记录
        import uuid
        change_id = str(uuid.uuid4())[:8]
        change = RegulationChange(
            change_id=change_id,
            regulation_id=regulation_id,
            change_type="repeal",
            old_version_id=latest_version.version_id,
            description=f"废止法规: {reason}",
            reference=""
        )
        
        self.changes[change_id] = change
        if regulation_id not in self.regulation_changes:
            self.regulation_changes[regulation_id] = []
        self.regulation_changes[regulation_id].append(change_id)
        
        self._save_data()
        logger.info(f"废止法规成功: {regulation_id}")
        return True
    
    def get_changes(self, regulation_id: str) -> List[RegulationChange]:
        """获取法规变更记录"""
        changes = []
        for change_id in self.regulation_changes.get(regulation_id, []):
            change = self.changes.get(change_id)
            if change:
                changes.append(change)
        # 按时间排序
        changes.sort(key=lambda c: c.change_date, reverse=True)
        return changes
    
    def get_regulation_status(self, regulation_id: str) -> Dict[str, Any]:
        """获取法规状态"""
        latest_version = self.get_latest_version(regulation_id)
        if not latest_version:
            return {"status": "not_found", "message": "法规不存在"}
        
        changes = self.get_changes(regulation_id)
        
        return {
            "regulation_id": regulation_id,
            "latest_version": latest_version.to_dict(),
            "status": latest_version.status,
            "version_count": len(self.regulation_versions.get(regulation_id, [])),
            "last_change": changes[0].to_dict() if changes else None
        }
    
    def check_updates(self) -> List[Dict[str, Any]]:
        """检查需要更新的法规"""
        updates = []
        today = datetime.now()
        
        for regulation_id, version_ids in self.regulation_versions.items():
            latest_version = self.versions[version_ids[0]]
            
            # 检查是否过期
            if latest_version.expiry_date and latest_version.expiry_date < today:
                updates.append({
                    "regulation_id": regulation_id,
                    "type": "expired",
                    "message": f"法规已过期: {latest_version.title}",
                    "expiry_date": latest_version.expiry_date.isoformat()
                })
            
            # 检查是否即将过期（30天内）
            elif latest_version.expiry_date and (latest_version.expiry_date - today).days <= 30:
                updates.append({
                    "regulation_id": regulation_id,
                    "type": "expiring_soon",
                    "message": f"法规即将过期: {latest_version.title}",
                    "expiry_date": latest_version.expiry_date.isoformat(),
                    "days_left": (latest_version.expiry_date - today).days
                })
        
        return updates


# 全局实例
regulation_version_service = RegulationVersionService()