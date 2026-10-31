"""审计项目智能初始化引擎。

职责（新建项目时自动完成）:
  1. 审计项目类型自动识别（规则化关键词打分 + 可选 LLM 增强，优雅降级）
  2. 根据类型自动规划"标准审计材料目录"与"成果文件夹"
  3. 在项目专属目录下生成目录脚手架（含说明清单）
  4. 对已上传资料自动归类（移入对应文件夹）并执行规范命名

设计原则:
  - 纯标准库实现，无 FastAPI / SQLAlchemy 依赖，便于独立测试与复用
  - 文件规范命名**保留系统 UUID 前缀**，确保现有文档预览/下载（按 UUID 前缀 glob）不受影响
  - 所有磁盘操作幂等，可重复调用
"""
from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# ──────────────────────────────────────────────────────────
# 数据结构
# ──────────────────────────────────────────────────────────

@dataclass
class FolderSpec:
    """单个标准资料/成果文件夹定义。"""

    code: str            # 稳定编码，如 "02_budget_exec"
    name: str            # 显示名（含排序前缀），如 "02_预算执行资料"
    group: str           # 所属分组: materials | results | misc
    purpose: str         # 用途说明
    doc_categories: list[str] = field(default_factory=list)  # 收纳的资料类别关键词（用于自动归类）


@dataclass
class AuditTypeDefinition:
    """一种审计项目类型的定义。"""

    key: str
    name: str
    description: str
    keywords: list[str]          # 用于类型识别的关键词
    plan_template_key: str       # 对应 audit.py 中的 PLAN_TEMPLATES 键
    material_folders: list[FolderSpec]
    result_folders: list[FolderSpec]


# ──────────────────────────────────────────────────────────
# 通用成果文件夹（所有类型共用）
# ──────────────────────────────────────────────────────────

def _common_result_folders() -> list[FolderSpec]:
    return [
        FolderSpec("r01_report", "审计报告", "results", "最终对外交付的审计报告正文及附件",
                   ["审计报告", "审计结果", "audit_report", "报告正文"]),
        FolderSpec("r02_decision", "审计决定书", "results", "审计决定书、处理处罚决定",
                   ["审计决定书", "处理处罚", "audit_decision", "决定"]),
        FolderSpec("r03_evidence", "审计取证单", "results", "审计取证单（问题底稿）",
                   ["取证单", "audit_evidence", "证据单", "问题单"]),
        FolderSpec("r04_workpaper", "审计工作底稿", "results", "审计工作底稿（程序执行记录）",
                   ["工作底稿", "底稿", "audit_worksheet", "wp"]),
        FolderSpec("r05_plan", "审计实施方案", "results", "审计实施方案",
                   ["实施方案", "审计方案", "audit_implementation_plan", "方案"]),
        FolderSpec("r06_ledger", "问题台账与移送", "results", "问题台账、移送处理书、线索登记",
                   ["台账", "移送", "线索", "问题清单", "ledger"]),
    ]


# ──────────────────────────────────────────────────────────
# 审计类型注册表
# ──────────────────────────────────────────────────────────

