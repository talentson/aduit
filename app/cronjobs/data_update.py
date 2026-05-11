"""
数据更新定时任务
"""

import time
import schedule
from app.core.logger import logger
from app.services.data_updater import get_data_updater
from app.core.logger import logger


def update_data():
    """
    更新数据的定时任务
    """
    logger.info("开始执行数据更新定时任务")
    
    try:
        # 获取数据更新服务
        updater = get_data_updater()
        
        # 执行全量更新
        result = updater.update_all_data()
        
        if result.get("success"):
            logger.info(f"数据更新成功: {result.get('message')}")
            logger.info(f"更新记录: {result.get('update_record')}")
        else:
            logger.error(f"数据更新失败: {result.get('error')}")
            
    except Exception as e:
        logger.error(f"执行数据更新任务失败: {str(e)}")


def incremental_update_task():
    """
    增量更新的定时任务
    """
    logger.info("开始执行增量更新定时任务")
    
    try:
        # 获取数据更新服务
        updater = get_data_updater()
        
        # 这里可以从数据源获取变更数据
        # 暂时使用模拟数据
        changed_data = {
            "audit_regulations": [],
            "audit_issues": [],
            "audit_cases": [],
            "industry_knowledge": {}
        }
        
        # 执行增量更新
        result = updater.incremental_update(changed_data)
        
        if result.get("success"):
            logger.info(f"增量更新成功: {result.get('message')}")
            logger.info(f"更新记录: {result.get('update_record')}")
        else:
            logger.error(f"增量更新失败: {result.get('error')}")
            
    except Exception as e:
        logger.error(f"执行增量更新任务失败: {str(e)}")


def start_scheduler():
    """
    启动调度器
    """
    # 每天凌晨2点执行全量更新
    schedule.every().day.at("02:00").do(update_data)
    
    # 每小时执行一次增量更新
    schedule.every().hour.do(incremental_update_task)
    
    logger.info("数据更新定时任务已启动")
    logger.info("全量更新: 每天凌晨2点")
    logger.info("增量更新: 每小时")
    
    # 持续运行调度器
    while True:
        schedule.run_pending()
        time.sleep(60)


if __name__ == "__main__":
    # 测试执行一次更新
    update_data()
    # 启动调度器
    # start_scheduler()
