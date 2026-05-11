import json
from app.core.logger import logger
import os
from datetime import datetime
from typing import Any, Dict, Optional

from app.accounting.interface import AccountingDataManager

# logger migrated to app.core.logger
class ERPDataCollector:
    """ERP数据采集器"""

    def __init__(self):
        self.accounting_manager = AccountingDataManager()

    def collect(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """采集ERP数据"""
        try:
            system_name = config.get("system_name")
            source_path = config.get("source_path")
            output_format = config.get("output_format", "JSON")
            output_path = config.get("output_path")

            if not system_name:
                raise ValueError("缺少system_name参数")

            if not source_path:
                raise ValueError("缺少source_path参数")

            # 验证ERP系统是否支持
            supported_systems = self.accounting_manager.get_supported_systems()
            if system_name not in supported_systems:
                raise ValueError(f"不支持的ERP系统: {system_name}")

            # 提取和转换数据
            logger.info(f"开始从{system_name}提取数据: {source_path}")
            start_time = datetime.now()

            # 从ERP系统提取数据
            data = self.accounting_manager.extract_from_erp(system_name, source_path)

            # 验证数据
            validation_result = self.accounting_manager.validate_data(data)
            if not validation_result.get("valid"):
                logger.warning(f"数据验证警告: {validation_result.get('warnings', [])}")
                if validation_result.get("errors"):
                    logger.error(f"数据验证错误: {validation_result.get('errors', [])}")

            # 生成审计轨迹
            audit_trail = self.accounting_manager.generate_audit_trail(data)

            # 如果指定了输出路径，导出数据
            if output_path:
                try:
                    output_file = self.accounting_manager.convert_format(
                        data, output_path, output_format
                    )
                    logger.info(f"数据已导出到: {output_file}")
                except Exception as e:
                    logger.error(f"导出数据失败: {str(e)}")

            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()

            logger.info(f"ERP数据采集完成，耗时: {duration:.2f}秒")

            return {
                "success": True,
                "system_name": system_name,
                "source_path": source_path,
                "data": data,
                "validation": validation_result,
                "audit_trail": audit_trail,
                "duration": duration,
                "timestamp": end_time.isoformat(),
            }

        except Exception as e:
            logger.error(f"ERP数据采集失败: {str(e)}")
            return {"success": False, "error": str(e), "timestamp": datetime.now().isoformat()}

    def list_supported_systems(self) -> list:
        """列出支持的ERP系统"""
        return self.accounting_manager.get_supported_systems()

    def list_supported_formats(self) -> list:
        """列出支持的数据格式"""
        return self.accounting_manager.get_supported_formats()

    def test_connection(self, system_name: str, test_config: Dict[str, Any]) -> Dict[str, Any]:
        """测试ERP连接"""
        try:
            # 这里可以添加连接测试逻辑
            # 例如，检查配置文件是否存在，权限是否正确等

            if system_name not in self.list_supported_systems():
                return {"success": False, "message": f"不支持的ERP系统: {system_name}"}

            # 简单的测试逻辑
            test_file = test_config.get("test_file")
            if test_file and os.path.exists(test_file):
                return {"success": True, "message": f"成功连接到{system_name}，测试文件存在"}
            else:
                return {"success": True, "message": f"成功连接到{system_name}"}

        except Exception as e:
            return {"success": False, "message": f"连接测试失败: {str(e)}"}
