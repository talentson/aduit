"""
统一知识库服务
整合数据库、向量索引、缓存，提供完整的知识管理功能
支持混合搜索：BM25 + 向量检索 + Reranking
"""

import uuid
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
import asyncpg
from app.core.logger import logger

from .vector_index import get_vector_index, FAISSVectorIndex
from .cache_manager import get_cache_manager, RedisCacheManager
from .message_queue import get_mq_manager, MessageQueueManager
from .hybrid_search import HybridSearcher, create_hybrid_searcher


class ComponentStatus:
    """组件状态"""
    def __init__(self, name: str):
        self.name = name
        self.healthy = False
        self.last_check = None
        self.error_count = 0
        self.error_message = ""

class KnowledgeItem:
    """知识条目模型"""
    
    def __init__(
        self,
        knowledge_id: str,
        title: str,
        content: str,
        category: str,
        tags: List[str],
        version: int,
        is_sensitive: bool,
        access_level: str,
        created_at: datetime,
        updated_at: datetime,
        created_by: str,
        embedding: Optional[List[float]] = None
    ):
        self.knowledge_id = knowledge_id
        self.title = title
        self.content = content
        self.category = category
        self.tags = tags
        self.version = version
        self.is_sensitive = is_sensitive
        self.access_level = access_level
        self.created_at = created_at
        self.updated_at = updated_at
        self.created_by = created_by
        self.embedding = embedding
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "knowledge_id": self.knowledge_id,
            "title": self.title,
            "content": self.content,
            "category": self.category,
            "tags": self.tags,
            "version": self.version,
            "is_sensitive": self.is_sensitive,
            "access_level": self.access_level,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "created_by": self.created_by,
            "embedding": self.embedding
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "KnowledgeItem":
        """从字典创建"""
        return cls(
            knowledge_id=data["knowledge_id"],
            title=data["title"],
            content=data["content"],
            category=data["category"],
            tags=data.get("tags", []),
            version=data.get("version", 1),
            is_sensitive=data.get("is_sensitive", False),
            access_level=data.get("access_level", "内部"),
            created_at=datetime.fromisoformat(data["created_at"]) if isinstance(data.get("created_at"), str) else data.get("created_at"),
            updated_at=datetime.fromisoformat(data["updated_at"]) if isinstance(data.get("updated_at"), str) else data.get("updated_at"),
            created_by=data["created_by"],
            embedding=data.get("embedding")
        )


