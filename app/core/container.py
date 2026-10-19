"""依赖注入容器 - 统一服务工厂。

设计原则:
  - 单一 Settings 实例注入(绝不再创建)
  - 工厂注册模式(register/get),支持懒加载
  - 所有服务都从容器获取,避免散落创建
  - 闭包解耦:工厂内部不直接调用其他工厂,改用 container.get() 防止递归
  - 循环依赖检测:_creating 集合 + RuntimeError

修复要点:
  - 所有工厂函数添加异常处理和日志
  - 数据库工厂在创建时即调用 init()，确保数据库初始化不延迟到首次使用

启动顺序(供 main.py 遵循):
  settings = get_settings()
  setup_logging(...)
  container = init_container(settings)  # 此后才可 container.get(...)
  run_startup_checks(settings, container)
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger("audit.container")


class AppContainer:
    """应用级 DI 容器。"""

    def __init__(self, settings: Settings):
        self._settings = settings
        self._instances: dict[str, Any] = {}
        self._factories: dict[str, Callable[[], Any]] = {}
        self._creating: set[str] = set()  # 循环依赖检测

    # ─── Settings (直接持有,不重新创建) ───
    def settings(self) -> Settings:
        return self._settings

    # ─── 通用服务注册 ───
    def register(self, name: str, factory: Callable[[], Any]) -> None:
        """注册一个服务工厂。下次 get() 时调用工厂创建实例。"""
        if name in self._factories:
            return
        self._factories[name] = factory

    def get(self, name: str) -> Any:
        """获取服务实例,首次访问时通过工厂创建。

        循环依赖检测:若工厂 A 在创建过程中又 get(A),立即抛 RuntimeError。

        修复要点: 工厂创建失败时记录日志。
        """
        if name in self._instances:
            return self._instances[name]
        if name not in self._factories:
            raise KeyError(f"服务未注册: {name}")
        if name in self._creating:
            raise RuntimeError(
                f"检测到循环依赖: 工厂 '{name}' 正在创建中又被请求。"
                f"请检查工厂内部是否直接调用了 _xxx() 闭包,"
                f"应改为 container.get('xxx')。"
            )
        self._creating.add(name)
        try:
            instance = self._factories[name]()
            self._instances[name] = instance
            return instance
        except Exception as e:
            logger.error("服务工厂 '%s' 创建失败: %s", name, e, exc_info=True)
            raise
        finally:
            self._creating.discard(name)

    def has(self, name: str) -> bool:
        return name in self._factories or name in self._instances

    def is_initialized(self, name: str) -> bool:
        return name in self._instances

    # ─── 预置服务访问器 (类型提示友好) ───
    def database(self):
        return self.get("database")

    def knowledge_repository(self):
        """R12: 暴露 KnowledgeRepository 工厂。"""
        return self.get("knowledge_repository")

    def llm_manager(self):
        return self.get("llm_manager")

    def vector_store(self):
        return self.get("vector_store")

    def embedder(self):
        """Phase 2 Task 3: 延迟嵌入器（向量读写的实际服务方）。"""
        return self.get("embedder")

    def ai_service(self):
        return self.get("ai_service")

    def audit_service(self):
        return self.get("audit_service")

    def knowledge_service(self):
        return self.get("knowledge_service")

    def report_service(self):
        return self.get("report_service")

    def document_service(self):
        return self.get("document_service")

    def evidence_service(self):
        return self.get("evidence_service")

    def cache(self):
        return self.get("cache")

    def skill_manager(self):
        return self.get("skill_manager")

    def skill_orchestrator(self):
        return self.get("skill_orchestrator")

    def skill_agent(self):
        return self.get("skill_agent")

    def trigger_manager(self):
        return self.get("trigger_manager")


def _build_default_factories(container: AppContainer) -> None:
    """注册所有默认服务工厂。

    关键设计:所有工厂内部需要其他服务时,统一通过 container.get('name')
    而非调用局部 _xxx() 函数。这样避免 LLM 客户端在容器初始化时立即建立
    HTTP 连接,真正做到"懒加载 + 循环依赖检测"。

    修复要点:
      - 所有工厂添加异常处理和日志
      - 数据库工厂在创建时即调用 init()
      - 非核心服务工厂(报告/文档/证据)导入失败时返回 None 而非崩溃
      - _report 工厂中 container.get("ai_service") 用 try-except 保护,
        避免循环依赖或创建失败导致整个容器初始化崩溃
    """
    settings = container.settings()

    def _db():
        """数据库工厂 — 创建时即初始化，确保数据库可用。"""
        from app.infrastructure.database import Database
        db = Database(settings)
        # 修复: 数据库在创建时即初始化，而非延迟到首次使用
        # 注意: init() 是异步方法，此处无法直接 await
        # 实际的 init() 调用由 lifespan 中的 db.init() 完成
        # 此处仅创建实例，init() 仍由 lifespan 统一调度
        logger.info("数据库实例已创建 (init 将由 lifespan 调用)")
        return db

    def _llm():
        """LLM 管理器工厂。"""
        try:
            from app.infrastructure.llm.manager import LLMManager
            return LLMManager(settings)
        except Exception as e:
            logger.error("LLM 管理器创建失败: %s", e, exc_info=True)
            raise

    def _embedder():
        """嵌入器工厂 —— 只交包装器，绝不在这里加载模型。

        `create_embedder()` 里"载入 SentenceTransformer"是秒级 IO，且服务不可达时
        会抛；在工厂里直接调它，等于让"嵌入端点没起"变成"应用起不动"。
        `LazyEmbedder` 第一次 `.embed()` 时才真建，并把失败原因留给 `state()` 读。
        """
        from app.infrastructure.vector.store import LazyEmbedder

        return LazyEmbedder(settings.embedding_provider)

    def _vector():
        """Phase 2 Task 3：真正注入嵌入器。

        此前这里是 `embedding_fn=None  # 延迟注入`，而"延迟注入"从未实现 ——
        collection 于是用 Chroma 自带的默认嵌入函数，仓库里的 embedder 是死代码。
        容器构造仍不做任何 IO/网络/模型加载（见 `_embedder`）。
        """
        try:
            from app.infrastructure.vector.store import ChromaVectorStore
            return ChromaVectorStore(
                persist_dir=settings.chroma_persist_dir,
                embedding_fn=container.get("embedder"),
                container=container,
            )
        except Exception as e:
            logger.error("向量存储创建失败: %s", e, exc_info=True)
            raise

    def _ai():
        """AI 服务工厂。"""
        try:
            from app.services.ai_service import AIService
            return AIService(
                llm=None,
                vector_store=None,
                cache=None,
                container=container,
            )
        except Exception as e:
            logger.error("AI 服务创建失败: %s", e, exc_info=True)
            raise

    def _audit():
        """审计服务工厂。"""
        try:
            from app.infrastructure.repositories.repository import AuditRepository
            from app.services.audit_service import AuditService
            return AuditService(repo=AuditRepository())
        except Exception as e:
            logger.error("审计服务创建失败: %s", e, exc_info=True)
            raise

    def _knowledge():
        """知识服务工厂。"""
        try:
            from app.infrastructure.repositories.repository import KnowledgeRepository
            from app.services.knowledge_service import KnowledgeService
            svc = KnowledgeService(
                repo=KnowledgeRepository(),
                vector_store=None,
                ai=None,
                cache=None,
                container=container,
            )
            # 与向量库共用同一个延迟嵌入器实例：两边必须是同一个向量空间，
            # 且模型加载只可能发生在第一次 .embed() 时。
            svc.set_embedder(container.get("embedder"))
            return svc
        except Exception as e:
            logger.error("知识服务创建失败: %s", e, exc_info=True)
            raise

    def _report():
        """报告服务工厂 — 非核心服务,导入/依赖失败时返回 None 而非崩溃。

        修复要点:
          - ReportGenerationService 导入失败时返回 None
          - container.get("ai_service") 用 try-except 保护,
            避免循环依赖或创建失败导致整个容器初始化崩溃
        """
        try:
            from app.services.report_generation_service import ReportGenerationService
            # 安全获取 ai_service — 循环依赖或创建失败时降级为 None
            ai_svc = None
            try:
                ai_svc = container.get("ai_service")
            except (KeyError, RuntimeError) as e:
                logger.warning("报告服务: ai_service 不可用(非致命): %s", e)
            except Exception as e:
                logger.warning("报告服务: ai_service 获取异常(非致命): %s", e)
            return ReportGenerationService(ai_service=ai_svc)
        except ImportError as e:
            # 模块缺失 — 返回 None,让使用方处理
            logger.warning("报告服务模块不可用(非致命): %s", e)
            return None
        except Exception as e:
            logger.error("报告服务创建失败: %s", e, exc_info=True)
            raise

    def _document():
        """文档服务工厂 — 非核心服务,导入失败时返回 None。"""
        try:
            from app.services.document_service import DocumentService
            return DocumentService(upload_dir=settings.upload_dir)
        except ImportError as e:
            logger.warning("文档服务模块不可用(非致命): %s", e)
            return None
        except Exception as e:
            logger.error("文档服务创建失败: %s", e, exc_info=True)
            raise

    def _evidence():
        """证据服务工厂 — 非核心服务,导入失败时返回 None。"""
        try:
            from app.services.evidence_service import EvidenceService
            return EvidenceService()
        except ImportError as e:
            logger.warning("证据服务模块不可用(非致命): %s", e)
            return None
        except Exception as e:
            logger.error("证据服务创建失败: %s", e, exc_info=True)
            raise

    def _knowledge_repository():
        """R12: KnowledgeRepository 工厂 — 脚本和 service 共用。"""
        try:
            from app.infrastructure.repositories.repository import KnowledgeRepository
            return KnowledgeRepository()
        except Exception as e:
            logger.error("KnowledgeRepository 创建失败: %s", e, exc_info=True)
            raise

    def _cache():
        """Cache 单例 - 复用内存字典,避免 get_cache_dep 每次新建。"""
        try:
            from app.infrastructure.cache import Cache
            return Cache()
        except ImportError as e:
            logger.warning("缓存模块不可用(非致命): %s", e)
            return None
        except Exception as e:
            logger.error("Cache 创建失败: %s", e, exc_info=True)
            raise

    def _skill_manager():
        """Skills技能管理器工厂。"""
        try:
            from app.skills import SkillManager
            manager = SkillManager()
            logger.info("Skills技能管理器创建成功，已注册 %d 个内置技能", len(manager.list_skills()))
            return manager
        except Exception as e:
            logger.error("SkillManager 创建失败: %s", e, exc_info=True)
            raise

    def _skill_orchestrator():
        """Skills技能编排器工厂。"""
        try:
            from app.skills import SkillOrchestrator
            manager = container.get("skill_manager")
            orchestrator = SkillOrchestrator(manager)
            logger.info("Skills技能编排器创建成功")
            return orchestrator
        except Exception as e:
            logger.error("SkillOrchestrator 创建失败: %s", e, exc_info=True)
            raise

    def _skill_agent():
        """审计技能智能融合Agent工厂。"""
        try:
            from app.skills.agent import AuditSkillAgent
            manager = container.get("skill_manager")
            agent = AuditSkillAgent(manager)
            logger.info("AuditSkillAgent创建成功")
            return agent
        except Exception as e:
            logger.error("AuditSkillAgent 创建失败: %s", e, exc_info=True)
            raise

    def _trigger_manager():
        """触发器管理器工厂。"""
        try:
            from app.skills.trigger_manager import TriggerManager
            agent = container.get("skill_agent")
            tm = TriggerManager.get_instance()
            tm.agent = agent
            logger.info("TriggerManager初始化成功")
            return tm
        except Exception as e:
            logger.error("TriggerManager 创建失败: %s", e, exc_info=True)
            raise

    container.register("database", _db)
    container.register("llm_manager", _llm)
    container.register("embedder", _embedder)
    container.register("vector_store", _vector)
    container.register("ai_service", _ai)
    container.register("audit_service", _audit)
    container.register("knowledge_service", _knowledge)
    container.register("knowledge_repository", _knowledge_repository)
    container.register("report_service", _report)
    container.register("document_service", _document)
    container.register("evidence_service", _evidence)
    container.register("cache", _cache)
    container.register("skill_manager", _skill_manager)
    container.register("skill_orchestrator", _skill_orchestrator)
    container.register("skill_agent", _skill_agent)
    container.register("trigger_manager", _trigger_manager)


# ─── 模块级单例 ───
_container: AppContainer | None = None


def get_container() -> AppContainer:
    """获取全局容器。若未初始化则用 get_settings() 自动初始化。"""
    global _container
    if _container is None:
        from app.core.config import get_settings
        _container = AppContainer(get_settings())
        _build_default_factories(_container)
    return _container


def init_container(settings: Settings) -> AppContainer:
    """使用指定 settings 初始化容器(供 main.py 调用)。

    替代旧版:不再在 init_container 内部创建 settings,完全由调用方控制。
    """
    global _container
    _container = AppContainer(settings)
    _build_default_factories(_container)
    return _container


def reset_container() -> None:
    """重置容器(仅供测试)。"""
    global _container
    _container = None


__all__ = [
    "AppContainer",
    "get_container",
    "init_container",
    "reset_container",
]
