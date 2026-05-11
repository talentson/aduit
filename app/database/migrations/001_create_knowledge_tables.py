"""
知识库AI优化系统 - 数据库迁移脚本
创建知识库相关的表结构

迁移版本: 001
创建时间: 2024-03-16
作者: CodeArts Agent
"""

from datetime import datetime
from typing import Optional
import asyncpg
from app.core.logger import logger


class Migration001CreateKnowledgeTables:
    """创建知识库相关表结构的迁移"""
    
    VERSION = "001"
    NAME = "create_knowledge_tables"
    CREATED_AT = datetime(2024, 3, 16)
    
    def __init__(self, connection: asyncpg.Connection):
        self.conn = connection
    
    async def up(self):
        """执行迁移 - 创建表结构"""
        logger.info(f"开始执行迁移 {self.VERSION}: {self.NAME}")
        
        try:
            # 1. 启用pgvector扩展
            await self._enable_pgvector()
            
            # 2. 创建知识条目表
            await self._create_knowledge_items_table()
            
            # 3. 创建知识版本历史表
            await self._create_knowledge_versions_table()
            
            # 4. 创建知识关联表
            await self._create_knowledge_relations_table()
            
            # 5. 创建审计日志表
            await self._create_audit_logs_table()
            
            # 6. 创建索引
            await self._create_indexes()
            
            logger.info(f"迁移 {self.VERSION} 执行成功")
            
        except Exception as e:
            logger.error(f"迁移 {self.VERSION} 执行失败: {e}")
            raise
    
    async def down(self):
        """回滚迁移 - 删除表结构"""
        logger.info(f"开始回滚迁移 {self.VERSION}: {self.NAME}")
        
        try:
            # 按依赖关系逆序删除表
            await self.conn.execute("DROP TABLE IF EXISTS audit_logs CASCADE")
            await self.conn.execute("DROP TABLE IF EXISTS knowledge_relations CASCADE")
            await self.conn.execute("DROP TABLE IF EXISTS knowledge_versions CASCADE")
            await self.conn.execute("DROP TABLE IF EXISTS knowledge_items CASCADE")
            
            logger.info(f"迁移 {self.VERSION} 回滚成功")
            
        except Exception as e:
            logger.error(f"迁移 {self.VERSION} 回滚失败: {e}")
            raise
    
    async def _enable_pgvector(self):
        """启用pgvector扩展"""
        logger.info("启用pgvector扩展...")
        
        # 检查扩展是否已安装
        exists = await self.conn.fetchval(
            "SELECT EXISTS(SELECT 1 FROM pg_extension WHERE extname = 'vector')"
        )
        
        if not exists:
            await self.conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
            logger.info("pgvector扩展安装成功")
        else:
            logger.info("pgvector扩展已存在")
    
    async def _create_knowledge_items_table(self):
        """创建知识条目表"""
        logger.info("创建knowledge_items表...")
        
        await self.conn.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_items (
                knowledge_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                title VARCHAR(200) NOT NULL,
                content TEXT NOT NULL,
                category VARCHAR(50) NOT NULL CHECK (category IN ('法规', '案例', '最佳实践', '技术文档')),
                tags TEXT[],
                embedding vector(384),
                version INTEGER NOT NULL DEFAULT 1,
                is_sensitive BOOLEAN DEFAULT FALSE,
                access_level VARCHAR(20) DEFAULT '内部' CHECK (access_level IN ('公开', '内部', '机密')),
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                created_by UUID NOT NULL
            )
        """)
        
        logger.info("knowledge_items表创建成功")
    
    async def _create_knowledge_versions_table(self):
        """创建知识版本历史表"""
        logger.info("创建knowledge_versions表...")
        
        await self.conn.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_versions (
                version_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                knowledge_id UUID NOT NULL,
                version INTEGER NOT NULL,
                title VARCHAR(200) NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                created_by UUID NOT NULL,
                
                CONSTRAINT fk_knowledge_id FOREIGN KEY (knowledge_id) 
                    REFERENCES knowledge_items(knowledge_id) ON DELETE CASCADE,
                CONSTRAINT unique_knowledge_version UNIQUE (knowledge_id, version)
            )
        """)
        
        logger.info("knowledge_versions表创建成功")
    
    async def _create_knowledge_relations_table(self):
        """创建知识关联表"""
        logger.info("创建knowledge_relations表...")
        
        await self.conn.execute("""
            CREATE TABLE IF NOT EXISTS knowledge_relations (
                relation_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                source_knowledge_id UUID NOT NULL,
                target_knowledge_id UUID NOT NULL,
                relation_type VARCHAR(20) NOT NULL CHECK (relation_type IN ('引用', '包含', '相关', '矛盾')),
                strength DECIMAL(3, 2) NOT NULL CHECK (strength >= 0 AND strength <= 1),
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                
                CONSTRAINT fk_source_knowledge FOREIGN KEY (source_knowledge_id) 
                    REFERENCES knowledge_items(knowledge_id) ON DELETE CASCADE,
                CONSTRAINT fk_target_knowledge FOREIGN KEY (target_knowledge_id) 
                    REFERENCES knowledge_items(knowledge_id) ON DELETE CASCADE
            )
        """)
        
        logger.info("knowledge_relations表创建成功")
    
    async def _create_audit_logs_table(self):
        """创建审计日志表"""
        logger.info("创建audit_logs表...")
        
        await self.conn.execute("""
            CREATE TABLE IF NOT EXISTS audit_logs (
                log_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                user_id UUID NOT NULL,
                operation VARCHAR(20) NOT NULL CHECK (operation IN ('查询', '创建', '更新', '删除', '导出')),
                knowledge_id UUID,
                operation_time TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                ip_address INET NOT NULL,
                user_agent VARCHAR(500),
                result VARCHAR(20) NOT NULL CHECK (result IN ('成功', '失败', '拒绝')),
                error_message TEXT
            )
        """)
        
        logger.info("audit_logs表创建成功")
    
    async def _create_indexes(self):
        """创建索引"""
        logger.info("创建索引...")
        
        # knowledge_items表索引
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_category ON knowledge_items(category)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_created_at ON knowledge_items(created_at)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_knowledge_created_by ON knowledge_items(created_by)")
        
        # 向量索引（使用IVFFlat）
        # 注意：需要足够的数据量才能创建IVFFlat索引，这里先创建基础索引
        await self.conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_knowledge_embedding 
            ON knowledge_items 
            USING ivfflat (embedding vector_cosine_ops)
            WITH (lists = 100)
        """)
        
        # knowledge_versions表索引
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_version_knowledge_id ON knowledge_versions(knowledge_id)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_version_created_at ON knowledge_versions(created_at)")
        
        # knowledge_relations表索引
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_relation_source ON knowledge_relations(source_knowledge_id)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_relation_target ON knowledge_relations(target_knowledge_id)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_relation_type ON knowledge_relations(relation_type)")
        
        # audit_logs表索引
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_user_id ON audit_logs(user_id)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_knowledge_id ON audit_logs(knowledge_id)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_operation_time ON audit_logs(operation_time)")
        await self.conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_operation ON audit_logs(operation)")
        
        logger.info("索引创建成功")


async def run_migration(connection: asyncpg.Connection, direction: str = "up"):
    """
    执行迁移
    
    Args:
        connection: 数据库连接
        direction: 迁移方向，"up"或"down"
    """
    migration = Migration001CreateKnowledgeTables(connection)
    
    if direction == "up":
        await migration.up()
    elif direction == "down":
        await migration.down()
    else:
        raise ValueError(f"无效的迁移方向: {direction}")


if __name__ == "__main__":
    import asyncio
    import os
    from dotenv import load_dotenv
    
    async def main():
        # 加载环境变量
        load_dotenv()
        
        # 获取数据库连接信息
        database_url = os.getenv("DATABASE_URL")
        if not database_url:
            raise ValueError("DATABASE_URL环境变量未设置")
        
        # 创建连接
        conn = await asyncpg.connect(database_url)
        
        try:
            # 执行迁移
            await run_migration(conn, "up")
            logger.info("迁移执行成功！")
        finally:
            await conn.close()
    
    asyncio.run(main())
