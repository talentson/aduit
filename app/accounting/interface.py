import csv
import datetime
import json
import os
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional


class AccountingDataInterface:
    """会计电子数据接口基类"""

    def __init__(self):
        self.supported_erp_systems = [
            "SAP",
            "Oracle ERP",
            "Kingdee K/3 WISE",
            "UFIDA U8",
            "Microsoft Dynamics",
        ]
        self.supported_formats = ["XML", "JSON", "CSV"]

    def import_data(self, file_path: str, format_type: str) -> Dict[str, Any]:
        """导入会计数据"""
        if format_type.upper() not in self.supported_formats:
            raise ValueError(f"不支持的格式: {format_type}")

        try:
            if format_type.upper() == "JSON":
                return self._import_json(file_path)
            elif format_type.upper() == "XML":
                return self._import_xml(file_path)
            elif format_type.upper() == "CSV":
                return self._import_csv(file_path)
        except Exception as e:
            raise Exception(f"导入数据失败: {str(e)}")

    def export_data(self, data: Dict[str, Any], output_path: str, format_type: str) -> str:
        """导出会计数据"""
        if format_type.upper() not in self.supported_formats:
            raise ValueError(f"不支持的格式: {format_type}")

        try:
            if format_type.upper() == "JSON":
                return self._export_json(data, output_path)
            elif format_type.upper() == "XML":
                return self._export_xml(data, output_path)
            elif format_type.upper() == "CSV":
                return self._export_csv(data, output_path)
        except Exception as e:
            raise Exception(f"导出数据失败: {str(e)}")

    def _import_json(self, file_path: str) -> Dict[str, Any]:
        """导入JSON格式数据"""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            # 尝试以二进制模式读取
            with open(file_path, "rb") as f:
                content = f.read().decode("utf-8")
                return json.loads(content)

    def _import_xml(self, file_path: str) -> Dict[str, Any]:
        """导入XML格式数据"""
        tree = ET.parse(file_path)
        root = tree.getroot()
        return self._xml_to_dict(root)

    def _import_csv(self, file_path: str) -> Dict[str, Any]:
        """导入CSV格式数据"""
        data = {"records": []}
        with open(file_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                data["records"].append(row)
        return data

    def _export_json(self, data: Dict[str, Any], output_path: str) -> str:
        """导出为JSON格式"""
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return output_path

    def _export_xml(self, data: Dict[str, Any], output_path: str) -> str:
        """导出为XML格式"""
        root = ET.Element("AccountingData")
        self._dict_to_xml(data, root)
        tree = ET.ElementTree(root)
        tree.write(output_path, encoding="utf-8", xml_declaration=True)
        return output_path

    def _export_csv(self, data: Dict[str, Any], output_path: str) -> str:
        """导出为CSV格式"""
        if "records" not in data:
            raise ValueError("CSV导出需要包含'records'字段")

        if not data["records"]:
            with open(output_path, "w", encoding="utf-8", newline="") as f:
                pass
            return output_path

        fieldnames = data["records"][0].keys()
        with open(output_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(data["records"])
        return output_path

    def _xml_to_dict(self, element) -> Dict[str, Any]:
        """将XML元素转换为字典"""
        result = {}
        for child in element:
            if len(child) > 0:
                child_data = self._xml_to_dict(child)
                if child.tag in result:
                    if not isinstance(result[child.tag], list):
                        result[child.tag] = [result[child.tag]]
                    result[child.tag].append(child_data)
                else:
                    result[child.tag] = child_data
            else:
                result[child.tag] = child.text
        return result

    def _dict_to_xml(self, data: Dict[str, Any], element):
        """将字典转换为XML元素"""
        for key, value in data.items():
            if isinstance(value, dict):
                child = ET.SubElement(element, key)
                self._dict_to_xml(value, child)
            elif isinstance(value, list):
                for item in value:
                    child = ET.SubElement(element, key)
                    if isinstance(item, dict):
                        self._dict_to_xml(item, child)
                    else:
                        child.text = str(item)
            else:
                child = ET.SubElement(element, key)
                child.text = str(value)


class ERPSystemAdapter:
    """ERP系统适配器基类"""

    def __init__(self, system_name: str):
        self.system_name = system_name
        self.interface = AccountingDataInterface()

    def extract_data(self, source_path: str) -> Dict[str, Any]:
        """从ERP系统提取数据"""
        raise NotImplementedError("子类必须实现extract_data方法")

    def transform_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """转换数据为标准格式"""
        raise NotImplementedError("子类必须实现transform_data方法")

    def load_data(self, data: Dict[str, Any], target_path: str, format_type: str) -> str:
        """加载数据到目标系统"""
        return self.interface.export_data(data, target_path, format_type)


class SAPAdapter(ERPSystemAdapter):
    """SAP系统适配器"""

    def __init__(self):
        super().__init__("SAP")

    def extract_data(self, source_path: str) -> Dict[str, Any]:
        """从SAP提取数据"""
        # 假设SAP导出的是XML格式
        if source_path.endswith(".xml"):
            return self.interface.import_data(source_path, "XML")
        elif source_path.endswith(".json"):
            # 直接读取JSON文件内容
            try:
                with open(source_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                with open(source_path, "rb") as f:
                    content = f.read().decode("utf-8")
                    return json.loads(content)
        else:
            raise ValueError("SAP数据文件格式不支持")

    def transform_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """转换SAP数据为标准格式"""
        # 处理SAP特有字段，转换为标准格式
        standard_data = {
            "system": "SAP",
            "extracted_at": datetime.datetime.now().isoformat(),
            "financial_data": {
                "general_ledger": [],
                "accounts_payable": [],
                "accounts_receivable": [],
            },
        }

        # 示例转换逻辑
        if "GLAccount" in data:
            for gl in data["GLAccount"]:
                standard_data["financial_data"]["general_ledger"].append(
                    {
                        "account_code": gl.get("AccountCode", ""),
                        "account_name": gl.get("AccountName", ""),
                        "balance": float(gl.get("Balance", "0")),
                    }
                )

        return standard_data


class OracleERPAdapter(ERPSystemAdapter):
    """Oracle ERP系统适配器"""

    def __init__(self):
        super().__init__("Oracle ERP")

    def extract_data(self, source_path: str) -> Dict[str, Any]:
        """从Oracle ERP提取数据"""
        # 假设Oracle ERP导出的是CSV格式
        if source_path.endswith(".csv"):
            return self.interface.import_data(source_path, "CSV")
        elif source_path.endswith(".xml"):
            return self.interface.import_data(source_path, "XML")
        elif source_path.endswith(".json"):
            # 直接读取JSON文件内容
            try:
                with open(source_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                with open(source_path, "rb") as f:
                    content = f.read().decode("utf-8")
                    return json.loads(content)
        else:
            raise ValueError("Oracle ERP数据文件格式不支持")

    def transform_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """转换Oracle ERP数据为标准格式"""
        standard_data = {
            "system": "Oracle ERP",
            "extracted_at": datetime.datetime.now().isoformat(),
            "financial_data": {
                "general_ledger": [],
                "accounts_payable": [],
                "accounts_receivable": [],
            },
        }

        # 示例转换逻辑
        if "records" in data:
            for record in data["records"]:
                if record.get("RecordType") == "GL":
                    standard_data["financial_data"]["general_ledger"].append(
                        {
                            "account_code": record.get("Account"),
                            "account_name": record.get("Description"),
                            "balance": float(record.get("Amount", "0")),
                        }
                    )

        return standard_data


class KingdeeAdapter(ERPSystemAdapter):
    """金蝶K/3 WISE系统适配器"""

    def __init__(self):
        super().__init__("Kingdee K/3 WISE")

    def extract_data(self, source_path: str) -> Dict[str, Any]:
        """从金蝶K/3 WISE提取数据"""
        # 假设金蝶导出的是JSON格式
        if source_path.endswith(".json"):
            return self.interface.import_data(source_path, "JSON")
        elif source_path.endswith(".xml"):
            return self.interface.import_data(source_path, "XML")
        else:
            raise ValueError("金蝶K/3 WISE数据文件格式不支持")

    def transform_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """转换金蝶K/3 WISE数据为标准格式"""
        standard_data = {
            "system": "Kingdee K/3 WISE",
            "extracted_at": datetime.datetime.now().isoformat(),
            "financial_data": {
                "general_ledger": [],
                "accounts_payable": [],
                "accounts_receivable": [],
            },
        }

        # 示例转换逻辑
        if "GL" in data:
            for gl in data["GL"]:
                standard_data["financial_data"]["general_ledger"].append(
                    {
                        "account_code": gl.get("科目编码"),
                        "account_name": gl.get("科目名称"),
                        "balance": float(gl.get("余额", "0")),
                    }
                )

        return standard_data


class UFIDAAdapter(ERPSystemAdapter):
    """用友U8系统适配器"""

    def __init__(self):
        super().__init__("UFIDA U8")

    def extract_data(self, source_path: str) -> Dict[str, Any]:
        """从用友U8提取数据"""
        # 假设用友U8导出的是XML格式
        if source_path.endswith(".xml"):
            return self.interface.import_data(source_path, "XML")
        elif source_path.endswith(".csv"):
            return self.interface.import_data(source_path, "CSV")
        else:
            raise ValueError("用友U8数据文件格式不支持")

    def transform_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """转换用友U8数据为标准格式"""
        standard_data = {
            "system": "UFIDA U8",
            "extracted_at": datetime.datetime.now().isoformat(),
            "financial_data": {
                "general_ledger": [],
                "accounts_payable": [],
                "accounts_receivable": [],
            },
        }

        # 示例转换逻辑
        if "U8Data" in data and "GL" in data["U8Data"]:
            for gl in data["U8Data"]["GL"]:
                standard_data["financial_data"]["general_ledger"].append(
                    {
                        "account_code": gl.get("Code"),
                        "account_name": gl.get("Name"),
                        "balance": float(gl.get("Balance", "0")),
                    }
                )

        return standard_data


class MicrosoftDynamicsAdapter(ERPSystemAdapter):
    """Microsoft Dynamics系统适配器"""

    def __init__(self):
        super().__init__("Microsoft Dynamics")

    def extract_data(self, source_path: str) -> Dict[str, Any]:
        """从Microsoft Dynamics提取数据"""
        # 假设Microsoft Dynamics导出的是JSON格式
        if source_path.endswith(".json"):
            return self.interface.import_data(source_path, "JSON")
        elif source_path.endswith(".csv"):
            return self.interface.import_data(source_path, "CSV")
        else:
            raise ValueError("Microsoft Dynamics数据文件格式不支持")

    def transform_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """转换Microsoft Dynamics数据为标准格式"""
        standard_data = {
            "system": "Microsoft Dynamics",
            "extracted_at": datetime.datetime.now().isoformat(),
            "financial_data": {
                "general_ledger": [],
                "accounts_payable": [],
                "accounts_receivable": [],
            },
        }

        # 示例转换逻辑
        if "LedgerEntries" in data:
            for entry in data["LedgerEntries"]:
                standard_data["financial_data"]["general_ledger"].append(
                    {
                        "account_code": entry.get("AccountNumber"),
                        "account_name": entry.get("AccountName"),
                        "balance": float(entry.get("Amount", "0")),
                    }
                )

        return standard_data


class AccountingDataManager:
    """会计数据管理器"""

    def __init__(self):
        self.adapters = {
            "SAP": SAPAdapter(),
            "Oracle ERP": OracleERPAdapter(),
            "Kingdee K/3 WISE": KingdeeAdapter(),
            "UFIDA U8": UFIDAAdapter(),
            "Microsoft Dynamics": MicrosoftDynamicsAdapter(),
        }
        self.interface = AccountingDataInterface()

    def get_supported_systems(self) -> List[str]:
        """获取支持的ERP系统列表"""
        return list(self.adapters.keys())

    def get_supported_formats(self) -> List[str]:
        """获取支持的数据格式列表"""
        return self.interface.supported_formats

    def extract_from_erp(self, system_name: str, source_path: str) -> Dict[str, Any]:
        """从ERP系统提取数据"""
        if system_name not in self.adapters:
            raise ValueError(f"不支持的ERP系统: {system_name}")

        adapter = self.adapters[system_name]
        raw_data = adapter.extract_data(source_path)
        return adapter.transform_data(raw_data)

    def convert_format(self, data: Dict[str, Any], output_path: str, target_format: str) -> str:
        """转换数据格式"""
        return self.interface.export_data(data, output_path, target_format)

    def import_and_convert(
        self, input_path: str, input_format: str, output_path: str, output_format: str
    ) -> str:
        """导入并转换数据格式"""
        data = self.interface.import_data(input_path, input_format)
        return self.interface.export_data(data, output_path, output_format)

    def validate_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """验证数据完整性"""
        validation_result = {"valid": True, "errors": [], "warnings": []}

        # 检查必要字段
        if "financial_data" not in data:
            validation_result["valid"] = False
            validation_result["errors"].append("缺少financial_data字段")
        else:
            financial_data = data["financial_data"]
            if "general_ledger" not in financial_data:
                validation_result["warnings"].append("缺少general_ledger数据")

            # 验证数据格式
            if "general_ledger" in financial_data:
                for i, entry in enumerate(financial_data["general_ledger"]):
                    if "account_code" not in entry:
                        validation_result["errors"].append(f"第{i+1}条总账记录缺少account_code")
                    if "balance" not in entry:
                        validation_result["errors"].append(f"第{i+1}条总账记录缺少balance")
                    elif not isinstance(entry["balance"], (int, float)):
                        try:
                            entry["balance"] = float(entry["balance"])
                        except (ValueError, TypeError):
                            validation_result["errors"].append(
                                f"第{i+1}条总账记录的balance格式不正确"
                            )

        return validation_result

    def generate_audit_trail(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """生成审计轨迹"""
        audit_trail = {
            "timestamp": datetime.datetime.now().isoformat(),
            "data_source": data.get("system", "Unknown"),
            "record_count": {
                "general_ledger": len(data.get("financial_data", {}).get("general_ledger", [])),
                "accounts_payable": len(data.get("financial_data", {}).get("accounts_payable", [])),
                "accounts_receivable": len(
                    data.get("financial_data", {}).get("accounts_receivable", [])
                ),
            },
            "total_balance": {
                "general_ledger": sum(
                    float(entry.get("balance", 0))
                    for entry in data.get("financial_data", {}).get("general_ledger", [])
                ),
                "accounts_payable": sum(
                    float(entry.get("balance", 0))
                    for entry in data.get("financial_data", {}).get("accounts_payable", [])
                ),
                "accounts_receivable": sum(
                    float(entry.get("balance", 0))
                    for entry in data.get("financial_data", {}).get("accounts_receivable", [])
                ),
            },
        }

        return audit_trail
