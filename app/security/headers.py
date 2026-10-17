"""安全 HTTP 响应头 - Round 84。

OWASP 推荐的安全响应头设置。
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SecurityHeaders:
    """安全响应头配置。"""

    # XSS 防护
    x_content_type_options: str = "nosniff"
    x_xss_protection: str = "1; mode=block"
    x_frame_options: str = "DENY"

    # HSTS - 强制 HTTPS
    strict_transport_security: str = "max-age=31536000; includeSubDomains"

    # CSP - 内容安全策略
    # R51-R60: Remove 'unsafe-eval' from script-src - not needed for React production builds
    # and introduces XSS risk by allowing eval() of attacker-controlled strings.
    content_security_policy: str = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: https:; "
        "font-src 'self' data:; "
        "connect-src 'self' https:; "
        "frame-ancestors 'none';"
    )

    # Referrer 策略
    referrer_policy: str = "strict-origin-when-cross-origin"

    # Permissions
    permissions_policy: str = (
        "geolocation=(), microphone=(), camera=(), "
        "payment=(), usb=(), magnetometer=(), gyroscope=()"
    )

    # Cross-Origin
    cross_origin_opener_policy: str = "same-origin"
    cross_origin_embedder_policy: str = "require-corp"
    cross_origin_resource_policy: str = "same-origin"

    # 其他
    server: str = ""  # 隐藏服务器信息
    powered_by: str = ""  # 隐藏技术栈

    def to_dict(self) -> dict[str, str]:
        """转为 HTTP 头字典(只包含非空值)。"""
        return {
            "X-Content-Type-Options": self.x_content_type_options,
            "X-XSS-Protection": self.x_xss_protection,
            "X-Frame-Options": self.x_frame_options,
            "Strict-Transport-Security": self.strict_transport_security,
            "Content-Security-Policy": self.content_security_policy,
            "Referrer-Policy": self.referrer_policy,
            "Permissions-Policy": self.permissions_policy,
            "Cross-Origin-Opener-Policy": self.cross_origin_opener_policy,
            "Cross-Origin-Embedder-Policy": self.cross_origin_embedder_policy,
            "Cross-Origin-Resource-Policy": self.cross_origin_resource_policy,
        }

    def apply(self, headers: dict[str, str]) -> dict[str, str]:
        """合并到现有头字典(覆盖)。"""
        merged = dict(headers)
        merged.update(self.to_dict())
        return merged


DEFAULT_HEADERS = SecurityHeaders()


__all__ = ["SecurityHeaders", "DEFAULT_HEADERS"]
