"""
审计系统银行流水分析集成模块
将银行流水分析功能集成到主审计系统中
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
from fastapi import APIRouter, File, Form, HTTPException, UploadFile

# 银行流水分析服务配置
BANK_FLOW_SERVICE_URL = "http://localhost:8000"


class AuditBankFlowIntegrator:
    """审计系统银行流水分析集成器"""

    def __init__(self, service_url: str = BANK_FLOW_SERVICE_URL):
        self.service_url = service_url
        self.session = requests.Session()

    def import_bank_statements(self, files: List[UploadFile]) -> Dict[str, Any]:
        """
        导入银行流水文件到审计系统

        Args:
            files: 银行流水文件列表

        Returns:
            导入结果
        """
        try:
            # 准备文件数据
            file_data = []
            for file in files:
                file_data.append(("files", (file.filename, file.file, file.content_type)))

            # 调用银行流水服务
            response = self.session.post(
                f"{self.service_url}/bank-flow/import-statements", files=file_data
            )

            if response.status_code == 200:
                return response.json()
            else:
                raise HTTPException(
                    status_code=response.status_code, detail=f"银行流水导入失败: {response.text}"
                )

        except Exception as e:
            raise HTTPException(status_code=500, detail=f"导入银行流水时出错: {str(e)}")

    def analyze_fund_flows(self) -> Dict[str, Any]:
        """
        分析资金流向

        Returns:
            资金流向分析结果
        """
        try:
            response = self.session.post(f"{self.service_url}/bank-flow/analyze-flows")

            if response.status_code == 200:
                return response.json()
            else:
                raise HTTPException(
                    status_code=response.status_code, detail=f"资金流向分析失败: {response.text}"
                )

        except Exception as e:
            raise HTTPException(status_code=500, detail=f"分析资金流向时出错: {str(e)}")

    def get_suspicious_paths(self, detail: bool = False) -> Dict[str, Any]:
        """
        获取可疑资金流向路径

        Args:
            detail: 是否返回详细信息

        Returns:
            可疑路径列表
        """
        try:
            params = {"detail": str(detail).lower()}
            response = self.session.get(
                f"{self.service_url}/bank-flow/suspicious-paths", params=params
            )

            if response.status_code == 200:
                return response.json()
            else:
                raise HTTPException(
                    status_code=response.status_code, detail=f"获取可疑路径失败: {response.text}"
                )

        except Exception as e:
            raise HTTPException(status_code=500, detail=f"获取可疑路径时出错: {str(e)}")

    def generate_analysis_report(self, format: str = "html") -> Dict[str, Any]:
        """
        生成银行流水分析报告

        Args:
            format: 报告格式 (html, json, pdf)

        Returns:
            分析报告
        """
        try:
            response = self.session.get(f"{self.service_url}/bank-flow/report/{format}")

            if response.status_code == 200:
                return response.json()
            else:
                raise HTTPException(
                    status_code=response.status_code, detail=f"生成报告失败: {response.text}"
                )

        except Exception as e:
            raise HTTPException(status_code=500, detail=f"生成报告时出错: {str(e)}")

    def get_account_list(self) -> Dict[str, Any]:
        """
        获取账户列表

        Returns:
            账户信息列表
        """
        try:
            response = self.session.get(f"{self.service_url}/bank-flow/accounts")

            if response.status_code == 200:
                return response.json()
            else:
                raise HTTPException(
                    status_code=response.status_code, detail=f"获取账户列表失败: {response.text}"
                )

        except Exception as e:
            raise HTTPException(status_code=500, detail=f"获取账户列表时出错: {str(e)}")

    def get_analysis_statistics(self) -> Dict[str, Any]:
        """
        获取分析统计信息

        Returns:
            统计信息
        """
        try:
            response = self.session.get(f"{self.service_url}/bank-flow/statistics")

            if response.status_code == 200:
                return response.json()
            else:
                raise HTTPException(
                    status_code=response.status_code, detail=f"获取统计信息失败: {response.text}"
                )

        except Exception as e:
            raise HTTPException(status_code=500, detail=f"获取统计信息时出错: {str(e)}")


# 创建集成路由器
integration_router = APIRouter(prefix="/audit/bank-flow", tags=["审计银行流水分析"])

# 初始化集成器
bank_flow_integrator = AuditBankFlowIntegrator()


@integration_router.post("/import")
async def import_bank_statements_integration(files: List[UploadFile] = File(...)):
    """
    审计系统集成 - 导入银行流水文件
    """
    return bank_flow_integrator.import_bank_statements(files)


@integration_router.post("/analyze")
async def analyze_fund_flows_integration():
    """
    审计系统集成 - 分析资金流向
    """
    return bank_flow_integrator.analyze_fund_flows()


@integration_router.get("/suspicious-paths")
async def get_suspicious_paths_integration(detail: bool = False):
    """
    审计系统集成 - 获取可疑资金流向
    """
    return bank_flow_integrator.get_suspicious_paths(detail)


@integration_router.get("/report/{format}")
async def generate_report_integration(format: str = "html"):
    """
    审计系统集成 - 生成分析报告
    """
    return bank_flow_integrator.generate_analysis_report(format)


@integration_router.get("/accounts")
async def get_accounts_integration():
    """
    审计系统集成 - 获取账户列表
    """
    return bank_flow_integrator.get_account_list()


@integration_router.get("/statistics")
async def get_statistics_integration():
    """
    审计系统集成 - 获取分析统计
    """
    return bank_flow_integrator.get_analysis_statistics()


@integration_router.get("/health")
async def bank_flow_health_check():
    """
    银行流水服务健康检查
    """
    try:
        response = requests.get(f"{BANK_FLOW_SERVICE_URL}/health", timeout=5)
        if response.status_code == 200:
            return {"status": "healthy", "bank_flow_service": "running"}
        else:
            return {"status": "unhealthy", "bank_flow_service": "not_responding"}
    except Exception as e:
        return {"status": "unhealthy", "bank_flow_service": "connection_failed", "error": str(e)}


# 审计系统主集成配置
def integrate_bank_flow_to_audit_system(app):
    """
    将银行流水分析功能集成到审计系统

    Args:
        app: FastAPI应用实例
    """
    # 添加银行流水分析路由
    app.include_router(integration_router)

    # 添加健康检查端点
    @app.get("/audit/system-health")
    async def audit_system_health():
        """审计系统整体健康检查"""
        bank_flow_health = await bank_flow_health_check()
        return {
            "audit_system": "healthy",
            "bank_flow_module": bank_flow_health,
            "timestamp": "2026-03-02T12:30:00Z",
        }

    logger.info("銀行流水分析模块已成功集成到审计系统")
    logger.info(f"银行流水服务地址: {BANK_FLOW_SERVICE_URL}")
    logger.info("可通过 /audit/bank-flow/* 端点访问银行流水分析功能")
