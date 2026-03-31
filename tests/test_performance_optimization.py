"""
性能优化测试脚本
测试Celery异步任务、缓存机制、分阶段处理和大规模文档处理的性能
"""

import time
import asyncio
import os
from pathlib import Path
from app.core.cache import cache_manager
from app.core.data_processor import document_pipeline, batch_processor
from app.services.document_parser import DocumentParser
from app.services.tasks.document_processing import batch_process_documents, process_document_directory


def test_celery_tasks():
    """测试Celery任务性能"""
    print("=== 测试Celery任务性能 ===")
    
    # 准备测试文件
    test_files = []
    test_dir = "c:\\Users\\talen\\Documents\\opencode\\audit_system\\审计取证"
    if os.path.exists(test_dir):
        for file in os.listdir(test_dir)[:5]:  # 取前5个文件测试
            if Path(file).suffix.lower() in ['.doc', '.docx', '.pdf']:
                test_files.append(os.path.join(test_dir, file))
    
    if not test_files:
        print("没有找到测试文件")
        return
    
    print(f"测试文件: {len(test_files)}个")
    
    # 测试批量处理任务
    start_time = time.time()
    result = batch_process_documents.delay(test_files, max_workers=4)
    print(f"提交批量处理任务，任务ID: {result.id}")
    
    # 等待任务完成
    while not result.ready():
        time.sleep(1)
    
    task_time = time.time() - start_time
    print(f"批量处理完成，耗时: {task_time:.2f}秒")
    
    # 测试目录处理任务
    if os.path.exists(test_dir):
        start_time = time.time()
        dir_result = process_document_directory.delay(test_dir, max_workers=4)
        print(f"提交目录处理任务，任务ID: {dir_result.id}")
        
        while not dir_result.ready():
            time.sleep(1)
        
        dir_time = time.time() - start_time
        print(f"目录处理完成，耗时: {dir_time:.2f}秒")


async def test_cache_performance():
    """测试缓存性能"""
    print("\n=== 测试缓存性能 ===")
    
    # 测试缓存设置和获取
    test_data = {"key1": "value1", "key2": "value2", "key3": "value3"}
    
    # 预热缓存
    start_time = time.time()
    await cache_manager.warm_up(test_data)
    warmup_time = time.time() - start_time
    print(f"缓存预热耗时: {warmup_time:.4f}秒")
    
    # 测试缓存命中
    start_time = time.time()
    for key in test_data.keys():
        value = await cache_manager.get(key)
        print(f"获取缓存 {key}: {value}")
    hit_time = time.time() - start_time
    print(f"缓存命中耗时: {hit_time:.4f}秒")
    
    # 测试缓存统计
    stats = cache_manager.get_statistics()
    print(f"缓存统计: {stats}")


async def test_data_processing_pipeline():
    """测试分阶段数据处理流程"""
    print("\n=== 测试分阶段数据处理流程 ===")
    
    # 准备测试文件
    test_files = []
    test_dir = "c:\\Users\\talen\\Documents\\opencode\\audit_system\\审计取证"
    if os.path.exists(test_dir):
        for file in os.listdir(test_dir)[:3]:  # 取前3个文件测试
            if Path(file).suffix.lower() in ['.doc', '.docx', '.pdf']:
                test_files.append(os.path.join(test_dir, file))
    
    if not test_files:
        print("没有找到测试文件")
        return
    
    print(f"测试文件: {len(test_files)}个")
    
    # 测试文档处理管道
    start_time = time.time()
    result = await document_pipeline.process(test_files)
    pipeline_time = time.time() - start_time
    
    print(f"分阶段处理完成，耗时: {pipeline_time:.2f}秒")
    print(f"处理结果: {result['summary']}")


async def test_batch_processing():
    """测试批量处理性能"""
    print("\n=== 测试批量处理性能 ===")
    
    # 准备测试文件
    test_files = []
    test_dir = "c:\\Users\\talen\\Documents\\opencode\\audit_system\\审计取证"
    if os.path.exists(test_dir):
        for file in os.listdir(test_dir)[:10]:  # 取前10个文件测试
            if Path(file).suffix.lower() in ['.doc', '.docx', '.pdf']:
                test_files.append(os.path.join(test_dir, file))
    
    if not test_files:
        print("没有找到测试文件")
        return
    
    print(f"测试文件: {len(test_files)}个")
    
    # 创建文档解析器
    parser = DocumentParser()
    
    # 测试批量处理
    start_time = time.time()
    # 将同步函数包装为异步函数
    async def async_parse(file_path):
        return parser.parse(file_path)
    
    results = await batch_processor.process_batch(
        test_files,
        async_parse
    )
    batch_time = time.time() - start_time
    
    print(f"批量处理完成，耗时: {batch_time:.2f}秒")
    print(f"成功: {len([r for r in results if 'error' not in r])}")
    print(f"失败: {len([r for r in results if 'error' in r])}")


async def test_large_document_processing():
    """测试大文档处理性能"""
    print("\n=== 测试大文档处理性能 ===")
    
    # 查找大文件
    test_dir = "c:\\Users\\talen\\Documents\\opencode\\audit_system\\审计取证"
    large_files = []
    
    if os.path.exists(test_dir):
        for file in os.listdir(test_dir):
            file_path = os.path.join(test_dir, file)
            if os.path.isfile(file_path):
                size = os.path.getsize(file_path)
                if size > 1024 * 1024:  # 大于1MB
                    large_files.append((file_path, size))
    
    if not large_files:
        print("没有找到大文件")
        return
    
    # 按大小排序，取最大的3个文件
    large_files.sort(key=lambda x: x[1], reverse=True)
    test_files = [f[0] for f in large_files[:3]]
    
    print(f"测试大文件: {len(test_files)}个")
    for file in test_files:
        size = os.path.getsize(file) / (1024 * 1024)
        print(f"  - {Path(file).name}: {size:.2f}MB")
    
    # 测试大文档解析
    parser = DocumentParser()
    
    for file_path in test_files:
        start_time = time.time()
        result = parser.parse_large_document(file_path)
        parse_time = time.time() - start_time
        
        if "error" in result:
            print(f"解析 {Path(file_path).name} 失败: {result['error']}")
        else:
            size = os.path.getsize(file_path) / (1024 * 1024)
            print(f"解析 {Path(file_path).name} ({size:.2f}MB) 耗时: {parse_time:.2f}秒")
            print(f"  单词数: {len(result['content'].split())}")
            print(f"  分块数: {len(result['chunks'])}")


async def main():
    """主测试函数"""
    print("开始性能优化测试...")
    
    # 测试缓存性能
    await test_cache_performance()
    
    # 测试分阶段数据处理
    await test_data_processing_pipeline()
    
    # 测试批量处理
    await test_batch_processing()
    
    # 测试大文档处理
    await test_large_document_processing()
    
    # 测试Celery任务（需要Celery worker运行）
    # test_celery_tasks()
    
    print("\n性能测试完成！")


if __name__ == "__main__":
    asyncio.run(main())
