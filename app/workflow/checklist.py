"""审计清单模板 - Round 56。

预定义的审计检查项清单,可按行业/项目类型加载。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ChecklistItem:
    """单个清单条目。"""

    item_id: str
    title: str
    description: str = ""
    category: str = ""           # 分类(财务/合规/工程 等)
    required: bool = True
    hint: str = ""               # 提示/操作建议
    regulation: str = ""         # 法规依据
    weight: int = 1              # 权重(影响最终得分)


@dataclass
class ChecklistTemplate:
    """清单模板。"""

    id: str
    name: str
    description: str = ""
    industry: str = "通用"
    items: list[ChecklistItem] = field(default_factory=list)
    version: str = "1.0"

    def by_category(self) -> dict[str, list[ChecklistItem]]:
        result: dict[str, list[ChecklistItem]] = {}
        for it in self.items:
            result.setdefault(it.category or "未分类", []).append(it)
        return result

    def required(self) -> list[ChecklistItem]:
        return [it for it in self.items if it.required]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "industry": self.industry,
            "version": self.version,
            "item_count": len(self.items),
            "required_count": len(self.required()),
        }


# ─── 标准清单 ───
STANDARD_CHECKLIST = ChecklistTemplate(
    id="standard",
    name="标准审计清单",
    description="通用审计任务的标准检查清单",
    industry="通用",
    version="2.0",
    items=[
        # 财务
        ChecklistItem(
            item_id="fin-01", title="核查大额现金收支",
            description="检查 10 万元以上现金收支凭证",
            category="财务", required=True,
            hint="重点核对银行回单、记账凭证、原始单据",
            regulation="《会计法》第十四条", weight=3,
        ),
        ChecklistItem(
            item_id="fin-02", title="白条入账检查",
            description="检查是否存在不合规票据入账",
            category="财务", required=True,
            regulation="《会计基础工作规范》", weight=2,
        ),
        ChecklistItem(
            item_id="fin-03", title="往来款项核对",
            description="函证或核对主要应收/应付",
            category="财务", required=True, weight=2,
        ),
        # 合规
        ChecklistItem(
            item_id="com-01", title="招投标程序合规",
            description="化整为零、围标串标等违规行为",
            category="合规", required=True,
            regulation="《招标投标法》", weight=3,
        ),
        ChecklistItem(
            item_id="com-02", title="合同审批流程",
            description="重大合同是否经过适当审批",
            category="合规", required=True, weight=2,
        ),
        ChecklistItem(
            item_id="com-03", title="三重一大决策",
            description="重大事项决策是否符合程序",
            category="合规", required=True, weight=3,
        ),
        # 工程
        ChecklistItem(
            item_id="eng-01", title="工程量真实性",
            description="现场核实工程量与结算一致性",
            category="工程", required=False, weight=2,
        ),
        ChecklistItem(
            item_id="eng-02", title="材料价格合理性",
            description="大宗材料价格信息价对比",
            category="工程", required=False, weight=1,
        ),
        # 内控
        ChecklistItem(
            item_id="ctl-01", title="不相容职务分离",
            description="关键岗位是否有效分离",
            category="内控", required=True, weight=2,
        ),
        ChecklistItem(
            item_id="ctl-02", title="授权审批制度",
            description="分级授权是否健全",
            category="内控", required=True, weight=2,
        ),
    ],
)


_REGISTRY: dict[str, ChecklistTemplate] = {
    STANDARD_CHECKLIST.id: STANDARD_CHECKLIST,
}


def get_standard_checklist() -> ChecklistTemplate:
    return STANDARD_CHECKLIST


def register_checklist(template: ChecklistTemplate, overwrite: bool = False) -> None:
    if template.id in _REGISTRY and not overwrite:
        raise ValueError(f"清单 '{template.id}' 已存在")
    _REGISTRY[template.id] = template


def get_checklist(template_id: str) -> ChecklistTemplate:
    if template_id not in _REGISTRY:
        raise KeyError(f"未知清单: {template_id}")
    return _REGISTRY[template_id]


def list_checklists() -> list[dict[str, str]]:
    return [
        {
            "id": t.id,
            "name": t.name,
            "industry": t.industry,
            "version": t.version,
            "item_count": str(len(t.items)),
        }
        for t in _REGISTRY.values()
    ]


__all__ = [
    "ChecklistItem",
    "ChecklistTemplate",
    "STANDARD_CHECKLIST",
    "get_standard_checklist",
    "register_checklist",
    "get_checklist",
    "list_checklists",
]