AUDIT_TYPE_REGISTRY: dict[str, AuditTypeDefinition] = {
    "budget": AuditTypeDefinition(
        key="budget",
        name="预算执行及决算草案审计",
        description="对本级预算执行与其他财政收支、决算草案的真实合法效益进行的审计。",
        keywords=[
            "预算执行", "决算草案", "财政决算", "预算草案", "本级预算", "人大批复",
            "政府预算", "财政总预算", "国库集中支付", "预算收支", "决算报告", "财政审计",
            "四本预算", "转移支付", "政府债务",
        ],
        plan_template_key="fiscal",
        material_folders=[
            FolderSpec("m01_auth", "01_立项与授权", "materials", "审计通知书、审计方案、授权委托文件",
                       ["通知书", "授权", "委托", "立项", "审计方案"]),
            FolderSpec("m02_budget", "02_预算编制与批复", "materials", "预算草案、人大及政府批复、预算调整",
                       ["预算草案", "预算编制", "人大", "批复", "政府预算", "预算调整", "年初预算"]),
            FolderSpec("m03_exec", "03_预算执行资料", "materials", "财政总预算会计账、预算收支执行表、国库报表",
                       ["预算执行", "总预算会计", "收支执行", "国库", "集中支付", "执行表", "月报"]),
            FolderSpec("m04_final", "04_决算草案资料", "materials", "决算草案报表、决算编制说明、结余资金",
                       ["决算", "决算草案", "决算报表", "决算说明", "结余"]),
            FolderSpec("m05_transfer", "05_转移支付", "materials", "转移支付下达文件、分配台账、绩效目标",
                       ["转移支付", "专项转移", "一般性转移", "下达", "分配", "指标"]),
            FolderSpec("m06_debt", "06_政府债务", "materials", "政府债务台账、债券发行与还本付息文件",
                       ["政府债务", "地方政府债", "债券", "隐性债务", "还本付息", "债务限额"]),
            FolderSpec("m07_feedback", "07_被审计单位反馈", "materials", "意见征询、回复说明、承诺书",
                       ["反馈", "意见", "回复", "说明", "承诺", "征求意见"]),
        ],
        result_folders=_common_result_folders(),
    ),
    "construction": AuditTypeDefinition(
        key="construction",
        name="建设项目审计",
        description="对政府投资建设项目的建设程序、造价、财务及绩效进行的审计（含竣工决算审计）。",
        keywords=[
            "建设项目", "工程审计", "政府投资", "基建", "竣工决算", "工程造价", "招投标",
            "施工", "工程", "项目建设", "固定资产投资", "概算", "结算", "工地", "监理",
        ],
        plan_template_key="investment",
        material_folders=[
            FolderSpec("m01_approval", "01_立项与审批", "materials", "立项批复、可研、初设、概算审批",
                       ["立项", "可研", "初设", "概算", "批复", "审批", "核准"]),
            FolderSpec("m02_land", "02_征地拆迁", "materials", "征地批复、拆迁补偿协议与台账",
                       ["征地", "拆迁", "征收", "补偿", "用地", "供地"]),
            FolderSpec("m03_bid", "03_招投标与合同", "materials", "招标公告、投标文件、中标通知、合同",
                       ["招标", "投标", "中标", "合同", "串标", "围标", "工程量清单", "采购"]),
            FolderSpec("m04_manage", "04_工程管理", "materials", "监理日志、施工组织、变更签证、工期记录",
                       ["监理", "施工", "隐蔽工程", "变更", "签证", "工期", "管理"]),
            FolderSpec("m05_cost", "05_工程造价", "materials", "竣工结算、决算、审价报告、造价咨询",
                       ["结算", "决算", "造价", "审价", "工程量清单", "变更造价"]),
            FolderSpec("m06_finance", "06_财务核算", "materials", "建设资金账簿、拨款凭证、核算资料",
                       ["财务", "会计", "资金", "拨款", "核算", "账簿", "凭证"]),
            FolderSpec("m07_perf", "07_投资绩效", "materials", "运营数据、效益分析、绩效自评",
                       ["绩效", "效益", "运营", "自评", "产能"]),
            FolderSpec("m08_feedback", "08_被审计单位反馈", "materials", "意见回复与说明",
                       ["反馈", "意见", "回复", "说明", "承诺"]),
        ],
        result_folders=_common_result_folders(),
    ),
    "special_fund": AuditTypeDefinition(
        key="special_fund",
        name="专项资金审计",
        description="对特定用途财政专项资金（涉农、社保、科技、扶贫等）的设立、分配、使用与绩效进行的审计。",
        keywords=[
            "专项资金", "专款", "涉农资金", "社保资金", "科技资金", "扶贫", "补助资金",
            "奖补", "专项资金审计", "资金管理办法", "项目资金", "拨付", "补贴",
        ],
        plan_template_key="fiscal",
        material_folders=[
            FolderSpec("m01_setup", "01_资金设立与依据", "materials", "专项资金设立文件、管理办法、下达依据",
                       ["专项资金", "设立", "管理办法", "依据", "文号", "制度"]),
            FolderSpec("m02_alloc", "02_资金下达与分配", "materials", "指标下达、分配方案、拨付台账",
                       ["下达", "分配", "指标", "拨付", "台账", "方案"]),
            FolderSpec("m03_account", "03_资金管理与核算", "materials", "专账核算、结余结转、管理台账",
                       ["专账", "核算", "管理", "结余", "结转", "账务"]),
            FolderSpec("m04_use", "04_资金使用与绩效", "materials", "项目支出凭证、绩效目标与自评",
                       ["使用", "绩效", "项目", "支出", "用途", "自评", "目标"]),
            FolderSpec("m05_supervise", "05_监督检查与问题", "materials", "检查通报、违规问题线索（挪用/截留/挤占）",
                       ["检查", "问题", "违规", "挪用", "截留", "挤占", "通报"]),
            FolderSpec("m06_feedback", "06_被审计单位反馈", "materials", "意见回复与说明",
                       ["反馈", "意见", "回复", "说明", "承诺"]),
        ],
        result_folders=_common_result_folders(),
    ),
    "economic_responsibility": AuditTypeDefinition(
        key="economic_responsibility",
        name="经济责任审计",
        description="对党政主要领导干部和国有企业领导人员任职期间经济责任履行情况进行的审计。",
        keywords=[
            "经济责任", "领导干部", "任期", "离任", "任中", "国企领导", "党政主要",
            "责任人", "履职", "三重一大", "廉洁", "责任审计",
        ],
        plan_template_key="economy",
        material_folders=[
            FolderSpec("m01_tenure", "01_任职与授权", "materials", "任职文件、分工、职责授权",
                       ["任职", "分工", "职责", "任命", "授权", "简历"]),
            FolderSpec("m02_policy", "02_贯彻方针政策", "materials", "方针政策执行、决策部署落实情况",
                       ["方针", "政策", "决策", "部署", "落实", "执行"]),
            FolderSpec("m03_finance", "03_财政财务收支", "materials", "财政财务收支、预算执行资料",
                       ["财政", "财务", "收支", "预算", "会计"]),
            FolderSpec("m04_decision", "04_重大经济决策", "materials", "三重一大事项、会议纪要、决策程序",
                       ["三重一大", "决策", "会议", "纪要", "程序", "重大经济事项"]),
            FolderSpec("m05_control", "05_内部管理与风控", "materials", "内控制度、风险管理、廉洁制度",
                       ["内控", "风险", "制度", "廉洁", "管理", "合规"]),
            FolderSpec("m06_reform", "06_以往审计整改", "materials", "以往审计发现问题及整改情况",
                       ["整改", "以往", "屡查屡犯", "问题", "落实"]),
            FolderSpec("m07_feedback", "07_被审计单位反馈", "materials", "述职报告、意见回复与说明",
                       ["述职", "反馈", "意见", "回复", "说明", "承诺"]),
        ],
        result_folders=_common_result_folders()
        + [FolderSpec("r07_eval", "审计评价", "results", "经济责任审计评价书/评价意见",
                      ["评价", "审计评价", "履职评价", "责任评价"])],
    ),
    "fiscal": AuditTypeDefinition(
        key="fiscal",
        name="财政审计（综合）",
        description="综合性财政收支审计，适用于未进一步细分的一般财政审计项目。",
        keywords=["财政", "税务", "国库", "非税收入", "部门预算", "财政收支"],
        plan_template_key="fiscal",
        material_folders=[
            FolderSpec("m01_auth", "01_立项与授权", "materials", "审计通知书、授权文件",
                       ["通知书", "授权", "立项"]),
            FolderSpec("m02_revenue", "02_财政收入", "materials", "税收、非税收入、国库入库资料",
                       ["收入", "税收", "非税", "国库", "入库"]),
            FolderSpec("m03_expend", "03_财政支出", "materials", "部门预算、支出执行、决算资料",
                       ["支出", "预算", "决算", "执行"]),
            FolderSpec("m04_feedback", "04_被审计单位反馈", "materials", "意见回复与说明",
                       ["反馈", "意见", "回复", "说明"]),
        ],
        result_folders=_common_result_folders(),
    ),
    "enterprise": AuditTypeDefinition(
        key="enterprise",
        name="企业审计",
        description="对国有企业财务收支、资产质量、经营绩效与国资保值增值进行的审计。",
        keywords=["企业审计", "国企", "国有", "财务收支", "资产负债", "保值增值", "公司审计", "经营绩效"],
        plan_template_key="enterprise",
        material_folders=[
            FolderSpec("m01_profile", "01_企业概况与治理", "materials", "公司章程、股权结构、治理架构",
                       ["概况", "治理", "章程", "股权", "架构"]),
            FolderSpec("m02_finance", "02_财务收支", "materials", "财务报表、会计账簿、收支凭证",
                       ["财务", "收支", "报表", "会计", "账簿"]),
            FolderSpec("m03_policy", "03_政策与国资", "materials", "重大政策执行、国资监管要求落实",
                       ["政策", "国资", "保值增值", "监管"]),
            FolderSpec("m04_control", "04_内控与风险", "materials", "内控制度、风险管理、三重一大",
                       ["内控", "风险", "三重一大", "制度"]),
            FolderSpec("m05_asset", "05_资产与负债", "materials", "资产盘点、负债核实、减值测试",
                       ["资产", "负债", "减值", "盘点", "核实"]),
            FolderSpec("m06_feedback", "06_被审计单位反馈", "materials", "意见回复与说明",
                       ["反馈", "意见", "回复", "说明"]),
        ],
        result_folders=_common_result_folders(),
    ),
    "general": AuditTypeDefinition(
        key="general",
        name="通用审计",
        description="无法归入上述类型的通用审计项目，提供基础资料与成果目录。",
        keywords=[],
        plan_template_key="general",
        material_folders=[
            FolderSpec("m01_auth", "01_立项与授权", "materials", "审计通知书、授权文件",
                       ["通知书", "授权", "立项"]),
            FolderSpec("m02_basic", "02_基础资料", "materials", "被审计单位基本情况、制度文件",
                       ["基本情况", "制度", "简介", "资料"]),
            FolderSpec("m03_finance", "03_财务资料", "materials", "财务报表、账簿、凭证",
                       ["财务", "报表", "账簿", "凭证", "会计"]),
            FolderSpec("m04_feedback", "04_被审计单位反馈", "materials", "意见回复与说明",
                       ["反馈", "意见", "回复", "说明"]),
        ],
        result_folders=_common_result_folders(),
    ),
}


