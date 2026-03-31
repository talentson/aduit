import json
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from app.integrations.erp_integration import erp_integration_manager
from app.integrations.project_management_integration import project_management_integration_manager

logger = logging.getLogger("integrations.sync_service")


class SyncService:
    """数据同步服务"""

    def __init__(self):
        self.sync_interval = 300  # 默认同步间隔为5分钟（300秒）
        self.running = False
        self.sync_thread = None
        self.executor = ThreadPoolExecutor(max_workers=5)
        self.sync_history = []
        self.max_history = 100

    def start(self):
        """启动同步服务"""
        if self.running:
            logger.info("同步服务已经在运行")
            return False

        self.running = True
        self.sync_thread = threading.Thread(target=self._sync_loop, daemon=True)
        self.sync_thread.start()
        logger.info("同步服务已启动")
        return True

    def stop(self):
        """停止同步服务"""
        if not self.running:
            logger.info("同步服务未运行")
            return False

        self.running = False
        if self.sync_thread:
            self.sync_thread.join(timeout=5)
        self.executor.shutdown(wait=True)
        logger.info("同步服务已停止")
        return True

    def _sync_loop(self):
        """同步循环"""
        while self.running:
            try:
                start_time = datetime.now()
                self.sync_all_systems()
                end_time = datetime.now()
                duration = (end_time - start_time).total_seconds()

                # 计算下一次同步的等待时间，确保总间隔为sync_interval
                wait_time = max(0, self.sync_interval - duration)
                logger.info(
                    f"本次同步完成，耗时 {duration:.2f} 秒，下次同步将在 {wait_time:.2f} 秒后开始"
                )

                # 等待到下次同步
                time.sleep(wait_time)
            except Exception as e:
                logger.error(f"同步循环出错: {str(e)}")
                # 出错后等待一段时间再继续
                time.sleep(60)

    def sync_all_systems(self):
        """同步所有系统"""
        sync_results = {}

        # 同步ERP系统
        erp_results = self._sync_erp_systems()
        sync_results["erp"] = erp_results

        # 同步项目管理系统
        pm_results = self._sync_project_management_systems()
        sync_results["project_management"] = pm_results

        # 记录同步历史
        self._record_sync_history(sync_results)

        return sync_results

    def _sync_erp_systems(self) -> Dict[str, Any]:
        """同步ERP系统"""
        results = {}
        futures = {}

        # 获取所有ERP集成实例
        erp_systems = erp_integration_manager.list_integrations()

        for system_name in erp_systems:
            integration = erp_integration_manager.get_integration(system_name)
            if integration:
                # 确保系统已连接
                if not integration.connected:
                    integration.connect()

                # 提交同步任务到线程池
                future = self.executor.submit(
                    integration.sync_data,
                    ["general_ledger", "accounts_payable", "accounts_receivable"],
                )
                futures[future] = system_name

        # 收集同步结果
        for future in as_completed(futures):
            system_name = futures[future]
            try:
                result = future.result()
                results[system_name] = result
                if result.get("success"):
                    logger.info(f"{system_name} 同步成功")
                else:
                    logger.error(f"{system_name} 同步失败: {result.get('error')}")
            except Exception as e:
                logger.error(f"{system_name} 同步异常: {str(e)}")
                results[system_name] = {"success": False, "error": str(e)}

        return results

    def _sync_project_management_systems(self) -> Dict[str, Any]:
        """同步项目管理系统"""
        results = {}
        futures = {}

        # 获取所有项目管理系统集成实例
        pm_systems = project_management_integration_manager.list_integrations()

        for system_name in pm_systems:
            integration = project_management_integration_manager.get_integration(system_name)
            if integration:
                # 确保系统已连接
                if not integration.connected:
                    integration.connect()

                # 提交同步任务到线程池
                future = self.executor.submit(
                    integration.sync_data, ["issues", "projects", "tasks", "resources"]
                )
                futures[future] = system_name

        # 收集同步结果
        for future in as_completed(futures):
            system_name = futures[future]
            try:
                result = future.result()
                results[system_name] = result
                if result.get("success"):
                    logger.info(f"{system_name} 同步成功")
                else:
                    logger.error(f"{system_name} 同步失败: {result.get('error')}")
            except Exception as e:
                logger.error(f"{system_name} 同步异常: {str(e)}")
                results[system_name] = {"success": False, "error": str(e)}

        return results

    def _record_sync_history(self, sync_results: Dict[str, Any]):
        """记录同步历史"""
        history_entry = {"timestamp": datetime.now().isoformat(), "results": sync_results}

        self.sync_history.append(history_entry)

        # 保持历史记录不超过最大数量
        if len(self.sync_history) > self.max_history:
            self.sync_history = self.sync_history[-self.max_history :]

    def get_sync_history(self, limit: int = 10) -> List[Dict[str, Any]]:
        """获取同步历史"""
        return self.sync_history[-limit:]

    def get_last_sync_time(
        self, system_type: str = None, system_name: str = None
    ) -> Optional[datetime]:
        """获取最后同步时间"""
        # 遍历历史记录，找到最新的同步时间
        for history in reversed(self.sync_history):
            results = history.get("results", {})

            if system_type:
                system_results = results.get(system_type, {})
                if system_name:
                    if system_name in system_results:
                        sync_time_str = system_results[system_name].get("sync_time")
                        if sync_time_str:
                            return datetime.fromisoformat(sync_time_str)
                else:
                    # 找到该类型下任意系统的同步时间
                    for sys_name, sys_result in system_results.items():
                        sync_time_str = sys_result.get("sync_time")
                        if sync_time_str:
                            return datetime.fromisoformat(sync_time_str)
            else:
                # 找到任意系统的同步时间
                for sys_type, sys_type_results in results.items():
                    for sys_name, sys_result in sys_type_results.items():
                        sync_time_str = sys_result.get("sync_time")
                        if sync_time_str:
                            return datetime.fromisoformat(sync_time_str)

        return None

    def set_sync_interval(self, seconds: int):
        """设置同步间隔"""
        if seconds < 60:  # 最小同步间隔为1分钟
            logger.warning("同步间隔不能小于60秒，已设置为60秒")
            self.sync_interval = 60
        else:
            self.sync_interval = seconds
        logger.info(f"同步间隔已设置为 {self.sync_interval} 秒")

    def trigger_manual_sync(self) -> Dict[str, Any]:
        """手动触发同步"""
        logger.info("手动触发同步")
        return self.sync_all_systems()


# 全局同步服务实例
sync_service = SyncService()
