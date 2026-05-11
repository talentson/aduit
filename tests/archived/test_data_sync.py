#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试数据同步功能
"""

import logging
import time
from app.integrations.sync_service import sync_service
from app.integrations.erp_integration import erp_integration_manager
from app.integrations.project_management_integration import project_management_integration_manager

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def test_data_sync():
    """测试数据同步功能"""
    logger.info("开始测试数据同步功能...")
    
    # 1. 初始化ERP系统集成
    logger.info("初始化ERP系统集成...")
    
    # 创建SAP集成实例
    sap_config = {
        "host": "localhost",
        "port": 3300,
        "username": "test",
        "password": "test"
    }
    sap_integration = erp_integration_manager.create_integration("SAP", sap_config)
    if sap_integration:
        logger.info("成功创建SAP集成实例")
    else:
        logger.error("创建SAP集成实例失败")
    
    # 创建Oracle ERP集成实例
    oracle_config = {
        "host": "localhost",
        "port": 1521,
        "username": "test",
        "password": "test",
        "service_name": "ORCL"
    }
    oracle_integration = erp_integration_manager.create_integration("Oracle ERP", oracle_config)
    if oracle_integration:
        logger.info("成功创建Oracle ERP集成实例")
    else:
        logger.error("创建Oracle ERP集成实例失败")
    
    # 2. 初始化项目管理系统集成
    logger.info("初始化项目管理系统集成...")
    
    # 创建Jira集成实例
    jira_config = {
        "base_url": "https://jira.example.com",
        "username": "test",
        "api_token": "test_token"
    }
    jira_integration = project_management_integration_manager.create_integration("Jira", jira_config)
    if jira_integration:
        logger.info("成功创建Jira集成实例")
    else:
        logger.error("创建Jira集成实例失败")
    
    # 创建Microsoft Project集成实例
    ms_project_config = {
        "project_file": "C:\\Projects\\AuditSystem.mpp",
        "username": "test",
        "password": "test"
    }
    ms_project_integration = project_management_integration_manager.create_integration("Microsoft Project", ms_project_config)
    if ms_project_integration:
        logger.info("成功创建Microsoft Project集成实例")
    else:
        logger.error("创建Microsoft Project集成实例失败")
    
    # 3. 启动同步服务
    logger.info("启动同步服务...")
    sync_service.start()
    
    # 4. 等待服务启动
    time.sleep(2)
    
    # 5. 手动触发同步
    logger.info("手动触发同步...")
    sync_results = sync_service.trigger_manual_sync()
    logger.info(f"同步结果: {sync_results}")
    
    # 6. 检查同步历史
    logger.info("检查同步历史...")
    sync_history = sync_service.get_sync_history(limit=5)
    logger.info(f"同步历史: {sync_history}")
    
    # 7. 获取最后同步时间
    logger.info("获取最后同步时间...")
    last_sync_time = sync_service.get_last_sync_time()
    logger.info(f"最后同步时间: {last_sync_time}")
    
    # 8. 停止同步服务
    logger.info("停止同步服务...")
    sync_service.stop()
    
    logger.info("数据同步功能测试完成!")
    return True

if __name__ == "__main__":
    test_data_sync()