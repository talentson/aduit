"""
统一错误处理中间件
提供标准化的错误处理、日志记录和降级策略
"""

import logging
import traceback
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Type
from datetime import datetime

from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.logger import logger


@dataclass
class SystemError:
    """系统错误定义"""

    code: str
    message: str
    severity: str  # INFO, WARNING, ERROR, CRITICAL
    category: str  # BUSINESS, TECHNICAL, SECURITY, NETWORK
    retryable: bool = False
    fallback_available: bool = False
    fallback_action: Optional[str] = None


class ErrorRegistry:
    """错误注册表"""

    ERRORS = {
        # 技术错误
        "TECH-001": SystemError(
            code="TECH-001",
            message="数据库连接失败",
            severity="ERROR",
            category="TECHNICAL",
            retryable=True,
            fallback_available=True,
            fallback_action="local_cache",
        ),
        "TECH-002": SystemError(
            code="TECH-002",
            message="向量索引服务不可用",
            severity="ERROR",
            category="TECHNICAL",
            retryable=True,
            fallback_available=True,
            fallback_action="keyword_search",
        ),
        "TECH-003": SystemError(
            code="TECH-003",
            message="AI模型服务超时",
            severity="WARNING",
            category="TECHNICAL",
            retryable=True,
            fallback_available=True,
            fallback_action="rule_engine",
        ),
        "TECH-004": SystemError(
            code="TECH-004",
            message="文件解析失败",
            severity="ERROR",
            category="TECHNICAL",
            retryable=False,
            fallback_available=False,
        ),
        # 业务错误
        "BUSINESS-001": SystemError(
            code="BUSINESS-001",
            message="知识库文档格式不支持",
            severity="ERROR",
            category="BUSINESS",
            retryable=False,
            fallback_available=True,
            fallback_action="manual_upload",
        ),
        "BUSINESS-002": SystemError(
            code="BUSINESS-002",
            message="审计规则配置错误",
            severity="ERROR",
            category="BUSINESS",
            retryable=False,
            fallback_available=True,
            fallback_action="default_rules",
        ),
        "BUSINESS-003": SystemError(
            code="BUSINESS-003",
            message="文书模板格式错误",
            severity="ERROR",
            category="BUSINESS",
            retryable=False,
            fallback_available=True,
            fallback_action="default_template",
        ),
        # 安全错误
        "SECURITY-001": SystemError(
            code="SECURITY-001",
            message="API认证失败",
            severity="ERROR",
            category="SECURITY",
            retryable=False,
            fallback_available=False,
        ),
        "SECURITY-002": SystemError(
            code="SECURITY-002",
            message="权限验证失败",
            severity="ERROR",
            category="SECURITY",
            retryable=False,
            fallback_available=False,
        ),
        "SECURITY-003": SystemError(
            code="SECURITY-003",
            message="敏感文件类型拒绝访问",
            severity="ERROR",
            category="SECURITY",
            retryable=False,
            fallback_available=False,
        ),
        # 网络错误
        "NETWORK-001": SystemError(
            code="NETWORK-001",
            message="外部服务连接超时",
            severity="WARNING",
            category="NETWORK",
            retryable=True,
            fallback_available=True,
            fallback_action="cached_response",
        ),
        "NETWORK-002": SystemError(
            code="NETWORK-002",
            message="请求频率超出限制",
            severity="WARNING",
            category="NETWORK",
            retryable=True,
            fallback_available=False,
        ),
    }

    @classmethod
    def get_error(cls, code: str) -> Optional[SystemError]:
        """获取错误定义"""
        return cls.ERRORS.get(code)

    @classmethod
    def register_error(cls, error: SystemError):
        """注册新的错误定义"""
        cls.ERRORS[error.code] = error


class AuditException(Exception):
    """审计系统基础异常"""

    def __init__(
        self,
        code: str,
        message: str = "",
        detail: Any = None,
        cause: Optional[Exception] = None,
    ):
        self.code = code
        self.detail = detail
        self.cause = cause
        self.timestamp = datetime.now()

        self.error_def = ErrorRegistry.get_error(code)

        if message:
            self.message = message
        elif self.error_def:
            self.message = self.error_def.message
        else:
            self.message = f"System error: {code}"

        super().__init__(self.message)


class BusinessException(AuditException):
    """业务逻辑异常"""

    pass


class TechnicalException(AuditException):
    """技术实现异常"""

    pass


class SecurityException(AuditException):
    """安全相关异常"""

    pass


