"""
智能资料分析服务
自动识别被审计单位资料类型，匹配审计清单，发现缺失资料，提取审计问题
"""

import hashlib
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.core.logger import logger
from app.services.document_parser import DocumentParser
from app.services.model_config_manager import ModelConfigManager, TaskType


class DocumentTypeClassifier:
    """文档类型分类器"""

    TYPE_PATTERNS = {
        "合同协议": [r"合同", r"协议", r"Contract", r"Agreement"],
        "批复文件": [r"批复", r"审批", r"批准", r"批复文件"],
        "财务报表": [r"资产负债表", r"利润表", r"现金流量表", r"财务报告", r"科目余额表"],
        "发票票据": [r"发票", r"收据", r"票据", r"Invoice", r"Receipt"],
        "工程资料": [r"竣工", r"结算", r"决算", r"图纸", r"设计", r"工程"],
        "会议纪要": [r"会议纪要", r"会议记录", r"纪要"],
        "银行流水": [r"银行对账单", r"银行流水", r"交易明细"],
        "制度文件": [r"制度", r"规定", r"办法", r"细则", r"规程"],
        "清单目录": [r"清单", r"目录", r"列表", r"明细"],
        "承诺书": [r"承诺书", r"保证书"],
        "检测报告": [r"检测", r"检验", r"报告", r"鉴定"],
    }

    @classmethod
    def classify(cls, file_name: str, content: str = "") -> List[str]:
        """识别文档类型"""
        combined_text = f"{file_name} {content[:500]}".lower()
        matched_types = []

        for doc_type, patterns in cls.TYPE_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, combined_text, re.IGNORECASE):
                    if doc_type not in matched_types:
                        matched_types.append(doc_type)
                    break

        if not matched_types:
            matched_types.append("其他资料")

        return matched_types


