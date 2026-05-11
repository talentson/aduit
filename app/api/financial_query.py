import json
from app.core.logger import logger
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Body, Depends, HTTPException

from app.auth.jwt import get_current_active_user, require_roles
from app.core.audit_log import audit_logger
from app.database import User, UserRole
from app.integrations.erp_integration import erp_integration_manager
from app.integrations.project_management_integration import project_management_integration_manager

router = APIRouter(prefix="/api/financial", tags=["财务查询"])
# logger migrated to app.core.logger
@router.post("/query/voucher")
def query_voucher(
    system_name: str = Body(..., description="ERP系统名称"),
    params: Dict[str, Any] = Body(default={}, description="查询参数"),
    current_user: User = Depends(require_roles(UserRole.AUDITOR, UserRole.ADMIN)),
) -> Dict[str, Any]:
    """查询凭证"""
    try:
        # 验证系统是否存在
        integration = erp_integration_manager.get_integration(system_name)
        if not integration:
            audit_logger.log_operation(
                user_id=current_user.id,
                username=current_user.username,
                operation="query_voucher",
                resource=system_name,
                success=False,
                details={"params": params},
                error_message=f"ERP系统不存在: {system_name}",
            )
            raise HTTPException(status_code=404, detail=f"ERP系统不存在: {system_name}")

        # 确保系统已连接
        if not integration.connected:
            if not integration.connect():
                audit_logger.log_operation(
                    user_id=current_user.id,
                    username=current_user.username,
                    operation="query_voucher",
                    resource=system_name,
                    success=False,
                    details={"params": params},
                    error_message=f"无法连接到{system_name}系统",
                )
                raise HTTPException(status_code=500, detail=f"无法连接到{system_name}系统")

        # 执行查询
        result = integration.query_data("voucher", params)

        if not result.get("success"):
            error_msg = result.get("error", "查询失败")
            audit_logger.log_operation(
                user_id=current_user.id,
                username=current_user.username,
                operation="query_voucher",
                resource=system_name,
                success=False,
                details={"params": params},
                error_message=error_msg,
            )
            raise HTTPException(status_code=500, detail=error_msg)

        # 记录成功操作
        audit_logger.log_operation(
            user_id=current_user.id,
            username=current_user.username,
            operation="query_voucher",
            resource=system_name,
            success=True,
            details={"params": params, "result_count": len(result.get("data", []))},
        )

        return result
    except HTTPException:
        raise
    except Exception as e:
        error_msg = str(e)
        audit_logger.log_operation(
            user_id=current_user.id,
            username=current_user.username,
            operation="query_voucher",
            resource=system_name,
            success=False,
            details={"params": params},
            error_message=error_msg,
        )
        logger.error(f"凭证查询失败: {error_msg}")
        raise HTTPException(status_code=500, detail=error_msg)


@router.post("/query/account_details")
def query_account_details(
    system_name: str = Body(..., description="ERP系统名称"),
    params: Dict[str, Any] = Body(default={}, description="查询参数"),
    current_user: User = Depends(require_roles(UserRole.AUDITOR, UserRole.ADMIN)),
) -> Dict[str, Any]:
    """查询账目明细"""
    try:
        # 验证系统是否存在
        integration = erp_integration_manager.get_integration(system_name)
        if not integration:
            audit_logger.log_operation(
                user_id=current_user.id,
                username=current_user.username,
                operation="query_account_details",
                resource=system_name,
                success=False,
                details={"params": params},
                error_message=f"ERP系统不存在: {system_name}",
            )
            raise HTTPException(status_code=404, detail=f"ERP系统不存在: {system_name}")

        # 确保系统已连接
        if not integration.connected:
            if not integration.connect():
                audit_logger.log_operation(
                    user_id=current_user.id,
                    username=current_user.username,
                    operation="query_account_details",
                    resource=system_name,
                    success=False,
                    details={"params": params},
                    error_message=f"无法连接到{system_name}系统",
                )
                raise HTTPException(status_code=500, detail=f"无法连接到{system_name}系统")

        # 执行查询
        result = integration.query_data("general_ledger", params)

        if not result.get("success"):
            error_msg = result.get("error", "查询失败")
            audit_logger.log_operation(
                user_id=current_user.id,
                username=current_user.username,
                operation="query_account_details",
                resource=system_name,
                success=False,
                details={"params": params},
                error_message=error_msg,
            )
            raise HTTPException(status_code=500, detail=error_msg)

        # 记录成功操作
        audit_logger.log_operation(
            user_id=current_user.id,
            username=current_user.username,
            operation="query_account_details",
            resource=system_name,
            success=True,
            details={"params": params, "result_count": len(result.get("data", []))},
        )

        return result
    except HTTPException:
        raise
    except Exception as e:
        error_msg = str(e)
        audit_logger.log_operation(
            user_id=current_user.id,
            username=current_user.username,
            operation="query_account_details",
            resource=system_name,
            success=False,
            details={"params": params},
            error_message=error_msg,
        )
        logger.error(f"账目明细查询失败: {error_msg}")
        raise HTTPException(status_code=500, detail=error_msg)


