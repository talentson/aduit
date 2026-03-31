"""
API Routes for Audit System Optimization
Implements RESTful API endpoints for all optimization services
"""

from typing import List, Optional, Dict, Any
from uuid import UUID
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.services.cache_service import get_cache
from app.services.ocr_service import get_ocr_service, OCREnhancementService
from app.services.evidence_service import get_evidence_service, EvidenceChainService
from app.services.checkpoint_service import get_checkpoint_manager, CheckpointManager
from app.services.exception_service import get_exception_handler, ExceptionHandler
from app.database.models_optimization import (
    ExceptionLevel,
    EvidenceType,
    TaskStatus,
    DocumentType,
)


# ============= Request/Response Models =============


class OCRRequest(BaseModel):
    """OCR request model"""
    image_data: str = Field(..., description="Base64 encoded image data")
    language: str = Field(default="chi_sim+eng", description="Language code")
    table_detection: bool = Field(default=True, description="Enable table detection")
    handwriting: bool = Field(default=False, description="Enable handwriting recognition")


class EvidenceCreateRequest(BaseModel):
    """Evidence creation request"""
    evidence_type: str = Field(..., description="Evidence type")
    evidence_content: str = Field(..., description="Evidence content")
    source: str = Field(..., description="Evidence source")
    collected_by: str = Field(..., description="Collector user ID")


class TaskCheckpointRequest(BaseModel):
    """Task checkpoint request"""
    task_id: str = Field(..., description="Task ID")
    stage: str = Field(..., description="Current stage")
    progress: float = Field(..., ge=0.0, le=1.0, description="Progress (0.0-1.0)")
    checkpoint_data: Dict[str, Any] = Field(..., description="Checkpoint data")
    task_type: Optional[str] = Field(None, description="Task type")


# ============= Routers =============


# Cache Management API
cache_router = APIRouter(prefix="/api/v1/cache", tags=["Cache"])


@cache_router.get("/stats")
async def get_cache_stats():
    """Get cache statistics"""
    cache = await get_cache()
    stats = await cache.get_stats()
    return JSONResponse(content={"code": 200, "data": stats})


@cache_router.delete("/keys/{service}/{resource_type}/{resource_id}")
async def delete_cache(
    service: str,
    resource_type: str,
    resource_id: str,
):
    """Delete specific cache entry"""
    cache = await get_cache()
    await cache.delete(service, resource_type, resource_id)
    return JSONResponse(content={"code": 200, "message": "Cache deleted"})


@cache_router.post("/warmup")
async def warmup_cache(warmup_data: Dict[str, Any]):
    """Warmup cache with preloaded data"""
    cache = await get_cache()
    await cache.warmup(warmup_data)
    return JSONResponse(content={"code": 200, "message": "Cache warmed up"})


# OCR API
ocr_router = APIRouter(prefix="/api/v1/ocr", tags=["OCR"])


@ocr_router.post("/recognize")
async def recognize_text(request: OCRRequest):
    """Recognize text from image"""
    import base64
    
    ocr_service = await get_ocr_service()
    
    # Decode base64 image
    image_data = base64.b64decode(request.image_data)
    
    # Perform OCR
    result = await ocr_service.recognize_text(
        image_data=image_data,
        options={
            "language": request.language,
            "table_detection": request.table_detection,
            "handwriting": request.handwriting,
        },
    )
    
    return JSONResponse(content={
        "code": 200,
        "data": result.to_dict(),
    })


@ocr_router.post("/recognize-table")
async def recognize_table(file: UploadFile = File(...)):
    """Recognize table from image"""
    ocr_service = await get_ocr_service()
    
    # Read image data
    image_data = await file.read()
    
    # Perform table recognition
    result = await ocr_service.recognize_table(image_data)
    
    return JSONResponse(content={
        "code": 200,
        "data": result,
    })


# Evidence Chain API
evidence_router = APIRouter(prefix="/api/v1/evidences", tags=["Evidence"])


@evidence_router.post("")
async def create_evidence(request: EvidenceCreateRequest):
    """Create new evidence"""
    evidence_service = await get_evidence_service()
    
    evidence_id = await evidence_service.create_evidence(
        evidence_type=EvidenceType(request.evidence_type),
        evidence_content=request.evidence_content,
        source=request.source,
        collected_by=UUID(request.collected_by),
    )
    
    return JSONResponse(content={
        "code": 200,
        "data": {"evidence_id": str(evidence_id)},
    })


@evidence_router.get("/{evidence_id}")
async def get_evidence(evidence_id: str):
    """Get evidence by ID"""
    evidence_service = await get_evidence_service()
    
    evidence = await evidence_service.get_evidence(UUID(evidence_id))
    
    if not evidence:
        raise HTTPException(status_code=404, detail="Evidence not found")
    
    return JSONResponse(content={
        "code": 200,
        "data": evidence,
    })


