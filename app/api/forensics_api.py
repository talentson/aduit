from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Any, Dict, List, Optional
from pydantic import BaseModel
import uuid
from datetime import datetime

from app.api.deps import get_current_active_user
from app.api.models import success_response
from app.core.logger import logger

router = APIRouter(prefix="/forensics", tags=["审计取证"], dependencies=[Depends(get_current_active_user)])

_forensics_db: Dict[str, Dict[str, Any]] = {}


class ForensicsCreate(BaseModel):
    title: str
    description: Optional[str] = ""
    project_id: Optional[str] = None
    forensics_type: Optional[str] = "general"
    evidence_items: Optional[List[Dict[str, Any]]] = []


@router.post("/")
async def create_forensics(data: ForensicsCreate):
    fid = f"forensics_{uuid.uuid4().hex[:8]}"
    record = {
        "id": fid,
        "title": data.title,
        "description": data.description,
        "project_id": data.project_id,
        "forensics_type": data.forensics_type,
        "evidence_items": data.evidence_items,
        "status": "draft",
        "legal_provisions": [],
        "created_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
    }
    _forensics_db[fid] = record
    return success_response(record, "取证记录创建成功")


@router.get("/")
async def list_forensics(
    project_id: Optional[str] = None,
    status: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    records = list(_forensics_db.values())
    if project_id:
        records = [r for r in records if r.get("project_id") == project_id]
    if status:
        records = [r for r in records if r.get("status") == status]
    total = len(records)
    start = (page - 1) * page_size
    return success_response({"items": records[start:start + page_size], "total": total})


@router.get("/{forensics_id}")
async def get_forensics(forensics_id: str):
    record = _forensics_db.get(forensics_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"取证记录 {forensics_id} 不存在")
    return success_response(record)


@router.put("/{forensics_id}")
async def update_forensics(forensics_id: str, data: Dict[str, Any]):
    record = _forensics_db.get(forensics_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"取证记录 {forensics_id} 不存在")
    record.update(data)
    record["updated_at"] = datetime.now().isoformat()
    return success_response(record, "取证记录更新成功")


@router.delete("/{forensics_id}")
async def delete_forensics(forensics_id: str):
    if forensics_id not in _forensics_db:
        raise HTTPException(status_code=404, detail=f"取证记录 {forensics_id} 不存在")
    del _forensics_db[forensics_id]
    return success_response(message="取证记录删除成功")


@router.post("/{forensics_id}/legal-provisions")
async def generate_legal_provisions(forensics_id: str):
    record = _forensics_db.get(forensics_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"取证记录 {forensics_id} 不存在")
    record["legal_provisions"] = [{"article": "自动生成", "description": "请通过AI助手获取详细法条"}]
    return success_response(record, "法条生成成功")


@router.post("/{forensics_id}/ai-assistance")
async def ai_assistance(forensics_id: str, data: Dict[str, Any]):
    record = _forensics_db.get(forensics_id)
    if not record:
        raise HTTPException(status_code=404, detail=f"取证记录 {forensics_id} 不存在")
    query = data.get("query", "")
    return success_response({"answer": "AI助手暂时不可用，请稍后再试", "query": query})
