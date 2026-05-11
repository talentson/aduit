"""
案例分类和标签API
"""

from typing import List, Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Query

from app.services.case_category_service import case_category_service

router = APIRouter(prefix="/case-categories", tags=["case_categories"])


@router.get("/", response_model=List[Dict[str, Any]])
def get_case_categories():
    """
    获取案例分类树
    """
    try:
        categories = case_category_service.get_category_tree()
        return categories
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取案例分类失败: {str(e)}")


@router.post("/", response_model=Dict[str, Any])
def create_case_category(
    name: str,
    parent_id: Optional[str] = None,
    description: str = ""
):
    """
    创建案例分类
    """
    try:
        category = case_category_service.add_category(name, parent_id, description)
        return category.to_dict()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"创建案例分类失败: {str(e)}")


@router.put("/{category_id}", response_model=Dict[str, Any])
def update_case_category(
    category_id: str,
    name: Optional[str] = None,
    description: Optional[str] = None
):
    """
    更新案例分类
    """
    try:
        success = case_category_service.update_category(category_id, name, description)
        if not success:
            raise HTTPException(status_code=404, detail="分类不存在")
        category = case_category_service.get_category(category_id)
        return category.to_dict()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"更新案例分类失败: {str(e)}")


@router.delete("/{category_id}")
def delete_case_category(category_id: str):
    """
    删除案例分类
    """
    try:
        success = case_category_service.delete_category(category_id)
        if not success:
            raise HTTPException(status_code=404, detail="分类不存在")
        return {"message": "分类删除成功"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"删除案例分类失败: {str(e)}")


@router.get("/tags/list", response_model=List[Dict[str, Any]])
def get_tags(category: Optional[str] = None):
    """
    获取标签列表
    """
    try:
        tags = case_category_service.get_tags(category)
        return tags
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取标签失败: {str(e)}")


@router.post("/tags")
def create_tag(
    name: str,
    category: str = "default",
    description: str = ""
):
    """
    创建标签
    """
    try:
        case_category_service.add_tag(name, category, description)
        return {"message": "标签创建成功"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"创建标签失败: {str(e)}")


@router.delete("/tags/{tag_name}")
def delete_tag(tag_name: str):
    """
    删除标签
    """
    try:
        case_category_service.remove_tag(tag_name)
        return {"message": "标签删除成功"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"删除标签失败: {str(e)}")


@router.get("/tags/popular", response_model=List[Dict[str, Any]])
def get_popular_tags(limit: int = Query(10, ge=1, le=50)):
    """
    获取热门标签
    """
    try:
        tags = case_category_service.get_popular_tags(limit)
        return tags
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取热门标签失败: {str(e)}")
