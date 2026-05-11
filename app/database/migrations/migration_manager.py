"""
数据库迁移管理器
支持迁移的执行、回滚和版本管理
"""

import asyncio
import asyncpg
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any
from app.core.logger import logger


class MigrationManager:
    """数据库迁移管理器"""
    
    def __init__(self, connection: asyncpg.Connection, migrations_dir: str = None):
        self.conn = connection
        self.migrations_dir = Path(migrations_dir or "app/database/migrations")
    
    async def initialize(self):
        """初始化迁移系统 - 创建迁移记录表"""
        await self.conn.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version VARCHAR(10) PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                executed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                execution_time_ms INTEGER,
                success BOOLEAN DEFAULT TRUE
            )
        """)
        logger.info("迁移系统初始化完成")
    
    async def get_executed_migrations(self) -> List[Dict[str, Any]]:
        """获取已执行的迁移列表"""
        rows = await self.conn.fetch("""
            SELECT version, name, executed_at, execution_time_ms, success
            FROM schema_migrations
            ORDER BY version
        """)
        return [dict(row) for row in rows]
    
    async def get_pending_migrations(self) -> List[Path]:
        """获取待执行的迁移文件"""
        # 获取所有迁移文件
        migration_files = sorted(self.migrations_dir.glob("*.py"))
        
        # 获取已执行的迁移版本
        executed = await self.get_executed_migrations()
        executed_versions = {m["version"] for m in executed if m["success"]}
        
        # 过滤出待执行的迁移
        pending = []
        for file_path in migration_files:
            # 从文件名提取版本号 (例如: 001_create_knowledge_tables.py -> 001)
            version = file_path.stem.split("_")[0]
            if version not in executed_versions:
                pending.append(file_path)
        
        return pending
    
    async def execute_migration(self, migration_file: Path) -> bool:
        """
        执行单个迁移
        
        Args:
            migration_file: 迁移文件路径
            
        Returns:
            是否执行成功
        """
        # 导入迁移模块
        import importlib.util
        spec = importlib.util.spec_from_file_location("migration", migration_file)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        
        # 获取迁移信息
        migration_class = getattr(module, f"Migration{migration_file.stem.split('_')[0]}CreateKnowledgeTables", None)
        if not migration_class:
            logger.error(f"迁移文件 {migration_file} 中未找到迁移类")
            return False
        
        migration = migration_class(self.conn)
        version = migration.VERSION
        name = migration.NAME
        
        logger.info(f"开始执行迁移 {version}: {name}")
        start_time = datetime.now()
        
        try:
            # 执行迁移
            await migration.up()
            
            # 记录执行结果
            execution_time_ms = int((datetime.now() - start_time).total_seconds() * 1000)
            await self.conn.execute("""
                INSERT INTO schema_migrations (version, name, execution_time_ms, success)
                VALUES ($1, $2, $3, TRUE)
            """, version, name, execution_time_ms)
            
            logger.info(f"迁移 {version} 执行成功，耗时 {execution_time_ms}ms")
            return True
            
        except Exception as e:
            # 记录失败
            execution_time_ms = int((datetime.now() - start_time).total_seconds() * 1000)
            await self.conn.execute("""
                INSERT INTO schema_migrations (version, name, execution_time_ms, success)
                VALUES ($1, $2, $3, FALSE)
            """, version, name, execution_time_ms)
            
            logger.error(f"迁移 {version} 执行失败: {e}")
            return False
    
    async def rollback_migration(self, version: str) -> bool:
        """
        回滚指定版本的迁移
        
        Args:
            version: 迁移版本号
            
        Returns:
            是否回滚成功
        """
        # 查找迁移文件
        migration_files = list(self.migrations_dir.glob(f"{version}_*.py"))
        if not migration_files:
            logger.error(f"未找到版本 {version} 的迁移文件")
            return False
        
        migration_file = migration_files[0]
        
        # 导入迁移模块
        import importlib.util
        spec = importlib.util.spec_from_file_location("migration", migration_file)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        
        # 获取迁移类
        migration_class = getattr(module, f"Migration{version}CreateKnowledgeTables", None)
        if not migration_class:
            logger.error(f"迁移文件 {migration_file} 中未找到迁移类")
            return False
        
        migration = migration_class(self.conn)
        name = migration.NAME
        
        logger.info(f"开始回滚迁移 {version}: {name}")
        
        try:
            # 执行回滚
            await migration.down()
            
            # 删除迁移记录
            await self.conn.execute("""
                DELETE FROM schema_migrations WHERE version = $1
            """, version)
            
            logger.info(f"迁移 {version} 回滚成功")
            return True
            
        except Exception as e:
            logger.error(f"迁移 {version} 回滚失败: {e}")
            return False
    
    async def migrate(self, target_version: Optional[str] = None):
        """
        执行迁移
        
        Args:
            target_version: 目标版本，None表示执行所有待执行的迁移
        """
        await self.initialize()
        
        pending = await self.get_pending_migrations()
        
        if not pending:
            logger.info("没有待执行的迁移")
            return
        
        logger.info(f"发现 {len(pending)} 个待执行的迁移")
        
        for migration_file in pending:
            version = migration_file.stem.split("_")[0]
            
            # 如果指定了目标版本，检查是否达到
            if target_version and version > target_version:
                logger.info(f"已达到目标版本 {target_version}，停止执行")
                break
            
            success = await self.execute_migration(migration_file)
            if not success:
                logger.error(f"迁移 {version} 失败，停止执行后续迁移")
                break
    
    async def rollback(self, steps: int = 1):
        """
        回滚迁移
        
        Args:
            steps: 回滚步数，默认回滚最后一个迁移
        """
        await self.initialize()
        
        executed = await self.get_executed_migrations()
        
        if not executed:
            logger.info("没有已执行的迁移")
            return
        
        # 获取要回滚的迁移（按版本号降序）
        to_rollback = sorted(executed, key=lambda x: x["version"], reverse=True)[:steps]
        
        logger.info(f"准备回滚 {len(to_rollback)} 个迁移")
        
        for migration in to_rollback:
            success = await self.rollback_migration(migration["version"])
            if not success:
                logger.error(f"回滚 {migration['version']} 失败，停止执行后续回滚")
                break
    
    async def status(self) -> Dict[str, Any]:
        """
        获取迁移状态
        
        Returns:
            迁移状态信息
        """
        await self.initialize()
        
        executed = await self.get_executed_migrations()
        pending = await self.get_pending_migrations()
        
        return {
            "executed_count": len(executed),
            "pending_count": len(pending),
            "executed_migrations": executed,
            "pending_migrations": [f.stem for f in pending],
            "last_version": executed[-1]["version"] if executed else None
        }


async def run_migrations(database_url: str, command: str = "migrate", **kwargs):
    """
    运行迁移命令
    
    Args:
        database_url: 数据库连接URL
        command: 命令类型 (migrate, rollback, status)
        **kwargs: 命令参数
    """
    conn = await asyncpg.connect(database_url)
    
    try:
        manager = MigrationManager(conn)
        
        if command == "migrate":
            target_version = kwargs.get("target_version")
            await manager.migrate(target_version)
        elif command == "rollback":
            steps = kwargs.get("steps", 1)
            await manager.rollback(steps)
        elif command == "status":
            status = await manager.status()
            logger.info("\n迁移状态:")
            logger.info(f"已执行迁移: {status['executed_count']}")
            logger.info(f"待执行迁移: {status['pending_count']}")
            logger.info(f"最新版本: {status['last_version'] or '无'}")
            
            if status['executed_migrations']:
                logger.info("\n已执行的迁移:")
                for m in status['executed_migrations']:
                    status_str = "✓" if m['success'] else "✗"
                    logger.info(f"  {status_str} {m['version']}: {m['name']} ({m['execution_time_ms']}ms)")
            
            if status['pending_migrations']:
                logger.info("\n待执行的迁移:")
                for m in status['pending_migrations']:
                    logger.info(f"  - {m}")
        else:
            raise ValueError(f"未知命令: {command}")
    
    finally:
        await conn.close()


if __name__ == "__main__":
    import os
    from dotenv import load_dotenv
    
    # 加载环境变量
    load_dotenv()
    
    # 获取数据库连接信息
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise ValueError("DATABASE_URL环境变量未设置")
    
    # 运行迁移
    import sys
    command = sys.argv[1] if len(sys.argv) > 1 else "status"
    
    kwargs = {}
    if command == "rollback" and len(sys.argv) > 2:
        kwargs["steps"] = int(sys.argv[2])
    elif command == "migrate" and len(sys.argv) > 2:
        kwargs["target_version"] = sys.argv[2]
    
    asyncio.run(run_migrations(database_url, command, **kwargs))
