import asyncio
from datetime import datetime
from typing import Set

import asyncpg

from app.core.logger import logger
from app.services.knowledge.models import INDEX_STATUS_INDEXED, INDEX_STATUS_PENDING


class IndexCompensator:
    """索引补偿器：管理待补偿的向量索引条目"""

    def __init__(self, db_connection: asyncpg.Connection):
        self.db = db_connection
        self._pending_ids: Set[str] = set()

    async def record_pending(self, knowledge_id: str) -> None:
        """记录待补偿条目"""
        self._pending_ids.add(knowledge_id)
        logger.info(f"记录待补偿索引条目: {knowledge_id}, 当前待补偿数: {len(self._pending_ids)}")

    async def retry_pending(self, vector_index) -> int:
        if not self._pending_ids:
            logger.info("没有待补偿的索引条目")
            return 0

        try:
            pending_rows = await self.db.fetch(
                "SELECT knowledge_id, embedding FROM knowledge_items "
                "WHERE index_status = $1 AND embedding IS NOT NULL",
                INDEX_STATUS_PENDING,
            )
            db_pending_ids = {row["knowledge_id"] for row in pending_rows}
        except Exception as e:
            logger.warning(f"查询PENDING条目失败，使用内存记录: {e}")
            db_pending_ids = set()

        all_pending = self._pending_ids | db_pending_ids
        if not all_pending:
            return 0

        logger.info(f"开始补偿 {len(all_pending)} 个待索引条目")
        success_count = 0

        for kid in list(all_pending):
            try:
                row = await self.db.fetchrow(
                    "SELECT embedding FROM knowledge_items WHERE knowledge_id = $1", kid
                )
                if not row or row["embedding"] is None:
                    logger.warning(f"条目 {kid} 无嵌入向量，跳过补偿")
                    self._pending_ids.discard(kid)
                    continue

                embedding = row["embedding"]
                await vector_index.add_vector(kid, embedding)

                now = datetime.now()
                await self.db.execute(
                    "UPDATE knowledge_items SET index_status = $1, last_indexed_at = $2 "
                    "WHERE knowledge_id = $3",
                    INDEX_STATUS_INDEXED, now, kid,
                )

                self._pending_ids.discard(kid)
                success_count += 1
                logger.info(f"补偿成功: {kid}")

            except Exception as e:
                logger.warning(f"补偿失败: {kid}, 原因: {e}")

        logger.info(f"补偿完成: 成功 {success_count}/{len(all_pending)}")
        return success_count

    def get_pending_count(self) -> int:
        return len(self._pending_ids)
