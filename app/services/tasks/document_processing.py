"""
文档处理任务
"""

import concurrent.futures
from celery import shared_task
from app.services.document_parser import DocumentParser
from app.core.logger import logger


@shared_task(name="process_document")
def process_document(file_path: str):
    """
    处理文档
    
    Args:
        file_path: 文件路径
    
    Returns:
        处理结果
    """
    try:
        logger.info(f"开始处理文档: {file_path}")
        parser = DocumentParser()
        result = parser.parse(file_path)
        logger.info(f"文档处理完成: {file_path}")
        return result
    except Exception as e:
        logger.error(f"文档处理失败: {str(e)}")
        raise


@shared_task(name="batch_process_documents")
def batch_process_documents(file_paths: list, max_workers: int = 4):
    """
    批量处理文档（并行）
    
    Args:
        file_paths: 文件路径列表
        max_workers: 最大并行工作数
    
    Returns:
        处理结果列表
    """
    results = []
    try:
        logger.info(f"开始批量处理文档: {len(file_paths)}个文件，最大并行数: {max_workers}")
        parser = DocumentParser()
        
        # 使用线程池并行处理
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            # 提交所有任务
            future_to_file = {executor.submit(parser.parse, file_path): file_path for file_path in file_paths}
            
            # 收集结果
            for future in concurrent.futures.as_completed(future_to_file):
                file_path = future_to_file[future]
                try:
                    result = future.result()
                    result["file_path"] = file_path
                    results.append(result)
                except Exception as e:
                    logger.error(f"处理文件 {file_path} 失败: {str(e)}")
                    results.append({"error": str(e), "file_path": file_path})
        
        logger.info(f"批量文档处理完成，成功: {len([r for r in results if 'error' not in r])}, 失败: {len([r for r in results if 'error' in r])}")
        return results
    except Exception as e:
        logger.error(f"批量文档处理失败: {str(e)}")
        raise


@shared_task(name="process_document_directory")
def process_document_directory(directory: str, max_workers: int = 4):
    """
    处理目录下的所有文档
    
    Args:
        directory: 目录路径
        max_workers: 最大并行工作数
    
    Returns:
        处理结果
    """
    try:
        logger.info(f"开始处理目录: {directory}")
        parser = DocumentParser()
        
        # 首先获取所有支持的文件
        import os
        from pathlib import Path
        
        file_paths = []
        for root, dirs, files in os.walk(directory):
            for file in files:
                ext = Path(file).suffix.lower()
                if ext in parser.SUPPORTED_FORMATS:
                    file_paths.append(os.path.join(root, file))
        
        logger.info(f"找到 {len(file_paths)} 个支持的文件")
        
        # 并行处理
        results = batch_process_documents(file_paths, max_workers)
        
        logger.info(f"目录处理完成: {directory}")
        return {
            "directory": directory,
            "total_files": len(file_paths),
            "results": results
        }
    except Exception as e:
        logger.error(f"目录处理失败: {str(e)}")
        raise
