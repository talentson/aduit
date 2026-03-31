import os
import json
import hashlib
from typing import List, Optional, Dict, Any, Callable
from pathlib import Path
from datetime import datetime
from ..models.report_models import (
    ReportType, ReportStatus, RiskLevel,
    ReportMetadata, ReportSummary, ReportFile, ReportDetail
)


class ReportManager:
    """报告管理器 - 负责报告的存储、查询和管理"""
    
    def __init__(self, storage_dir: str = "outputs/bid_review"):
        self.storage_dir = Path(storage_dir)
        self.metadata_dir = self.storage_dir / "metadata"
        self._init_directories()
    
    def _init_directories(self):
        """初始化存储目录"""
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.metadata_dir.mkdir(parents=True, exist_ok=True)
    
    def _generate_report_id(self) -> str:
        """生成唯一的报告ID"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        random_str = hashlib.md5(os.urandom(16)).hexdigest()[:8]
        return f"REP_{timestamp}_{random_str}"
    
    def _get_metadata_path(self, report_id: str) -> Path:
        """获取报告元数据文件路径"""
        return self.metadata_dir / f"{report_id}.json"
    
    def _save_metadata(self, report_id: str, metadata: Dict[str, Any]):
        """保存报告元数据"""
        metadata_path = self._get_metadata_path(report_id)
        with open(metadata_path, 'w', encoding='utf-8') as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2, default=str)
    
    def _load_metadata(self, report_id: str) -> Optional[Dict[str, Any]]:
        """加载报告元数据"""
        metadata_path = self._get_metadata_path(report_id)
        if metadata_path.exists():
            with open(metadata_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        return None
    
    def register_report(
        self,
        report_name: str,
        report_type: ReportType,
        file_path: str,
        created_by: Optional[str] = None,
        summary: Optional[str] = None,
        risk_level: Optional[RiskLevel] = None,
        risk_score: float = 0.0,
        tags: Optional[List[str]] = None
    ) -> str:
        """
        注册一个新报告
        
        Args:
            report_name: 报告名称
            report_type: 报告类型
            file_path: 报告文件路径
            created_by: 创建者
            summary: 报告摘要
            risk_level: 风险等级
            risk_score: 风险评分
            tags: 标签列表
            
        Returns:
            报告ID
        """
        report_id = self._generate_report_id()
        file_path_obj = Path(file_path)
        
        metadata = {
            "report_id": report_id,
            "report_name": report_name,
            "report_type": report_type.value,
            "status": ReportStatus.COMPLETED.value,
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
            "created_by": created_by,
            "file_path": str(file_path_obj.absolute()),
            "file_size": file_path_obj.stat().st_size if file_path_obj.exists() else 0,
            "summary": summary,
            "risk_level": risk_level.value if risk_level else None,
            "risk_score": risk_score,
            "tags": tags or [],
            "file_count": 1
        }
        
        self._save_metadata(report_id, metadata)
        return report_id
    
    def get_report_summary(self, report_id: str) -> Optional[ReportSummary]:
        """获取报告摘要"""
        metadata = self._load_metadata(report_id)
        if not metadata:
            return None
        
        return ReportSummary(
            report_id=metadata["report_id"],
            report_name=metadata["report_name"],
            report_type=ReportType(metadata["report_type"]),
            status=ReportStatus(metadata["status"]),
            created_at=datetime.fromisoformat(metadata["created_at"]),
            file_path=metadata["file_path"],
            file_size=metadata["file_size"],
            summary=metadata.get("summary"),
            risk_level=RiskLevel(metadata["risk_level"]) if metadata.get("risk_level") else None,
            risk_score=metadata.get("risk_score", 0.0),
            tags=metadata.get("tags", [])
        )
    
    def get_report_detail(self, report_id: str) -> Optional[ReportDetail]:
        """获取报告详细信息"""
        metadata = self._load_metadata(report_id)
        if not metadata:
            return None
        
        content = None
        file_path = Path(metadata["file_path"])
        if file_path.exists():
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
            except Exception:
                pass
        
        report_metadata = ReportMetadata(
            report_type=ReportType(metadata["report_type"]),
            status=ReportStatus(metadata["status"]),
            created_at=datetime.fromisoformat(metadata["created_at"]),
            updated_at=datetime.fromisoformat(metadata["updated_at"]),
            created_by=metadata.get("created_by"),
            file_count=metadata.get("file_count", 1),
            risk_level=RiskLevel(metadata["risk_level"]) if metadata.get("risk_level") else None,
            risk_score=metadata.get("risk_score", 0.0),
            tags=metadata.get("tags", [])
        )
        
        return ReportDetail(
            report_id=metadata["report_id"],
            report_name=metadata["report_name"],
            report_type=ReportType(metadata["report_type"]),
            status=ReportStatus(metadata["status"]),
            created_at=datetime.fromisoformat(metadata["created_at"]),
            updated_at=datetime.fromisoformat(metadata["updated_at"]),
            created_by=metadata.get("created_by"),
            file_path=metadata["file_path"],
            file_size=metadata["file_size"],
            content=content,
            metadata=report_metadata,
            summary=metadata.get("summary"),
            risk_level=RiskLevel(metadata["risk_level"]) if metadata.get("risk_level") else None,
            risk_score=metadata.get("risk_score", 0.0),
            tags=metadata.get("tags", [])
        )
    
    def list_reports(
        self,
        report_type: Optional[ReportType] = None,
        status: Optional[ReportStatus] = None,
        risk_level: Optional[RiskLevel] = None,
        search_keyword: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        tags: Optional[List[str]] = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        limit: Optional[int] = None,
        offset: int = 0
    ) -> List[ReportSummary]:
        """
        列出报告，支持多种筛选和排序条件
        
        Args:
            report_type: 报告类型筛选
            status: 状态筛选
            risk_level: 风险等级筛选
            search_keyword: 搜索关键词
            start_date: 开始日期
            end_date: 结束日期
            tags: 标签筛选
            sort_by: 排序字段
            sort_order: 排序方向
            limit: 返回数量限制
            offset: 偏移量
            
        Returns:
            报告摘要列表
        """
        reports = []
        
        for metadata_file in self.metadata_dir.glob("*.json"):
            try:
                with open(metadata_file, 'r', encoding='utf-8') as f:
                    metadata = json.load(f)
                
                created_at = datetime.fromisoformat(metadata["created_at"])
                
                if report_type and metadata["report_type"] != report_type.value:
                    continue
                
                if status and metadata["status"] != status.value:
                    continue
                
                if risk_level and metadata.get("risk_level") != risk_level.value:
                    continue
                
                if search_keyword:
                    keyword = search_keyword.lower()
                    if (keyword not in metadata["report_name"].lower() and
                        keyword not in (metadata.get("summary") or "").lower() and
                        not any(keyword in tag.lower() for tag in metadata.get("tags", []))):
                        continue
                
                if start_date and created_at < start_date:
                    continue
                
                if end_date and created_at > end_date:
                    continue
                
                if tags:
                    report_tags = metadata.get("tags", [])
                    if not any(tag in report_tags for tag in tags):
                        continue
                
                reports.append(ReportSummary(
                    report_id=metadata["report_id"],
                    report_name=metadata["report_name"],
                    report_type=ReportType(metadata["report_type"]),
                    status=ReportStatus(metadata["status"]),
                    created_at=created_at,
                    file_path=metadata["file_path"],
                    file_size=metadata["file_size"],
                    summary=metadata.get("summary"),
                    risk_level=RiskLevel(metadata["risk_level"]) if metadata.get("risk_level") else None,
                    risk_score=metadata.get("risk_score", 0.0),
                    tags=metadata.get("tags", [])
                ))
                
            except Exception:
                continue
        
        sort_key_map = {
            "created_at": lambda x: x.created_at,
            "report_name": lambda x: x.report_name,
            "risk_score": lambda x: x.risk_score,
            "file_size": lambda x: x.file_size
        }
        
        key_func = sort_key_map.get(sort_by, sort_key_map["created_at"])
        reports.sort(key=key_func, reverse=(sort_order == "desc"))
        
        if offset > 0:
            reports = reports[offset:]
        
        if limit:
            reports = reports[:limit]
        
        return reports
    
    def delete_report(self, report_id: str) -> bool:
        """删除报告"""
        metadata = self._load_metadata(report_id)
        if not metadata:
            return False
        
        try:
            file_path = Path(metadata["file_path"])
            if file_path.exists():
                file_path.unlink()
            
            metadata_path = self._get_metadata_path(report_id)
            if metadata_path.exists():
                metadata_path.unlink()
            
            return True
        except Exception:
            return False
    
    def update_report(
        self,
        report_id: str,
        report_name: Optional[str] = None,
        status: Optional[ReportStatus] = None,
        summary: Optional[str] = None,
        risk_level: Optional[RiskLevel] = None,
        risk_score: Optional[float] = None,
        tags: Optional[List[str]] = None
    ) -> bool:
        """更新报告信息"""
        metadata = self._load_metadata(report_id)
        if not metadata:
            return False
        
        if report_name:
            metadata["report_name"] = report_name
        
        if status:
            metadata["status"] = status.value
        
        if summary is not None:
            metadata["summary"] = summary
        
        if risk_level:
            metadata["risk_level"] = risk_level.value
        
        if risk_score is not None:
            metadata["risk_score"] = risk_score
        
        if tags is not None:
            metadata["tags"] = tags
        
        metadata["updated_at"] = datetime.now().isoformat()
        self._save_metadata(report_id, metadata)
        return True
    
    def get_statistics(self) -> Dict[str, Any]:
        """获取报告统计信息"""
        total = 0
        by_type = {t.value: 0 for t in ReportType}
        by_status = {s.value: 0 for s in ReportStatus}
        by_risk = {r.value: 0 for r in RiskLevel}
        
        for metadata_file in self.metadata_dir.glob("*.json"):
            try:
                with open(metadata_file, 'r', encoding='utf-8') as f:
                    metadata = json.load(f)
                
                total += 1
                by_type[metadata["report_type"]] = by_type.get(metadata["report_type"], 0) + 1
                by_status[metadata["status"]] = by_status.get(metadata["status"], 0) + 1
                
                risk_level = metadata.get("risk_level")
                if risk_level:
                    by_risk[risk_level] = by_risk.get(risk_level, 0) + 1
                
            except Exception:
                continue
        
        return {
            "total_reports": total,
            "by_type": by_type,
            "by_status": by_status,
            "by_risk": by_risk
        }
    
    def get_all_tags(self) -> List[str]:
        """获取所有标签"""
        tags = set()
        
        for metadata_file in self.metadata_dir.glob("*.json"):
            try:
                with open(metadata_file, 'r', encoding='utf-8') as f:
                    metadata = json.load(f)
                
                for tag in metadata.get("tags", []):
                    tags.add(tag)
            except Exception:
                continue
        
        return sorted(list(tags))
