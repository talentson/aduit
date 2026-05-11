#!/usr/bin/env python3
"""Fix forensics.py"""
import os, shutil

API = r"E:\audit\app\api\v1\endpoints"
BK = os.path.join(API, "backups")
os.makedirs(BK, exist_ok=True)

# Backup
src = os.path.join(API, "forensics.py")
shutil.copy2(src, os.path.join(BK, "forensics.py.bak"))

# Write fixed forensics.py
with open(src, "w", encoding="utf-8") as f:
    f.write('''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""审计取证单API"""
from typing import Optional, Dict, Any
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
import uuid
from datetime import datetime

router = APIRouter(prefix="/api/v1/forensics", tags=["审计取证"])

class ForensicCreate(BaseModel):
    project_name: str
    audit_target: str
    audit_period: str
    matters: str

@router.post("/")
async def create_forensics(data: ForensicCreate) -> Dict[str, Any]:
    """创建审计取证单"""
    forensics_id = "F" + datetime.now().strftime("%Y%m%d%H%M%S")
    return {
        "success": True,
        "data": {
            "forensics_id": forensics_id,
            "project_name": data.project_name,
            "audit_target": data.audit_target,
            "audit_period": data.audit_period,
            "matters": data.matters,
            "status": "DRAFT",
            "created_at": datetime.now().isoformat()
        }
    }

@router.get("/")
async def list_forensics(project_id: Optional[str] = None) -> Dict[str, Any]:
    """获取取证单列表"""
    return {"success": True, "data": []}

@router.get("/{forensics_id}")
async def get_forensics(forensics_id: str) -> Dict[str, Any]:
    """获取取证单详情"""
    return {"success": False, "detail": "取证单不存在"}
''')

print("forensics.py fixed")