class UnifiedKnowledgeBase:
    """统一知识库服务"""
    
    def __init__(
        self,
        db_connection: asyncpg.Connection,
        vector_index: FAISSVectorIndex,
        cache_manager: RedisCacheManager,
        mq_manager: MessageQueueManager
    ):
        self.db = db_connection
        self.vector_index = vector_index
        self.cache = cache_manager
        self.mq = mq_manager
        
        # 组件状态监控
        self.component_status = {
            "database": ComponentStatus("database"),
            "vector_index": ComponentStatus("vector_index"),
            "cache": ComponentStatus("cache"),
            "message_queue": ComponentStatus("message_queue"),
            "hybrid_search": ComponentStatus("hybrid_search")
        }
        
        # 启动顺序
        self.startup_order = ["database", "cache", "vector_index", "message_queue", "hybrid_search"]
        
        # 降级模式
        self.degraded_mode = False
        self.degraded_reason = ""
    
    async def initialize(self) -> bool:
        """初始化知识库服务"""
        logger.info("开始初始化统一知识库服务...")
        
        try:
            # 按顺序初始化组件
            for component in self.startup_order:
                success = await self._initialize_component(component)
                if not success:
                    logger.warning(f"组件 {component} 初始化失败")
                    # 检查是否为关键组件
                    if component in ["database", "vector_index"]:
                        logger.error(f"关键组件 {component} 初始化失败，启用降级模式")
                        self.degraded_mode = True
                        self.degraded_reason = f"关键组件 {component} 初始化失败"
                        return False
            
            logger.success("统一知识库服务初始化完成")
            return True
            
        except Exception as e:
            logger.error(f"知识库初始化失败: {e}")
            self.degraded_mode = True
            self.degraded_reason = f"初始化异常: {str(e)}"
            return False
    
    async def _initialize_component(self, component: str) -> bool:
        """初始化单个组件"""
        try:
            if component == "database":
                return await self._check_database_health()
            elif component == "vector_index":
                return await self._check_vector_index_health()
            elif component == "cache":
                return await self._check_cache_health()
            elif component == "message_queue":
                return await self._check_mq_health()
            elif component == "hybrid_search":
                return await self._check_hybrid_search_health()
            else:
                logger.warning(f"未知组件: {component}")
                return False
                
        except Exception as e:
            logger.error(f"组件 {component} 检查失败: {e}")
            self.component_status[component].healthy = False
            self.component_status[component].error_message = str(e)
            return False
    
    async def _check_database_health(self) -> bool:
        """检查数据库健康状态"""
        try:
            # 执行简单查询测试连接
            result = await self.db.fetchval("SELECT 1")
            if result == 1:
                self.component_status["database"].healthy = True
                self.component_status["database"].last_check = datetime.now()
                logger.success("数据库连接正常")
                return True
            else:
                self.component_status["database"].healthy = False
                self.component_status["database"].error_message = "数据库查询返回异常"
                logger.error("数据库查询返回异常")
                return False
        except Exception as e:
            self.component_status["database"].healthy = False
            self.component_status["database"].error_message = str(e)
            logger.error(f"数据库连接失败: {e}")
            return False
    
    async def _check_vector_index_health(self) -> bool:
        """检查向量索引健康状态"""
        try:
            # 检查向量索引是否已加载
            if not self.vector_index or not self.vector_index.index:
                self.component_status["vector_index"].healthy = False
                self.component_status["vector_index"].error_message = "向量索引未加载"
                logger.error("向量索引未加载")
                return False
            
            # 检查索引维度
            if hasattr(self.vector_index, 'config'):
                dim = self.vector_index.config.VECTOR_DIM
                if dim != 384:  # 检查维度是否正确
                    logger.warning(f"向量索引维度异常: {dim} (期望384)")
            
            # 执行简单搜索测试
            test_query = "测试"
            try:
                results = await self.vector_index.search(test_query, 1, 0.0)
                if results is not None:
                    self.component_status["vector_index"].healthy = True
                    self.component_status["vector_index"].last_check = datetime.now()
                    logger.success("向量索引功能正常")
                    return True
                else:
                    self.component_status["vector_index"].healthy = False
                    self.component_status["vector_index"].error_message = "向量搜索返回空结果"
                    return False
            except Exception as e:
                self.component_status["vector_index"].healthy = False
                self.component_status["vector_index"].error_message = f"向量搜索失败: {e}"
                return False
                
        except Exception as e:
            self.component_status["vector_index"].healthy = False
            self.component_status["vector_index"].error_message = str(e)
            logger.error(f"向量索引检查失败: {e}")
            return False
    
    async def _check_cache_health(self) -> bool:
        """检查缓存健康状态"""
        try:
            # 测试缓存连接
            test_key = "health_check"
            test_value = "ok"
            
            # 设置测试值
            await self.cache.set(test_key, test_value, ex=5)
            
            # 获取测试值
            cached_value = await self.cache.get(test_key)
            
            if cached_value == test_value:
                self.component_status["cache"].healthy = True
                self.component_status["cache"].last_check = datetime.now()
                logger.success("缓存连接正常")
                return True
            else:
                self.component_status["cache"].healthy = False
                self.component_status["cache"].error_message = "缓存数据不一致"
                logger.error("缓存数据不一致")
                return False
                
        except Exception as e:
            self.component_status["cache"].healthy = False
            self.component_status["cache"].error_message = str(e)
            logger.warning(f"缓存连接失败: {e}，降级到无缓存模式")
            # 缓存不是关键组件，可以降级运行
            return True  # 返回True，允许降级
    
    async def _check_mq_health(self) -> bool:
        """检查消息队列健康状态"""
        try:
            # 测试消息队列连接
            if hasattr(self.mq, 'is_connected'):
                if self.mq.is_connected():
                    self.component_status["message_queue"].healthy = True
                    self.component_status["message_queue"].last_check = datetime.now()
                    logger.success("消息队列连接正常")
                    return True
                else:
                    self.component_status["message_queue"].healthy = False
                    self.component_status["message_queue"].error_message = "消息队列未连接"
                    logger.warning("消息队列未连接，降级到无消息队列模式")
                    return True  # 返回True，允许降级
            else:
                # 如果没有连接检查方法，假设正常
                self.component_status["message_queue"].healthy = True
                logger.info("消息队列功能可用")
                return True
                
        except Exception as e:
            self.component_status["message_queue"].healthy = False
            self.component_status["message_queue"].error_message = str(e)
            logger.warning(f"消息队列检查失败: {e}，降级到无消息队列模式")
            return True  # 返回True，允许降级
    
    async def _check_hybrid_search_health(self) -> bool:
        """检查混合搜索健康状态"""
        try:
            # 混合搜索依赖向量索引和缓存
            if (self.component_status["vector_index"].healthy and 
                self.component_status["cache"].healthy):
                self.component_status["hybrid_search"].healthy = True
                self.component_status["hybrid_search"].last_check = datetime.now()
                logger.success("混合搜索组件正常")
                return True
            else:
                self.component_status["hybrid_search"].healthy = False
                missing_components = []
                if not self.component_status["vector_index"].healthy:
                    missing_components.append("向量索引")
                if not self.component_status["cache"].healthy:
                    missing_components.append("缓存")
                self.component_status["hybrid_search"].error_message = f"依赖组件缺失: {', '.join(missing_components)}"
                logger.warning(f"混合搜索依赖组件缺失: {', '.join(missing_components)}")
                # 混合搜索可以降级到向量搜索
                return True  # 返回True，允许降级
                
        except Exception as e:
            self.component_status["hybrid_search"].healthy = False
            self.component_status["hybrid_search"].error_message = str(e)
            logger.warning(f"混合搜索检查失败: {e}，降级到向量搜索模式")
            return True  # 返回True，允许降级
    
    async def get_health_status(self) -> Dict[str, Any]:
        """获取健康状态"""
        status = {
            "overall": not self.degraded_mode,
            "degraded_mode": self.degraded_mode,
            "degraded_reason": self.degraded_reason if self.degraded_mode else "",
            "components": {}
        }
        
        for name, comp in self.component_status.items():
            status["components"][name] = {
                "healthy": comp.healthy,
                "last_check": comp.last_check.isoformat() if comp.last_check else None,
                "error_count": comp.error_count,
                "error_message": comp.error_message
            }
        
        return status
    
    async def health_check(self) -> bool:
        """执行健康检查"""
        try:
            # 检查所有组件
            components_to_check = ["database", "vector_index", "cache"]
            
            for component in components_to_check:
                if component == "database":
                    success = await self._check_database_health()
                elif component == "vector_index":
                    success = await self._check_vector_index_health()
                elif component == "cache":
                    success = await self._check_cache_health()
                
                if not success and component in ["database", "vector_index"]:
                    # 关键组件失败，进入降级模式
                    self.degraded_mode = True
                    self.degraded_reason = f"关键组件 {component} 健康检查失败"
                    logger.error(f"健康检查失败: 关键组件 {component} 异常")
                    return False
            
            # 更新降级状态
            if self.degraded_mode:
                # 检查是否恢复
                if (self.component_status["database"].healthy and 
                    self.component_status["vector_index"].healthy):
                    self.degraded_mode = False
                    self.degraded_reason = ""
                    logger.info("系统从降级模式恢复")
            
            return not self.degraded_mode
            
        except Exception as e:
            logger.error(f"健康检查异常: {e}")
            return False
    
    async def create_knowledge(
        self,
        title: str,
        content: str,
        category: str,
        tags: List[str],
        created_by: str,
        is_sensitive: bool = False,
        access_level: str = "内部"
    ) -> Dict[str, Any]:
        """
        创建知识
        
        Args:
            title: 标题
            content: 内容
            category: 分类
            tags: 标签列表
            created_by: 创建者ID
            is_sensitive: 是否敏感
            access_level: 访问级别
            
        Returns:
            创建的知识信息
        """
        logger.info(f"创建知识: {title}")
        
        # 检查降级模式
        if self.degraded_mode:
            logger.warning("系统处于降级模式，创建功能受限")
            # 在降级模式下，可以只创建基本记录
            pass
        
        try:
            # 生成知识ID
            knowledge_id = str(uuid.uuid4())
            
            # 创建向量嵌入
            embedding = None
            if self.component_status["vector_index"].healthy:
                try:
                    embedding = await self.vector_index.generate_embedding(content)
                except Exception as e:
                    logger.warning(f"向量嵌入生成失败: {e}")
            
            # 插入数据库
            now = datetime.now()
            await self.db.execute("""
                INSERT INTO knowledge_items (
                    knowledge_id, title, content, category, tags, version,
                    is_sensitive, access_level, created_at, updated_at, created_by, embedding
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
            """, knowledge_id, title, content, category, tags, 1,
                is_sensitive, access_level, now, now, created_by, embedding)
            
            # 添加到向量索引
            if embedding is not None and self.component_status["vector_index"].healthy:
                try:
                    await self.vector_index.add_vector(knowledge_id, embedding)
                except Exception as e:
                    logger.warning(f"向量索引添加失败: {e}")
            
            # 缓存知识
            if self.component_status["cache"].healthy:
                try:
                    cache_key = f"knowledge:{knowledge_id}"
                    knowledge_data = {
                        "knowledge_id": knowledge_id,
                        "title": title,
                        "content": content,
                        "category": category,
                        "tags": tags,
                        "version": 1,
                        "is_sensitive": is_sensitive,
                        "access_level": access_level,
                        "created_at": now.isoformat(),
                        "updated_at": now.isoformat(),
                        "created_by": created_by
                    }
                    await self.cache.set(cache_key, knowledge_data, ex=3600)
                except Exception as e:
                    logger.warning(f"缓存设置失败: {e}")
            
            # 发布创建事件
            if self.component_status["message_queue"].healthy:
                try:
                    await self.mq.publish_knowledge_event(
                        knowledge_id=knowledge_id,
                        event_type="created",
                        version=1,
                        updated_by=created_by
                    )
                except Exception as e:
                    logger.warning(f"消息发布失败: {e}")
            
            logger.info(f"知识创建成功: {knowledge_id}")
            
            return {
                "knowledge_id": knowledge_id,
                "title": title,
                "created_at": now.isoformat(),
                "vector_embedded": embedding is not None,
                "cached": self.component_status["cache"].healthy
            }
            
        except Exception as e:
            logger.error(f"知识创建失败: {e}")
            raise
    
    async def search_knowledge(
        self,
        query: str,
        top_k: int = 10,
        min_similarity: float = 0.5,
        category: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        搜索知识
        
        Args:
            query: 查询文本
            top_k: 返回数量
            min_similarity: 最小相似度
            category: 分类过滤
            
        Returns:
            搜索结果列表
        """
        logger.info(f"搜索知识: {query}")
        
        # 检查系统状态
        if self.degraded_mode:
            logger.warning("系统处于降级模式，搜索功能受限")
            # 降级模式下的简单搜索逻辑
            return await self._degraded_search(query, top_k, category)
        
        # 优先使用混合搜索（BM25 + 向量检索）
        if self.component_status["hybrid_search"].healthy:
            try:
                return await self._hybrid_search(query, top_k, min_similarity, category)
            except Exception as e:
                logger.warning(f"混合搜索失败，回退到向量检索: {e}")
                self.component_status["hybrid_search"].error_count += 1
                self.component_status["hybrid_search"].error_message = str(e)
        
        # 回退：向量检索
        if self.component_status["vector_index"].healthy:
            try:
                return await self._vector_search(query, top_k, min_similarity, category)
            except Exception as e:
                logger.warning(f"向量检索失败，回退到全文搜索: {e}")
                self.component_status["vector_index"].error_count += 1
                self.component_status["vector_index"].error_message = str(e)
        
        # 最终回退：数据库全文搜索
        return await self._fulltext_search(query, top_k, category)
    
    async def _hybrid_search(
        self,
        query: str,
        top_k: int,
        min_similarity: float,
        category: Optional[str]
    ) -> List[Dict[str, Any]]:
        """混合搜索实现"""
        # 获取所有知识作为候选
        all_knowledge = await self.get_knowledge_list(category=category, limit=500)
        
        if not all_knowledge:
            logger.warning("没有可搜索的知识数据")
            return []
        
        # 创建混合搜索器
        hybrid_searcher = create_hybrid_searcher(
            vector_weight=0.6,
            bm25_weight=0.4,
            enable_rerank=True
        )
        hybrid_searcher.set_vector_searcher(self.vector_index)
        
        # 转换为文档格式
        documents = [
            {
                'id': k.knowledge_id,
                'title': k.title,
                'content': k.content,
                'category': k.category,
                'tags': k.tags
            }
            for k in all_knowledge
        ]
        
        # 执行混合搜索
        hybrid_results = await hybrid_searcher.search(
            query=query,
            documents=documents,
            top_k=top_k,
            min_similarity=min_similarity
        )
        
        # 转换为标准格式
        results = []
        for r in hybrid_results:
            results.append({
                "knowledge_id": r.get('id', r.get('knowledge_id')),
                "title": r.get('title', ''),
                "content": r.get('content', '')[:200] + "..." if len(r.get('content', '')) > 200 else r.get('content', ''),
                "category": r.get('category', ''),
                "tags": r.get('tags', []),
                "version": r.get('version', 1),
                "similarity": r.get('hybrid_score', r.get('vector_score', 0)),
                "bm25_score": r.get('bm25_score', 0),
                "vector_score": r.get('vector_score', 0),
                "created_at": r.get('created_at', '')
            })
        
        logger.info(f"混合搜索完成，返回 {len(results)} 个结果")
        return results
    
    async def _vector_search(
        self,
        query: str,
        top_k: int,
        min_similarity: float,
        category: Optional[str]
    ) -> List[Dict[str, Any]]:
        """向量搜索实现"""
        vector_results = await self.vector_index.search(query, top_k * 2, min_similarity)
        
        # 获取知识详情
        results = []
        for result in vector_results:
            knowledge = await self.get_knowledge(result["knowledge_id"])
            if knowledge:
                # 分类过滤
                if category and knowledge.category != category:
                    continue
                
                results.append({
                    "knowledge_id": knowledge.knowledge_id,
                    "title": knowledge.title,
                    "content": knowledge.content[:200] + "..." if len(knowledge.content) > 200 else knowledge.content,
                    "category": knowledge.category,
                    "tags": knowledge.tags,
                    "version": knowledge.version,
                    "similarity": result["similarity"],
                    "created_at": knowledge.created_at.isoformat()
                })
                
                if len(results) >= top_k:
                    break
        
        logger.info(f"向量搜索完成，返回 {len(results)} 个结果")
        return results
    
    async def _fulltext_search(
        self,
        query: str,
        top_k: int,
        category: Optional[str]
    ) -> List[Dict[str, Any]]:
        """全文搜索实现"""
        # 构建查询
        sql_query = """
            SELECT * FROM knowledge_items 
            WHERE (title ILIKE $1 OR content ILIKE $1)
        """
        params = [f"%{query}%"]
        
        if category:
            sql_query += " AND category = $2"
            params.append(category)
        
        sql_query += " ORDER BY created_at DESC LIMIT $3"
        params.append(top_k)
        
        rows = await self.db.fetch(sql_query, *params)
        
        results = []
        for row in rows:
            results.append({
                "knowledge_id": row["knowledge_id"],
                "title": row["title"],
                "content": row["content"][:200] + "..." if len(row["content"]) > 200 else row["content"],
                "category": row["category"],
                "tags": row["tags"],
                "version": row["version"],
                "similarity": 0.5,  # 全文搜索默认相似度
                "created_at": row["created_at"].isoformat() if row["created_at"] else ""
            })
        
        logger.info(f"全文搜索完成，返回 {len(results)} 个结果")
        return results
    
    async def _degraded_search(
        self,
        query: str,
        top_k: int,
        category: Optional[str]
    ) -> List[Dict[str, Any]]:
        """降级模式下的搜索"""
        logger.warning("使用降级搜索模式")
        
        # 简单的数据库搜索
        return await self._fulltext_search(query, top_k, category)
    
    async def get_knowledge(
        self,
        knowledge_id: str,
        use_cache: bool = True
    ) -> Optional[KnowledgeItem]:
        """
        获取单个知识
        
        Args:
            knowledge_id: 知识ID
            use_cache: 是否使用缓存
            
        Returns:
            知识条目或None
        """
        # 检查缓存
        if use_cache and self.component_status["cache"].healthy:
            try:
                cache_key = f"knowledge:{knowledge_id}"
                cached_data = await self.cache.get(cache_key)
                if cached_data:
                    logger.info(f"从缓存获取知识: {knowledge_id}")
                    return KnowledgeItem.from_dict(cached_data)
            except Exception as e:
                logger.warning(f"缓存获取失败: {e}")
        
        # 从数据库获取
        try:
            row = await self.db.fetchrow(
                "SELECT * FROM knowledge_items WHERE knowledge_id = $1",
                knowledge_id
            )
            
            if row:
                knowledge = KnowledgeItem(
                    knowledge_id=row["knowledge_id"],
                    title=row["title"],
                    content=row["content"],
                    category=row["category"],
                    tags=row["tags"],
                    version=row["version"],
                    is_sensitive=row["is_sensitive"],
                    access_level=row["access_level"],
                    created_at=row["created_at"],
                    updated_at=row["updated_at"],
                    created_by=row["created_by"],
                    embedding=row["embedding"]
                )
                
                # 更新缓存
                if self.component_status["cache"].healthy:
                    try:
                        cache_key = f"knowledge:{knowledge_id}"
                        await self.cache.set(cache_key, knowledge.to_dict(), ex=3600)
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
        tags: Optional[List[str]] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[KnowledgeItem]:
        """
        获取知识列表
        
        Args:
            category: 分类过滤
            tags: 标签过滤
            limit: 返回数量
            offset: 偏移量
            
        Returns:
            知识列表
        """
        # 构建查询
        query = "SELECT * FROM knowledge_items WHERE 1=1"
        params = []
        
        if category:
            params.append(category)
            query += f" AND category = ${len(params)}"
        
        if tags:
            params.append(tags)
            query += f" AND tags && ${len(params)}"
        
        params.append(limit)
        query += f" ORDER BY created_at DESC LIMIT ${len(params)}"
        
        params.append(offset)
        query += f" OFFSET ${len(params)}"
        
        # 执行查询
        rows = await self.db.fetch(query, *params)
        
        # 转换为模型
        knowledge_list = []
        for row in rows:
            knowledge_list.append(KnowledgeItem(
                knowledge_id=row["knowledge_id"],
                title=row["title"],
                content=row["content"],
                category=row["category"],
                tags=row["tags"],
                version=row["version"],
                is_sensitive=row["is_sensitive"],
                access_level=row["access_level"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
                created_by=row["created_by"],
                embedding=row["embedding"]
            ))
        
        return knowledge_list
    
    async def update_knowledge(
        self,
        knowledge_id: str,
        title: Optional[str] = None,
        content: Optional[str] = None,
        category: Optional[str] = None,
        tags: Optional[List[str]] = None,
        is_sensitive: Optional[bool] = None,
        access_level: Optional[str] = None,
        updated_by: str = "system"
    ) -> bool:
        """
        更新知识
        
        Args:
            knowledge_id: 知识ID
            title: 新标题
            content: 新内容
            category: 新分类
            tags: 新标签列表
            is_sensitive: 是否敏感
            access_level: 访问级别
            updated_by: 更新者ID
            
        Returns:
            是否更新成功
        """
        logger.info(f"更新知识: {knowledge_id}")
        
        try:
            # 获取现有知识
            existing = await self.get_knowledge(knowledge_id, use_cache=False)
            if not existing:
                logger.error(f"知识不存在: {knowledge_id}")
                return False
            
            # 构建更新字段
            updates = []
            params = []
            
            if title is not None:
                updates.append(f"title = ${len(params) + 1}")
                params.append(title)
            
            if content is not None:
                updates.append(f"content = ${len(params) + 1}")
                params.append(content)
                
                # 更新向量嵌入
                if self.component_status["vector_index"].healthy:
                    try:
                        new_embedding = await self.vector_index.generate_embedding(content)
                        updates.append(f"embedding = ${len(params) + 1}")
                        params.append(new_embedding.tolist() if new_embedding is not None else None)
                        
                        # 更新向量索引
                        await self.vector_index.update_vector(knowledge_id, new_embedding)
                    except Exception as e:
                        logger.warning(f"向量更新失败: {e}")
            
            if category is not None:
                updates.append(f"category = ${len(params) + 1}")
                params.append(category)
            
            if tags is not None:
                updates.append(f"tags = ${len(params) + 1}")
                params.append(tags)
            
            if is_sensitive is not None:
                updates.append(f"is_sensitive = ${len(params) + 1}")
                params.append(is_sensitive)
            
            if access_level is not None:
                updates.append(f"access_level = ${len(params) + 1}")
                params.append(access_level)
            
            # 更新时间戳和版本
            now = datetime.now()
            updates.append(f"updated_at = ${len(params) + 1}")
            params.append(now)
            updates.append(f"version = ${len(params) + 1}")
            params.append(existing.version + 1)
            
            if not updates:
                logger.warning("没有需要更新的字段")
                return False
            
            # 执行更新
            update_query = f"""
                UPDATE knowledge_items 
                SET {', '.join(updates)}
                WHERE knowledge_id = ${len(params) + 1}
                RETURNING version
            """
            params.append(knowledge_id)
            
            result = await self.db.fetchval(update_query, *params)
            
            if result:
                # 清除缓存
                if self.component_status["cache"].healthy:
                    try:
                        cache_key = f"knowledge:{knowledge_id}"
                        await self.cache.delete(cache_key)
                    except Exception as e:
                        logger.warning(f"缓存清除失败: {e}")
                
                # 发布更新事件
                if self.component_status["message_queue"].healthy:
                    try:
                        await self.mq.publish_knowledge_event(
                            knowledge_id=knowledge_id,
                            event_type="updated",
                            version=result,
                            updated_by=updated_by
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
    
    async def delete_knowledge(
        self,
        knowledge_id: str,
        deleted_by: str = "system"
    ) -> bool:
        """
        删除知识
        
        Args:
            knowledge_id: 知识ID
            deleted_by: 删除者ID
            
        Returns:
            是否删除成功
        """
        logger.info(f"删除知识: {knowledge_id}")
        
        # 获取现有知识
        existing = await self.get_knowledge(knowledge_id, use_cache=False)
        if not existing:
            logger.error(f"知识不存在: {knowledge_id}")
            return False
        
        # 从数据库删除
        await self.db.execute("""
            DELETE FROM knowledge_items WHERE knowledge_id = $1
        """, knowledge_id)
        
        # 从向量索引删除
        if self.component_status["vector_index"].healthy:
            try:
                await self.vector_index.delete_vector(knowledge_id)
            except Exception as e:
                logger.warning(f"向量索引删除失败: {e}")
        
        # 清除缓存
        if self.component_status["cache"].healthy:
            try:
                cache_key = f"knowledge:{knowledge_id}"
                await self.cache.delete(cache_key)
            except Exception as e:
                logger.warning(f"缓存清除失败: {e}")
        
        # 发布删除事件
        if self.component_status["message_queue"].healthy:
            try:
                await self.mq.publish_knowledge_event(
                    knowledge_id=knowledge_id,
                    event_type="deleted",
                    version=existing.version,
                    updated_by=deleted_by
                )
            except Exception as e:
                logger.warning(f"消息发布失败: {e}")
        
        logger.info(f"知识删除成功: {knowledge_id}")
        return True
    
    async def get_status(self) -> Dict[str, Any]:
        """获取知识库状态"""
        return {
            "degraded_mode": self.degraded_mode,
            "degraded_reason": self.degraded_reason,
            "component_status": {
                name: {
                    "healthy": comp.healthy,
                    "last_check": comp.last_check.isoformat() if comp.last_check else None,
                    "error_count": comp.error_count,
                    "error_message": comp.error_message
                }
                for name, comp in self.component_status.items()
            },
            "knowledge_count": await self._get_knowledge_count(),
            "vector_index_size": await self._get_vector_index_size()
        }
    
    async def _get_knowledge_count(self) -> int:
        """获取知识数量"""
        try:
            count = await self.db.fetchval("SELECT COUNT(*) FROM knowledge_items")
            return count or 0
        except Exception as e:
            logger.warning(f"获取知识数量失败: {e}")
            return 0
    
    async def _get_vector_index_size(self) -> int:
        """获取向量索引大小"""
        try:
            if self.component_status["vector_index"].healthy and self.vector_index.index:
                return self.vector_index.index.ntotal
            return 0
        except Exception as e:
            logger.warning(f"获取向量索引大小失败: {e}")
            return 0