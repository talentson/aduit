"""审计实施方案内置模板数据。

提供4类实施方案模板的预设内容，供 document_generator 使用。
"""
from __future__ import annotations

IMPLEMENTATION_PLAN_TEMPLATES: dict[str, dict] = {
    "fiscal": {
        "name": "财政审计实施方案",
        "type": "fiscal",
        "content": {
            "objectives": "对XX部门/单位XX年度预算执行和其他财政收支情况进行审计",
            "scope": ["预算编制和执行情况", "非税收入管理", "政府采购", "资产管理", "专项资金"],
            "methods": ["查阅法", "复核法", "分析法", "抽查法", "函证法"],
        },
    },
    "economic_responsibility": {
        "name": "经济责任审计实施方案",
        "type": "economic_responsibility",
        "content": {
            "objectives": "对XXX同志任职期间经济责任履行情况进行审计",
            "scope": ["重大决策", "目标完成", "内部控制", "廉洁从业", "个人遵守廉政规定"],
            "methods": ["查阅资料", "个别访谈", "问卷调查", "实地查看", "数据分析"],
        },
    },
    "fixed_asset_investment": {
        "name": "固定资产投资审计实施方案",
        "type": "fixed_asset_investment",
        "content": {
            "objectives": "对XX建设项目投资情况进行审计",
            "scope": ["基本建设程序", "招投标管理", "合同管理", "工程造价", "资金使用"],
            "methods": ["现场踏勘", "测量核实", "市场询价", "定额套用审核", "数据分析"],
        },
    },
    "enterprise": {
        "name": "企业审计实施方案",
        "type": "enterprise",
        "content": {
            "objectives": "对企业资产负债损益真实性、合法性和效益性进行审计",
            "scope": ["资产质量", "负债情况", "损益真实", "所有者权益", "内控合规"],
            "methods": ["账证核对", "盘点抽盘", "函证确认", "分析程序", "重新计算"],
        },
    },
}


def get_plan_template(plan_type: str) -> dict | None:
    """根据类型获取实施方案模板，未找到时返回 None。"""
    return IMPLEMENTATION_PLAN_TEMPLATES.get(plan_type)