class AuditChecklistMatcher:
    """审计清单匹配器 - 基于实际审计资料整理"""

    STANDARD_CHECKLIST = {
        "工程基本建设程序": [
            "项目建议书及批复",
            "可行性研究报告批复",
            "初步设计批复",
            "施工图审查批复",
            "建设工程规划许可证",
            "建设用地规划许可证",
            "施工许可证",
            "建筑工程施工许可证",
            "项目选址意见书",
            "土地占用或使用相关手续",
            "政府同意成立项目部批复",
            "项目部成立文件",
            "项目资金来源及到位情况证明",
            "工程图纸设计审查合格书",
            "工程规划许可证工程规模调整的说明材料",
        ],
        "招标投标资料": [
            "招标文件",
            "招标公告",
            "招标代理协议",
            "投标文件（至少前三名）",
            "评标报告",
            "中标通知书",
            "招标备案批复",
        ],
        "工程合同资料": [
            "施工合同和补充协议",
            "设计合同及补充协议",
            "监理合同",
            "勘察合同",
            "造价咨询合同",
            "采购合同",
            "专业分包合同",
        ],
        "工程施工资料": [
            "施工日志",
            "施工组织设计",
            "现场签证单",
            "工作联系单",
            "施工现场会议纪要",
            "设计变更资料",
            "开工报告",
            "竣工报告",
            "验收资料",
        ],
        "工程财务资料": [
            "工程进度款申请",
            "工程款支付明细",
            "设计费支付明细",
            "监理费支付明细",
            "勘察费支付明细",
            "造价咨询费支付明细",
            "会计报表、帐册、凭证",
            "竣工财务决算报表",
            "竣工财务决算说明书",
        ],
        "工程结算资料": [
            "预算书（第三方机构审核后）",
            "结算书（第三方机构审核后）",
            "工程量计算书",
            "审核报告（初审报告、中间调整报告）",
            "定案表",
            "核实单（询证单）",
            "工程结算审查结果报告",
            "竣工验收报告",
        ],
        "工程监理资料": [
            "监理报告",
            "监理日志",
            "监理月报",
            "监理例会纪要",
            "下达的整改通知",
        ],
        "质量检测资料": [
            "各种质量检测报告",
            "合格证（桩基、工程材料）",
            "隐蔽工程验收单",
            "地勘报告",
        ],
        "财务资料": [
            "财务报表（资产负债表、利润表、现金流量表）",
            "会计凭证",
            "会计账簿",
            "年度会计报表",
            "预算报表",
            "决算报表",
            "银行对账单",
            "全部本外币银行账户统计一览表",
            "银行流水",
        ],
        "内控管理资料": [
            "经营管理规章制度汇编",
            "内部控制管理方面的制度性文件",
            "公司章程",
            "各职能部门职责介绍",
            "办事工作规程",
        ],
        "会议资料": [
            "董事会会议记录、会议纪要",
            "党委会会议记录、会议纪要",
            "行长办公会会议记录、会议纪要",
            "贷审会会议记录、会议纪要",
            "财审会会议记录、会议纪要",
            "项目指挥部会议记录",
            "市政府会议纪要",
        ],
        "人事资料": [
            "领导班子成员名单及分工",
            "人员编制、花名册",
            "目标责任书",
            "年度工作总结",
            "年度工作计划",
        ],
        "工程验收资料": [
            "竣工验收报告",
            "竣工验收备案",
            "竣工图（含CAD电子版）",
            "竣工财务决算审计报告",
        ],
    }

    ECONOMIC_RESPONSIBILITY_CHECKLIST = {
        "经济责任报告资料": [
            "被审计领导本人签字的履行经济责任情况的书面报告",
            "目标责任书及其工作任务完成情况",
            "经济工作方面业绩评估与奖惩情况",
        ],
        "财务资料": [
            "会计帐本",
            "凭证资料",
            "财务报表资料",
            "部门预算、决算文件",
            "绩效评价报告",
            "银行开户情况表",
            "财务自查报告",
        ],
        "管理资料": [
            "经济管理方面制度性文件",
            "财务管理方面制度性文件",
            "资产管理方面制度性文件",
            "廉政建设方面制度性文件",
        ],
        "机构人事资料": [
            "机构设置情况",
            "人员编制",
            "人员花名册",
            "领导工作分工情况",
        ],
        "决策资料": [
            "重要经济决策程序资料",
            "会议记录本",
            "会议纪要",
            "收发文登记簿",
        ],
        "业务资料": [
            "工作计划",
            "工作总结",
            "工作报告",
            "考核、检查结果",
            "业务档案",
            "以前年度审计及整改情况资料",
        ],
        "监督资料": [
            "上级巡视检查报告",
            "例行检查报告",
            "专项检查报告",
            "检查结论性文书",
            "内部巡视工作及整改情况",
        ],
        "工程项目资料": [
            "工程项目批准文件",
            "工程合同",
            "工程决算资料",
            "财务结算资料",
        ],
        "信息系统资料": [
            "信息系统建设情况",
            "有关电子数据",
        ],
    }

    SPECIAL_FUND_CHECKLIST = {
        "项目立项资料": [
            "项目建议书及批复",
            "可行性研究报告及批复",
            "初步设计审查批复",
            "土地征收申请书",
            "土地征收批准文件",
            "发改委立项批文（含项目概算表）",
        ],
        "规划许可资料": [
            "城乡规划和专项规划的证明",
            "土地利用总体规划的证明",
            "拆迁红线规划文件及拆迁红线图",
            "拆迁许可证",
        ],
        "拆迁资料": [
            "拆迁调查清册",
            "拆迁计划及实施方案",
            "补偿方案",
            "拆迁公告或收地文件",
            "拆迁单位资质证明",
            "房屋评估机构资质证明",
            "补偿对象权属证明",
            "房屋征收决定及公告记录",
            "评估报告（含估价思路和方法）",
            "拆迁协议书",
            "测量（查丈）报告",
            "拆迁公司、评估公司比选制度",
        ],
        "安置补偿资料": [
            "征地拆迁、安置补偿合同",
            "补偿标准文件",
        ],
        "资金管理资料": [
            "资金预算文件",
            "计划批复文件",
            "绩效目标文件",
            "资金拨付凭证",
            "工程进度和结算款支付单",
        ],
        "项目实施资料": [
            "项目实施过程记录资料",
            "前期设计文件",
            "招投标资料",
            "开工令",
            "完工自验报告",
            "竣工验收报告",
            "结算审计报告",
            "移交报告",
        ],
        "财务资料": [
            "会计账簿",
            "原始凭证（含直补、项目）",
            "资金平衡表",
            "总账、明细账",
            "出纳账本（现金、银行存款）",
        ],
        "监督检查资料": [
            "上级稽察报告",
            "审计报告",
            "整改报告",
            "自查报告",
        ],
        "移民资料（水库移民）": [
            "后扶政策配套文件",
            "移民后期扶持规划报告及审批文件",
            "避险解困方案",
            "脱贫解困方案",
            "美丽家园三年行动计划",
            "移民信访总结",
            "统计报表",
            "典型个案、经验总结、图片介绍",
        ],
    }

    BANK_AUDIT_CHECKLIST = {
        "银行治理资料": [
            "截至审计期末的经营管理概况",
            "组织结构及所属子公司等基本情况",
            "董事会、监事会等法人治理结构情况说明",
            "各职能部门职责介绍",
            "办事工作规程",
            "近三年各部门年度工作总结",
        ],
        "公司章程资本资料": [
            "公司章程",
            "资本金及注资变更情况",
            "经营管理规章制度汇编",
        ],
        "人事资料": [
            "领导班子成员名单及分工调整情况",
            "担任所属全资及控股、参股企业的职务情况",
        ],
        "会议资料": [
            "年度工作会议报告",
            "年度工作计划安排及材料",
            "董事会会议记录、会议纪要",
            "党委会会议记录、会议纪要",
            "行长办公会会议记录、会议纪要",
            "贷审会会议记录、会议纪要",
            "财审会会议记录、会议纪要",
        ],
        "财务资料": [
            "汇总财务报表（各币种报表）",
            "外部审计师出具的审计报告",
            "管理建议书",
            "本部年度财务报表及说明",
            "年度会计账簿",
            "会计决算草表及说明",
            "全部本外币银行账户统计一览表",
            "已销户的账户开销户时间、累计发生额和余额",
            "所属全资及控股企业年度汇总财务报表",
        ],
        "信贷资料": [
            "贷审会会议记录、会议纪要",
            "信贷审批记录",
        ],
        "监督检查资料": [
            "纪检监察部门检查项目清单",
            "检查报告",
            "内审部门检查报告",
            "外部监督部门（如银监会）检查报告",
            "内部巡视工作及整改落实情况",
        ],
        "业务资料": [
            "各业务部门资料归档清单明细",
        ],
    }

    @classmethod
    def match_checklist(cls, document_types: List[str], file_names: List[str], checklist_type: str = "standard") -> Dict[str, Any]:
        """匹配审计清单"""
        if checklist_type == "economic":
            checklist = cls.ECONOMIC_RESPONSIBILITY_CHECKLIST
        elif checklist_type == "special_fund":
            checklist = cls.SPECIAL_FUND_CHECKLIST
        elif checklist_type == "bank":
            checklist = cls.BANK_AUDIT_CHECKLIST
        else:
            checklist = cls.STANDARD_CHECKLIST

        combined = " ".join(document_types + file_names).lower()
        matched = {}
        missing = {}

        for category, items in checklist.items():
            matched_items = []
            missing_items = []

            for item in items:
                item_lower = item.lower()
                if item_lower in combined or any(
                    keyword.lower() in combined for keyword in item.split()
                ):
                    matched_items.append(item)
                else:
                    missing_items.append(item)

            matched[category] = matched_items
            missing[category] = missing_items

        return {
            "matched": matched,
            "missing": missing,
            "completeness": cls._calculate_completeness(matched),
            "checklist_type": checklist_type,
        }

    @classmethod
    def _calculate_completeness(cls, matched: Dict[str, List]) -> float:
        """计算完整性"""
        total = sum(len(items) for items in matched.values())
        if total == 0:
            return 0.0
        matched_count = sum(len(items) for items in matched.values())
        return round(matched_count / total * 100, 1) if total > 0 else 0.0


