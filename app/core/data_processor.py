"""
分阶段数据处理流程
支持数据的预处理、处理、后处理和结果整合
"""

import asyncio
from typing import Any, Dict, List, Callable, Optional
from app.core.logger import logger


class ProcessingStage:
    """处理阶段基类"""
    
    def __init__(self, name: str):
        self.name = name
    
    async def process(self, data: Any) -> Any:
        """处理数据"""
        raise NotImplementedError


class DataProcessor:
    """分阶段数据处理器"""
    
    def __init__(self):
        self.stages: List[ProcessingStage] = []
    
    def add_stage(self, stage: ProcessingStage):
        """添加处理阶段"""
        self.stages.append(stage)
    
    async def process(self, data: Any) -> Any:
        """
        执行分阶段处理
        
        Args:
            data: 输入数据
        
        Returns:
            处理结果
        """
        current_data = data
        
        for stage in self.stages:
            try:
                logger.info(f"开始执行阶段: {stage.name}")
                current_data = await stage.process(current_data)
                logger.info(f"完成执行阶段: {stage.name}")
            except Exception as e:
                logger.error(f"阶段 {stage.name} 执行失败: {str(e)}")
                raise
        
        return current_data
    
    def clear_stages(self):
        """清空处理阶段"""
        self.stages.clear()
    
    def get_stage_count(self) -> int:
        """获取阶段数量"""
        return len(self.stages)


class DocumentProcessingPipeline:
    """文档处理管道"""
    
    def __init__(self):
        self.processor = DataProcessor()
    
    def build_pipeline(self):
        """构建文档处理管道"""
        # 添加预处理阶段
        self.processor.add_stage(DocumentPreprocessingStage())
        # 添加处理阶段
        self.processor.add_stage(DocumentAnalysisStage())
        # 添加后处理阶段
        self.processor.add_stage(DocumentPostprocessingStage())
        # 添加结果整合阶段
        self.processor.add_stage(ResultIntegrationStage())
    
    async def process(self, documents: List[str]) -> Dict[str, Any]:
        """
        处理文档列表
        
        Args:
            documents: 文档路径列表
        
        Returns:
            处理结果
        """
        return await self.processor.process(documents)


class DocumentPreprocessingStage(ProcessingStage):
    """文档预处理阶段"""
    
    def __init__(self):
        super().__init__("文档预处理")
    
    async def process(self, data: List[str]) -> Dict[str, Any]:
        """
        预处理文档
        
        Args:
            data: 文档路径列表
        
        Returns:
            预处理结果
        """
        from app.services.document_parser import DocumentParser
        
        parser = DocumentParser()
        preprocessed_docs = []
        
        for doc_path in data:
            try:
                parsed = parser.parse(doc_path)
                preprocessed_docs.append({
                    "path": doc_path,
                    "content": parsed.get("content", ""),
                    "metadata": parsed.get("metadata", {}),
                    "chunks": parsed.get("chunks", []),
                    "tables": parsed.get("tables", [])
                })
            except Exception as e:
                logger.error(f"预处理文档 {doc_path} 失败: {str(e)}")
                preprocessed_docs.append({
                    "path": doc_path,
                    "error": str(e)
                })
        
        return {
            "preprocessed_docs": preprocessed_docs,
            "total_docs": len(data),
            "valid_docs": len([d for d in preprocessed_docs if "error" not in d])
        }


class DocumentAnalysisStage(ProcessingStage):
    """文档分析阶段"""
    
    def __init__(self):
        super().__init__("文档分析")
    
    async def process(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        分析文档
        
        Args:
            data: 预处理结果
        
        Returns:
            分析结果
        """
        preprocessed_docs = data.get("preprocessed_docs", [])
        analyzed_docs = []
        
        for doc in preprocessed_docs:
            if "error" in doc:
                analyzed_docs.append(doc)
                continue
            
            try:
                # 简单的分析逻辑
                analysis = {
                    "word_count": len(doc.get("content", "").split()),
                    "chunk_count": len(doc.get("chunks", [])),
                    "table_count": len(doc.get("tables", [])),
                    "has_tables": len(doc.get("tables", [])) > 0
                }
                
                doc["analysis"] = analysis
                analyzed_docs.append(doc)
            except Exception as e:
                logger.error(f"分析文档 {doc.get('path')} 失败: {str(e)}")
                doc["error"] = str(e)
                analyzed_docs.append(doc)
        
        data["analyzed_docs"] = analyzed_docs
        return data


class DocumentPostprocessingStage(ProcessingStage):
    """文档后处理阶段"""
    
    def __init__(self):
        super().__init__("文档后处理")
    
    async def process(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        后处理文档
        
        Args:
            data: 分析结果
        
        Returns:
            后处理结果
        """
        analyzed_docs = data.get("analyzed_docs", [])
        postprocessed_docs = []
        
        for doc in analyzed_docs:
            if "error" in doc:
                postprocessed_docs.append(doc)
                continue
            
            try:
                # 简单的后处理逻辑
                postprocessing = {
                    "processed_at": asyncio.get_event_loop().time(),
                    "status": "processed"
                }
                
                doc["postprocessing"] = postprocessing
                postprocessed_docs.append(doc)
            except Exception as e:
                logger.error(f"后处理文档 {doc.get('path')} 失败: {str(e)}")
                doc["error"] = str(e)
                postprocessed_docs.append(doc)
        
        data["postprocessed_docs"] = postprocessed_docs
        return data


class ResultIntegrationStage(ProcessingStage):
    """结果整合阶段"""
    
    def __init__(self):
        super().__init__("结果整合")
    
    async def process(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        整合处理结果
        
        Args:
            data: 后处理结果
        
        Returns:
            整合结果
        """
        postprocessed_docs = data.get("postprocessed_docs", [])
        
        # 统计信息
        stats = {
            "total": len(postprocessed_docs),
            "success": len([d for d in postprocessed_docs if "error" not in d]),
            "failed": len([d for d in postprocessed_docs if "error" in d]),
            "with_tables": len([d for d in postprocessed_docs if not "error" in d and d.get("analysis", {}).get("has_tables", False)])
        }
        
        # 生成报告
        report = {
            "summary": stats,
            "documents": postprocessed_docs,
            "processed_at": asyncio.get_event_loop().time()
        }
        
        return report


class BatchDataProcessor:
    """批量数据处理器"""
    
    def __init__(self, batch_size: int = 10):
        self.batch_size = batch_size
    
    async def process_batch(self, items: List[Any], process_func: Callable) -> List[Any]:
        """
        批量处理数据
        
        Args:
            items: 待处理项目列表
            process_func: 处理函数
        
        Returns:
            处理结果列表
        """
        results = []
        
        # 分批处理
        for i in range(0, len(items), self.batch_size):
            batch = items[i:i + self.batch_size]
            logger.info(f"处理批次: {i//self.batch_size + 1}/{(len(items) + self.batch_size - 1)//self.batch_size}")
            
            # 并行处理批次内的项目
            tasks = []
            for item in batch:
                task = asyncio.create_task(process_func(item))
                tasks.append(task)
            
            batch_results = await asyncio.gather(*tasks, return_exceptions=True)
            
            # 处理结果
            for item, result in zip(batch, batch_results):
                if isinstance(result, Exception):
                    results.append({"item": item, "error": str(result)})
                else:
                    results.append({"item": item, "result": result})
        
        return results


# 全局数据处理器实例
data_processor = DataProcessor()
document_pipeline = DocumentProcessingPipeline()
document_pipeline.build_pipeline()
batch_processor = BatchDataProcessor()
