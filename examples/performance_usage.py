"""性能优化组件使用示例

展示如何在业务代码中使用新的性能优化组件。
"""

import asyncio
from app.infrastructure.cache import get_cache
from app.infrastructure.http_pool import get_http_pool
from app.infrastructure.task_queue import get_task_queue, TaskPriority
from app.middleware.streaming import json_stream, json_stream_lines


# ==================== 1. 多级缓存使用示例 ====================

async def cache_example():
    """多级缓存使用示例"""
    cache = get_cache()
    
    # 基本读写
    await cache.set("user:123", '{"name": "张三", "role": "admin"}')
    user_data = await cache.get("user:123")
    print(f"用户数据: {user_data}")
    
    # 自定义TTL（L2缓存1小时，L1缓存30秒）
    await cache.set(
        "analysis:result:456",
        '{"issues": [...]}',
        ttl=3600,
        l1_ttl=30,
    )
    
    # 模式清除（清除所有用户缓存）
    deleted = await cache.invalidate("user:*")
    print(f"已清除 {deleted} 个用户缓存")
    
    # 获取统计信息
    stats = cache.get_stats()
    print(f"L1命中率: {stats['l1_hit_rate']}%")
    print(f"总体命中率: {stats['overall_hit_rate']}%")


# ==================== 2. HTTP连接池使用示例 ====================

async def http_pool_example():
    """HTTP连接池使用示例"""
    pool = get_http_pool()
    
    # 获取Ollama的连接池化客户端
    ollama_client = await pool.get_client(
        base_url="http://localhost:11434",
        timeout=120.0,
    )
    
    # 使用客户端发送请求（连接自动复用）
    response = await ollama_client.post("/api/generate", json={
        "model": "qwen3:8b",
        "prompt": "你好",
    })
    result = response.json()
    
    # 查看连接池统计
    stats = pool.get_stats()
    print(f"活跃连接池数: {stats['active_pools']}")
    print(f"创建的客户端数: {stats['clients_created']}")


# ==================== 3. 异步任务队列使用示例 ====================

async def task_queue_example():
    """异步任务队列使用示例"""
    queue = get_task_queue()
    
    # 示例：后台分析任务
    async def analyze_document(document_id: str):
        """模拟耗时分析任务"""
        await asyncio.sleep(5)  # 模拟LLM调用
        return {"document_id": document_id, "status": "completed"}
    
    # 提交高优先级任务
    task_id = await queue.submit(
        func=analyze_document,
        priority=TaskPriority.HIGH,
        task_id="analysis-doc-001",
        document_id="doc_12345",
    )
    print(f"任务已提交: {task_id}")
    
    # 等待结果（带超时）
    try:
        result = await queue.get_result(task_id, timeout=10.0)
        if result.status.value == "completed":
            print(f"分析完成: {result.result}")
            print(f"耗时: {result.duration_ms:.2f}ms")
    except asyncio.TimeoutError:
        print("任务执行超时")
    
    # 批量提交知识库导入任务
    async def import_knowledge(batch: list):
        """批量导入知识库"""
        await asyncio.sleep(2)
        return {"imported": len(batch)}
    
    for i in range(10):
        await queue.submit(
            func=import_knowledge,
            priority=TaskPriority.LOW,
            batch=[f"item_{i}_{j}" for j in range(100)],
        )
    
    # 查看队列状态
    stats = queue.get_stats()
    print(f"待处理任务: {stats['pending_count']}")
    print(f"成功率: {stats['success_rate']}%")


# ==================== 4. 流式响应使用示例 ====================

async def streaming_example():
    """流式响应使用示例"""
    
    # 生成大型数据集的流式响应
    async def generate_large_dataset():
        for i in range(10000):
            yield {
                "id": i,
                "name": f"项目_{i}",
                "value": i * 100,
            }
    
    # 使用流式JSON数组响应
    response = await json_stream(generate_large_dataset())
    
    # 或者使用NDJSON格式（每行一个对象）
    response_ndjson = await json_stream_lines(generate_large_dataset())
    
    return response


# ==================== 5. 完整集成示例 ====================

async def integrated_analysis_service(document_text: str):
    """完整的分析服务示例，整合所有性能组件"""
    from app.infrastructure.cache import get_cache
    from app.infrastructure.task_queue import get_task_queue, TaskPriority
    
    cache = get_cache()
    queue = get_task_queue()
    
    # 1. 先检查缓存
    doc_hash = __import__("hashlib").md5(document_text.encode()).hexdigest()[:16]
    cache_key = f"analysis:{doc_hash}"
    
    cached_result = await cache.get(cache_key)
    if cached_result:
        return cached_result  # 缓存命中，直接返回
    
    # 2. 缓存未命中，提交到任务队列异步处理
    async def perform_analysis(text: str):
        """实际的分析逻辑（可能很耗时）"""
        # 这里调用LLM进行分析...
        await asyncio.sleep(3)  # 模拟
        
        result = {
            "document_hash": doc_hash,
            "issues": [
                {"id": 1, "severity": "high", "description": "问题1"},
                {"id": 2, "severity": "medium", "description": "问题2"},
            ],
            "confidence_score": 0.95,
        }
        
        # 分析完成后写入缓存
        await cache.set(cache_key, __import__("json").dumps(result), ttl=3600)
        
        return result
    
    # 3. 提交高优先级任务并等待结果
    task_id = await queue.submit(
        func=perform_analysis,
        priority=TaskPriority.HIGH,
        text=document_text,
    )
    
    # 4. 等待结果（可配置超时）
    task_result = await queue.get_result(task_id, timeout=60.0)
    
    if task_result.status.value == "completed":
        return task_result.result
    else:
        raise Exception(f"分析失败: {task_result.error}")


if __name__ == "__main__":
    # 运行示例
    asyncio.run(cache_example())
    asyncio.run(http_pool_example())
    asyncio.run(task_queue_example())
