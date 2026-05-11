from app.core.container import container
from app.core.registry import service_registry
from app.services.interfaces import (
    AuditAnalyzerInterface,
    DocumentParserInterface,
    ILLMService,
    RulesDatabaseInterface,
    IKnowledgeBase,
    ReportGeneratorInterface,
    BankFlowAnalyzerInterface
)
from app.services.implementations import AuditAnalyzerService


def register_services():
    """注册所有服务"""
    try:
        # 注册审计分析器服务
        audit_analyzer = AuditAnalyzerService()
        container.register(AuditAnalyzerInterface, audit_analyzer)
        service_registry.register_service(
            "audit_analyzer", 
            audit_analyzer,
            version="1.0",
            metadata={"description": "审计分析器服务", "status": "active"}
        )
        logger.info("审计分析器服务注册成功")
    except Exception as e:
        logger.info(f"服务注册失败: {e}")
        import traceback
        traceback.print_exc()
    
    # 后续可以添加其他服务的注册
    # 例如：
    # container.register(DocumentParserInterface, DocumentParserService())
    # service_registry.register_service("document_parser", container.resolve(DocumentParserInterface))


def get_service(interface):
    """获取服务"""
    return container.resolve(interface)


def list_services():
    """列出所有服务"""
    return service_registry.list_services()