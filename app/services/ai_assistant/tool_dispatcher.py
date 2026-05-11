"""
工具调用调度逻辑
知识�?法规/混合搜索辅助、LLM调用调度
"""

from typing import Any, Dict

from app.core.logger import logger
from app.services.error_handler import (
    CircuitBreakerOpenError,
    degradation_manager,
)
from app.services.llm import llm_manager

try:
    from app.services.hybrid_search_service import get_hybrid_search_service
except ImportError:
    get_hybrid_search_service = None


class ToolDispatcherMixin:
    """工具调用调度 Mixin - 混合搜索、LLM调用调度、降级响�?""

    def get_assistance(self, query: str, context: Dict[str, Any] = None) -> Dict[str, Any]:
        logger.info(f"获取AI辅助: query={query[:50]}...")

        try:
            context = context or {}
            project_name = context.get("project_name", "未知项目")
            audit_target = context.get("audit_target", "未知对象")
            audit_period = context.get("audit_period", "未知期间")
            audit_type = context.get("audit_type", "general")
            existing_issues = context.get("existing_issues", [])

            search_result = None
            search_report = ""
            rag_context = ""
            if get_hybrid_search_service is not None:
                try:
                    hs = get_hybrid_search_service()
                    search_result = hs.search(query, k=5, include_web=True)
                    rag_context = hs.build_rag_context(query, search_result)
                    search_report = search_result.get("search_report", "")
                    logger.info(
                        f"混合搜索: local={search_result.get('total_local',0)}, "
                        f"web={search_result.get('total_web',0)}, "
                        f"time={search_result.get('time_ms',0)}ms"
                    )
                except Exception as e:
                    logger.warning(f"混合搜索失败，降级为无上下文: {e}")

            prompt_parts = []
            prompt_parts.append(f"""你是一名经验丰富的审计专家。请回答以下审计相关问题�?
## 项目信息
- 审计项目：{project_name}
- 审计对象：{audit_target}
- 审计期间：{audit_period}
- 审计类型：{audit_type}

""")

            if rag_context:
                prompt_parts.append(rag_context)
                prompt_parts.append("\n")

            prompt_parts.append(f"""## 用户问题
{query}

""")

            if existing_issues:
                prompt_parts.append("## 已发现的问题\n")
                for issue in existing_issues[:10]:
                    prompt_parts.append(f"- {issue.get('name', '')}: {issue.get('description', '')}\n")
                prompt_parts.append("\n")

            if context.get("extracted_info"):
                prompt_parts.append(f"## 审计资料摘要\n{str(context['extracted_info'])[:2000]}\n\n")

            prompt_parts.append("""## 回答要求
1. 优先依据内部知识库（权威精准）回�?2. 联网信息仅供参考，须注明来源并提示需验证
3. 回答专业、准确、有据可�?4. 涉及法规依据应指明具体条�?""")

            prompt = "".join(prompt_parts)
            response = self._call_llm_with_fallback(prompt)

            return {
                "success": True,
                "query": query,
                "response": response,
                "project_name": project_name,
                "audit_target": audit_target,
                "degradation_mode": degradation_manager.degradation_level.value,
                "search": {
                    "local_count": search_result.get("total_local", 0) if search_result else 0,
                    "web_count": search_result.get("total_web", 0) if search_result else 0,
                    "web_triggered": search_result.get("web_triggered", False) if search_result else False,
                    "web_available": search_result.get("web_available", False) if search_result else False,
                    "time_ms": search_result.get("time_ms", 0) if search_result else 0,
                    "report": search_report,
                },
            }

        except CircuitBreakerOpenError as e:
            logger.warning(f"LLM服务熔断器开�? {str(e)}")
            return self._generate_degraded_assistance_response(query, "LLM服务暂时不可用，请稍后重�?)
        except Exception as e:
            logger.error(f"获取AI辅助失败: {str(e)}")
            return self._generate_degraded_assistance_response(query, f"处理失败: {str(e)}")

    def _call_llm_with_fallback(self, prompt: str, max_tokens: int = 2000) -> str:
        try:
            result = degradation_manager.execute_with_fallback(
                "llm_service", self._direct_llm_call, prompt, max_tokens,
            )
            return result if result else self._default_assistance_response()
        except CircuitBreakerOpenError:
            logger.warning("LLM service circuit breaker is open")
            return self._default_assistance_response()
        except Exception as e:
            logger.error(f"LLM调用失败: {str(e)}")
            return self._default_assistance_response()

    def _direct_llm_call(self, prompt: str, max_tokens: int = 2000) -> str:
        result = None
        for model in self.model_priority:
            try:
                result = llm_manager.generate(model=model, prompt=prompt, temperature=0.3, max_tokens=max_tokens)
                if result and result.strip():
                    return result
            except Exception as e:
                logger.warning(f"模型 {model} 调用失败: {str(e)}")
                continue
        return result if result else ""

    def _default_assistance_response(self) -> str:
        return """您好，AI辅助服务当前暂时不可用。请稍后重试�?
如需紧急帮助，建议您：
1. 查阅相关审计法规和制度文�?2. 联系有经验的审计人员
3. 尝试提供更详细的上下文信�?
如有其他问题，欢迎随时咨询�?""

    def _generate_degraded_assistance_response(self, query: str, error_message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "query": query,
            "response": f"{error_message}\n\n建议您稍后重试，或联系系统管理员检查AI服务状态�?,
            "degradation_mode": degradation_manager.degradation_level.value,
        }
