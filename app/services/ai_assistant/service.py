"""
增强版审计AI助手
集成异常处理、状态机、断点续传、多级降级策略

Facade: 重新导出所有公共 API，保持向后兼容
"""

from app.services.ai_assistant.conversation_manager import ConversationManagerMixin
from app.services.ai_assistant.context_builder import ContextBuilderMixin
from app.services.ai_assistant.response_generator import ResponseGeneratorMixin
from app.services.ai_assistant.tool_dispatcher import ToolDispatcherMixin


class EnhancedAuditAIAssistant(
    ConversationManagerMixin,
    ContextBuilderMixin,
    ResponseGeneratorMixin,
    ToolDispatcherMixin,
):
    """增强版审计AI助手 - 集成稳定性优化（由 Mixin 组合）"""
    pass


enhanced_audit_ai_assistant = EnhancedAuditAIAssistant()
audit_ai_assistant = EnhancedAuditAIAssistant(enable_resume=False)
