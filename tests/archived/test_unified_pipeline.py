#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试统一处理流水线
"""

import logging
import time
from app.services.unified_pipeline import get_unified_pipeline_manager

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def test_unified_pipeline():
    """测试统一处理流水线"""
    logger.info("开始测试统一处理流水线...")
    
    # 获取统一流水线管理器
    pipeline_manager = get_unified_pipeline_manager()
    
    # 列出所有流水线
    pipelines = pipeline_manager.list_pipelines()
    logger.info(f"可用流水线: {pipelines['pipelines']}")
    
    # 获取默认流水线信息
    default_pipeline = pipeline_manager.get_pipeline("unified_default")
    logger.info(f"默认流水线信息: {default_pipeline}")
    
    # 准备测试数据
    test_data = [
        {
            "id": "test1",
            "content": "审计风险评估是审计过程中的重要环节，需要根据相关法规和标准进行。",
            "metadata": {
                "source": "test",
                "type": "text",
                "created_at": "2026-04-07"
            }
        },
        {
            "id": "test2",
            "content": "财务报表审计需要进行风险评估，包括固有风险、控制风险和检查风险。",
            "metadata": {
                "source": "test",
                "type": "text",
                "created_at": "2026-04-07"
            }
        }
    ]
    
    # 定义进度回调函数
    def progress_callback(progress):
        logger.info(f"处理进度: {progress:.2f}")
    
    # 运行默认统一流水线
    logger.info("运行默认统一流水线...")
    result = pipeline_manager.run_default_pipeline(test_data, progress_callback)
    
    if result["success"]:
        logger.info(f"流水线执行成功，总耗时: {result['duration']:.2f}ms")
        logger.info(f"处理结果: {result['results']}")
        logger.info(f"输出数据类型: {type(result['output']).__name__}")
    else:
        logger.error(f"流水线执行失败: {result['error']}")
    
    # 创建自定义流水线
    logger.info("创建自定义流水线...")
    custom_stages = [
        {"type": "import", "config": {"enable_ocr": False}},
        {"type": "text_cleaner", "config": {}},
        {"type": "entity_extractor", "config": {"use_llm": False}},
        {"type": "classify", "config": {"use_rule_classifier": True}},
        {"type": "index", "config": {"enable_vector_index": True}}
    ]
    
    create_result = pipeline_manager.create_pipeline(
        name="custom_pipeline",
        stages=custom_stages,
        config={"enable_error_recovery": True}
    )
    
    if create_result["success"]:
        logger.info("自定义流水线创建成功")
        
        # 运行自定义流水线
        logger.info("运行自定义流水线...")
        custom_result = pipeline_manager.run_pipeline("custom_pipeline", test_data)
        
        if custom_result["success"]:
            logger.info(f"自定义流水线执行成功，总耗时: {custom_result['duration']:.2f}ms")
        else:
            logger.error(f"自定义流水线执行失败: {custom_result['error']}")
    else:
        logger.error(f"创建自定义流水线失败: {create_result['error']}")
    
    logger.info("统一处理流水线测试完成!")
    return True

if __name__ == "__main__":
    test_unified_pipeline()