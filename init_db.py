"""初始化数据库 + 创建默认管理员 - 薄壳,委托给 bootstrap。

历史保留: 该文件是 v6 之前独立初始化脚本的入口。
当前统一入口: app.scripts.bootstrap.run_full_bootstrap()

使用:
  python init_db.py             # 完整 bootstrap (数据库 + 管理员 + 演示数据)
  python -m app.scripts.bootstrap  # 等价命令
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

# 确保项目根目录在 sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent))


async def _main() -> None:
    from app.scripts.bootstrap import run_full_bootstrap
    await run_full_bootstrap()


if __name__ == "__main__":
    asyncio.run(_main())
