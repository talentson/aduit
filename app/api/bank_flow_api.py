"""
银行流水分析API路由
"""

import os
import tempfile
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile

from app.core.logger import logger
from app.services.enhanced_bank_flow_analyzer import EnhancedBankFlowAnalyzer

from app.api.deps import get_current_active_user

router = APIRouter(prefix="/bank-flow",

    dependencies=[Depends(get_current_active_user)]

)

# 全局银行流水分析器实例
bank_flow_analyzer = EnhancedBankFlowAnalyzer()


@router.post("/import", tags=["银行流水分析"])
async def import_bank_statements(files: List[UploadFile] = File(...)):
    """
    导入银行流水文件

    Args:
        files: 银行流水文件列表

    Returns:
        导入结果
    """
    try:
        file_paths = []

        # 保存上传的文件
        for file in files:
            with tempfile.NamedTemporaryFile(
                delete=False, suffix=os.path.splitext(file.filename)[1]
            ) as temp_file:
                content = await file.read()
                temp_file.write(content)
                file_paths.append(temp_file.name)

        # 导入银行流水
        result = bank_flow_analyzer.import_bank_statements(file_paths)

        # 清理临时文件
        for path in file_paths:
            try:
                os.unlink(path)
            except OSError:
                pass

        return result

    except Exception as e:
        logger.error(f"导入银行流水失败: {e}")
        raise HTTPException(status_code=500, detail=f"导入银行流水失败: {str(e)}")


@router.post("/analyze", tags=["银行流水分析"])
async def analyze_bank_flows(files: List[UploadFile] = File(...)):
    """
    导入并分析银行流水
    
    Args:
        files: 银行流水文件列表
    
    Returns:
        分析结果
    """
    try:
        file_paths = []
        
        # 保存上传的文件
        for file in files:
            with tempfile.NamedTemporaryFile(
                delete=False, suffix=os.path.splitext(file.filename)[1]
            ) as temp_file:
                content = await file.read()
                temp_file.write(content)
                file_paths.append(temp_file.name)
        
        # 导入银行流水
        import_result = bank_flow_analyzer.import_bank_statements(file_paths)
        
        # 构建资金流向网络
        bank_flow_analyzer.build_flow_network()
        
        # 分析可疑流向
        suspicious = bank_flow_analyzer.analyze_suspicious_flows()
        
        # 清理临时文件
        for path in file_paths:
            try:
                os.unlink(path)
            except OSError:
                pass
        
        return {
            "success": True,
            "import_result": import_result,
            "suspicious_count": len(suspicious),
            "message": f"分析完成，发现{len(suspicious)}个可疑交易"
        }
    except Exception as e:
        logger.error(f"银行流水分析失败: {e}")
        raise HTTPException(status_code=500, detail=f"分析失败: {str(e)}")



@router.get("/analyze/suspicious", tags=["银行流水分析"])
async def analyze_suspicious_flows():
    """
    分析可疑资金流向

    Returns:
        可疑资金流向列表
    """
    try:
        # 构建资金流向网络
        bank_flow_analyzer.build_flow_network()

        # 分析可疑流向
        suspicious_paths = bank_flow_analyzer.analyze_suspicious_flows()

        # 转换为字典格式
        result = []
        for path in suspicious_paths:
            path_dict = {
                "path_id": path.path_id,
                "source_account": path.source_account,
                "target_account": path.target_account,
                "total_amount": path.total_amount,
                "transaction_count": path.transaction_count,
                "path_nodes": path.path_nodes,
                "risk_level": path.risk_level,
                "risk_factors": path.risk_factors,
                "pattern": path.pattern.name if path.pattern else "",
            }
            result.append(path_dict)

        return result

    except Exception as e:
        logger.error(f"分析可疑资金流向失败: {e}")
        raise HTTPException(status_code=500, detail=f"分析可疑资金流向失败: {str(e)}")


@router.get("/analyze/patterns", tags=["银行流水分析"])
async def recognize_transaction_patterns():
    """
    识别交易模式

    Returns:
        交易模式识别结果
    """
    try:
        patterns = bank_flow_analyzer.recognize_transaction_patterns()

        # 转换为字典格式
        result = []
        for pattern_result in patterns:
            pattern_dict = {
                "pattern": pattern_result.pattern.name,
                "transaction_count": len(pattern_result.transactions),
                "confidence": pattern_result.confidence,
                "description": pattern_result.pattern_description,
                "recommendations": pattern_result.recommendations,
            }
            result.append(pattern_dict)

        return result

    except Exception as e:
        logger.error(f"识别交易模式失败: {e}")
        raise HTTPException(status_code=500, detail=f"识别交易模式失败: {str(e)}")


@router.get("/analyze/anomalies", tags=["银行流水分析"])
async def detect_anomalies(
    method: str = Query("statistical", description="检测方法: statistical 或 cluster")
):
    """
    检测异常交易

    Args:
        method: 检测方法，支持 statistical (统计方法) 或 cluster (聚类方法)

    Returns:
        异常交易列表
    """
    try:
        anomalies = bank_flow_analyzer.detect_anomalies(method)

        # 转换为字典格式
        result = []
        for transaction in anomalies:
            trans_dict = {
                "transaction_id": transaction.transaction_id,
                "account_id": transaction.account_id,
                "transaction_date": transaction.transaction_date.strftime("%Y-%m-%d %H:%M:%S"),
                "amount": transaction.amount,
                "transaction_type": transaction.transaction_type.value,
                "counterparty_account": transaction.counterparty_account,
                "counterparty_name": transaction.counterparty_name,
                "transaction_summary": transaction.transaction_summary,
                "risk_score": transaction.risk_score,
            }
            result.append(trans_dict)

        return result

    except Exception as e:
        logger.error(f"检测异常交易失败: {e}")
        raise HTTPException(status_code=500, detail=f"检测异常交易失败: {str(e)}")


@router.get("/visualization", tags=["银行流水分析"])
async def get_visualization_data():
    """
    获取数据可视化所需的数据

    Returns:
        可视化数据
    """
    try:
        # 构建资金流向网络
        bank_flow_analyzer.build_flow_network()

        # 生成可视化数据
        visualization_data = bank_flow_analyzer.generate_visualization_data()

        return visualization_data

    except Exception as e:
        logger.error(f"生成可视化数据失败: {e}")
        raise HTTPException(status_code=500, detail=f"生成可视化数据失败: {str(e)}")


@router.post("/report", tags=["银行流水分析"])
async def generate_custom_report(report_config: Dict[str, Any]):
    """
    生成自定义报表

    Args:
        report_config: 报表配置

    Returns:
        报表数据
    """
    try:
        report = bank_flow_analyzer.generate_custom_report(report_config)
        return report

    except Exception as e:
        logger.error(f"生成自定义报表失败: {e}")
        raise HTTPException(status_code=500, detail=f"生成自定义报表失败: {str(e)}")


@router.get("/stats", tags=["银行流水分析"])
async def get_system_stats():
    """
    获取系统统计信息

    Returns:
        系统统计信息
    """
    try:
        stats = {
            "total_transactions": len(bank_flow_analyzer.transactions),
            "total_accounts": len(bank_flow_analyzer.accounts),
            "total_edges": (
                bank_flow_analyzer.flow_graph.number_of_edges()
                if bank_flow_analyzer.flow_graph
                else 0
            ),
        }
        return stats

    except Exception as e:
        logger.error(f"获取系统统计信息失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取系统统计信息失败: {str(e)}")
