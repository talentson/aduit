"""
Audit System Test Dataset
标准化测试数据集 - 覆盖不同场景、不同复杂度的测试用例
用于AI模型准确率评估和系统功能验证
"""

import json
import os
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional
import random


@dataclass
class AuditDocument:
    """审计文档测试数据"""
    doc_id: str
    doc_type: str
    title: str
    content: str
    source: str
    category: str
    entities: Dict[str, List[str]] = field(default_factory=dict)
    issues: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class AuditIssue:
    """审计问题测试用例"""
    issue_id: str
    category: str
    severity: str
    title: str
    description: str
    keywords: List[str]
    related_regulations: List[str]
    expected_detection: bool = True


@dataclass
class RegulationCase:
    """法规测试用例"""
    regulation_id: str
    name: str
    category: str
    content: str
    key_points: List[str]
    applicable_issues: List[str]


@dataclass
class TestScenario:
    """完整测试场景"""
    scenario_id: str
    name: str
    description: str
    difficulty: str
    documents: List[AuditDocument]
    expected_issues: List[AuditIssue]
    success_criteria: Dict[str, float]


class AuditTestDataset:
    """审计系统标准化测试数据集"""

    def __init__(self, data_dir: str = None):
        self.data_dir = Path(data_dir) if data_dir else Path(__file__).parent
        self.documents: List[AuditDocument] = []
        self.issues: List[AuditIssue] = []
        self.regulations: List[RegulationCase] = []
        self.scenarios: List[TestScenario] = []

    def load_dataset(self) -> bool:
        """加载测试数据集"""
        try:
            self._load_documents()
            self._load_issues()
            self._load_regulations()
            self._load_scenarios()
            return True
        except Exception as e:
            print(f"加载测试数据集失败: {e}")
            return False

    def _load_documents(self):
        """从JSON文件加载审计文档测试数据"""
        doc_file = self.data_dir / "audit_documents" / "documents.json"
        if doc_file.exists():
            with open(doc_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.documents = [AuditDocument(**doc) for doc in data]

    def _load_issues(self):
        """加载审计问题测试用例"""
        issue_file = self.data_dir / "expected_results" / "issues.json"
        if issue_file.exists():
            with open(issue_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.issues = [AuditIssue(**issue) for issue in data]

    def _load_regulations(self):
        """加载法规测试用例"""
        reg_file = self.data_dir / "test_knowledge" / "regulations.json"
        if reg_file.exists():
            with open(reg_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.regulations = [RegulationCase(**reg) for reg in data]

    def _load_scenarios(self):
        """加载完整测试场景"""
        scenario_file = self.data_dir / "scenarios.json"
        if scenario_file.exists():
            with open(scenario_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                for scenario in data:
                    docs = [AuditDocument(**d) for d in scenario.pop("documents", [])]
                    expected = [AuditIssue(**i) for i in scenario.pop("expected_issues", [])]
                    scenario_obj = TestScenario(
                        documents=docs,
                        expected_issues=expected,
                        **scenario
                    )
                    self.scenarios.append(scenario_obj)

    def save_dataset(self):
        """保存测试数据集到JSON文件"""
        self.data_dir.mkdir(parents=True, exist_ok=True)

        doc_dir = self.data_dir / "audit_documents"
        doc_dir.mkdir(exist_ok=True)
        with open(doc_dir / "documents.json", "w", encoding="utf-8") as f:
            json.dump([asdict(d) for d in self.documents], f, ensure_ascii=False, indent=2)

        expected_dir = self.data_dir / "expected_results"
        expected_dir.mkdir(exist_ok=True)
        with open(expected_dir / "issues.json", "w", encoding="utf-8") as f:
            json.dump([asdict(i) for i in self.issues], f, ensure_ascii=False, indent=2)

        knowledge_dir = self.data_dir / "test_knowledge"
        knowledge_dir.mkdir(exist_ok=True)
        with open(knowledge_dir / "regulations.json", "w", encoding="utf-8") as f:
            json.dump([asdict(r) for r in self.regulations], f, ensure_ascii=False, indent=2)

        with open(self.data_dir / "scenarios.json", "w", encoding="utf-8") as f:
            scenarios_data = []
            for s in self.scenarios:
                s_dict = asdict(s)
                s_dict["documents"] = [asdict(d) for d in s.documents]
                s_dict["expected_issues"] = [asdict(i) for i in s.expected_issues]
                scenarios_data.append(s_dict)
            json.dump(scenarios_data, f, ensure_ascii=False, indent=2)

    def generate_sample_dataset(self):
        """生成示例测试数据集"""
        self._generate_sample_documents()
        self._generate_sample_issues()
        self._generate_sample_regulations()
        self._generate_sample_scenarios()

    def _generate_sample_documents(self):
        """生成示例审计文档"""
        self.documents = [
            AuditDocument(
                doc_id="DOC001",
                doc_type="financial_statement",
                title="某单位2023年度财务决算报告",
                content="""
                某市财政局2023年度部门决算报告

                一、基本情况
                本单位为某市政府组成部门，主要负责全市财政收支管理等工作。
                2023年度收入合计5.6亿元，支出合计5.2亿元。

                二、预算执行情况
                2023年度预算收入5.5亿元，实际收入5.6亿元，完成预算的101.8%。
                预算支出5.0亿元，实际支出5.2亿元，完成预算的104%。

                三、财政收支情况
                一般公共预算收入3.2亿元
                政府性基金收入1.8亿元
                国有资本经营收入0.6亿元

                四、"三公"经费支出情况
                因公出国(境)费用15万元
                公务接待费用28万元
                公务用车购置及运行费45万元

                五、存在的问题
                1. 部分项目预算执行率偏低
                2. 个别支出报销不规范
                3. 固定资产管理有待加强
                """,
                source="某市财政局",
                category="财政决算",
                entities={
                    "金额": ["5.6亿元", "5.2亿元", "5.5亿元", "3.2亿元", "1.8亿元", "0.6亿元"],
                    "日期": ["2023年"],
                    "机构": ["某市财政局"]
                },
                issues=[
                    {"issue_id": "ISS001", "type": "预算执行偏差", "severity": "一般"}
                ]
            ),
            AuditDocument(
                doc_id="DOC002",
                doc_type="procurement_contract",
                title="办公设备采购合同",
                content="""
                政府采购合同

                合同编号: CG-2023-001
                采购单位: 某市某局
                供应商: 某某办公设备有限公司

                一、采购内容
                办公电脑50台，单价5000元，合计250,000元
                打印机10台，单价3000元，合计30,000元

                二、合同总价
                人民币贰拾捌万元整(¥280,000元)

                三、付款方式
                验收合格后一次性支付

                四、存在问题
                1. 采购方式为询价采购，但未按要求进行三家比价
                2. 合同签订日期早于采购计划批准日期
                3. 验收报告缺少验收人员签字
                """,
                source="某市某局",
                category="政府采购",
                entities={
                    "金额": ["250,000元", "30,000元", "280,000元"],
                    "日期": ["2023年"],
                    "机构": ["某某办公设备有限公司"]
                },
                issues=[
                    {"issue_id": "ISS002", "type": "采购违规", "severity": "重要"}
                ]
            ),
            AuditDocument(
                doc_id="DOC003",
                doc_type="bank_statement",
                title="银行对账单摘要",
                content="""
                银行对账单

                账户: 某市财政局基本户
                账号: 12345678901234567890
                开户行: 某某银行

                2023年1-12月交易明细:

                1月5日 收到财政拨款 50,000,000.00
                1月10日 发放工资 2,500,000.00
                1月15日 支付办公费用 150,000.00
                2月3日 收到专项拨款 20,000,000.00
                3月8日 支付工程项目款 15,000,000.00
                ...

                存在的问题:
                1. 存在大额现金提取情况，单笔超过5万元
                2. 部分转账收款单位与开票单位不一致
                3. 存在公款私存嫌疑
                """,
                source="某某银行",
                category="银行对账",
                entities={
                    "金额": ["50,000,000.00", "2,500,000.00", "150,000.00"],
                    "账户": ["12345678901234567890"]
                },
                issues=[
                    {"issue_id": "ISS003", "type": "资金管理问题", "severity": "重大"}
                ]
            ),
        ]

    def _generate_sample_issues(self):
        """生成示例审计问题"""
        self.issues = [
            AuditIssue(
                issue_id="ISS001",
                category="预算管理",
                severity="一般",
                title="预算执行率偏差",
                description="部分项目预算执行率低于70%或超过110%",
                keywords=["预算执行", "偏差", "执行率"],
                related_regulations=["预算法第二十七条", "财政违法行为处罚处分条例"]
            ),
            AuditIssue(
                issue_id="ISS002",
                category="采购违规",
                severity="重要",
                title="政府采购程序不规范",
                description="未按规定进行三家比价或公开招标",
                keywords=["政府采购", "比价", "招标", "违规"],
                related_regulations=["政府采购法第三十六条", "招标投标法"]
            ),
            AuditIssue(
                issue_id="ISS003",
                category="资金管理",
                severity="重大",
                title="大额现金管理不规范",
                description="单笔提取现金超过规定限额",
                keywords=["现金管理", "大额现金", "公款私存"],
                related_regulations=["现金管理暂行条例", "财政违法行为处罚处分条例"]
            ),
            AuditIssue(
                issue_id="ISS004",
                category="财务管理",
                severity="重要",
                title="报销凭证不完整",
                description="报销发票缺少必要的签字或盖章",
                keywords=["报销", "发票", "凭证", "签字"],
                related_regulations=["会计法第十四条", "财务报销管理办法"]
            ),
            AuditIssue(
                issue_id="ISS005",
                category="资产管理",
                severity="一般",
                title="固定资产账实不符",
                description="固定资产账面数与实际盘点数量不一致",
                keywords=["固定资产", "盘点", "账实不符"],
                related_regulations=["行政事业单位国有资产管理办法"]
            ),
        ]

    def _generate_sample_regulations(self):
        """生成示例法规"""
        self.regulations = [
            RegulationCase(
                regulation_id="REG001",
                name="中华人民共和国预算法",
                category="法律",
                content="国家实行中央和地方分税制财政管理体制...",
                key_points=["预算管理", "收支平衡", "预算监督"],
                applicable_issues=["预算执行偏差", "超预算支出"]
            ),
            RegulationCase(
                regulation_id="REG002",
                name="中华人民共和国政府采购法",
                category="法律",
                content="政府采购是指各级国家机关、事业单位和团体组织...",
                key_points=["公开透明", "公平竞争", "诚实信用"],
                applicable_issues=["采购程序不规范", "规避公开招标"]
            ),
            RegulationCase(
                regulation_id="REG003",
                name="现金管理暂行条例",
                category="行政法规",
                content="开户单位之间的经济往来，除按本条例规定的范围可使用现金外，应当通过开户银行进行转账结算...",
                key_points=["现金使用范围", "库存限额", "现金管理"],
                applicable_issues=["大额现金提取", "公款私存"]
            ),
        ]

    def _generate_sample_scenarios(self):
        """生成示例测试场景"""
        self.scenarios = [
            TestScenario(
                scenario_id="SCEN001",
                name="财政资金审计场景",
                description="对某市财政局2023年度财政资金使用情况进行审计",
                difficulty="中等",
                documents=[self.documents[0]],
                expected_issues=[self.issues[0]],
                success_criteria={
                    "detection_rate": 0.9,
                    "accuracy": 0.85,
                    "processing_time": 30
                }
            ),
            TestScenario(
                scenario_id="SCEN002",
                name="政府采购审计场景",
                description="对某单位办公设备采购项目进行专项审计",
                difficulty="简单",
                documents=[self.documents[1]],
                expected_issues=[self.issues[1]],
                success_criteria={
                    "detection_rate": 0.95,
                    "accuracy": 0.9,
                    "processing_time": 20
                }
            ),
            TestScenario(
                scenario_id="SCEN003",
                name="银行资金追踪审计场景",
                description="对某单位银行账户资金流动进行追踪审计",
                difficulty="复杂",
                documents=[self.documents[2]],
                expected_issues=[self.issues[2]],
                success_criteria={
                    "detection_rate": 0.85,
                    "accuracy": 0.8,
                    "processing_time": 60
                }
            ),
        ]

    def get_dataset_stats(self) -> Dict[str, Any]:
        """获取数据集统计信息"""
        return {
            "total_documents": len(self.documents),
            "total_issues": len(self.issues),
            "total_regulations": len(self.regulations),
            "total_scenarios": len(self.scenarios),
            "issues_by_category": self._count_by_field(self.issues, "category"),
            "issues_by_severity": self._count_by_field(self.issues, "severity"),
            "documents_by_type": self._count_by_field(self.documents, "doc_type"),
            "scenarios_by_difficulty": self._count_by_field(self.scenarios, "difficulty"),
        }

    def _count_by_field(self, items: List, field: str) -> Dict[str, int]:
        """按字段统计"""
        counts = {}
        for item in items:
            value = getattr(item, field, "unknown")
            counts[value] = counts.get(value, 0) + 1
        return counts

    def export_for_evaluation(self) -> Dict[str, Any]:
        """导出评估格式的数据"""
        return {
            "test_cases": [
                {
                    "input": doc.content,
                    "expected_issues": [
                        {"id": issue.issue_id, "category": issue.category}
                        for issue in self.issues
                        if issue.expected_detection
                    ],
                    "metadata": {
                        "doc_id": doc.doc_id,
                        "doc_type": doc.doc_type,
                        "category": doc.category
                    }
                }
                for doc in self.documents
            ],
            "evaluation_metrics": {
                "accuracy": {"threshold": 0.9, "description": "准确率"},
                "recall": {"threshold": 0.85, "description": "召回率"},
                "f1_score": {"threshold": 0.87, "description": "F1分数"}
            }
        }


def create_default_dataset() -> AuditTestDataset:
    """创建默认测试数据集"""
    dataset = AuditTestDataset()
    dataset.generate_sample_dataset()
    return dataset


if __name__ == "__main__":
    dataset = create_default_dataset()
    dataset.save_dataset()
    print("测试数据集已生成:")
    print(json.dumps(dataset.get_dataset_stats(), indent=2, ensure_ascii=False))
