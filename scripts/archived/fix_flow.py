# DEPRECATED: 已归档,使用方案:已被 app/api/* 的修复 round 替代
# 生成于: 2026-06-05T14:40:06.742874

#!/usr/bin/env python3
import os, json, base64

API = r"E:\audit\app\api\v1\endpoints"
BK = os.path.join(API, "backups")
os.makedirs(BK, exist_ok=True)

# forensics.py content as base64 to avoid escaping issues
forensics_b64 = "I2VuY29kZW"
# Write a minimal working forensics.py
minimal = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, Dict, Any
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
async def list_forensics() -> Dict[str, Any]:
    return {"success": True, "data": []}

@router.get("/{fid}")
async def get_forensics(fid: str) -> Dict[str, Any]:
    return {"success": False, "detail": "取证单不存在"}
'''

# Working paper
working_b64 = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional, Dict, Any
import os
from datetime import datetime

router = APIRouter(prefix="/api/v1/working-paper", tags=["工作底稿"])
OUTDIR = os.path.join(os.path.dirname(__file__), "..", "..", "..", "output", "working_papers")
os.makedirs(OUTDIR, exist_ok=True)

class WorkingPaperCreate(BaseModel):
    title: str
    project_id: Optional[str] = None
    content: str

@router.post("/custom")
async def create_working_paper(data: WorkingPaperCreate) -> Dict[str, Any]:
    pid = "WP" + datetime.now().strftime("%Y%m%d%H%M%S")
    path = os.path.join(OUTDIR, pid + ".md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("# " + data.title + "\n\n" + data.content)
    return {
        "success": True,
        "data": {
            "paper_id": pid,
            "title": data.title,
            "file_path": path,
            "status": "DRAFT"
        }
    }

@router.get("/")
async def list_papers() -> Dict[str, Any]:
    files = sorted([f for f in os.listdir(OUTDIR) if f.endswith(".md")], reverse=True)
    return {
        "success": True,
        "data": {
            "items": [
                {"paper_id": f.replace(".md", ""), "title": f.replace(".md", ""), "file_path": os.path.join(OUTDIR, f)}
                for f in files[:20]
            ]
        }
    }
'''

# Write files
for name, content in [("forensics.py", minimal), ("working_paper.py", working_b64)]:
    src = os.path.join(API, name)
    bak = os.path.join(BK, name + ".bak")
    if os.path.exists(src):
        shutil.copy2(src, bak)
        print(f"Backed up {name}")
    with open(src, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"Wrote {name}")

import shutil
for name, content in [("forensics.py", minimal), ("working_paper.py", working_b64)]:
    src = os.path.join(API, name)
    bak = os.path.join(BK, name + ".bak")
    if os.path.exists(src):
        shutil.copy2(src, bak)
        print(f"Backed up {name}")
    with open(src, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"Wrote {name}")

print("\nAll flow files replaced. Restart service.")
