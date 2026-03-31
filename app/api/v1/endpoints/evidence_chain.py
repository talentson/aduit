from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Dict, Any, List, Optional
from uuid import UUID
from app.services.evidence_service import get_evidence_service, EvidenceChainService
from app.core.logger import logger
from app.auth.jwt import get_current_user
from app.database.models import User

router = APIRouter()


@router.get("/{evidence_id}/chain")
async def get_evidence_chain(
    evidence_id: str,
    max_depth: int = Query(10, ge=1, le=20),
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """从指定证据开始，追溯所有相关的证据链条，返回可用于可视化的数据结构"""
    try:
        service = await get_evidence_service()
        
        try:
            evidence_uuid = UUID(evidence_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="无效的证据ID格式")
        
        chain = await service.build_evidence_chain(
            conclusion_id=evidence_uuid,
            max_depth=max_depth
        )
        
        return {
            "success": True,
            "data": chain
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取证据链失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{evidence_id}/chain/visualize")
async def visualize_evidence_chain(
    evidence_id: str,
    max_depth: int = Query(10, ge=1, le=20),
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """返回D3.js兼容的节点和边数据，用于前端渲染证据链图"""
    try:
        service = await get_evidence_service()
        
        try:
            evidence_uuid = UUID(evidence_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="无效的证据ID格式")
        
        chain = await service.build_evidence_chain(
            conclusion_id=evidence_uuid,
            max_depth=max_depth
        )
        
        visualization_data = await service.visualize_chain(chain)
        
        return {
            "success": True,
            "data": visualization_data
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取证据链可视化数据失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{evidence_id}/relations")
async def get_evidence_relations(
    evidence_id: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """返回与指定证据相关的所有关系，包括支持关系、时间关系等"""
    try:
        service = await get_evidence_service()
        
        try:
            evidence_uuid = UUID(evidence_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="无效的证据ID格式")
        
        evidence_data = await service.get_evidence(evidence_uuid)
        if not evidence_data:
            raise HTTPException(status_code=404, detail="证据不存在")
        
        relations = await service.discover_relations(evidence_uuid)
        
        return {
            "success": True,
            "data": {
                "evidence": evidence_data,
                "relations": relations,
                "total_relations": len(relations)
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取证据关联关系失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/project/{project_id}/chains")
async def get_project_evidence_chains(
    project_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """返回项目中所有证据的关联图谱，用于全局视图"""
    try:
        return {
            "success": True,
            "data": {
                "project_id": project_id,
                "chains": [],
                "total": 0,
                "message": "项目级别证据链功能开发中"
            }
        }
    except Exception as e:
        logger.error(f"获取项目证据链失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{evidence_id}/verify")
async def verify_evidence_chain(
    evidence_id: str,
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """检查证据链是否完整，所有证据是否都有足够的支撑关系"""
    try:
        service = await get_evidence_service()
        
        try:
            evidence_uuid = UUID(evidence_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="无效的证据ID格式")
        
        chain = await service.build_evidence_chain(
            conclusion_id=evidence_uuid,
            max_depth=10
        )
        
        return {
            "success": True,
            "data": {
                "evidence_id": evidence_id,
                "is_complete": chain.get("is_complete", False),
                "evidence_count": len(chain.get("evidences", [])),
                "relation_count": len(chain.get("relations", [])),
                "verification_result": "完整" if chain.get("is_complete") else "不完整"
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"验证证据链失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