# 顶层目录命名
GROUP_DIRS = {
    "materials": "01_标准审计材料",
    "results": "02_成果文件夹",
    "misc": "03_待归类",
}


NAMING_RULES = [
    "1. 文件命名保留系统 UUID 前缀（用于检索与下载关联），格式为：{UUID}_{序号}_{资料主题}.{扩展名}。",
    "2. 资料按类别自动归入『01_标准审计材料』或『02_成果文件夹』下的对应子目录。",
    "3. 无法自动判断类别的资料统一放入『03_待归类』，由人工复核后迁移。",
    "4. 顶层目录固定为：00_项目说明 / 01_标准审计材料 / 02_成果文件夹 / 03_待归类。",
    "5. 同一子目录内资料按两位序号（01、02…）排序，便于按审计程序顺序查阅。",
]


# ──────────────────────────────────────────────────────────
# 类型识别
# ──────────────────────────────────────────────────────────

# 字段权重：名称/对象命中权重更高
_FIELD_WEIGHTS = {"name": 3, "audit_object": 3, "description": 2, "extra": 1}


def classify_audit_type(
    *,
    name: str = "",
    description: str = "",
    audit_object: str = "",
    extra_text: str = "",
    use_llm: bool = False,
) -> dict[str, Any]:
    """规则化审计项目类型识别。

    返回:
      {
        type_key, type_name, confidence, reasons, candidates, method
      }
    use_llm=True 时尝试调用 LLM 增强（失败自动降级为规则结果）。
    """
    texts = {
        "name": name or "",
        "audit_object": audit_object or "",
        "description": description or "",
        "extra": extra_text or "",
    }

    scores: dict[str, int] = dict.fromkeys(AUDIT_TYPE_REGISTRY, 0)
    reasons: dict[str, list[str]] = {k: [] for k in AUDIT_TYPE_REGISTRY}

    for key, defn in AUDIT_TYPE_REGISTRY.items():
        if key == "general":
            continue  # general 作为默认兜底，不参与关键词加分
        s = 0
        for field_name, text in texts.items():
            if not text:
                continue
            w = _FIELD_WEIGHTS[field_name]
            for kw in defn.keywords:
                if kw and kw in text:
                    s += w
                    if kw not in reasons[key]:
                        reasons[key].append(kw)
        scores[key] = s

    ranked = sorted(
        ((k, s) for k, s in scores.items() if s > 0),
        key=lambda x: x[1],
        reverse=True,
    )
    best_key = ranked[0][0] if ranked else "general"
    best_score = ranked[0][1] if ranked else 0
    total = sum(scores.values()) or 1
    confidence = round(best_score / total, 3) if best_score > 0 else 0.0

    result = {
        "type_key": best_key,
        "type_name": AUDIT_TYPE_REGISTRY[best_key].name,
        "confidence": confidence,
        "reasons": reasons.get(best_key, []),
        "candidates": [
            {"type_key": k, "type_name": AUDIT_TYPE_REGISTRY[k].name, "score": s}
            for k, s in ranked[:5]
        ],
        "method": "rule_based",
    }

    if use_llm:
        try:
            llm_result = _classify_with_llm(name, description, audit_object, extra_text)
            if llm_result and llm_result.get("type_key") in AUDIT_TYPE_REGISTRY:
                # 以 LLM 结果为准，但保留规则命中的 reasons 作为佐证
                result["type_key"] = llm_result["type_key"]
                result["type_name"] = AUDIT_TYPE_REGISTRY[llm_result["type_key"]].name
                result["method"] = "llm"
                # `confidence` 是规则给**旧胜者**算的关键词权重份额（`:323`），
                # 类型一旦被 LLM 换掉，那个数说的就不是这一行了 —— 我们也没有任何
                # 校准过的把握可给，所以置 None，而不是留着一个会张冠李戴的数字。
                result["confidence"] = None
                result["llm_reasons"] = llm_result.get("reasons", [])
        except Exception:
            # LLM 不可用或失败 → 保持规则结果
            pass

    return result


