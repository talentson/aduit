# 合同风险分析功能使用指南

## 功能概述

合同风险分析功能基于微信公众号案例，提供全面的合同风险识别、分析和报告生成能力。该功能能够：

1. **识别条款缺失风险** - 检测合同中关键条款的缺失
2. **识别条款模糊风险** - 检测条款表述不清晰、存在歧义
3. **识别条款冲突风险** - 检测条款之间的矛盾和冲突
4. **识别违法条款风险** - 检测违反法律法规的条款
5. **识别不公平条款风险** - 检测显失公平的条款
6. **识别支付条款风险** - 检测支付条款的不合理之处
7. **识别违约责任风险** - 检测违约责任条款的问题
8. **识别争议解决风险** - 检测争议解决机制的缺陷

## 快速开始

### 1. API调用

#### 单个合同分析

```python
import requests

# 上传合同文件进行分析
url = "http://localhost:8000/api/contract-risk/analyze"
files = {"contract_file": open("contract.pdf", "rb")}
data = {
    "contract_name": "采购合同示例",
    "contract_type": "采购合同",
    "enable_semantic": True,
    "enable_llm": False
}

response = requests.post(url, files=files, data=data)
result = response.json()

print(f"风险等级: {result['risk_level']}")
print(f"风险评分: {result['risk_score']}")
print(f"关键发现: {result['key_findings']}")
```

#### 批量合同分析

```python
url = "http://localhost:8000/api/contract-risk/batch-analyze"
files = [
    ("contract_files", open("contract1.pdf", "rb")),
    ("contract_files", open("contract2.pdf", "rb"))
]

response = requests.post(url, files=files)
result = response.json()

print(f"分析完成: {result['analyzed_contracts']}/{result['total_contracts']}")
```

#### 获取分析报告

```python
report_id = "your-report-id"
url = f"http://localhost:8000/api/contract-risk/report/{report_id}"

response = requests.get(url)
report = response.json()

print(f"报告详情: {report}")
```

### 2. 代码调用

```python
from app.contract_risk import ContractRiskAnalyzer
from app.contract_risk.models import ContractDocument, ContractMetadata

# 创建分析器
analyzer = ContractRiskAnalyzer()

# 准备合同数据
metadata = ContractMetadata(
    contract_id="CONTRACT_001",
    contract_name="采购合同",
    contract_type="采购合同",
    total_pages=5,
    file_path="/path/to/contract.pdf"
)

contract = ContractDocument(
    metadata=metadata,
    full_text="合同内容...",
    clauses=[]  # 可选，系统会自动解析
)

# 执行分析
report = analyzer.analyze_contract(
    contract,
    enable_semantic_analysis=True,
    enable_llm_analysis=False
)

# 查看结果
print(f"风险等级: {report.risk_level}")
print(f"风险评分: {report.risk_score}")
print(f"风险指标数量: {len(report.risk_indicators)}")

for indicator in report.risk_indicators:
    print(f"- {indicator.category}: {indicator.description}")
```

## 风险类别说明

| 风险类别 | 说明 | 严重程度 |
|---------|------|---------|
| 条款缺失风险 | 关键条款未约定 | 高 |
| 条款模糊风险 | 表述不清晰、存在歧义 | 中 |
| 条款冲突风险 | 条款之间存在矛盾 | 高 |
| 违法违规风险 | 违反法律法规 | 高 |
| 不公平条款风险 | 显失公平的条款 | 高 |
| 支付条款风险 | 支付条款不合理 | 中 |
| 违约责任风险 | 违约责任不明确或不对等 | 高 |
| 争议解决风险 | 争议解决机制不完善 | 中 |
| 知识产权风险 | 知识产权归属不明 | 高 |
| 保密条款风险 | 保密义务未约定 | 中 |
| 解除终止风险 | 解除条件不明确 | 中 |

## 风险等级说明

| 风险等级 | 分数范围 | 说明 |
|---------|---------|------|
| 高风险 | ≥ 0.7 | 需要立即处理，可能导致重大损失 |
| 中风险 | 0.4 - 0.7 | 需要关注，建议修改完善 |
| 低风险 | 0 - 0.4 | 建议优化，提升合同质量 |
| 无风险 | 0 | 未发现明显风险 |

## 自定义规则

可以添加自定义风险识别规则：

```python
from app.contract_risk.models import RiskRule, RiskCategory, RiskLevel

custom_rule = RiskRule(
    rule_id="CUSTOM_001",
    category=RiskCategory.CLAUSE_MISSING,
    name="缺少验收条款",
    description="合同中未约定验收标准和程序",
    keywords=["验收", "验收标准", "验收程序"],
    patterns=[],
    legal_basis=["《民法典》第六百二十条"],
    severity=RiskLevel.HIGH,
    suggestion_template="建议增加验收条款，明确验收标准、程序和期限"
)

analyzer.rule_engine.add_rule(custom_rule)
```

## API接口列表

| 接口 | 方法 | 说明 |
|-----|------|------|
| `/api/contract-risk/analyze` | POST | 单个合同分析 |
| `/api/contract-risk/batch-analyze` | POST | 批量合同分析 |
| `/api/contract-risk/report/{report_id}` | GET | 获取报告详情 |
| `/api/contract-risk/report/{report_id}/download` | GET | 下载报告 |
| `/api/contract-risk/rules` | GET | 获取风险规则列表 |
| `/api/contract-risk/statistics` | GET | 获取分析统计 |

## 支持的文件格式

- PDF (.pdf)
- Word文档 (.docx, .doc)
- 纯文本 (.txt)

## 注意事项

1. 建议启用语义分析以获得更全面的风险识别
2. LLM分析需要配置大语言模型客户端
3. 批量分析时注意控制并发数量
4. 分析结果仅供参考，重要合同建议人工复核

## 示例代码

完整示例请参考 `app/contract_risk/tests/test_contract_risk.py`
