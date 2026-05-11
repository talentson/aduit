"""CRUD operations mixin for UnifiedKnowledgeBase."""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.core.logger import logger
from app.services.case_category_service import case_category_service
from app.services.knowledge.models import (
    INDEX_STATUS_INDEXED,
    INDEX_STATUS_PENDING,
    KnowledgeItem,
)
from app.services.regulation_version_service import regulation_version_service


class UnifiedKnowledgeBaseCRUDMixin:
    """CRUD functionality for UnifiedKnowledgeBase.

    Requires the host class to provide:
    - self.db: asyncpg.Connection
    - self.vector_index: FAISSVectorIndex
    - self.cache: RedisCacheManager
    - self.mq: MessageQueueManager
    - self.component_status: Dict[str, ComponentStatus]
    - self.degraded_mode: bool
    - self.index_compensator: IndexCompensator
    """

    # ── CRUD: Create ──

    async def create_knowledge(
        self,
        title: str,
        content: str,
        category: str,
        sub_category: str = "",
        tags: List[str] = None,
        created_by: str = "system",
        is_sensitive: bool = False,
        access_level: str = "内部",
        status: str = "active",
        source: str = "manual",
        language: str = "zh-CN",
        metadata: Dict[str, Any] = None,
        parent_id: str = None,
        related_ids: List[str] = None,
    ) -> Dict[str, Any]:
        logger.info(f"创建知识: {title}")

        if self.degraded_mode:
            logger.warning("系统处于降级模式，仅写入数据库")
            try:
                knowledge_id = str(uuid.uuid4())
                tags = tags or []
                metadata = metadata or {}
                related_ids = related_ids or []
                now = datetime.now()

                await self.db.execute(
                    """
                    INSERT INTO knowledge_items (
                        knowledge_id, title, content, category, sub_category, tags, version,
                        is_sensitive, access_level, status, source, language, metadata,
                        created_at, updated_at, created_by, updated_by, embedding,
                        parent_id, related_ids, index_status
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13,
                             $14, $15, $16, $17, $18, $19, $20, $21)
                    """,
                    knowledge_id, title, content, category, sub_category, tags, 1,
                    is_sensitive, access_level, status, source, language, metadata,
                    now, now, created_by, created_by, None, parent_id, related_ids,
                    INDEX_STATUS_PENDING,
                )

                await self.index_compensator.record_pending(knowledge_id)

                return {
                    "knowledge_id": knowledge_id,
                    "title": title,
                    "category": category,
                    "sub_category": sub_category,
                    "created_at": now.isoformat(),
                    "vector_embedded": False,
                    "cached": False,
                    "index_status": INDEX_STATUS_PENDING,
                }
            except Exception as e:
                logger.error(f"降级模式创建知识失败: {e}")
                raise

        try:
            knowledge_id = str(uuid.uuid4())
            tags = tags or []
            metadata = metadata or {}
            related_ids = related_ids or []

            if category == "审计案例" and sub_category:
                if not case_category_service.validate_category(sub_category):
                    raise ValueError(f"无效的案例分类: {sub_category}")

            invalid_tags = case_category_service.validate_tags(tags)
            if invalid_tags:
                raise ValueError(f"无效的标签: {', '.join(invalid_tags)}")

            for tag in tags:
                case_category_service.increment_tag_usage(tag)

            version_info = None
            if category == "法规条文":
                version_number = metadata.get("version", "1.0")
                effective_date_str = metadata.get("effective_date")
                expiry_date_str = metadata.get("expiry_date")

                effective_date = None
                if effective_date_str:
                    try:
                        effective_date = datetime.fromisoformat(effective_date_str)
                    except Exception:
                        logger.warning(f"无效的生效日期: {effective_date_str}")

                expiry_date = None
                if expiry_date_str:
                    try:
                        expiry_date = datetime.fromisoformat(expiry_date_str)
                    except Exception:
                        logger.warning(f"无效的过期日期: {expiry_date_str}")

                version = regulation_version_service.create_version(
                    regulation_id=knowledge_id,
                    title=title,
                    content=content,
                    version_number=version_number,
                    effective_date=effective_date,
                    expiry_date=expiry_date,
                    changes=metadata.get("changes", []),
                    created_by=created_by,
                )
                version_info = version.to_dict()

            embedding = None
            if self.component_status["vector_index"].healthy:
                try:
                    embedding = await self.vector_index.generate_embedding(content)
                except Exception as e:
                    logger.warning(f"向量嵌入生成失败: {e}")

            now = datetime.now()
            index_status = INDEX_STATUS_PENDING
            await self.db.execute(
                """
                INSERT INTO knowledge_items (
                    knowledge_id, title, content, category, sub_category, tags, version,
                    is_sensitive, access_level, status, source, language, metadata,
                    created_at, updated_at, created_by, updated_by, embedding,
                    parent_id, related_ids, index_status
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13,
                         $14, $15, $16, $17, $18, $19, $20, $21)
                """,
                knowledge_id, title, content, category, sub_category, tags, 1,
                is_sensitive, access_level, status, source, language, metadata,
                now, now, created_by, created_by, embedding, parent_id, related_ids,
                index_status,
            )

            vector_indexed = False
            if embedding is not None and self.component_status["vector_index"].healthy:
                try:
                    await self.vector_index.add_vector(knowledge_id, embedding)
                    now_indexed = datetime.now()
                    await self.db.execute(
                        "UPDATE knowledge_items SET index_status = $1, last_indexed_at = $2 "
                        "WHERE knowledge_id = $3",
                        INDEX_STATUS_INDEXED, now_indexed, knowledge_id,
                    )
                    index_status = INDEX_STATUS_INDEXED
                    vector_indexed = True
                except Exception as e:
                    logger.warning(f"向量索引添加失败，记录补偿任务: {e}")
                    await self.index_compensator.record_pending(knowledge_id)

            if self.component_status["cache"].healthy:
                try:
                    cache_key = f"knowledge:{knowledge_id}"
                    knowledge_data = {
                        "knowledge_id": knowledge_id,
                        "title": title,
                        "content": content,
                        "category": category,
                        "sub_category": sub_category,
                        "tags": tags,
                        "version": 1,
                        "is_sensitive": is_sensitive,
                        "access_level": access_level,
                        "status": status,
                        "source": source,
                        "language": language,
                        "metadata": metadata,
                        "created_at": now.isoformat(),
                        "updated_at": now.isoformat(),
                        "created_by": created_by,
                        "updated_by": created_by,
                        "parent_id": parent_id,
                        "related_ids": related_ids,
                        "embedding": embedding,
                    }
                    await self.cache.set(cache_key, knowledge_data, ttl=3600)
                except Exception as e:
                    logger.warning(f"缓存设置失败（不影响创建）: {e}")

            if self.component_status["message_queue"].healthy:
                try:
                    await self.mq.publish_knowledge_event(
                        knowledge_id=knowledge_id,
                        event_type="created",
                        version=1,
                        updated_by=created_by,
                    )
                except Exception as e:
                    logger.warning(f"消息发布失败: {e}")

            logger.info(f"知识创建成功: {knowledge_id}, index_status={index_status}")

            return {
                "knowledge_id": knowledge_id,
                "title": title,
                "category": category,
                "sub_category": sub_category,
                "created_at": now.isoformat(),
                "vector_embedded": vector_indexed,
                "cached": self.component_status["cache"].healthy,
                "index_status": index_status,
            }

        except Exception as e:
            logger.error(f"知识创建失败: {e}")
            raise

    # ── CRUD: Read ──

    async def get_knowledge(self, knowledge_id: str, use_cache: bool = True) -> Optional[KnowledgeItem]:
        if use_cache and self.component_status["cache"].healthy:
            try:
                cache_key = f"knowledge:{knowledge_id}"
                cached_data = await self.cache.get(cache_key)
                if cached_data:
                    logger.info(f"从缓存获取知识: {knowledge_id}")
                    return KnowledgeItem.from_dict(cached_data)
            except Exception as e:
                logger.warning(f"缓存获取失败: {e}")

        try:
            row = await self.db.fetchrow(
                "SELECT * FROM knowledge_items WHERE knowledge_id = $1", knowledge_id
            )

            if row:
                knowledge = KnowledgeItem(
                    knowledge_id=row["knowledge_id"],
                    title=row["title"],
                    content=row["content"],
                    category=row["category"],
                    sub_category=row.get("sub_category", ""),
                    tags=row["tags"],
                    version=row["version"],
                    is_sensitive=row["is_sensitive"],
                    access_level=row["access_level"],
                    status=row.get("status", "active"),
                    source=row.get("source", "manual"),
                    language=row.get("language", "zh-CN"),
                    metadata=row.get("metadata", {}),
                    created_at=row["created_at"],
                    updated_at=row["updated_at"],
                    created_by=row["created_by"],
                    updated_by=row.get("updated_by", row["created_by"]),
                    embedding=row["embedding"],
                    parent_id=row.get("parent_id"),
                    related_ids=row.get("related_ids", []),
                )

                if self.component_status["cache"].healthy:
                    try:
                        cache_key = f"knowledge:{knowledge_id}"
                        await self.cache.set(cache_key, knowledge.to_dict(), ttl=3600)
                    except Exception as e:
                        logger.warning(f"缓存更新失败: {e}")

                return knowledge
            else:
                logger.warning(f"知识不存在: {knowledge_id}")
                return None

        except Exception as e:
            logger.error(f"获取知识失败: {e}")
            return None

    async def get_knowledge_list(
        self,
        category: Optional[str] = None,
        sub_category: Optional[str] = None,
        tags: Optional[List[str]] = None,
        status: Optional[str] = None,
        source: Optional[str] = None,
        access_level: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[KnowledgeItem]:
        query = "SELECT * FROM knowledge_items WHERE 1=1"
        params = []

        if category:
            params.append(category)
            query += f" AND category = ${len(params)}"

        if sub_category:
            params.append(sub_category)
            query += f" AND sub_category = ${len(params)}"

        if tags:
            params.append(tags)
            query += f" AND tags && ${len(params)}"

        if status:
            params.append(status)
            query += f" AND status = ${len(params)}"

        if source:
            params.append(source)
            query += f" AND source = ${len(params)}"

        if access_level:
            params.append(access_level)
            query += f" AND access_level = ${len(params)}"

        params.append(limit)
        query += f" ORDER BY created_at DESC LIMIT ${len(params)}"

        params.append(offset)
        query += f" OFFSET ${len(params)}"

        rows = await self.db.fetch(query, *params)

        knowledge_list = []
        for row in rows:
            knowledge_list.append(KnowledgeItem(
                knowledge_id=row["knowledge_id"],
                title=row["title"],
                content=row["content"],
                category=row["category"],
                sub_category=row.get("sub_category", ""),
                tags=row["tags"],
                version=row["version"],
                is_sensitive=row["is_sensitive"],
                access_level=row["access_level"],
                status=row.get("status", "active"),
                source=row.get("source", "manual"),
                language=row.get("language", "zh-CN"),
                metadata=row.get("metadata", {}),
                created_at=row["created_at"],
                updated_at=row["updated_at"],
                created_by=row["created_by"],
                updated_by=row.get("updated_by", row["created_by"]),
                embedding=row["embedding"],
                parent_id=row.get("parent_id"),
                related_ids=row.get("related_ids", []),
            ))

        return knowledge_list

    # ── CRUD: Update ──

    async def update_knowledge(
        self,
        knowledge_id: str,
        title: Optional[str] = None,
        content: Optional[str] = None,
        category: Optional[str] = None,
        sub_category: Optional[str] = None,
        tags: Optional[List[str]] = None,
        status: Optional[str] = None,
        source: Optional[str] = None,
        language: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        parent_id: Optional[str] = None,
        related_ids: Optional[List[str]] = None,
        is_sensitive: Optional[bool] = None,
        access_level: Optional[str] = None,
        updated_by: str = "system",
    ) -> bool:
        logger.info(f"更新知识: {knowledge_id}")

        try:
            existing = await self.get_knowledge(knowledge_id, use_cache=False)
            if not existing:
                logger.error(f"知识不存在: {knowledge_id}")
                return False

            if (category == "审计案例" or existing.category == "审计案例") and sub_category:
                if not case_category_service.validate_category(sub_category):
                    logger.error(f"无效的案例分类: {sub_category}")
                    return False

            if tags:
                invalid_tags = case_category_service.validate_tags(tags)
                if invalid_tags:
                    logger.error(f"无效的标签: {', '.join(invalid_tags)}")
                    return False
                for tag in tags:
                    case_category_service.increment_tag_usage(tag)

            if existing.category == "法规条文" and (title or content or metadata):
                version_number = "1.0"
                if metadata and "version" in metadata:
                    version_number = metadata["version"]
                elif existing.metadata and "version" in existing.metadata:
                    version_number = existing.metadata["version"]

                try:
                    major, minor = map(int, version_number.split("."))
                    new_version_number = f"{major}.{minor + 1}"
                except Exception:
                    new_version_number = f"{version_number}.1"

                effective_date_str = metadata.get("effective_date") if metadata else None
                expiry_date_str = metadata.get("expiry_date") if metadata else None
                changes = metadata.get("changes", []) if metadata else []

                effective_date = None
                if effective_date_str:
                    try:
                        effective_date = datetime.fromisoformat(effective_date_str)
                    except Exception:
                        logger.warning(f"无效的生效日期: {effective_date_str}")

                expiry_date = None
                if expiry_date_str:
                    try:
                        expiry_date = datetime.fromisoformat(expiry_date_str)
                    except Exception:
                        logger.warning(f"无效的过期日期: {expiry_date_str}")

                regulation_version_service.create_version(
                    regulation_id=knowledge_id,
                    title=title if title else existing.title,
                    content=content if content else existing.content,
                    version_number=new_version_number,
                    effective_date=effective_date,
                    expiry_date=expiry_date,
                    changes=changes,
                    created_by=updated_by,
                )

            updates = []
            params = []

            if title is not None:
                updates.append(f"title = ${len(params) + 1}")
                params.append(title)

            if content is not None:
                updates.append(f"content = ${len(params) + 1}")
                params.append(content)

                if self.component_status["vector_index"].healthy:
                    try:
                        new_embedding = await self.vector_index.generate_embedding(content)
                        updates.append(f"embedding = ${len(params) + 1}")
                        params.append(new_embedding.tolist() if new_embedding is not None else None)
                        await self.vector_index.update_vector(knowledge_id, new_embedding)
                    except Exception as e:
                        logger.warning(f"向量更新失败: {e}")

            if category is not None:
                updates.append(f"category = ${len(params) + 1}")
                params.append(category)

            if sub_category is not None:
                updates.append(f"sub_category = ${len(params) + 1}")
                params.append(sub_category)

            if tags is not None:
                updates.append(f"tags = ${len(params) + 1}")
                params.append(tags)

            if status is not None:
                updates.append(f"status = ${len(params) + 1}")
                params.append(status)

            if source is not None:
                updates.append(f"source = ${len(params) + 1}")
                params.append(source)

            if language is not None:
                updates.append(f"language = ${len(params) + 1}")
                params.append(language)

            if metadata is not None:
                updates.append(f"metadata = ${len(params) + 1}")
                params.append(metadata)

            if parent_id is not None:
                updates.append(f"parent_id = ${len(params) + 1}")
                params.append(parent_id)

            if related_ids is not None:
                updates.append(f"related_ids = ${len(params) + 1}")
                params.append(related_ids)

            if is_sensitive is not None:
                updates.append(f"is_sensitive = ${len(params) + 1}")
                params.append(is_sensitive)

            if access_level is not None:
                updates.append(f"access_level = ${len(params) + 1}")
                params.append(access_level)

            now = datetime.now()
            updates.append(f"updated_at = ${len(params) + 1}")
            params.append(now)
            updates.append(f"version = ${len(params) + 1}")
            params.append(existing.version + 1)
            updates.append(f"updated_by = ${len(params) + 1}")
            params.append(updated_by)

            if not updates:
                logger.warning("没有需要更新的字段")
                return False

            update_query = f"""
                UPDATE knowledge_items
                SET {', '.join(updates)}
                WHERE knowledge_id = ${len(params) + 1}
                RETURNING version
            """
            params.append(knowledge_id)

            result = await self.db.fetchval(update_query, *params)

            if result:
                if self.component_status["cache"].healthy:
                    try:
                        cache_key = f"knowledge:{knowledge_id}"
                        await self.cache.delete(cache_key)
                    except Exception as e:
                        logger.warning(f"缓存清除失败: {e}")

                if self.component_status["message_queue"].healthy:
                    try:
                        await self.mq.publish_knowledge_event(
                            knowledge_id=knowledge_id,
                            event_type="updated",
                            version=result,
                            updated_by=updated_by,
                        )
                    except Exception as e:
                        logger.warning(f"消息发布失败: {e}")

                logger.info(f"知识更新成功: {knowledge_id}, 版本: {result}")
                return True
            else:
                logger.error(f"知识更新失败: {knowledge_id}")
                return False

        except Exception as e:
            logger.error(f"知识更新异常: {e}")
            return False

    # ── CRUD: Delete ──

    async def delete_knowledge(self, knowledge_id: str, deleted_by: str = "system") -> bool:
        logger.info(f"删除知识: {knowledge_id}")

        existing = await self.get_knowledge(knowledge_id, use_cache=False)
        if not existing:
            logger.error(f"知识不存在: {knowledge_id}")
            return False

        await self.db.execute("DELETE FROM knowledge_items WHERE knowledge_id = $1", knowledge_id)

        if self.component_status["vector_index"].healthy:
            try:
                await self.vector_index.delete_vector(knowledge_id)
            except Exception as e:
                logger.warning(f"向量索引删除失败: {e}")

        if self.component_status["cache"].healthy:
            try:
                cache_key = f"knowledge:{knowledge_id}"
                await self.cache.delete(cache_key)
            except Exception as e:
                logger.warning(f"缓存清除失败: {e}")

        if self.component_status["message_queue"].healthy:
            try:
                await self.mq.publish_knowledge_event(
                    knowledge_id=knowledge_id,
                    event_type="deleted",
                    version=existing.version,
                    updated_by=deleted_by,
                )
            except Exception as e:
                logger.warning(f"消息发布失败: {e}")

        logger.info(f"知识删除成功: {knowledge_id}")
        return True