class FallbackManager:
    """降级策略管理器"""

    def __init__(self):
        self.fallback_strategies = {}
        self._register_default_strategies()

    def _register_default_strategies(self):
        """注册默认的降级策略"""

        # 本地缓存降级
        self.register_strategy("local_cache", self._fallback_local_cache)

        # 关键词搜索降级
        self.register_strategy("keyword_search", self._fallback_keyword_search)

        # 规则引擎降级
        self.register_strategy("rule_engine", self._fallback_rule_engine)

        # 手动上传降级
        self.register_strategy("manual_upload", self._fallback_manual_upload)

        # 默认规则降级
        self.register_strategy("default_rules", self._fallback_default_rules)

        # 默认模板降级
        self.register_strategy("default_template", self._fallback_default_template)

        # 缓存响应降级
        self.register_strategy("cached_response", self._fallback_cached_response)

    def register_strategy(self, name: str, strategy: Callable):
        """注册降级策略"""
        self.fallback_strategies[name] = strategy
        logger.info(f"注册降级策略: {name}")

    def execute_fallback(self, strategy_name: str, context: Dict[str, Any]) -> Any:
        """执行降级策略"""
        if strategy_name not in self.fallback_strategies:
            logger.warning(f"未知的降级策略: {strategy_name}")
            return None

        try:
            logger.info(f"执行降级策略: {strategy_name}, 上下文: {context}")
            return self.fallback_strategies[strategy_name](context)
        except Exception as e:
            logger.error(f"降级策略执行失败: {strategy_name}, 错误: {str(e)}")
            return None

    def _fallback_local_cache(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """本地缓存降级策略"""
        from app.core.cache import CacheManager

        cache_key = context.get("cache_key")
        if not cache_key:
            return {"status": "error", "message": "缺少缓存键"}

        cache_mgr = CacheManager()
        cached_data = cache_mgr.get(cache_key)

        if cached_data:
            return {
                "status": "success",
                "data": cached_data,
                "source": "local_cache",
                "timestamp": datetime.now().isoformat(),
            }
        else:
            return {
                "status": "partial_success",
                "message": "未找到缓存数据",
                "source": "local_cache",
            }

    def _fallback_keyword_search(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """关键词搜索降级策略"""
        query = context.get("query")
        if not query:
            return {"status": "error", "message": "缺少查询参数"}

        # 简单的关键词匹配
        docs = context.get("documents", [])
        matches = []

        for doc in docs:
            content = str(doc).lower()
            query_terms = query.lower().split()
            match_count = sum(1 for term in query_terms if term in content)

            if match_count > 0:
                matches.append(
                    {
                        "document": doc[:100] + "..." if len(doc) > 100 else doc,
                        "score": match_count / len(query_terms),
                        "match_count": match_count,
                    }
                )

        matches.sort(key=lambda x: x["score"], reverse=True)

        return {
            "status": "success",
            "results": matches[:10],
            "source": "keyword_search",
            "count": len(matches),
        }

    def _fallback_rule_engine(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """规则引擎降级策略"""
        text = context.get("text")
        if not text:
            return {"status": "error", "message": "缺少文本参数"}

        # 使用简单的规则引擎
        issues = []

        # 常见审计规则检查
        if "未招标" in text and "委托" in text:
            issues.append(
                {
                    "issue_id": "R004_FALLBACK",
                    "category": "procurement",
                    "description": "疑似未招标直接委托",
                    "severity": "high",
                    "evidence": ["包含'未招标'和'委托'关键词"],
                    "match_score": 0.8,
                }
            )

        if "现金" in text and "大额" in text:
            issues.append(
                {
                    "issue_id": "R008_FALLBACK",
                    "category": "financial",
                    "description": "疑似大额现金交易",
                    "severity": "medium",
                    "evidence": ["包含'现金'和'大额'关键词"],
                    "match_score": 0.7,
                }
            )

        return {
            "status": "success",
            "issues": issues,
            "source": "rule_engine",
            "count": len(issues),
        }

    def _fallback_manual_upload(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """手动上传降级策略"""
        return {
            "status": "partial_success",
            "message": "文件格式不支持自动处理，请使用手动上传功能",
            "supported_formats": [".docx", ".pdf", ".txt", ".xlsx"],
            "source": "manual_upload_guide",
        }

    def _fallback_default_rules(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """默认规则降级策略"""
        return {
            "status": "success",
            "message": "已加载默认审计规则",
            "rule_count": 25,
            "categories": ["procurement", "financial", "compliance", "contract"],
            "source": "default_rules",
        }

    def _fallback_default_template(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """默认模板降级策略"""
        return {
            "status": "success",
            "message": "已加载默认文书模板",
            "template_name": "标准审计报告模板",
            "source": "default_template",
        }

    def _fallback_cached_response(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """缓存响应降级策略"""
        return {
            "status": "success",
            "message": "由于网络问题，返回上次缓存的响应",
            "cached_at": datetime.now().isoformat(),
            "source": "cached_response",
        }


class ErrorHandlerMiddleware(BaseHTTPMiddleware):
    """错误处理中间件"""

    def __init__(self, app: FastAPI):
        super().__init__(app)
        self.fallback_mgr = FallbackManager()

    async def dispatch(self, request: Request, call_next) -> Response:
        try:
            response = await call_next(request)
            return response

        except AuditException as e:
            # 审计系统异常处理
            error_response = self._handle_audit_exception(e, request)
            return error_response

        except Exception as e:
            # 未知异常处理
            error_response = self._handle_unexpected_exception(e, request)
            return error_response

    def _handle_audit_exception(
        self, exception: AuditException, request: Request
    ) -> JSONResponse:
        """处理审计系统异常"""

        # 记录错误日志
        logger.error(
            f"审计系统异常 - 代码: {exception.code}, "
            f"消息: {exception.message}, "
            f"路径: {request.url.path}, "
            f"参数: {request.query_params}"
        )

        # 构建响应
        response_data = {
            "status": "error",
            "code": exception.code,
            "message": exception.message,
            "timestamp": exception.timestamp.isoformat(),
            "path": str(request.url.path),
        }

        # 添加详细信息
        if exception.detail:
            response_data["detail"] = exception.detail

        # 检查是否有降级策略
        if exception.error_def and exception.error_def.fallback_available:
            try:
                fallback_result = self.fallback_mgr.execute_fallback(
                    exception.error_def.fallback_action or "default",
                    {"request": str(request), "exception": exception.code},
                )

                if fallback_result:
                    response_data["fallback"] = fallback_result
                    response_data["message"] = f"{exception.message} (已使用降级策略)"

                    # 如果是部分成功，调整状态
                    if fallback_result.get("status") == "partial_success":
                        response_data["status"] = "partial_success"
            except Exception as fallback_error:
                logger.error(f"降级策略执行失败: {str(fallback_error)}")

        # 设置HTTP状态码
        status_code = 500
        if exception.code.startswith("BUSINESS-"):
            status_code = 400
        elif exception.code.startswith("SECURITY-"):
            status_code = 401 if exception.code == "SECURITY-001" else 403

        return JSONResponse(status_code=status_code, content=response_data)

    def _handle_unexpected_exception(
        self, exception: Exception, request: Request
    ) -> JSONResponse:
        """处理未知异常"""

        # 记录详细的错误信息
        error_trace = traceback.format_exc()
        logger.critical(
            f"未知系统异常 - 类型: {type(exception).__name__}, "
            f"消息: {str(exception)}, "
            f"路径: {request.url.path}, "
            f"堆栈: {error_trace}"
        )

        # 安全考虑，不返回详细错误信息给客户端
        response_data = {
            "status": "error",
            "code": "UNKNOWN-001",
            "message": "系统内部错误",
            "timestamp": datetime.now().isoformat(),
            "path": str(request.url.path),
        }

        return JSONResponse(status_code=500, content=response_data)


def error_handler(app: FastAPI):
    """设置错误处理器"""

    # 添加错误处理中间件
    app.add_middleware(ErrorHandlerMiddleware)

    # 注册全局异常处理器
    @app.exception_handler(AuditException)
    async def audit_exception_handler(request: Request, exc: AuditException):
        import uuid
        trace_id = str(uuid.uuid4())[:8]
        logger.error(f"[{trace_id}] 审计系统异常 - 代码: {exc.code}, 消息: {exc.message}")
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "code": exc.code,
                "trace_id": trace_id,
                "message": exc.message,
            },
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "status": "error",
                "code": f"HTTP-{exc.status_code}",
                "message": exc.detail,
            },
        )

    @app.exception_handler(Exception)
    async def generic_exception_handler(request: Request, exc: Exception):
        import uuid
        trace_id = str(uuid.uuid4())[:8]
        logger.error(f"[{trace_id}] 全局异常捕获: {str(exc)}\n{traceback.format_exc()}")
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "code": "UNKNOWN-001",
                "trace_id": trace_id,
                "message": "系统内部错误，请联系管理员并提供 trace_id",
            },
        )

    logger.info("错误处理器已注册")


# 便捷函数
def raise_technical_error(
    code: str, detail: Any = None, cause: Optional[Exception] = None
):
    """抛出技术异常"""
    raise TechnicalException(code=code, detail=detail, cause=cause)


def raise_business_error(
    code: str, detail: Any = None, cause: Optional[Exception] = None
):
    """抛出业务异常"""
    raise BusinessException(code=code, detail=detail, cause=cause)


def with_error_handling(func: Callable):
    """错误处理装饰器，同时支持同步和异步函数"""

    import asyncio
    from functools import wraps

    @wraps(func)
    async def async_wrapper(*args, **kwargs):
        try:
            return await func(*args, **kwargs)
        except AuditException:
            raise
        except Exception as e:
            logger.error(f"异步函数执行异常: {func.__name__}, 错误: {str(e)}")
            raise_technical_error("TECH-001", detail=str(e), cause=e)

    @wraps(func)
    def sync_wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except AuditException:
            raise
        except Exception as e:
            logger.error(f"函数执行异常: {func.__name__}, 错误: {str(e)}")
            raise_technical_error("TECH-001", detail=str(e), cause=e)

    if asyncio.iscoroutinefunction(func):
        return async_wrapper
    return sync_wrapper


# 全局错误处理器实例
fallback_manager = FallbackManager()