def _classify_with_llm(name: str, description: str, audit_object: str, extra_text: str) -> dict | None:
    """调用 LLM 识别类型（按需懒加载，避免硬依赖）。"""
    from app.core.container import get_container

    container = get_container()
    ai_svc = container.ai_service()
    type_list = "\n".join(
        f"- {k}: {v.name}" for k, v in AUDIT_TYPE_REGISTRY.items()
    )
    prompt = (
        "你是审计项目分类专家。请根据以下信息判断审计项目类型，"
        "仅从给定类型中选择最匹配的一个。\n\n"
        f"可选类型:\n{type_list}\n\n"
        f"项目名称: {name or '(无)'}\n"
        f"被审计对象: {audit_object or '(无)'}\n"
        f"项目描述: {description or '(无)'}\n"
        f"补充资料摘要: {extra_text[:2000] or '(无)'}\n\n"
        "请以 JSON 返回: {\"type_key\": \"...\", \"reasons\": [\"...\"]}，不要输出其他内容。"
    )
    resp = ai_svc.chat([{"role": "user", "content": prompt}], temperature=0.1)
    import re as _re

    m = _re.search(r"\{[\s\S]*\}", resp or "")
    if not m:
        return None
    data = json.loads(m.group())
    return {"type_key": data.get("type_key"), "reasons": data.get("reasons", [])}


