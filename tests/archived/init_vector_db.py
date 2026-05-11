import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

def init_faiss_vector_db():
    try:
        from app.services.vector_store import get_vector_store
        from app.core.logger import logger

        logger.info("=" * 60)
        logger.info("开始初始化FAISS向量数据库...")
        logger.info("=" * 60)

        store = get_vector_store()
        count = store.count()

        logger.info(f"向量数据库初始化成功!")
        logger.info(f"当前向量数: {count}")

        from app.services.vector_store.vector_index import FAISS_INDEX_PATH
        index_path = Path(FAISS_INDEX_PATH)
        if index_path.exists():
            logger.info(f"FAISS索引文件: {index_path}")
            logger.info(f"文件大小: {index_path.stat().st_size / 1024 / 1024:.2f} MB")
        else:
            logger.info("索引文件尚未创建（首次添加向量时会自动创建）")

        logger.info("=" * 60)
        return True

    except Exception as e:
        print(f"初始化失败: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    print("初始化FAISS向量数据库...")
    success = init_faiss_vector_db()
    if success:
        print("✅ 初始化完成!")
    else:
        print("❌ 初始化失败!")
        sys.exit(1)
