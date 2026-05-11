"""
案例分类管理服务
支持多级分类体系和多维度标签管理
"""

import json
from typing import Dict, List, Optional, Any
from pathlib import Path
from datetime import datetime

from app.core.logger import logger


class CaseCategory:
    """案例分类"""
    def __init__(
        self,
        category_id: str,
        name: str,
        parent_id: Optional[str] = None,
        level: int = 1,
        description: str = "",
        tags: List[str] = None
    ):
        self.category_id = category_id
        self.name = name
        self.parent_id = parent_id
        self.level = level
        self.description = description
        self.tags = tags or []
        self.children: List[CaseCategory] = []
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "category_id": self.category_id,
            "name": self.name,
            "parent_id": self.parent_id,
            "level": self.level,
            "description": self.description,
            "tags": self.tags,
            "children": [child.to_dict() for child in self.children]
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CaseCategory":
        """从字典创建"""
        category = cls(
            category_id=data["category_id"],
            name=data["name"],
            parent_id=data.get("parent_id"),
            level=data.get("level", 1),
            description=data.get("description", ""),
            tags=data.get("tags", [])
        )
        for child_data in data.get("children", []):
            child = cls.from_dict(child_data)
            category.add_child(child)
        return category
    
    def add_child(self, child: "CaseCategory"):
        """添加子分类"""
        child.parent_id = self.category_id
        child.level = self.level + 1
        self.children.append(child)
    
    def remove_child(self, child_id: str) -> bool:
        """移除子分类"""
        for i, child in enumerate(self.children):
            if child.category_id == child_id:
                self.children.pop(i)
                return True
        return False
    
    def find_category(self, category_id: str) -> Optional["CaseCategory"]:
        """查找分类"""
        if self.category_id == category_id:
            return self
        for child in self.children:
            found = child.find_category(category_id)
            if found:
                return found
        return None


class TagManager:
    """标签管理器"""
    def __init__(self):
        self.tags: Dict[str, Dict[str, Any]] = {}
        self.tag_categories: Dict[str, List[str]] = {}
    
    def add_tag(self, tag_name: str, category: str = "default", description: str = ""):
        """添加标签"""
        if tag_name not in self.tags:
            self.tags[tag_name] = {
                "name": tag_name,
                "category": category,
                "description": description,
                "created_at": datetime.now().isoformat(),
                "usage_count": 0
            }
        
        if category not in self.tag_categories:
            self.tag_categories[category] = []
        if tag_name not in self.tag_categories[category]:
            self.tag_categories[category].append(tag_name)
    
    def remove_tag(self, tag_name: str):
        """移除标签"""
        if tag_name in self.tags:
            category = self.tags[tag_name]["category"]
            del self.tags[tag_name]
            if category in self.tag_categories and tag_name in self.tag_categories[category]:
                self.tag_categories[category].remove(tag_name)
    
    def get_tags(self, category: Optional[str] = None) -> List[Dict[str, Any]]:
        """获取标签列表"""
        if category:
            tag_names = self.tag_categories.get(category, [])
            return [self.tags[tag_name] for tag_name in tag_names if tag_name in self.tags]
        return list(self.tags.values())
    
    def increment_usage(self, tag_name: str):
        """增加标签使用次数"""
        if tag_name in self.tags:
            self.tags[tag_name]["usage_count"] += 1
    
    def get_popular_tags(self, limit: int = 10) -> List[Dict[str, Any]]:
        """获取热门标签"""
        return sorted(
            self.tags.values(),
            key=lambda x: x["usage_count"],
            reverse=True
        )[:limit]