@router.post("/query/income_expense")
def query_income_expense(
    system_name: str = Body(..., description="ERP系统名称"),
    params: Dict[str, Any] = Body(default={}, description="查询参数"),
    current_user: User = Depends(require_roles(UserRole.AUDITOR, UserRole.ADMIN)),
) -> Dict[str, Any]:
    """查询收支记录"""
    try:
        # 验证系统是否存在
        integration = erp_integration_manager.get_integration(system_name)
        if not integration:
            audit_logger.log_operation(
                user_id=current_user.id,
                username=current_user.username,
                operation="query_income_expense",
                resource=system_name,
                success=False,
                details={"params": params},
                error_message=f"ERP系统不存在: {system_name}",
            )
            raise HTTPException(status_code=404, detail=f"ERP系统不存在: {system_name}")

        # 确保系统已连接
        if not integration.connected:
            if not integration.connect():
                audit_logger.log_operation(
                    user_id=current_user.id,
                    username=current_user.username,
                    operation="query_income_expense",
                    resource=system_name,
                    success=False,
                    details={"params": params},
                    error_message=f"无法连接到{system_name}系统",
                )
                raise HTTPException(status_code=500, detail=f"无法连接到{system_name}系统")

        # 执行查询 - 合并应付账款和应收账款
        accounts_payable = integration.query_data("accounts_payable", params)
        accounts_receivable = integration.query_data("accounts_receivable", params)

        if not accounts_payable.get("success") or not accounts_receivable.get("success"):
            audit_logger.log_operation(
                user_id=current_user.id,
                username=current_user.username,
                operation="query_income_expense",
                resource=system_name,
                success=False,
                details={"params": params},
                error_message="查询失败",
            )
            raise HTTPException(status_code=500, detail="查询失败")

        # 合并结果
        result = {
            "success": True,
            "data": {
                "accounts_payable": accounts_payable.get("data", []),
                "accounts_receivable": accounts_receivable.get("data", []),
            },
        }

        # 记录成功操作
        audit_logger.log_operation(
            user_id=current_user.id,
            username=current_user.username,
            operation="query_income_expense",
            resource=system_name,
            success=True,
            details={
                "params": params,
                "payable_count": len(accounts_payable.get("data", [])),
                "receivable_count": len(accounts_receivable.get("data", [])),
            },
        )

        return result
    except HTTPException:
        raise
    except Exception as e:
        error_msg = str(e)
        audit_logger.log_operation(
            user_id=current_user.id,
            username=current_user.username,
            operation="query_income_expense",
            resource=system_name,
            success=False,
            details={"params": params},
            error_message=error_msg,
        )
        logger.error(f"收支记录查询失败: {error_msg}")
        raise HTTPException(status_code=500, detail=error_msg)


@router.post("/query/budget")
def query_budget(
    system_name: str = Body(..., description="ERP系统名称"),
    params: Dict[str, Any] = Body(default={}, description="查询参数"),
    current_user: User = Depends(require_roles(UserRole.AUDITOR, UserRole.ADMIN)),
) -> Dict[str, Any]:
    """查询预算执行情况"""
    try:
        # 验证系统是否存在
        integration = erp_integration_manager.get_integration(system_name)
        if not integration:
            audit_logger.log_operation(
                user_id=current_user.id,
                username=current_user.username,
                operation="query_budget",
                resource=system_name,
                success=False,
                details={"params": params},
                error_message=f"ERP系统不存在: {system_name}",
            )
            raise HTTPException(status_code=404, detail=f"ERP系统不存在: {system_name}")

        # 确保系统已连接
        if not integration.connected:
            if not integration.connect():
                audit_logger.log_operation(
                    user_id=current_user.id,
                    username=current_user.username,
                    operation="query_budget",
                    resource=system_name,
                    success=False,
                    details={"params": params},
                    error_message=f"无法连接到{system_name}系统",
                )
                raise HTTPException(status_code=500, detail=f"无法连接到{system_name}系统")

        # 执行查询
        result = integration.query_data("budget", params)

        if not result.get("success"):
            error_msg = result.get("error", "查询失败")
            audit_logger.log_operation(
                user_id=current_user.id,
                username=current_user.username,
                operation="query_budget",
                resource=system_name,
                success=False,
                details={"params": params},
                error_message=error_msg,
            )
            raise HTTPException(status_code=500, detail=error_msg)

        # 记录成功操作
        audit_logger.log_operation(
            user_id=current_user.id,
            username=current_user.username,
            operation="query_budget",
            resource=system_name,
            success=True,
            details={"params": params, "result_count": len(result.get("data", []))},
        )

        return result
    except HTTPException:
        raise
    except Exception as e:
        error_msg = str(e)
        audit_logger.log_operation(
            user_id=current_user.id,
            username=current_user.username,
            operation="query_budget",
            resource=system_name,
            success=False,
            details={"params": params},
            error_message=error_msg,
        )
        logger.error(f"预算执行情况查询失败: {error_msg}")
        raise HTTPException(status_code=500, detail=error_msg)


