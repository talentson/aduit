# API路由整合管理
# v5.0.0: 统一使用/api/v1路由结构

from fastapi import APIRouter
from app.api.v1.router import api_v1_router

# 创建主路由
api_router = APIRouter()

# ==================== 统一v1路由 ====================
# 所有API都通过/api/v1前缀访问
api_router.include_router(api_v1_router, prefix="/api/v1")

# ==================== 兼容性说明 ====================
# 旧的路由已废弃,统一迁移到/api/v1下:
# - /knowledge/* → /api/v1/knowledge/*
# - /audit/* → /api/v1/audit/*
# - /document/* → /api/v1/document/*
# - /ai/* → /api/v1/ai/*
# - /bank-flow/* → /api/v1/bank-flow/*
# - /forensics/* → /api/v1/forensics/*
# - /dashboard/* → /api/v1/dashboard/*
# - /settings/* → /api/v1/settings/*
# - /system/* → /api/v1/system/*