class CaseCategoryService:
    """案例分类服务"""
    
    def __init__(self):
        self.root_categories: List[CaseCategory] = []
        self.category_map: Dict[str, CaseCategory] = {}
        self.tag_manager = TagManager()
        self.data_path = Path("app/data/case_categories.json")
        self._load_data()
        self._initialize_default_categories()
    
    def _load_data(self):
        """加载分类数据"""
        try:
            if self.data_path.exists():
                with open(self.data_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    for category_data in data.get("categories", []):
                        category = CaseCategory.from_dict(category_data)
                        self.root_categories.append(category)
                        self._build_category_map(category)
                    
                    # 加载标签
                    for tag_data in data.get("tags", []):
                        self.tag_manager.add_tag(
                            tag_name=tag_data["name"],
                            category=tag_data.get("category", "default"),
                            description=tag_data.get("description", "")
                        )
                logger.info(f"加载案例分类数据成功: {len(self.category_map)} 个分类")
        except Exception as e:
            logger.warning(f"加载分类数据失败: {e}")
    
    def _save_data(self):
        """保存分类数据"""
        try:
            data = {
                "categories": [category.to_dict() for category in self.root_categories],
                "tags": list(self.tag_manager.tags.values()),
                "updated_at": datetime.now().isoformat()
            }
            with open(self.data_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            logger.info("保存案例分类数据成功")
        except Exception as e:
            logger.error(f"保存分类数据失败: {e}")
    
    def _build_category_map(self, category: CaseCategory):
        """构建分类映射"""
        self.category_map[category.category_id] = category
        for child in category.children:
            self._build_category_map(child)
    
    def _initialize_default_categories(self):
        """初始化默认分类"""
        if not self.root_categories:
            # 一级分类
            finance_category = CaseCategory(
                category_id="finance",
                name="财务审计",
                description="财务相关审计案例"
            )
            
            compliance_category = CaseCategory(
                category_id="compliance",
                name="合规审计",
                description="合规相关审计案例"
            )
            
            performance_category = CaseCategory(
                category_id="performance",
                name="绩效审计",
                description="绩效相关审计案例"
            )
            
            special_category = CaseCategory(
                category_id="special",
                name="专项审计",
                description="专项审计案例"
            )
            
            # 二级分类
            finance_category.add_child(CaseCategory(
                category_id="finance_fraud",
                name="财务舞弊",
                description="财务舞弊相关案例"
            ))
            
            finance_category.add_child(CaseCategory(
                category_id="finance_cost",
                name="成本核算",
                description="成本核算相关案例"
            ))
            
            compliance_category.add_child(CaseCategory(
                category_id="compliance_regulation",
                name="法规遵循",
                description="法规遵循相关案例"
            ))
            
            compliance_category.add_child(CaseCategory(
                category_id="compliance_internal",
                name="内部控制",
                description="内部控制相关案例"
            ))
            
            performance_category.add_child(CaseCategory(
                category_id="performance_efficiency",
                name="效率效益",
                description="效率效益相关案例"
            ))
            
            performance_category.add_child(CaseCategory(
                category_id="performance_management",
                name="管理绩效",
                description="管理绩效相关案例"
            ))
            
            special_category.add_child(CaseCategory(
                category_id="special_project",
                name="项目审计",
                description="项目审计相关案例"
            ))
            
            special_category.add_child(CaseCategory(
                category_id="special_investment",
                name="投资审计",
                description="投资审计相关案例"
            ))
            
            self.root_categories.extend([
                finance_category,
                compliance_category,
                performance_category,
                special_category
            ])
            
            # 构建分类映射
            for category in self.root_categories:
                self._build_category_map(category)
            
            # 初始化默认标签
            default_tags = [
                ("财务造假", "财务审计"),
                ("虚增收入", "财务审计"),
                ("费用虚列", "财务审计"),
                ("内部控制缺陷", "合规审计"),
                ("法规违反", "合规审计"),
                ("效率低下", "绩效审计"),
                ("资源浪费", "绩效审计"),
                ("项目延期", "专项审计"),
                ("投资损失", "专项审计"),
                ("重大风险", "通用"),
                ("典型案例", "通用"),
                ("行业案例", "通用")
            ]
            
            for tag_name, tag_category in default_tags:
                self.tag_manager.add_tag(tag_name, tag_category)
            
            self._save_data()
            logger.info("初始化默认案例分类成功")
    
    def add_category(self, name: str, parent_id: Optional[str] = None, description: str = "") -> CaseCategory:
        """添加分类"""
        import uuid
        category_id = str(uuid.uuid4())[:8]
        
        if parent_id:
            parent = self.category_map.get(parent_id)
            if not parent:
                raise ValueError(f"父分类不存在: {parent_id}")
            
            category = CaseCategory(
                category_id=category_id,
                name=name,
                parent_id=parent_id,
                level=parent.level + 1,
                description=description
            )
            parent.add_child(category)
        else:
            category = CaseCategory(
                category_id=category_id,
                name=name,
                description=description
            )
            self.root_categories.append(category)
        
        self.category_map[category_id] = category
        self._save_data()
        logger.info(f"添加分类成功: {name}")
        return category
    
    def update_category(self, category_id: str, name: Optional[str] = None, description: Optional[str] = None) -> bool:
        """更新分类"""
        category = self.category_map.get(category_id)
        if not category:
            return False
        
        if name:
            category.name = name
        if description is not None:
            category.description = description
        
        self._save_data()
        logger.info(f"更新分类成功: {category_id}")
        return True
    
    def delete_category(self, category_id: str) -> bool:
        """删除分类"""
        category = self.category_map.get(category_id)
        if not category:
            return False
        
        # 检查是否有子分类
        if category.children:
            raise ValueError("该分类下有子分类，无法删除")
        
        # 从父分类中移除
        if category.parent_id:
            parent = self.category_map.get(category.parent_id)
            if parent:
                parent.remove_child(category_id)
        else:
            # 根分类
            for i, root_cat in enumerate(self.root_categories):
                if root_cat.category_id == category_id:
                    self.root_categories.pop(i)
                    break
        
        del self.category_map[category_id]
        self._save_data()
        logger.info(f"删除分类成功: {category_id}")
        return True
    
    def get_category(self, category_id: str) -> Optional[CaseCategory]:
        """获取分类"""
        return self.category_map.get(category_id)
    
    def get_all_categories(self) -> List[CaseCategory]:
        """获取所有分类"""
        return self.root_categories
    
    def get_category_tree(self) -> List[Dict[str, Any]]:
        """获取分类树"""
        return [category.to_dict() for category in self.root_categories]
    
    def add_tag(self, tag_name: str, category: str = "default", description: str = ""):
        """添加标签"""
        self.tag_manager.add_tag(tag_name, category, description)
        self._save_data()
        logger.info(f"添加标签成功: {tag_name}")
    
    def remove_tag(self, tag_name: str):
        """移除标签"""
        self.tag_manager.remove_tag(tag_name)
        self._save_data()
        logger.info(f"移除标签成功: {tag_name}")
    
    def get_tags(self, category: Optional[str] = None) -> List[Dict[str, Any]]:
        """获取标签列表"""
        return self.tag_manager.get_tags(category)
    
    def get_popular_tags(self, limit: int = 10) -> List[Dict[str, Any]]:
        """获取热门标签"""
        return self.tag_manager.get_popular_tags(limit)
    
    def increment_tag_usage(self, tag_name: str):
        """增加标签使用次数"""
        self.tag_manager.increment_usage(tag_name)
        self._save_data()
    
    def validate_category(self, category_id: str) -> bool:
        """验证分类是否存在"""
        return category_id in self.category_map
    
    def validate_tags(self, tags: List[str]) -> List[str]:
        """验证标签是否存在，返回不存在的标签"""
        invalid_tags = []
        for tag in tags:
            if tag not in self.tag_manager.tags:
                invalid_tags.append(tag)
        return invalid_tags


# 全局实例
case_category_service = CaseCategoryService()