class KeyInfoExtractor:
    """关键信息提取器"""

    @classmethod
    def extract_amounts(cls, content: str) -> List[str]:
        """提取金额"""
        patterns = [
            r"[\u4e00-\u9fa5]?[0-9]+[\u4e00-\u9fa5]*元",
            r"[0-9,]+\.[0-9]{2}",
            r"[\u4e00-\u9fa5]?[0-9,]+万元",
            r"[0-9,]+万元",
        ]

        amounts = []
        for pattern in patterns:
            matches = re.findall(pattern, content)
            amounts.extend(matches)

        return list(set(amounts))[:20]

    @classmethod
    def extract_dates(cls, content: str) -> List[str]:
        """提取日期"""
        patterns = [
            r"\d{4}年\d{1,2}月\d{1,2}日",
            r"\d{4}-\d{2}-\d{2}",
            r"\d{4}/\d{2}/\d{2}",
        ]

        dates = []
        for pattern in patterns:
            matches = re.findall(pattern, content)
            dates.extend(matches)

        return list(set(dates))[:10]

    @classmethod
    def extract_names(cls, content: str) -> List[str]:
        """提取名称实体"""
        patterns = [
            r"单位名称：([^\n]+)",
            r"公司名称：([^\n]+)",
            r"项目名称：([^\n]+)",
            r"乙方：([^\n]+)",
            r"甲方：([^\n]+)",
        ]

        names = []
        for pattern in patterns:
            matches = re.findall(pattern, content)
            names.extend(matches)

        return list(set(names))[:10]

    @classmethod
    def extract_issues(cls, content: str) -> List[Dict[str, str]]:
        """使用AI模型提取审计问题"""
        return []