# ──────────────────────────────────────────────────────────
# 目录规划
# ──────────────────────────────────────────────────────────

def build_folder_plan(type_key: str, *, project: Any | None = None) -> dict[str, Any]:
    """根据类型构建标准资料/成果目录规划（纯内存，不写盘）。"""
    defn = AUDIT_TYPE_REGISTRY.get(type_key, AUDIT_TYPE_REGISTRY["general"])

    materials = [ _folder_to_dict(f) for f in defn.material_folders ]
    results = [ _folder_to_dict(f) for f in defn.result_folders ]

    checklist: list[dict[str, str]] = []
    for f in defn.material_folders + defn.result_folders:
        for cat in f.doc_categories:
            checklist.append({"folder": f.name, "category": cat})

    return {
        "type_key": defn.key,
        "type_name": defn.name,
        "description": defn.description,
        "plan_template_key": defn.plan_template_key,
        "material_folders": materials,
        "result_folders": results,
        "checklist": checklist,
        "naming_rules": NAMING_RULES,
    }


def _folder_to_dict(f: FolderSpec) -> dict[str, Any]:
    return {
        "code": f.code,
        "name": f.name,
        "group": f.group,
        "purpose": f.purpose,
        "doc_categories": f.doc_categories,
        "dir": f"{GROUP_DIRS[f.group]}/{f.name}" if f.group != "misc" else GROUP_DIRS["misc"],
    }


