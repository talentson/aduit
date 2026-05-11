import json
from app.core.logger import logger
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.auth.jwt import require_roles
from app.database import User, UserRole
from app.integrations.backup_restore import backup_restore_manager

router = APIRouter(prefix="/api/backup", tags=["备份还原"])
# logger migrated to app.core.logger
@router.get("/systems")
def list_supported_systems(
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> Dict[str, Any]:
    """列出所有支持的备份还原系统"""
    try:
        systems = backup_restore_manager.list_supported_systems()
        return {"success": True, "systems": systems}
    except Exception as e:
        logger.error(f"列出支持的系统失败: {str(e)}")


@router.post("/create")
async def create_backup(
    system_name: str = Form(..., description="系统名称"),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> Dict[str, Any]:
    """创建数据备份"""
    try:
        result = backup_restore_manager.create_backup(
            system_name=system_name,
            user_id=current_user.id,
            username=current_user.username,
        )
        return {"success": True, "result": result}
    except Exception as e:
        logger.error(f"创建备份失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))



@router.post("/restore")
async def restore_from_backup(
    system_name: str = Form(..., description="系统名称"),
    backup_file: UploadFile = File(..., description="备份文件"),
    config: Optional[str] = Form(None, description="配置参数（JSON格式）"),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> Dict[str, Any]:
    """从备份文件还原数据"""
    try:
        # 解析配置参数
        config_dict = {}
        if config:
            try:
                config_dict = json.loads(config)
            except json.JSONDecodeError:
                raise HTTPException(status_code=400, detail="config参数格式错误，应为JSON格式")

        # 保存上传的备份文件
        from app.core.config import config as app_config
        temp_dir = app_config.BASE_DIR / "data" / "temp"
        temp_dir.mkdir(parents=True, exist_ok=True)
        backup_path = temp_dir / backup_file.filename

        with open(backup_path, "wb") as f:
            content = await backup_file.read()
            f.write(content)

        # 执行还原操作
        result = backup_restore_manager.restore_from_backup(
            system_name=system_name,
            backup_file=str(backup_path),
            config=config_dict,
            user_id=current_user.id,
            username=current_user.username,
        )

        # 清理临时文件
        if backup_path.exists():
            backup_path.unlink()

        if not result.get("success"):
            raise HTTPException(status_code=500, detail=result.get("error"))

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"还原备份失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/validate")
async def validate_backup_file(
    system_name: str = Form(..., description="系统名称"),
    backup_file: UploadFile = File(..., description="备份文件"),
    current_user: User = Depends(require_roles(UserRole.ADMIN)),
) -> Dict[str, Any]:
    """验证备份文件"""
    try:
        # 保存上传的备份文件
        from app.core.config import config as app_config
        temp_dir = app_config.BASE_DIR / "data" / "temp"
        temp_dir.mkdir(parents=True, exist_ok=True)
        backup_path = temp_dir / backup_file.filename

        with open(backup_path, "wb") as f:
            content = await backup_file.read()
            f.write(content)

        # 创建还原实例并验证文件
        instance = backup_restore_manager.create_restore_instance(system_name, {})
        if not instance:
            raise HTTPException(status_code=400, detail=f"不支持的系统: {system_name}")

        # 解析备份文件
        data = instance.parse_backup_file(str(backup_path))

        # 验证数据
        is_valid = instance.validate_data(data)

        # 清理临时文件和实例
        if backup_path.exists():
            backup_path.unlink()
        instance.cleanup()

        return {
            "success": True,
            "valid": is_valid,
            "system": system_name,
            "backup_file": backup_file.filename,
            "data_info": {
                "system": data.get("system"),
                "backup_date": data.get("backup_date"),
                "data_size": len(str(data.get("data", {}))),
            },
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"验证备份文件失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
