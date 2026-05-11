import asyncio
import json
from app.core.logger import logger
import os
import schedule
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any

from app.ai.self_evolution import evolution_engine
from app.data_collection.sources.audit_official import AuditOfficialCollector
from app.data_collection.sources.social_media import SocialMediaCollector
from app.core.config import config as app_config
from app.services.document_parser_optimized import OptimizedDocumentParser
from app.services.rag_system import rag_system

# logger migrated to app.core.logger
class EnhancedAILearning:
    """增强版AI学习系统"""

    def __init__(self):
        self.official_collector = AuditOfficialCollector()
        self.social_media_collector = SocialMediaCollector()
        self.document_parser = OptimizedDocumentParser(enable_ocr=True)
        self.data_storage_path = app_config.BASE_DIR / "data" / "ai_learning"
        self.data_storage_path.mkdir(parents=True, exist_ok=True)
        self.is_running = False
        self.is_autonomous_learning = False
        logger.info("增强版AI学习系统初始化完成")

    def start(self):
        """启动AI学习系统"""
        if self.is_running:
            logger.warning("AI学习系统已经在运行中")
            return

        self.is_running = True
        logger.info("启动增强版AI学习系统")

        # 调度定时任务
        self._schedule_tasks()

        # 启动任务执行循环
        import threading
        self._task_thread = threading.Thread(target=self._run_scheduled_tasks_sync)
        self._task_thread.daemon = True
        self._task_thread.start()

    def _run_scheduled_tasks_sync(self):
        """同步运行调度的任务"""
        while self.is_running:
            schedule.run_pending()
            time.sleep(60)  # 每分钟检查一次

    def stop(self):
        """停止AI学习系统"""
        self.is_running = False
        self.is_autonomous_learning = False
        logger.info("停止增强版AI学习系统")

    def _schedule_tasks(self):
        """调度定时任务"""
        # 每2天的0:00-6:00运行自主学习
        schedule.every(2).days.at("00:00").do(self.start_autonomous_learning)
        logger.info("已调度自主学习任务")

    async def _run_scheduled_tasks(self):
        """运行调度的任务"""
        while self.is_running:
            schedule.run_pending()
            await asyncio.sleep(60)  # 每分钟检查一次

    def start_autonomous_learning(self):
        """启动自主学习"""
        if self.is_autonomous_learning:
            logger.warning("自主学习已经在运行中")
            return

        self.is_autonomous_learning = True
        logger.info("开始自主学习任务")

        try:
            # 执行自主学习
            self._execute_autonomous_learning()
        finally:
            self.is_autonomous_learning = False
            logger.info("自主学习任务完成")

    def _execute_autonomous_learning(self):
        """执行自主学习"""
        # 1. 采集官方网站数据
        self._collect_official_data()

        # 2. 采集社交媒体数据
        self._collect_social_media_data()

        # 3. 处理和整合数据
        self._process_and_integrate_data()

    def _collect_official_data(self):
        """采集官方网站数据"""
        logger.info("开始采集官方审计数据")
        try:
            # 采集国家审计署数据
            audit_office_data = self.official_collector.collect_audit_office_data()
            
            # 采集各级审计机关数据
            local_audit_data = self.official_collector.collect_local_audit_data()
            
            # 处理采集的数据
            processed_data = self._process_collected_data(audit_office_data, local_audit_data)
            
            # 保存数据
            self._save_collected_data(processed_data, "official")
            
            # 更新模型
            self._update_model_with_data(processed_data)
            
            logger.info("官方审计数据采集完成")
        except Exception as e:
            logger.error(f"官方审计数据采集失败: {e}")

    def _collect_social_media_data(self):
        """采集社交媒体数据"""
        logger.info("开始采集社交媒体审计内容")
        try:
            # 采集微信公众号数据
            wechat_data = self.social_media_collector.collect_wechat_data()
            
            # 采集其他平台数据
            other_platforms_data = self.social_media_collector.collect_other_platforms()
            
            # 处理采集的数据
            processed_data = self._process_collected_data(wechat_data, other_platforms_data)
            
            # 保存数据
            self._save_collected_data(processed_data, "social_media")
            
            # 更新模型
            self._update_model_with_data(processed_data)
            
            logger.info("社交媒体审计内容采集完成")
        except Exception as e:
            logger.error(f"社交媒体审计内容采集失败: {e}")

    def _process_collected_data(self, *data_sources):
        """处理采集的数据"""
        processed_data = []
        
        for data_source in data_sources:
            if not data_source or not data_source.get("success"):
                continue
            
            items = data_source.get("data", {}).get("items", [])
            for item in items:
                processed_item = self._normalize_item(item)
                if processed_item:
                    processed_data.append(processed_item)
        
        return processed_data

    def _normalize_item(self, item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """标准化数据项"""
        try:
            # 提取关键信息
            title = item.get("title", "")
            content = item.get("content", "")
            source = item.get("source", "")
            publish_date = item.get("publish_date", datetime.now().isoformat())
            
            # 生成审计问题类型
            problem_type = self._extract_problem_type(content)
            
            # 构建标准化数据
            normalized_item = {
                "audit_statement": title,
                "problem_description": content,
                "problem_type": problem_type,
                "regulatory_qualification": self._extract_regulatory_qualification(content),
                "handling_principles": self._extract_handling_principles(content),
                "audit_recommendations": self._extract_audit_recommendations(content),
                "source": source,
                "publish_date": publish_date,
                "collected_at": datetime.now().isoformat()
            }
            
            return normalized_item
        except Exception as e:
            logger.error(f"数据标准化失败: {e}")
            return None

    def _extract_problem_type(self, content: str) -> str:
        """提取问题类型"""
        # 关键词映射
        keywords = {
            "财务问题": ["财务", "账目", "资金", "收支", "预算"],
            "合规问题": ["合规", "违法", "违规", "制度", "规定"],
            "管理问题": ["管理", "流程", "制度", "责任", "监督"],
            "质量问题": ["质量", "安全", "标准", "规范"],
            "效率问题": ["效率", "效益", "成本", "时间"],
            "廉政问题": ["廉政", "腐败", "受贿", "贪污"],
            "环境问题": ["环境", "污染", "生态", "资源"],
            "安全问题": ["安全", "事故", "隐患", "防护"],
            "信息问题": ["信息", "数据", "系统", "隐私"],
            "其他问题": []
        }
        
        # 匹配关键词
        for problem_type, type_keywords in keywords.items():
            if any(keyword in content for keyword in type_keywords):
                return problem_type
        
        return "其他问题"

    def _extract_regulatory_qualification(self, content: str) -> str:
        """提取法规定性"""
        # 简单实现，实际项目中可能需要更复杂的NLP处理
        return "根据相关法律法规"

    def _extract_handling_principles(self, content: str) -> str:
        """提取处理处罚原则"""
        # 简单实现，实际项目中可能需要更复杂的NLP处理
        return "按照相关规定处理"

    def _extract_audit_recommendations(self, content: str) -> str:
        """提取审计建议"""
        # 简单实现，实际项目中可能需要更复杂的NLP处理
        return "加强管理，完善制度"

    def _save_collected_data(self, data: List[Dict], data_type: str):
        """保存采集的数据"""
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            file_path = self.data_storage_path / f"{data_type}_{timestamp}.json"
            
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            
            logger.info(f"已保存{len(data)}条{data_type}数据到{file_path}")
        except Exception as e:
            logger.error(f"保存采集数据失败: {e}")

    def _update_model_with_data(self, data: List[Dict]):
        """使用采集的数据更新模型"""
        if not data:
            logger.warning("没有数据可用于更新模型")
            return
        
        try:
            # 准备训练数据
            issues = []
            for item in data:
                issue = {
                    "description": item.get("problem_description", ""),
                    "category": item.get("problem_type", "其他问题")
                }
                issues.append(issue)
            
            # 调用进化引擎训练模型
            result = evolution_engine.train_model_from_documents([], issues)
            
            if result.get("success"):
                logger.info("模型更新成功")
            else:
                logger.warning(f"模型更新失败: {result.get('message', '未知错误')}")
        except Exception as e:
            logger.error(f"更新模型失败: {e}")

    def _process_and_integrate_data(self):
        """处理和整合数据"""
        # 读取所有采集的数据文件
        data_files = list(self.data_storage_path.glob("*.json"))
        all_data = []
        
        for file_path in data_files:
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    all_data.extend(data)
            except Exception as e:
                logger.error(f"读取数据文件失败: {e}")
        
        # 去重
        unique_data = []
        seen_content = set()
        for item in all_data:
            content = item.get("problem_description", "")
            if content and content not in seen_content:
                seen_content.add(content)
                unique_data.append(item)
        
        logger.info(f"整合了{len(unique_data)}条唯一数据")

        # 更新知识库
        self._update_knowledge_base(unique_data)

    def _update_knowledge_base(self, data: List[Dict]):
        """更新知识库"""
        for item in data:
            # 添加到知识库
            rag_system.add_document(
                text=item.get("problem_description", ""),
                metadata={
                    "type": "case",
                    "title": item.get("audit_statement", ""),
                    "category": item.get("problem_type", "其他问题"),
                    "source": item.get("source", ""),
                    "publish_date": item.get("publish_date", "")
                }
            )

    def learn_from_documents(self, file_paths: List[str]) -> Dict[str, Any]:
        """从文档中学习"""
        logger.info(f"开始从{len(file_paths)}个文档中学习")
        
        try:
            # 解析文档
            parsed_data = self.document_parser.parse_files(file_paths)
            
            # 提取问题
            issues = self._extract_issues_from_parsed_data(parsed_data)
            
            # 训练模型
            result = evolution_engine.train_model_from_documents(file_paths, issues)
            
            # 更新知识库
            self._update_knowledge_from_parsed_data(parsed_data)
            
            logger.info("文档学习完成")
            
            return {
                "success": True,
                "message": "文档学习成功",
                "parsed_data": parsed_data,
                "issues_extracted": len(issues),
                "model_update": result
            }
        except Exception as e:
            logger.error(f"文档学习失败: {e}")
            return {
                "success": False,
                "message": str(e)
            }

    def learn_from_folder(self, folder_path: str) -> Dict[str, Any]:
        """从文件夹中学习"""
        logger.info(f"开始从文件夹{folder_path}中学习")
        
        try:
            # 扫描文件夹
            file_paths = []
            for root, dirs, files in os.walk(folder_path):
                for file in files:
                    file_ext = os.path.splitext(file)[1].lower()
                    if file_ext in [".docx", ".doc", ".xlsx", ".xls", ".pdf", ".txt", ".md"]:
                        file_paths.append(os.path.join(root, file))
            
            if not file_paths:
                return {
                    "success": False,
                    "message": "文件夹中没有可学习的文档"
                }
            
            # 从文档中学习
            return self.learn_from_documents(file_paths)
        except Exception as e:
            logger.error(f"文件夹学习失败: {e}")
            return {
                "success": False,
                "message": str(e)
            }

    def _extract_issues_from_parsed_data(self, parsed_data: Dict[str, Any]) -> List[Dict[str, Any]]:
        """从解析的数据中提取问题"""
        issues = []
        
        # 从文档中提取问题
        for doc in parsed_data.get("documents", []):
            text = doc.get("text", "")
            issues.extend(self._extract_issues_from_text(text))
        
        # 从文本中提取问题
        for text_item in parsed_data.get("texts", []):
            text = text_item.get("text", "")
            issues.extend(self._extract_issues_from_text(text))
        
        return issues

    def _extract_issues_from_text(self, text: str) -> List[Dict[str, Any]]:
        """从文本中提取问题"""
        issues = []
        
        # 简单的问题提取逻辑
        keywords = ["问题", "违规", "错误", "缺陷", "不足"]
        
        for keyword in keywords:
            if keyword in text:
                # 提取包含关键词的句子
                sentences = text.split("。")
                for sentence in sentences:
                    if keyword in sentence:
                        issues.append({
                            "description": sentence.strip(),
                            "category": self._extract_problem_type(sentence)
                        })
        
        return issues

    def _update_knowledge_from_parsed_data(self, parsed_data: Dict[str, Any]):
        """从解析的数据中更新知识库"""
        # 从文档中更新知识库
        for doc in parsed_data.get("documents", []):
            text = doc.get("text", "")
            rag_system.add_document(
                text=text,
                metadata={
                    "type": "document",
                    "file_path": doc.get("file_path", ""),
                    "paragraph_count": doc.get("paragraph_count", 0),
                    "table_count": doc.get("table_count", 0)
                }
            )

    def get_learning_status(self) -> Dict[str, Any]:
        """获取学习状态"""
        return {
            "is_running": self.is_running,
            "is_autonomous_learning": self.is_autonomous_learning,
            "last_collected": datetime.now().isoformat(),
            "data_storage_path": str(self.data_storage_path),
            "collected_files_count": len(list(self.data_storage_path.glob("*.json"))),
            "scheduled_tasks": [
                {
                    "name": "自主学习",
                    "schedule": "每2天的0:00-6:00"
                }
            ]
        }

    def get_learning_metrics(self) -> Dict[str, Any]:
        """获取学习指标"""
        # 统计数据
        data_files = list(self.data_storage_path.glob("*.json"))
        total_data = 0
        data_by_type = {}
        
        for file_path in data_files:
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    total_data += len(data)
                    
                    # 按类型统计
                    file_type = file_path.stem.split("_")[0]
                    if file_type not in data_by_type:
                        data_by_type[file_type] = 0
                    data_by_type[file_type] += len(data)
            except Exception:
                pass
        
        return {
            "total_learning_data": total_data,
            "data_by_type": data_by_type,
            "learning_files_count": len(data_files),
            "last_updated": datetime.now().isoformat()
        }


# 全局实例
enhanced_ai_learning = EnhancedAILearning()
