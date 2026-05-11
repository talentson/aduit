from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from typing import Any, Dict, Optional

from app.api.deps import get_current_active_user
from app.api.models import success_response
from app.core.logger import logger

router = APIRouter(prefix="/document", tags=["文档管理"], dependencies=[Depends(get_current_active_user)])

_documents_db: Dict[str, Dict[str, Any]] = {}
_doc_counter = 0


def _next_doc_id() -> str:
    global _doc_counter
    _doc_counter += 1
    return f"doc_{_doc_counter:04d}"


@router.post("/parse")
async def upload_and_parse(file: UploadFile = File(...)):
    doc_id = _next_doc_id()
    content_bytes = await file.read()
    doc = {
        "id": doc_id,
        "filename": file.filename,
        "content_type": file.content_type,
        "size": len(content_bytes),
        "status": "parsed",
    }
    _documents_db[doc_id] = doc
    return success_response(doc, "文档上传解析成功")


@router.get("/list")
async def list_documents(
    type: Optional[str] = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    docs = list(_documents_db.values())
    if type:
        docs = [d for d in docs if type in d.get("content_type", "")]
    total = len(docs)
    return success_response({"items": docs[offset:offset + limit], "total": total})


@router.get("/{doc_id}/content")
async def get_document_content(doc_id: str):
    doc = _documents_db.get(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail=f"文档 {doc_id} 不存在")
    return success_response({"id": doc_id, "content": "", "filename": doc.get("filename")})


@router.get("/{doc_id}/preview")
async def preview_document(doc_id: str):
    doc = _documents_db.get(doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail=f"文档 {doc_id} 不存在")
    return success_response({"id": doc_id, "preview_url": f"/api/v1/document/{doc_id}/content"})


@router.delete("/{doc_id}")
async def delete_document(doc_id: str):
    if doc_id not in _documents_db:
        raise HTTPException(status_code=404, detail=f"文档 {doc_id} 不存在")
    del _documents_db[doc_id]
    return success_response(message="文档删除成功")


@router.post("/generate")
async def generate_report(data: Dict[str, Any]):
    return success_response({"task_id": f"gen_{_next_doc_id()}", "status": "processing"}, "报告生成任务已创建")
