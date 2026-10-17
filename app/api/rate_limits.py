"""Rate limiting constants — per-endpoint tier definitions.

R152 (2026-07-15): 扩展限流层级，覆盖全部敏感端点。
"""
# 认证端点 — 最严格限制，防止暴破/凭证填充
TIER_LOGIN = "5/minute"

# 文件上传端点 — 防止资源耗尽
TIER_FILE_UPLOAD = "10/minute"

# API Key 敏感操作 — 防止批量创建/泄露
TIER_API_KEY = "15/minute"

# 通用 API — 基础保护
TIER_GENERAL = "60/minute"

# 管理端点 — 限制操作频率
TIER_ADMIN = "30/minute"