# ──────────────────────────────────────────────────────────
# 目录脚手架
# ──────────────────────────────────────────────────────────

def scaffold_project_folders(project_dir: str | Path, plan: dict[str, Any]) -> dict[str, Any]:
    """在项目专属目录下生成目录脚手架（含说明清单）。幂等。"""
    root = Path(project_dir)
    created: list[str] = []

    mat_root = root / GROUP_DIRS["materials"]
    res_root = root / GROUP_DIRS["results"]
    misc_root = root / GROUP_DIRS["misc"]
    info_root = root / "00_项目说明"
    for d in (mat_root, res_root, misc_root, info_root):
        d.mkdir(parents=True, exist_ok=True)
        created.append(str(d))

    for f in plan.get("material_folders", []):
        d = mat_root / f["name"]
        d.mkdir(parents=True, exist_ok=True)
        created.append(str(d))
        _write_folder_readme(d, f)
    for f in plan.get("result_folders", []):
        d = res_root / f["name"]
        d.mkdir(parents=True, exist_ok=True)
        created.append(str(d))
        _write_folder_readme(d, f)

    # 顶层说明清单
    readme = info_root / "README_资料目录说明.md"
    readme.write_text(_build_readme(plan), encoding="utf-8")
    created.append(str(readme))

    return {"created_dirs": created, "readme": str(readme)}


def _write_folder_readme(folder: Path, spec: dict[str, Any]) -> None:
    content = (
        f"# {spec['name']}\n\n"
        f"用途：{spec['purpose']}\n\n"
        f"建议归入的资料类别：{', '.join(spec.get('doc_categories', [])) or '（通用）'}\n"
    )
    (folder / "._资料说明.txt").write_text(content, encoding="utf-8")


def _build_readme(plan: dict[str, Any]) -> str:
    lines = [
        "# 审计项目资料目录说明",
        "",
        f"审计类型：**{plan.get('type_name', '')}**（{plan.get('type_key', '')}）",
        f"类型说明：{plan.get('description', '')}",
        "",
        "## 目录结构",
        "",
        "- `00_项目说明/`：本说明文件",
        "- `01_标准审计材料/`：按审计类型规划的标准取证/支撑材料",
        "- `02_成果文件夹/`：审计成果文书（报告、决定、底稿、取证单等）",
        "- `03_待归类/`：暂无法自动归类的资料，人工复核后迁移",
        "",
        "### 标准审计材料",
    ]
    for f in plan.get("material_folders", []):
        lines.append(f"  - `{f['name']}`：{f['purpose']}")
    lines.append("")
    lines.append("### 成果文件夹")
    for f in plan.get("result_folders", []):
        lines.append(f"  - `{f['name']}`：{f['purpose']}")
    lines.append("")
    lines.append("## 规范命名规则")
    for r in plan.get("naming_rules", NAMING_RULES):
        lines.append(r)
    lines.append("")
    lines.append("> 本目录由系统根据审计项目类型自动生成，可结合项目实际增删子目录。")
    return "\n".join(lines)


