from fastapi import APIRouter, HTTPException, Depends
from typing import Dict, List, Any
from app.core.service_config import get_service
from app.services.interfaces.audit_analyzer import AuditAnalyzerInterface

from app.api.deps import get_current_active_user

router = APIRouter(prefix="/audit", tags=["audit"],

    dependencies=[Depends(get_current_active_user)]

)


def get_audit_analyzer():
    """获取审计分析器服务"""
    try:
        return get_service(AuditAnalyzerInterface)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get audit analyzer service: {str(e)}")


@router.post("/analyze", response_model=List[Dict[str, Any]])
async def analyze_audit_data(data: Dict[str, Any], analyzer: AuditAnalyzerInterface = Depends(get_audit_analyzer)):
    """分析审计数据"""
    try:
        result = analyzer.analyze(data)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")


@router.post("/extract-key-info", response_model=Dict[str, Any])
async def extract_key_info(data: Dict[str, Any], analyzer: AuditAnalyzerInterface = Depends(get_audit_analyzer)):
    """提取关键信息"""
    try:
        result = analyzer.extract_key_info(data)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Key info extraction failed: {str(e)}")


@router.post("/match-rules", response_model=List[Dict[str, Any]])
async def match_rules(data: Dict[str, Any], analyzer: AuditAnalyzerInterface = Depends(get_audit_analyzer)):
    """匹配规则库"""
    try:
        result = analyzer.match_rules(data)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Rule matching failed: {str(e)}")
