#!/usr/bin/env python3
"""
备份数据访问工具
用于打开并访问已还原的备份数据
"""

import argparse
import json
from app.core.logger import logger
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.audit_log import audit_logger
from app.integrations.backup_restore import backup_restore_manager

# 配置日志
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
# logger migrated to app.core.logger
class BackupAccessTool:
    """备份数据访问工具"""

    def __init__(self):
        self.supported_systems = backup_restore_manager.list_supported_systems()

    def validate_backup_file(self, backup_file: str) -> Dict[str, Any]:
        """验证备份文件

        Args:
            backup_file: 备份文件路径

        Returns:
            验证结果
        """
        try:
            # 检查文件是否存在
            if not os.path.exists(backup_file):
                return {"success": False, "error": f"备份文件不存在: {backup_file}"}

            # 尝试读取文件
            with open(backup_file, "r", encoding="utf-8") as f:
                data = json.load(f)

            # 验证文件格式
            if not isinstance(data, dict):
                return {"success": False, "error": "备份文件格式错误，应为JSON对象"}

            # 验证必要字段
            required_fields = ["system", "backup_date", "data"]
            for field in required_fields:
                if field not in data:
                    return {"success": False, "error": f"备份文件缺少必要字段: {field}"}

            # 验证系统类型
            system = data.get("system")
            if system not in self.supported_systems:
                return {"success": False, "error": f"不支持的系统类型: {system}"}

            return {
                "success": True,
                "data": data,
                "system": system,
                "backup_date": data.get("backup_date"),
                "data_size": len(str(data.get("data", {}))),
            }
        except json.JSONDecodeError as e:
            return {"success": False, "error": f"备份文件不是有效的JSON格式: {str(e)}"}
        except Exception as e:
            return {"success": False, "error": f"验证备份文件失败: {str(e)}"}

    def preview_backup_data(self, backup_file: str) -> Dict[str, Any]:
        """预览备份数据

        Args:
            backup_file: 备份文件路径

        Returns:
            预览结果
        """
        # 先验证文件
        validation_result = self.validate_backup_file(backup_file)
        if not validation_result.get("success"):
            return validation_result

        data = validation_result.get("data")
        system = validation_result.get("system")

        # 生成预览信息
        preview = {"system": system, "backup_date": data.get("backup_date"), "data_structure": {}}

        # 分析数据结构
        backup_data = data.get("data", {})
        for key, value in backup_data.items():
            if isinstance(value, list):
                preview["data_structure"][key] = {
                    "type": "list",
                    "count": len(value),
                    "sample": value[:3] if len(value) > 3 else value,
                }
            elif isinstance(value, dict):
                preview["data_structure"][key] = {"type": "dict", "keys": list(value.keys())}
            else:
                preview["data_structure"][key] = {"type": type(value).__name__, "value": value}

        return {"success": True, "preview": preview}

    def import_backup_data(
        self, backup_file: str, system_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """导入备份数据

        Args:
            backup_file: 备份文件路径
            system_name: 系统名称（可选，默认从备份文件中获取）

        Returns:
            导入结果
        """
        # 先验证文件
        validation_result = self.validate_backup_file(backup_file)
        if not validation_result.get("success"):
            return validation_result

        data = validation_result.get("data")
        system = system_name or validation_result.get("system")

        try:
            # 创建还原实例
            instance = backup_restore_manager.create_restore_instance(system, {})
            if not instance:
                return {"success": False, "error": f"无法创建{system}备份还原实例"}

            # 验证数据
            if not instance.validate_data(data):
                return {"success": False, "error": "数据验证失败"}

            # 还原数据
            if not instance.restore_data(data):
                return {"success": False, "error": "数据还原失败"}

            # 记录操作
            audit_logger.log_operation(
                user_id=0,  # 命令行工具使用默认用户ID
                username="backup_access_tool",
                operation="import_backup_data",
                resource=system,
                success=True,
                details={"backup_file": backup_file},
            )

            return {
                "success": True,
                "message": f"{system}数据导入成功",
                "system": system,
                "backup_file": backup_file,
            }
        except Exception as e:
            # 记录错误
            audit_logger.log_operation(
                user_id=0,
                username="backup_access_tool",
                operation="import_backup_data",
                resource=system,
                success=False,
                details={"backup_file": backup_file},
                error_message=str(e),
            )

            return {"success": False, "error": f"导入备份数据失败: {str(e)}"}

    def list_supported_systems(self) -> List[str]:
        """列出支持的系统"""
        return self.supported_systems


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description="备份数据访问工具")
    subparsers = parser.add_subparsers(dest="command", help="可用命令")

    # 验证命令
    validate_parser = subparsers.add_parser("validate", help="验证备份文件")
    validate_parser.add_argument("backup_file", help="备份文件路径")

    # 预览命令
    preview_parser = subparsers.add_parser("preview", help="预览备份数据")
    preview_parser.add_argument("backup_file", help="备份文件路径")

    # 导入命令
    import_parser = subparsers.add_parser("import", help="导入备份数据")
    import_parser.add_argument("backup_file", help="备份文件路径")
    import_parser.add_argument("--system", help="系统名称（可选）")

    # 列出系统命令
    list_parser = subparsers.add_parser("list-systems", help="列出支持的系统")

    args = parser.parse_args()

    tool = BackupAccessTool()

    if args.command == "validate":
        result = tool.validate_backup_file(args.backup_file)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    elif args.command == "preview":
        result = tool.preview_backup_data(args.backup_file)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    elif args.command == "import":
        result = tool.import_backup_data(args.backup_file, args.system)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    elif args.command == "list-systems":
        systems = tool.list_supported_systems()
        print(json.dumps({"success": True, "systems": systems}, indent=2, ensure_ascii=False))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