# ──────────────────────────────────────────────────────────
# 资料自动归类与规范命名
# ──────────────────────────────────────────────────────────

_UNSAFE_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]+')
_MULTI_UNDERSCORE = re.compile(r'_+')


def _sanitize_stem(stem: str) -> str:
    """清理文件名主题部分：去 UUID 前缀、去残留序号、去不安全字符、限长。"""
    s = stem.strip()
    # 去掉可能存在的 UUID 前缀
    if len(s) > 36 and re.match(r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-', s):
        s = s.split("_", 1)[-1]
    # 去掉首部可能残留的序号前缀（如 01_，避免二次整理时序号叠加）
    s = re.sub(r'^\d{2}_', '', s)
    s = _UNSAFE_CHARS.sub("_", s)
    s = _MULTI_UNDERSCORE.sub("_", s).strip("_ ")
    return s[:60] or "资料"


def _uuid_prefix_from_stem(stem: str) -> str:
    """若文件名已含 UUID 前缀则复用，否则生成新的。"""
    if re.match(r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$', stem.split("_")[0]):
        return stem.split("_")[0]
    return str(uuid.uuid4())


def _build_folder_index(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """展开为可用于匹配的扁平文件夹列表。"""
    index: list[dict[str, Any]] = []
    for f in plan.get("material_folders", []):
        index.append({
            "dir": f"{GROUP_DIRS['materials']}/{f['name']}",
            "name": f["name"],
            "keywords": f.get("doc_categories", []),
        })
    for f in plan.get("result_folders", []):
        index.append({
            "dir": f"{GROUP_DIRS['results']}/{f['name']}",
            "name": f["name"],
            "keywords": f.get("doc_categories", []),
        })
    return index


def _categorize_file(filename: str, index: list[dict[str, Any]]) -> tuple[str, int, str]:
    """根据文件名判断应归入的文件夹。返回 (相对目录, 得分, 命中关键词)。"""

    best_dir = GROUP_DIRS["misc"]
    best_score = 0
    best_kw = ""
    for entry in index:
        score = 0
        hit = ""
        for kw in entry["keywords"]:
            if kw and kw.lower() in filename.lower():
                # 长关键词优先（更具体）
                score += len(kw)
                hit = kw
        if score > best_score:
            best_score = score
            best_dir = entry["dir"]
            best_kw = hit
    return best_dir, best_score, best_kw


def organize_uploaded_files(
    project_dir: str | Path,
    plan: dict[str, Any],
    *,
    dry_run: bool = False,
    recursive: bool = True,
) -> dict[str, Any]:
    """将项目目录下已上传的资料自动归类并规范命名。幂等。

    返回:
      {
        total, organized, skipped, by_folder, mappings: [{original, renamed, target_folder, category, action}], unmatched
      }
    """
    root = Path(project_dir)
    if not root.exists():
        return {"error": f"项目目录不存在: {root}"}

    index = _build_folder_index(plan)

    # 枚举候选文件（不含 00_项目说明 与隐藏/说明文件）
    candidates: list[Path] = []
    iterator = root.rglob("*") if recursive else root.glob("*")
    for p in iterator:
        if not p.is_file():
            continue
        if p.name.startswith(".") or p.name.startswith("._"):
            continue
        if "00_项目说明" in p.parts:
            continue
        candidates.append(p)

    # 阶段一：按目标文件夹分组，组内按路径稳定排序后分配序号，生成期望文件名
    grouped: dict[str, list[tuple[Path, str]]] = {}
    for p in candidates:
        target_dir_rel, _score, hit_kw = _categorize_file(p.name, index)
        grouped.setdefault(target_dir_rel, []).append((p, hit_kw))

    desired: dict[Path, tuple[str, str, str]] = {}  # p -> (new_name, target_dir_rel, hit_kw)
    for target_dir_rel, items in grouped.items():
        # 稳定排序: 按「去除 UUID 前缀与序号后的干净名 + 扩展名」排序,
        # 而非完整路径(含随机 UUID 前缀)。否则同一文件夹内多文件时,
        # 两次 organize 因 UUID 字典序与原文件名序不一致而重新编号 → 破坏幂等。
        items.sort(key=lambda x: _sanitize_stem(x[0].stem) + x[0].suffix)
        for seq, (p, hit_kw) in enumerate(items, start=1):
            stem = p.stem
            uuid_prefix = _uuid_prefix_from_stem(stem)
            clean = _sanitize_stem(stem)
            new_name = f"{uuid_prefix}_{seq:02d}_{clean}{p.suffix}"
            desired[p] = (new_name, target_dir_rel, hit_kw)

    # 阶段二：执行（移动 / 重命名 / 跳过）
    by_folder: dict[str, int] = {}
    mappings: list[dict[str, str]] = []
    organized = 0
    skipped = 0
    unmatched: list[str] = []

    for p in candidates:
        new_name, target_dir_rel, hit_kw = desired[p]
        target_dir = root / target_dir_rel
        already_in_place = p.parent.resolve() == target_dir.resolve()

        if already_in_place and p.name == new_name:
            action = "skipped"
            skipped += 1
        else:
            action = "moved" if not already_in_place else "renamed"
            organized += 1
            if not dry_run:
                target_dir.mkdir(parents=True, exist_ok=True)
                new_path = target_dir / new_name
                if new_path.exists() and new_path.resolve() != p.resolve():
                    new_name = f"{uuid_prefix}_{clean}_{uuid.uuid4().hex[:4]}{p.suffix}"
                    new_path = target_dir / new_name
                if p.resolve() != new_path.resolve():
                    p.rename(new_path)

        by_folder[target_dir_rel] = by_folder.get(target_dir_rel, 0) + 1
        if target_dir_rel == GROUP_DIRS["misc"]:
            unmatched.append(new_name)
        mappings.append({
            "original": str(p.relative_to(root)),
            "renamed": new_name,
            "target_folder": target_dir_rel,
            "category": hit_kw or "(未识别)",
            "action": action,
        })

    return {
        "total": len(candidates),
        "organized": organized,
        "skipped": skipped,
        "by_folder": by_folder,
        "mappings": mappings,
        "unmatched": unmatched,
        "dry_run": dry_run,
    }


# ──────────────────────────────────────────────────────────
# 便捷组合：创建项目时的一站式初始化
# ──────────────────────────────────────────────────────────

def init_project_setup(
    *,
    name: str = "",
    description: str = "",
    audit_object: str = "",
    audit_period: str = "",
    audit_scope: str = "",
    audit_type: str | None = None,
    project_dir: str | Path | None = None,
    use_llm: bool = False,
    scaffold: bool = True,
) -> dict[str, Any]:
    """识别类型 → 规划目录 → （可选）脚手架。返回类型、规划与创建结果。"""
    if not audit_type or audit_type not in AUDIT_TYPE_REGISTRY:
        cls = classify_audit_type(
            name=name, description=description, audit_object=audit_object,
            extra_text=audit_scope or "", use_llm=use_llm,
        )
        audit_type = cls["type_key"]
    else:
        cls = {
            "type_key": audit_type,
            "type_name": AUDIT_TYPE_REGISTRY[audit_type].name,
            "confidence": 1.0,
            "reasons": [],
            "candidates": [],
            "method": "explicit",
        }

    plan = build_folder_plan(audit_type)
    scaffold_result: dict[str, Any] = {}
    if scaffold and project_dir is not None:
        scaffold_result = scaffold_project_folders(project_dir, plan)

    return {
        "classification": cls,
        "audit_type": audit_type,
        "folder_plan": plan,
        "scaffold": scaffold_result,
    }
