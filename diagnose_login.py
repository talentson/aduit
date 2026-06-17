"""诊断登录问题 - 薄壳,委托给 health check 端点。

历史保留: 该文件原本用于手动诊断 admin 凭据。
当前统一入口: GET /api/v1/health/ready (服务启动后即可调用)

如需手动重置管理员密码,请运行:  python init_db.py
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


async def _main() -> None:
    print("=" * 60)
    print("  审计系统 - 登录诊断工具")
    print("=" * 60)
    print()
    print("该工具已被新机制取代:")
    print("  1. 启动后端服务: python -m uvicorn app.main:app --port 8000")
    print("  2. 访问健康检查: http://localhost:8000/api/v1/health/ready")
    print("  3. 重置管理员密码: python init_db.py")
    print()
    print("默认管理员凭据 (从 Settings 配置):")
    from app.core.config import get_settings
    s = get_settings()
    print(f"  用户名: {s.default_admin_username}")
    print(f"  密码:   {s.default_admin_password}")
    print()
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(_main())
