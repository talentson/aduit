# 银行流水分析API端点

from fastapi import APIRouter, Depends, HTTPException, File, UploadFile
from typing import Dict, Any, List
from app.services.bank_flow_analyzer import bank_flow_analyzer
from app.utils.security import input_validator
from app.auth.jwt import get_current_user
from app.database import User

router = APIRouter()


@router.post("/analyze")
async def analyze_bank_flow(
    files: List[UploadFile] = File(...),
    current_user: User = Depends(get_current_user)
) -> Dict[str, Any]:
    """分析银行流水
    
    上传银行流水文件，分析资金流向和异常。
    """
    try:
        # 验证文件类型和大小
        allowed_extensions = [".csv", ".xlsx", ".xls"]
        max_file_size = 10 * 1024 * 1024  # 10MB
        
        for file in files:
            # 验证文件扩展名
            if not input_validator.validate_file_extension(file.filename, allowed_extensions):
                raise HTTPException(status_code=400, detail=f"不支持的文件类型: {file.filename}")
            
            # 验证文件大小
            content = await file.read()
            if len(content) > max_file_size:
                raise HTTPException(status_code=400, detail=f"文件大小超过限制: {file.filename}")
            
            # 重置文件指针
            await file.seek(0)
        
        # 保存上传的文件
        file_paths = []
        for file in files:
            # 保存文件到临时目录
            import tempfile
            import os
            with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(file.filename)[1]) as temp_file:
                content = await file.read()
                temp_file.write(content)
                file_paths.append(temp_file.name)
        
        # 分析银行流水
        result = bank_flow_analyzer.analyze(file_paths)
        
        # 清理临时文件
        for path in file_paths:
            try:
                os.remove(path)
            except OSError:
                pass
        
        return {
            "success": True,
            "data": result
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail="分析银行流水失败")


@router.post("/visualize")
async def visualize_bank_flow(data: Dict[str, Any]) -> Dict[str, Any]:
    """可视化银行流水
    
    生成银行流水的可视化结果。
    """
    try:
        result = bank_flow_analyzer.visualize(data)
        return {
            "success": True,
            "data": result
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
