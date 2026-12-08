"""API v1 router - consolidates all route modules.

修复要点:
  - 路由模块导入失败 / 缺 `router` 变量 → **启动即失败**（Phase 1 Task 4 之前是
    `except ImportError: logger.warning(...)` 然后继续，等于"少一整组路由也能起来"。
    那种 fail-open 最坏的情形是安全端点没挂上而运维以为它在：请求 404，日志里只有一行
    warning，`/docs` 看上去还正常。现在由 tests/test_audit_chain.py 的
    `test_every_route_module_imports_and_exposes_router` 先把每个模块都验一遍，
    确认没有已知失败项，再把它改成致命。）
  - 统一路由前缀和标签命名规范
"""
from __future__ import annotations

import importlib

from fastapi import APIRouter

router = APIRouter()

# ─── 路由模块清单（导入失败即致命，见模块 docstring）───
_route_modules: list[tuple[str, str, str | None, str | None]] = [
    # (模块路径, 路由变量名, 前缀, 标签)
    ("app.api.health", "router", "/health", "健康检查"),
    ("app.api.auth", "router", "/auth", "认证"),
    ("app.api.audit", "router", "/projects", "审计项目"),
    ("app.api.knowledge", "router", "/knowledge", "知识库"),
    # R101: 批量操作 API(独立前缀,避免与单条 CRUD 路径冲突)
    ("app.api.knowledge_bulk", "router", "/knowledge/bulk", "知识库批量"),
    ("app.api.document", "router", "/documents", "文档管理"),
    ("app.api.analysis", "router", "/analysis", "AI分析"),
    # Phase 1 Task 3: 审计结论查询（结论落库后可追溯，重启不再失效）
    ("app.api.findings", "router", "/findings", "审计结论"),
    # Phase 1 Task 4: 防篡改审计轨迹查询 + 链校验（P1-1）
    ("app.api.audit_events", "router", "/audit-events", "审计事件链"),
    ("app.api.report_v2", "router", "/reports", "报告生成"),
    ("app.api.system", "router", "/system", "系统配置"),
    # R18-R20 业务辅助
    ("app.api.cases", "router", "/cases", "案例库"),
    ("app.api.rules", "router", "/rules", "规则引擎"),
    ("app.api.dashboard", "router", "/dashboard", "业务辅助"),
    # R141: 综合指标仪表盘
    ("app.api.dashboard_v2", "router", "/dashboard/v2", "内部仪表盘"),
    # R181: 平台管理 API(API Key / Webhook / 通知 / 租户)
    ("app.api.admin", "router", "/admin", "平台管理(管理员)"),
    # R36-R45 审计工作底稿
    ("app.api.workpapers", "router", "/workpapers", "审计工作底稿"),
    # R151-R160 知识图谱
    ("app.api.graph", "router", "/graph", "知识图谱"),
    # R181-R190 实时推送
    ("app.api.realtime", "router", "/realtime", "实时推送"),
    # R184 聚合 API
    ("app.api.aggregate", "router", "/aggregate", "聚合 API"),
    # R191-R195 灰度发布
    ("app.api.release", "router", "/release", "灰度发布"),
    # QW-5 多数据库连接管理
    ("app.api.dbconn", "router", "/dbconn", "数据库连接"),
    # MT-3 备份管理
    ("app.api.backup", "router", "/backup", "备份管理"),
    # MT-1 交叉引用引擎
    ("app.api.crossref", "router", "/crossref", "交叉引用"),
    # MT-5 项目状态同步
    ("app.api.state", "router", "/state", "项目状态"),
    # MT-2 审计抽样
    ("app.api.sampling", "router", "/sampling", "审计抽样"),
    # MT-4 数据脱敏
    ("app.api.masking", "router", "/masking", "数据脱敏"),
    # 用户满意度调查
    ("app.api.survey", "router", "/survey", "用户满意度调查"),
    # 用户设置(通知偏好/界面偏好)
    ("app.api.settings", "router", "/settings", "用户设置"),
    # 审计技能智能融合Agent API
    ("app.api.skills", "router", "/skills", "审计技能Agent"),
    # Stub 模块 — 前端有调用但后端尚未完整实现,返回 501 避免前端 404
    ("app.api.sync_tasks", "router", "/sync", "同步任务"),
    ("app.api.bank_flow", "router", "/bank-flow", "银行流水分析"),
    ("app.api.bid_review", "router", "/bid-review", "招投标审查"),
    ("app.api.data_collection", "router", "/data-collection", "数据采集"),
    # 跨年科目余额穿透分析（"九把穿透刀·跨年轨迹穿透"对外服务）
    ("app.api.ledger_penetration", "router", "/ledger-penetration", "科目余额穿透"),
    # 工作台单案闭环：显式案卷绑定、创建者/管理员 ACL 与幂等进入
    ("app.workbench_case.router", "router", "/workbench-cases", "工作台案卷"),
    ("app.workbench_case.preparation_api", "router", "/workbench-cases", "准备信息"),
    ("app.workbench_case.documents_api", "router", "/workbench-cases", "准备文书"),
    ("app.workbench_case.gates_api", "router", "/workbench-cases", "准备门禁"),
    ("app.workbench_case.evidence_api", "router", "/workbench-cases", "证据只读"),
    ("app.workbench_case.workpapers_api", "router", "/workbench-cases", "底稿只读"),
    ("app.workbench_case.masked_exports_api", "router", "/workbench-cases", "脱敏外发与复核"),
]

def _mount_routes(modules: list[tuple[str, str, str | None, str | None]]) -> None:
    """按清单导入并挂载路由；任何一条挂不上都是致命错误。

    单独抽成函数只为了**可测**：tests/test_audit_chain.py 用一条不存在的模块和一条
    没有 `router` 的模块分别断言这里会抛（R7）。行为与抽函数前完全一致。
    """
    for module_path, attr_name, prefix, tag in modules:
        module = importlib.import_module(module_path)
        sub_router = getattr(module, attr_name, None)
        if sub_router is None:
            raise RuntimeError(f"路由模块 {module_path} 中没有 {attr_name}，拒绝静默跳过注册")
        include_kwargs: dict = {}
        if prefix:
            include_kwargs["prefix"] = prefix
        if tag:
            include_kwargs["tags"] = [tag]
        router.include_router(sub_router, **include_kwargs)


_mount_routes(_route_modules)