@router.get("/systems")
def list_systems(
    current_user: User = Depends(require_roles(UserRole.AUDITOR, UserRole.ADMIN))
) -> Dict[str, Any]:
    """列出所有可用的系统"""
    try:
        # 获取ERP系统
        erp_systems = erp_integration_manager.list_integrations()

        # 获取项目管理系统
        pm_systems = project_management_integration_manager.list_integrations()

        result = {
            "success": True,
            "systems": {"erp": erp_systems, "project_management": pm_systems},
        }

        # 记录成功操作
        audit_logger.log_operation(
            user_id=current_user.id,
            username=current_user.username,
            operation="list_systems",
            resource="systems",
            success=True,
            details={"erp_count": len(erp_systems), "pm_count": len(pm_systems)},
        )

        return result
    except Exception as e:
        error_msg = str(e)
        audit_logger.log_operation(
            user_id=current_user.id,
            username=current_user.username,
            operation="list_systems",
            resource="systems",
            success=False,
            error_message=error_msg,
        )
        logger.error(f"列出系统失败: {error_msg}")
        raise HTTPException(status_code=500, detail=error_msg)


@router.post("/project/query")
def query_project_data(
    system_name: str = Body(..., description="项目管理系统名称"),
    query_type: str = Body(..., description="查询类型"),
    params: Dict[str, Any] = Body(default={}, description="查询参数"),
    current_user: User = Depends(require_roles(UserRole.AUDITOR, UserRole.ADMIN)),
) -> Dict[str, Any]:
    """查询项目管理系统数据"""
    try:
        # 验证系统是否存在
        integration = project_management_integration_manager.get_integration(system_name)
        if not integration:
            audit_logger.log_operation(
                user_id=current_user.id,
                username=current_user.username,
                operation="query_project_data",
                resource=system_name,
                success=False,
                details={"query_type": query_type, "params": params},
                error_message=f"项目管理系统不存在: {system_name}",
            )
            raise HTTPException(status_code=404, detail=f"项目管理系统不存在: {system_name}")

        # 确保系统已连接
        if not integration.connected:
            if not integration.connect():
                audit_logger.log_operation(
                    user_id=current_user.id,
                    username=current_user.username,
                    operation="query_project_data",
                    resource=system_name,
                    success=False,
                    details={"query_type": query_type, "params": params},
                    error_message=f"无法连接到{system_name}系统",
                )
                raise HTTPException(status_code=500, detail=f"无法连接到{system_name}系统")

        # 执行查询
        result = integration.query_data(query_type, params)

        if not result.get("success"):
            error_msg = result.get("error", "查询失败")
            audit_logger.log_operation(
                user_id=current_user.id,
                username=current_user.username,
                operation="query_project_data",
                resource=system_name,
                success=False,
                details={"query_type": query_type, "params": params},
                error_message=error_msg,
            )
            raise HTTPException(status_code=500, detail=error_msg)

        # 记录成功操作
        audit_logger.log_operation(
            user_id=current_user.id,
            username=current_user.username,
            operation="query_project_data",
            resource=system_name,
            success=True,
            details={
                "query_type": query_type,
                "params": params,
                "result_count": len(result.get("data", [])),
            },
        )

        return result
    except HTTPException:
        raise
    except Exception as e:
        error_msg = str(e)
        audit_logger.log_operation(
            user_id=current_user.id,
            username=current_user.username,
            operation="query_project_data",
            resource=system_name,
            success=False,
            details={"query_type": query_type, "params": params},
            error_message=error_msg,
        )
        logger.error(f"项目管理系统查询失败: {error_msg}")
        raise HTTPException(status_code=500, detail=error_msg)
