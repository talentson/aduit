"""API v1 router - consolidates all route modules.

修复要点:
  - 所有路由模块导入使用 try-except 保护,避免模块不存在导致启动失败
  - 统一路由前缀和标签命名规范
"""
from fastapi import APIRouter

from app.core.exceptions import AppError
from app.core.logging import get_logger

logger = get_logger("audit.router")

router = APIRouter()

# ─── 安全导入路由模块(模块不存在时跳过并记录警告) ───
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
]

for module_path, attr_name, prefix, tag in _route_modules:
    try:
        import importlib
        module = importlib.import_module(module_path)
        sub_router = getattr(module, attr_name, None)
        if sub_router is None:
            logger.warning("路由模块 %s 中未找到 %s,跳过注册", module_path, attr_name)
            continue
        include_kwargs: dict = {}
        if prefix:
            include_kwargs["prefix"] = prefix
        if tag:
            include_kwargs["tags"] = [tag]
        router.include_router(sub_router, **include_kwargs)
    except ImportError as e:
        logger.warning("路由模块 %s 导入失败,跳过注册: %s", module_path, e)
    except AppError:
        raise
    except Exception as e:
        logger.warning("路由模块 %s 注册异常,跳过: %s", module_path, e)
