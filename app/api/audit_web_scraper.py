"""
AI网页爬虫API - 基于Page-Agent理念
用于自动抓取国家各级审计机关官方网站和审计相关自媒体内容
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.services.audit_web_scraper import AuditTarget, web_scraper
from app.services.knowledge_base import AuditKnowledgeBase

from app.api.deps import get_current_active_user

router = APIRouter(

    dependencies=[Depends(get_current_active_user)]

)


class SaveScrapedDataRequest(BaseModel):
    url: str
    items: List[Dict[str, Any]]
    target_name: str = ""


class AddTargetRequest(BaseModel):
    name: str
    url: str
    target_type: str  # website, wechat, social_media
    category: str  # national, provincial, municipal, media
    description: str = ""


class ScrapingTaskRequest(BaseModel):
    target_type: Optional[str] = None
    category: Optional[str] = None
    max_items: int = 20


@router.get("/targets")
async def get_targets(
    target_type: str = Query(None, description="过滤类型: website, wechat, social_media"),
    category: str = Query(None, description="过滤类别: national, provincial, municipal, media")
):
    """获取所有审计目标列表"""
    targets = web_scraper.get_targets(target_type, category)
    return {
        "total": len(targets),
        "targets": [t.to_dict() for t in targets]
    }


@router.post("/targets")
async def add_target(request: AddTargetRequest):
    """添加新的爬取目标"""
    target = AuditTarget(
        name=request.name,
        url=request.url,
        target_type=request.target_type,
        category=request.category,
        description=request.description
    )
    web_scraper.add_target(target)
    return {"success": True, "message": f"已添加目标: {request.name}"}


@router.get("/targets/{target_name}")
async def get_target_detail(target_name: str):
    """获取特定目标的详细信息"""
    targets = web_scraper.get_targets()
    for target in targets:
        if target.name == target_name:
            return target.to_dict()
    raise HTTPException(status_code=404, detail=f"目标不存在: {target_name}")


@router.get("/scraped/files")
async def get_scraped_files():
    """获取已爬取的文件列表"""
    files = web_scraper.get_scraped_files()
    return {"total": len(files), "files": files}


@router.get("/scraped/data/{filename}")
async def get_scraped_data(filename: str):
    """获取特定爬取文件的数据"""
    filepath = os.path.join(web_scraper.data_dir, filename)
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="文件不存在")
    
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data


@router.get("/sources/national")
async def get_national_sources():
    """获取国家级审计机关列表"""
    targets = web_scraper.get_targets(category="national")
    return {
        "total": len(targets),
        "sources": [t.to_dict() for t in targets]
    }


@router.get("/sources/provincial")
async def get_provincial_sources():
    """获取省级审计机关列表"""
    targets = web_scraper.get_targets(category="provincial")
    return {
        "total": len(targets),
        "sources": [t.to_dict() for t in targets]
    }


@router.get("/sources/media")
async def get_media_sources():
    """获取审计相关媒体列表"""
    targets = web_scraper.get_targets(category="media")
    return {
        "total": len(targets),
        "sources": [t.to_dict() for t in targets]
    }


@router.post("/scrape/start")
async def start_scrape_task(
    target_type: str = Query(..., description="爬取类型: website, wechat, social_media"),
    category: str = Query(None, description="爬取类别: national, provincial, municipal, media"),
    keyword: str = Query("", description="搜索关键词")
):
    """
    启动爬取任务
    注意: 实际爬取需要配置Playwright或其他浏览器自动化工具
    """
    targets = web_scraper.get_targets(target_type, category)
    
    if not targets:
        return {
            "success": False,
            "message": f"没有找到匹配的目标: type={target_type}, category={category}"
        }
    
    # 返回任务信息，实际爬取需要前端配合
    return {
        "success": True,
        "message": f"找到 {len(targets)} 个目标待爬取",
        "task_id": f"scrape_{int(os.times().elapsed * 1000)}",
        "targets": [t.to_dict() for t in targets[:10]],
        "note": "请在浏览器环境中使用Playwright执行实际爬取"
    }


@router.get("/status")
async def get_scraper_status():
    """获取爬虫状态"""
    targets = web_scraper.get_targets()
    files = web_scraper.get_scraped_files()
    
    return {
        "status": "ready",
        "total_targets": len(targets),
        "targets_by_type": {
            "website": len([t for t in targets if t.target_type == "website"]),
            "wechat": len([t for t in targets if t.target_type == "wechat"]),
            "social_media": len([t for t in targets if t.target_type == "social_media"])
        },
        "targets_by_category": {
            "national": len([t for t in targets if t.category == "national"]),
            "provincial": len([t for t in targets if t.category == "provincial"]),
            "municipal": len([t for t in targets if t.category == "municipal"]),
            "media": len([t for t in targets if t.category == "media"])
        },
        "scraped_files": len(files),
        "data_directory": web_scraper.data_dir
    }


@router.post("/save")
async def save_scraped_data(request: SaveScrapedDataRequest):
    """保存爬取的数据"""
    target = AuditTarget(
        name=request.target_name or request.url,
        url=request.url,
        target_type="website",
        category="scraped",
        description="爬取的数据"
    )
    
    filepath = web_scraper.save_scraped_data(target, request.items)
    return {
        "success": True,
        "message": f"已保存 {len(request.items)} 条数据",
        "filepath": filepath
    }


@router.post("/import-to-knowledge")
async def import_to_knowledge(filename: str = Query(..., description="要导入的文件名")):
    """将爬取的数据导入知识库"""
    filepath = os.path.join(web_scraper.data_dir, filename)
    
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="文件不存在")
    
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        kb = AuditKnowledgeBase()
        
        # 提取内容并导入
        items = data.get("items", [])
        imported_count = 0
        
        for item in items:
            content = item.get("content", "")
            if content:
                kb.add_custom_content(content, "web_scraping")
                imported_count += 1
        
        return {
            "success": True,
            "message": f"成功导入 {imported_count} 条内容到知识库",
            "imported": imported_count
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"导入失败: {str(e)}")