class SmartMaterialAnalyzer:
    """智能资料分析器"""

    def __init__(self):
        self.parser = DocumentParser(enable_ocr=False)
        self.classifier = DocumentTypeClassifier()
        self.checklist_matcher = AuditChecklistMatcher()
        self.info_extractor = KeyInfoExtractor()
        self._llm_service = None

    async def analyze_file(self, file_path: str) -> Dict[str, Any]:
        """分析单个文件"""
        try:
            file_path_obj = Path(file_path)
            if not file_path_obj.exists():
                return {"error": f"文件不存在: {file_path}"}

            file_name = file_path_obj.name
            file_ext = file_path_obj.suffix.lower()
            file_size = file_path_obj.stat().st_size

            doc_type = self.classifier.classify(file_name)
            parsed_content = await self.parser.parse(file_path)

            content = parsed_content.get("content", "")
            amounts = self.info_extractor.extract_amounts(content)
            dates = self.info_extractor.extract_dates(content)
            names = self.info_extractor.extract_names(content)

            return {
                "file_id": str(uuid4()),
                "file_name": file_name,
                "file_path": file_path,
                "file_type": file_ext,
                "file_size": file_size,
                "document_types": doc_type,
                "content_preview": content[:500] if content else "",
        "key_amounts": amounts,
                "key_dates": dates,
                "key_names": names,
                "hash": self._calculate_hash(content),
            }

        except Exception as e:
            logger.error(f"分析文件失败: {file_path}, error: {e}")
            return {"error": str(e), "file_path": file_path}

    async def analyze_batch(self, file_paths: List[str]) -> Dict[str, Any]:
        """批量分析文件"""
        results = {"documents": [], "errors": [], "summary": {}}

        for file_path in file_paths:
            result = await self.analyze_file(file_path)
            if "error" in result:
                results["errors"].append(result)
            else:
                results["documents"].append(result)

        results["summary"] = self._generate_summary(results["documents"])

        return results

    async def analyze_with_checklist(
        self, file_paths: List[str], audit_type: str = "工程基本建设程序"
    ) -> Dict[str, Any]:
        """使用审计清单分析资料"""
        analysis = await self.analyze_batch(file_paths)

        document_types = []
        file_names = []
        for doc in analysis["documents"]:
            document_types.extend(doc.get("document_types", []))
            file_names.append(doc.get("file_name", ""))

        checklist_type_map = {
            "经济责任审计": "economic",
            "专项资金审计": "special_fund",
            "银行审计": "bank",
        }
        checklist_type = checklist_type_map.get(audit_type, "standard")
        checklist_result = self.checklist_matcher.match_checklist(
            document_types, file_names, checklist_type
        )

        return {
            **analysis,
            "checklist_result": checklist_result,
            "audit_type": audit_type,
            "checklist_type": checklist_type,
        }

    async def generate_audit_plan(
        self, project_id: str, file_paths: List[str], project_info: Dict[str, Any]
    ) -> Dict[str, Any]:
        """基于资料生成审计实施方案"""
        analysis = await self.analyze_with_checklist(file_paths)

        audit_contents = self._generate_audit_contents(analysis)

        plan_data = {
            "project_name": project_info.get("name", "审计项目"),
            "audit_objective": project_info.get("description", "根据提供的资料进行审计"),
            "time_scope": f"{datetime.now().year}年度",
            "space_scope": project_info.get("audit_target", "被审计单位"),
            "audit_contents": audit_contents,
            "audit_method": "文件审核法、数据分析法、比较分析法",
            "team": project_info.get("team", []),
            "requirements": ["严格按照审计实施方案执行", "确保审计证据充分可靠", "及时完成审计工作底稿"],
        }

        return {
            "plan_data": plan_data,
            "analysis_result": analysis,
            "missing_documents": analysis.get("checklist_result", {}).get("missing", {}),
        }

    def _generate_summary(self, documents: List[Dict]) -> Dict[str, Any]:
        """生成分析摘要"""
        type_count = {}
        total_size = 0

        for doc in documents:
            total_size += doc.get("file_size", 0)
            for doc_type in doc.get("document_types", []):
                type_count[doc_type] = type_count.get(doc_type, 0) + 1

        return {
            "total_documents": len(documents),
            "total_size": total_size,
            "type_distribution": type_count,
        }

    def _generate_audit_contents(self, analysis: Dict[str, Any]) -> List[Dict[str, str]]:
        """根据资料生成审计内容"""
        contents = []
        matched = analysis.get("checklist_result", {}).get("matched", {})

        if matched.get("工程基本建设程序"):
            contents.append({
                "title": "基本建设程序审计",
                "description": f"检查{', '.join(matched['工程基本建设程序'][:3])}等文件是否齐全、程序是否合规",
            })

        if matched.get("财务资料"):
            contents.append({
                "title": "财务数据审计",
                "description": f"审核{', '.join(matched['财务资料'][:3])}等财务资料的真实性、合法性",
            })

        if matched.get("合同管理"):
            contents.append({
                "title": "合同管理审计",
                "description": f"检查{', '.join(matched['合同管理'][:2])}等合同文件的完整性、合规性",
            })

        if not contents:
            contents.append({
                "title": "综合审计",
                "description": "根据提供的资料进行综合审计分析",
            })

        return contents

    def _calculate_hash(self, content: str) -> str:
        """计算内容哈希"""
        return hashlib.md5(content.encode("utf-8", errors="ignore")).hexdigest()


smart_material_analyzer = SmartMaterialAnalyzer()
