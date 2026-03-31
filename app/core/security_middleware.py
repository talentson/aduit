"""
Security Middleware
Provides input validation, XSS protection, and injection prevention
"""

import re
from typing import Dict, Any

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from app.utils.security import input_validator


class SecurityMiddleware(BaseHTTPMiddleware):
    """安全中间件，处理输入验证和防注入"""

    async def dispatch(self, request: Request, call_next):
        """处理请求"""
        # 处理请求前的安全检查
        await self._process_request(request)
        
        # 处理请求
        response = await call_next(request)
        
        # 处理响应
        self._process_response(response)
        
        return response

    async def _process_request(self, request: Request):
        """处理请求前的安全检查"""
        # 检查URL参数
        if request.query_params:
            validated_params = self._validate_query_params(request.query_params)
            # 替换查询参数
            request._query_params = validated_params

    def _process_response(self, response: Response):
        """处理响应"""
        response.headers.update({
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "X-XSS-Protection": "1; mode=block",
            "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
        })
        
        # 确保响应头包含正确的编码设置，防止中文乱码
        content_type = response.headers.get("Content-Type", "")
        if content_type.startswith("application/json") and "charset" not in content_type:
            response.headers["Content-Type"] = "application/json; charset=utf-8"
        elif content_type.startswith("text/") and "charset" not in content_type:
            response.headers["Content-Type"] = f"{content_type}; charset=utf-8"

    def _validate_form_data(self, form_data: Dict[str, Any]) -> Dict[str, Any]:
        """验证表单数据"""
        validated_data = {}
        for key, value in form_data.items():
            if isinstance(value, str):
                validated_data[key] = self._sanitize_input(value)
            else:
                validated_data[key] = value
        return validated_data

    def _validate_json_data(self, json_data: Any) -> Any:
        """验证JSON数据"""
        if isinstance(json_data, dict):
            validated_data = {}
            for key, value in json_data.items():
                validated_data[key] = self._validate_json_data(value)
            return validated_data
        elif isinstance(json_data, list):
            return [self._validate_json_data(item) for item in json_data]
        elif isinstance(json_data, str):
            return self._sanitize_input(json_data)
        else:
            return json_data

    def _validate_query_params(self, query_params: Dict[str, Any]) -> Dict[str, Any]:
        """验证查询参数"""
        validated_params = {}
        for key, value in query_params.items():
            if isinstance(value, str):
                validated_params[key] = self._sanitize_input(value)
            else:
                validated_params[key] = value
        return validated_params

    def _sanitize_input(self, input_str: str) -> str:
        """清理输入数据，防止XSS和注入攻击"""
        # 移除控制字符
        sanitized = re.sub(r"[\x00-\x1f\x7f]", "", input_str)
        
        # 转义HTML特殊字符
        sanitized = sanitized.replace("&", "&amp;")
        sanitized = sanitized.replace("<", "&lt;")
        sanitized = sanitized.replace(">", "&gt;")
        sanitized = sanitized.replace('"', "&quot;")
        sanitized = sanitized.replace("'", "&#x27;")
        sanitized = sanitized.replace("/", "&#x2F;")
        
        # 防止SQL注入
        sanitized = self._prevent_sql_injection(sanitized)
        
        # 防止命令注入
        sanitized = self._prevent_command_injection(sanitized)
        
        return sanitized

    def _prevent_sql_injection(self, input_str: str) -> str:
        """
        防止SQL注入 - 使用参数化查询，不依赖字符串过滤
        
        注意: 此方法仅作为额外层的安全防护。
        真正的SQL注入防护应该:
        1. 使用ORM的参数化查询 (已实现)
        2. 使用存储过程
        3. 严格限制数据库用户权限
        
        此方法现在只做基本的输入验证和转义
        """
        # 基本输入验证
        if not input_str:
            return input_str
            
        # 只移除明显的SQL注入模式，但不破坏正常数据
        # 移除了之前删除SQL关键字的逻辑，因为它会破坏正常数据
        
        # 转义特殊字符以防止注入
        # 注意：这不应该作为主要防护手段，ORM参数化查询才是
        sanitized = input_str
        
        # 限制输入长度防止DoS
        max_length = 10000
        if len(sanitized) > max_length:
            sanitized = sanitized[:max_length]
        
        # 移除SQL注释（这些永远不会出现在合法输入中）
        sanitized = re.sub(r"/\*.*?\*/", "", sanitized, flags=re.DOTALL)
        
        return sanitized

    def _prevent_command_injection(self, input_str: str) -> str:
        """防止命令注入
        
        注意: 此方法仅做基本的安全检测，不做输入修改。
        真正的命令注入防护应该:
        1. 永远不要将用户输入直接传入 os.system/subprocess 等
        2. 使用 subprocess.run(..., shell=False) 避免 shell 注入
        3. 对文件路径使用 pathlib 进行规范化
        """
        # 检测可疑的注入模式（仅记录警告，不修改输入）
        dangerous_patterns = [
            r";\s*(?:rm|del|format|shutdown|reboot)",
            r"\|\s*(?:bash|sh|cmd|powershell)",
            r"`[^`]*`",  # 反引号执行
            r"\$\([^)]*\)",  # 命令替换
        ]
        import re
        for pattern in dangerous_patterns:
            if re.search(pattern, input_str, re.IGNORECASE):
                from app.core.logger import logger
                logger.warning(f"Potential command injection pattern detected in input")
                break
        
        return input_str