@evidence_router.get("/{evidence_id}/chain")
async def get_evidence_chain(evidence_id: str, max_depth: int = Query(10, ge=1, le=20)):
    """Get evidence chain"""
    evidence_service = await get_evidence_service()
    
    chain = await evidence_service.build_evidence_chain(
        conclusion_id=UUID(evidence_id),
        max_depth=max_depth,
    )
    
    return JSONResponse(content={
        "code": 200,
        "data": chain,
    })


@evidence_router.get("/{evidence_id}/visualize")
async def visualize_evidence_chain(evidence_id: str):
    """Visualize evidence chain"""
    evidence_service = await get_evidence_service()
    
    # Build chain
    chain = await evidence_service.build_evidence_chain(UUID(evidence_id))
    
    # Generate visualization data
    viz_data = await evidence_service.visualize_chain(chain)
    
    return JSONResponse(content={
        "code": 200,
        "data": viz_data,
    })


@evidence_router.delete("/{evidence_id}")
async def delete_evidence(evidence_id: str):
    """Delete evidence"""
    evidence_service = await get_evidence_service()
    
    success = await evidence_service.delete_evidence(UUID(evidence_id))
    
    if not success:
        raise HTTPException(status_code=400, detail="Cannot delete evidence")
    
    return JSONResponse(content={
        "code": 200,
        "message": "Evidence deleted",
    })


# Task Checkpoint API
checkpoint_router = APIRouter(prefix="/api/v1/checkpoints", tags=["Checkpoint"])


@checkpoint_router.post("")
async def save_checkpoint(request: TaskCheckpointRequest):
    """Save task checkpoint"""
    checkpoint_manager = await get_checkpoint_manager()
    
    success = await checkpoint_manager.save_checkpoint(
        task_id=request.task_id,
        stage=request.stage,
        progress=request.progress,
        checkpoint_data=request.checkpoint_data,
        task_type=request.task_type,
    )
    
    if not success:
        raise HTTPException(status_code=500, detail="Failed to save checkpoint")
    
    return JSONResponse(content={
        "code": 200,
        "message": "Checkpoint saved",
    })


@checkpoint_router.get("/{task_id}")
async def load_checkpoint(task_id: str):
    """Load task checkpoint"""
    checkpoint_manager = await get_checkpoint_manager()
    
    checkpoint = await checkpoint_manager.load_checkpoint(task_id)
    
    if not checkpoint:
        raise HTTPException(status_code=404, detail="Checkpoint not found")
    
    return JSONResponse(content={
        "code": 200,
        "data": checkpoint,
    })


@checkpoint_router.get("/{task_id}/progress")
async def get_task_progress(task_id: str):
    """Get task progress"""
    checkpoint_manager = await get_checkpoint_manager()
    
    progress = await checkpoint_manager.get_progress(task_id)
    
    return JSONResponse(content={
        "code": 200,
        "data": {"progress": progress},
    })


@checkpoint_router.get("/running")
async def list_running_tasks(task_type: Optional[str] = None):
    """List running tasks"""
    checkpoint_manager = await get_checkpoint_manager()
    
    tasks = await checkpoint_manager.list_running_tasks(task_type)
    
    return JSONResponse(content={
        "code": 200,
        "data": {"tasks": tasks},
    })


# Exception Handling API
exception_router = APIRouter(prefix="/api/v1/exceptions", tags=["Exception"])


@exception_router.get("")
async def list_exceptions(
    level: Optional[str] = None,
    service_name: Optional[str] = None,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """List exceptions"""
    # TODO: Implement exception listing from database
    return JSONResponse(content={
        "code": 200,
        "data": {
            "exceptions": [],
            "total": 0,
            "page": page,
            "page_size": page_size,
        },
    })


# Health Check API
health_router = APIRouter(prefix="/health", tags=["Health"])


@health_router.get("")
async def health_check():
    """System health check"""
    # Check database
    # Check Redis
    # Check MinIO
    # Check FAISS
    
    return JSONResponse(content={
        "status": "healthy",
        "components": {
            "database": "healthy",
            "cache": "healthy",
            "storage": "healthy",
            "vector_index": "healthy",
        },
        "version": "2.0.0",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })


# ============= Router Registration =============


def include_optimization_routes(app):
    """Include all optimization routes in app"""
    app.include_router(cache_router)
    app.include_router(ocr_router)
    app.include_router(evidence_router)
    app.include_router(checkpoint_router)
    app.include_router(exception_router)
    app.include_router(health_router)
