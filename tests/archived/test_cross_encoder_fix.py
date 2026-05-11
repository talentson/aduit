#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试Cross-encoder模型修复
"""

import logging
from app.services.model_manager import model_manager
from app.services.rerank_model import CrossEncoderRerankModel

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def test_cross_encoder_model():
    """测试Cross-encoder模型加载"""
    logger.info("开始测试Cross-encoder模型...")
    
    # 检查模型是否可用
    is_available = model_manager.is_model_available("cross-encoder")
    logger.info(f"Cross-encoder模型是否可用: {is_available}")
    
    # 测试模型预测
    try:
        # 测试重排序功能
        rerank_model = CrossEncoderRerankModel()
        logger.info(f"Rerank模型是否可用: {rerank_model.is_available()}")
        
        # 测试重排序
        query = "审计风险评估"
        documents = [
            "审计风险评估是审计过程中的重要环节",
            "财务报表审计需要进行风险评估",
            "内部控制审计与风险评估密切相关",
            "审计风险包括固有风险、控制风险和检查风险"
        ]
        
        import asyncio
        results = asyncio.run(rerank_model.rerank(query, documents, top_k=3))
        logger.info(f"重排序结果: {results}")
        
        logger.info("Cross-encoder模型测试成功!")
        return True
    except Exception as e:
        logger.error(f"Cross-encoder模型测试失败: {e}")
        return False

if __name__ == "__main__":
    test_cross_encoder_model()