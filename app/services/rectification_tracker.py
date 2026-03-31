"""
整改跟踪管理功能
"""

from typing import Dict, List, Optional, Any
from datetime import datetime
from app.core.logger import logger


class RectificationTracker:
    """
    整改跟踪管理器
    """
    
    def __init__(self):
        self.rectification_items = {}
    
    def create_rectification_item(self, issue_id: str, issue_description: str, 
                                 severity: str, deadline: str, 
                                 responsible_department: str) -> str:
        """
        创建整改项
        
        Args:
            issue_id: 问题ID
            issue_description: 问题描述
            severity: 严重程度
            deadline: 整改期限
            responsible_department: 责任部门
        
        Returns:
            整改项ID
        """
        item_id = f"rect_{issue_id}_{datetime.now().timestamp()}"
        self.rectification_items[item_id] = {
            "item_id": item_id,
            "issue_id": issue_id,
            "issue_description": issue_description,
            "severity": severity,
            "deadline": deadline,
            "responsible_department": responsible_department,
            "status": "pending",  # pending, in_progress, completed, overdue
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
            "actions": []
        }
        return item_id
    
    def update_rectification_status(self, item_id: str, status: str, 
                                  action: str, evidence: Optional[str] = None) -> None:
        """
        更新整改状态
        
        Args:
            item_id: 整改项ID
            status: 状态
            action: 采取的行动
            evidence: 整改证据
        """
        if item_id not in self.rectification_items:
            raise ValueError(f"Rectification item {item_id} not found")
        
        # 记录行动
        action_record = {
            "action_id": f"action_{item_id}_{datetime.now().timestamp()}",
            "action": action,
            "evidence": evidence,
            "status": status,
            "created_at": datetime.now().isoformat()
        }
        
        self.rectification_items[item_id]["actions"].append(action_record)
        self.rectification_items[item_id]["status"] = status
        self.rectification_items[item_id]["updated_at"] = datetime.now().isoformat()
    
    def get_rectification_item(self, item_id: str) -> Optional[Dict[str, Any]]:
        """
        获取整改项
        
        Args:
            item_id: 整改项ID
        
        Returns:
            整改项信息
        """
        return self.rectification_items.get(item_id)
    
    def get_rectification_items(self, status: Optional[str] = None, 
                              department: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        获取整改项列表
        
        Args:
            status: 状态过滤
            department: 部门过滤
        
        Returns:
            整改项列表
        """
        items = []
        for item in self.rectification_items.values():
            if status and item["status"] != status:
                continue
            if department and item["responsible_department"] != department:
                continue
            items.append(item)
        return items
    
    def get_overdue_items(self) -> List[Dict[str, Any]]:
        """
        获取逾期整改项
        
        Returns:
            逾期整改项列表
        """
        overdue_items = []
        current_date = datetime.now().isoformat()
        
        for item in self.rectification_items.values():
            if item["status"] not in ["completed"] and item["deadline"] < current_date:
                overdue_items.append(item)
        return overdue_items
    
    def generate_rectification_report(self, department: Optional[str] = None) -> Dict[str, Any]:
        """
        生成整改报告
        
        Args:
            department: 部门过滤
        
        Returns:
            整改报告
        """
        items = self.get_rectification_items(department=department)
        
        # 统计信息
        total_items = len(items)
        completed_items = sum(1 for item in items if item["status"] == "completed")
        in_progress_items = sum(1 for item in items if item["status"] == "in_progress")
        pending_items = sum(1 for item in items if item["status"] == "pending")
        overdue_items = sum(1 for item in items if item["status"] not in ["completed"] and item["deadline"] < datetime.now().isoformat())
        
        # 按严重程度统计
        severity_stats = {}
        for item in items:
            severity = item["severity"]
            if severity not in severity_stats:
                severity_stats[severity] = {"total": 0, "completed": 0}
            severity_stats[severity]["total"] += 1
            if item["status"] == "completed":
                severity_stats[severity]["completed"] += 1
        
        report = {
            "report_date": datetime.now().isoformat(),
            "department": department,
            "statistics": {
                "total_items": total_items,
                "completed_items": completed_items,
                "in_progress_items": in_progress_items,
                "pending_items": pending_items,
                "overdue_items": overdue_items,
                "completion_rate": completed_items / total_items if total_items > 0 else 0
            },
            "severity_stats": severity_stats,
            "items": items
        }
        
        return report
    
    def send_reminders(self) -> List[Dict[str, Any]]:
        """
        发送整改提醒
        
        Returns:
            提醒列表
        """
        reminders = []
        current_date = datetime.now()
        
        for item in self.rectification_items.values():
            if item["status"] in ["pending", "in_progress"]:
                deadline = datetime.fromisoformat(item["deadline"])
                days_until_deadline = (deadline - current_date).days
                
                if days_until_deadline <= 3 and days_until_deadline >= 0:
                    reminder = {
                        "item_id": item["item_id"],
                        "issue_id": item["issue_id"],
                        "issue_description": item["issue_description"],
                        "deadline": item["deadline"],
                        "days_until_deadline": days_until_deadline,
                        "responsible_department": item["responsible_department"],
                        "status": item["status"]
                    }
                    reminders.append(reminder)
        
        return reminders


# 创建全局整改跟踪管理器实例
rectification_tracker = RectificationTracker()
