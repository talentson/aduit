from app.core.logger import logger
# logger migrated to app.core.logger
try:
    import faiss
    FAISS_AVAILABLE = True
except ImportError:
    faiss = None
    FAISS_AVAILABLE = False
    logger.warning("faiss-cpu 未安装，向量索引功能不可用。安装: pip install faiss-cpu")

# ChromaDB legacy path disabled by default (FAISS-only vector store)
CHROMADB_AVAILABLE = False
chromadb = None

try:
    import celery
    CELERY_AVAILABLE = True
except ImportError:
    celery = None
    CELERY_AVAILABLE = False
    logger.warning("celery 未安装，异步任务队列不可用。安装: pip install celery")

try:
    import redis
    REDIS_AVAILABLE = True
except ImportError:
    redis = None
    REDIS_AVAILABLE = False
    logger.warning("redis 未安装，缓存和会话管理降级为本地模式。安装: pip install redis")

try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    psutil = None
    PSUTIL_AVAILABLE = False
    logger.warning("psutil 未安装，系统监控功能不可用。安装: pip install psutil")

try:
    import httpx
    HTTPX_AVAILABLE = True
except ImportError:
    httpx = None
    HTTPX_AVAILABLE = False
    logger.warning("httpx 未安装，异步HTTP客户端不可用。安装: pip install httpx")

try:
    import sentence_transformers
    SENTENCE_TRANSFORMERS_AVAILABLE = True
except ImportError:
    sentence_transformers = None
    SENTENCE_TRANSFORMERS_AVAILABLE = False
    logger.warning("sentence-transformers 未安装，本地嵌入模型不可用。安装: pip install sentence-transformers")
