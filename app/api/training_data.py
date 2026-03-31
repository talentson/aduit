from fastapi import APIRouter, Depends, File, UploadFile, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import List, Optional, Dict, Any, AsyncGenerator
import os
import uuid
import tempfile
import asyncio
from datetime import datetime
from pathlib import Path

from app.services.document_parser_optimized import OptimizedDocumentParser, OCRProcessor
from app.core.logger import logger

from app.api.deps import get_current_active_user

router = APIRouter(

    dependencies=[Depends(get_current_active_user)]

)

# 上传目录
UPLOAD_DIR = Path(tempfile.gettempdir()) / "audit_training_uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

# 支持的文件格式
SUPPORTED_FORMATS = {
    "document": [".doc", ".docx", ".pdf", ".txt", ".md"],
    "image": [".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".gif", ".webp"]
}

# 文档解析器实例
document_parser = OptimizedDocumentParser(enable_ocr=True)


class UploadResult(BaseModel):
    """上传结果模型"""
    file_id: str
    file_name: str
    original_name: str
    file_type: str
    file_size: int
    status: str
    extracted_text: Optional[str] = None
    ocr_confidence: Optional[int] = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = {}


class BatchUploadResponse(BaseModel):
    """批量上传响应模型"""
    total_files: int
    success_count: int
    failed_count: int
    results: List[UploadResult]
    processing_time: float


class FolderScanRequest(BaseModel):
    """文件夹扫描请求模型"""
    folder_path: str
    recursive: bool = True
    include_patterns: Optional[List[str]] = None
    exclude_patterns: Optional[List[str]] = None


class FolderScanResponse(BaseModel):
    """文件夹扫描响应模型"""
    folder_path: str
    total_files: int
    supported_files: int
    unsupported_files: int
    files: List[Dict[str, Any]]
    processing_time: float


class FolderImportResponse(BaseModel):
    """文件夹导入响应模型"""
    folder_path: str
    total_files: int
    success_count: int
    failed_count: int
    results: List[UploadResult]
    processing_time: float


@router.post("/upload", response_model=UploadResult)
async def upload_training_file(file: UploadFile = File(...)):
    """上传单个训练数据文件"""
    try:
        # 验证文件格式
        file_ext = Path(file.filename).suffix.lower()
        if not any(file_ext in formats for formats in SUPPORTED_FORMATS.values()):
            raise HTTPException(
                status_code=400, 
                detail=f"不支持的文件格式: {file_ext}。支持的格式: {', '.join([ext for formats in SUPPORTED_FORMATS.values() for ext in formats])}"
            )
        
        # 生成唯一文件名
        file_id = str(uuid.uuid4())
        file_path = UPLOAD_DIR / f"{file_id}_{file.filename}"
        
        # 保存文件
        content = await file.read()
        file_size = len(content)
        
        # 检查文件大小（限制为100MB）
        if file_size > 100 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="文件大小超过限制（100MB）")
        
        with open(file_path, "wb") as f:
            f.write(content)
        
        # 处理文件
        result = await process_training_file(str(file_path), file_id, file.filename, file_size)
        
        # 清理临时文件
        try:
            os.remove(file_path)
        except OSError:
            pass
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"文件上传失败: {e}")
        raise HTTPException(status_code=500, detail=f"文件处理失败: {str(e)}")


@router.post("/upload/batch", response_model=BatchUploadResponse)
async def batch_upload_training_files(files: List[UploadFile] = File(...)):
    """批量上传训练数据文件"""
    import time
    start_time = time.time()
    
    results = []
    success_count = 0
    failed_count = 0
    
    for file in files:
        try:
            # 验证文件格式
            file_ext = Path(file.filename).suffix.lower()
            if not any(file_ext in formats for formats in SUPPORTED_FORMATS.values()):
                result = UploadResult(
                    file_id=str(uuid.uuid4()),
                    file_name=file.filename,
                    original_name=file.filename,
                    file_type=file_ext,
                    file_size=0,
                    status="failed",
                    error=f"不支持的文件格式: {file_ext}"
                )
                failed_count += 1
            else:
                # 生成唯一文件名
                file_id = str(uuid.uuid4())
                file_path = UPLOAD_DIR / f"{file_id}_{file.filename}"
                
                # 保存文件
                content = await file.read()
                file_size = len(content)
                
                # 检查文件大小（限制为100MB）
                if file_size > 100 * 1024 * 1024:
                    result = UploadResult(
                        file_id=file_id,
                        file_name=file.filename,
                        original_name=file.filename,
                        file_type=file_ext,
                        file_size=file_size,
                        status="failed",
                        error="文件大小超过限制（100MB）"
                    )
                    failed_count += 1
                else:
                    with open(file_path, "wb") as f:
                        f.write(content)
                    
                    # 处理文件
                    result = await process_training_file(str(file_path), file_id, file.filename, file_size)
                    
                    # 清理临时文件
                    try:
                        os.remove(file_path)
                    except OSError:
                        pass
                    
                    if result.status == "success":
                        success_count += 1
                    else:
                        failed_count += 1
            
            results.append(result)
            
        except Exception as e:
            logger.error(f"文件处理失败: {e}")
            result = UploadResult(
                file_id=str(uuid.uuid4()),
                file_name=file.filename,
                original_name=file.filename,
                file_type=Path(file.filename).suffix.lower(),
                file_size=0,
                status="failed",
                error=str(e)
            )
            results.append(result)
            failed_count += 1
    
    processing_time = round(time.time() - start_time, 2)
    
    return BatchUploadResponse(
        total_files=len(files),
        success_count=success_count,
        failed_count=failed_count,
        results=results,
        processing_time=processing_time
    )


async def process_training_file(file_path: str, file_id: str, original_name: str, file_size: int) -> UploadResult:
    """处理训练数据文件"""
    try:
        file_ext = Path(file_path).suffix.lower()
        
        # 解析文件
        parser_result = document_parser.parse_files([file_path])
        
        # 提取文本内容
        extracted_text = ""
        ocr_confidence = None
        
        # 从解析结果中提取文本
        if parser_result.get("texts"):
            for text_item in parser_result["texts"]:
                if isinstance(text_item.get("text"), str):
                    extracted_text += text_item["text"] + "\n"
        
        # 从OCR结果中提取信息
        if parser_result.get("ocr_results"):
            for ocr_result in parser_result["ocr_results"]:
                if ocr_result.get("success") and ocr_result.get("text"):
                    extracted_text += ocr_result["text"] + "\n"
                # 这里可以添加OCR置信度的提取逻辑
        
        # 生成元数据
        metadata = {
            "file_extension": file_ext,
            "processing_date": datetime.now().isoformat(),
            "parser_stats": parser_result.get("stats", {}),
            "has_ocr": len(parser_result.get("ocr_results", [])) > 0,
            "text_length": len(extracted_text)
        }
        
        # 检查是否有错误
        if parser_result.get("errors"):
            error_message = "; ".join([err.get("error", "Unknown error") for err in parser_result["errors"]])
            return UploadResult(
                file_id=file_id,
                file_name=Path(file_path).name,
                original_name=original_name,
                file_type=file_ext,
                file_size=file_size,
                status="partial",
                extracted_text=extracted_text if extracted_text else None,
                ocr_confidence=ocr_confidence,
                error=error_message,
                metadata=metadata
            )
        
        return UploadResult(
            file_id=file_id,
            file_name=Path(file_path).name,
            original_name=original_name,
            file_type=file_ext,
            file_size=file_size,
            status="success",
            extracted_text=extracted_text if extracted_text else None,
            ocr_confidence=ocr_confidence,
            metadata=metadata
        )
        
    except Exception as e:
        logger.error(f"处理文件失败: {e}")
        return UploadResult(
            file_id=file_id,
            file_name=Path(file_path).name,
            original_name=original_name,
            file_type=Path(file_path).suffix.lower(),
            file_size=file_size,
            status="failed",
            error=str(e),
            metadata={}
        )


@router.get("/formats")
async def get_supported_formats():
    """获取支持的文件格式"""
    return {
        "supported_formats": SUPPORTED_FORMATS,
        "max_file_size": "100MB",
        "ocr_support": document_parser.ocr_processor.is_available() if document_parser.ocr_processor else False
    }


@router.post("/process-url")
async def process_url_document(url: str):
    """处理URL文档（可选功能）"""
    try:
        import requests
        from io import BytesIO
        
        # 下载文档
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        
        # 生成文件名
        file_name = Path(url).name or f"downloaded_{uuid.uuid4()}"
        file_ext = Path(file_name).suffix.lower()
        
        # 验证文件格式
        if not any(file_ext in formats for formats in SUPPORTED_FORMATS.values()):
            raise HTTPException(
                status_code=400, 
                detail=f"不支持的文件格式: {file_ext}"
            )
        
        # 保存到临时文件
        file_id = str(uuid.uuid4())
        file_path = UPLOAD_DIR / f"{file_id}_{file_name}"
        
        with open(file_path, "wb") as f:
            f.write(response.content)
        
        file_size = os.path.getsize(file_path)
        
        # 处理文件
        result = await process_training_file(str(file_path), file_id, file_name, file_size)
        
        # 清理临时文件
        try:
            os.remove(file_path)
        except OSError:
            pass
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"处理URL文档失败: {e}")
        raise HTTPException(status_code=500, detail=f"处理URL文档失败: {str(e)}")


@router.post("/scan-folder", response_model=FolderScanResponse)
async def scan_folder(request: FolderScanRequest):
    """扫描文件夹并返回文件列表"""
    import time
    start_time = time.time()
    
    folder_path = request.folder_path
    recursive = request.recursive
    include_patterns = request.include_patterns
    exclude_patterns = request.exclude_patterns
    
    # 验证文件夹路径
    if not os.path.exists(folder_path):
        raise HTTPException(status_code=400, detail=f"文件夹路径不存在: {folder_path}")
    
    if not os.path.isdir(folder_path):
        raise HTTPException(status_code=400, detail=f"指定路径不是文件夹: {folder_path}")
    
    files = []
    total_files = 0
    supported_files = 0
    unsupported_files = 0
    
    try:
        # 遍历文件夹
        if recursive:
            for root, _, filenames in os.walk(folder_path):
                for filename in filenames:
                    file_path = os.path.join(root, filename)
                    total_files += 1
                    
                    # 检查文件格式
                    file_ext = Path(file_path).suffix.lower()
                    is_supported = any(file_ext in formats for formats in SUPPORTED_FORMATS.values())
                    
                    if is_supported:
                        supported_files += 1
                    else:
                        unsupported_files += 1
                    
                    # 检查包含和排除模式
                    if include_patterns:
                        if not any(pattern in filename for pattern in include_patterns):
                            continue
                    
                    if exclude_patterns:
                        if any(pattern in filename for pattern in exclude_patterns):
                            continue
                    
                    file_size = os.path.getsize(file_path)
                    files.append({
                        "file_path": file_path,
                        "file_name": filename,
                        "file_extension": file_ext,
                        "file_size": file_size,
                        "is_supported": is_supported,
                        "relative_path": os.path.relpath(file_path, folder_path)
                    })
        else:
            # 只扫描当前文件夹
            for filename in os.listdir(folder_path):
                file_path = os.path.join(folder_path, filename)
                if os.path.isfile(file_path):
                    total_files += 1
                    
                    # 检查文件格式
                    file_ext = Path(file_path).suffix.lower()
                    is_supported = any(file_ext in formats for formats in SUPPORTED_FORMATS.values())
                    
                    if is_supported:
                        supported_files += 1
                    else:
                        unsupported_files += 1
                    
                    # 检查包含和排除模式
                    if include_patterns:
                        if not any(pattern in filename for pattern in include_patterns):
                            continue
                    
                    if exclude_patterns:
                        if any(pattern in filename for pattern in exclude_patterns):
                            continue
                    
                    file_size = os.path.getsize(file_path)
                    files.append({
                        "file_path": file_path,
                        "file_name": filename,
                        "file_extension": file_ext,
                        "file_size": file_size,
                        "is_supported": is_supported,
                        "relative_path": filename
                    })
        
        processing_time = round(time.time() - start_time, 2)
        
        return FolderScanResponse(
            folder_path=folder_path,
            total_files=total_files,
            supported_files=supported_files,
            unsupported_files=unsupported_files,
            files=files,
            processing_time=processing_time
        )
        
    except Exception as e:
        logger.error(f"扫描文件夹失败: {e}")
        raise HTTPException(status_code=500, detail=f"扫描文件夹失败: {str(e)}")


@router.post("/import-folder", response_model=FolderImportResponse)
async def import_folder(request: FolderScanRequest):
    """导入文件夹内的所有支持的文件"""
    import time
    start_time = time.time()
    
    folder_path = request.folder_path
    recursive = request.recursive
    include_patterns = request.include_patterns
    exclude_patterns = request.exclude_patterns
    
    # 验证文件夹路径
    if not os.path.exists(folder_path):
        raise HTTPException(status_code=400, detail=f"文件夹路径不存在: {folder_path}")
    
    if not os.path.isdir(folder_path):
        raise HTTPException(status_code=400, detail=f"指定路径不是文件夹: {folder_path}")
    
    results = []
    total_files = 0
    success_count = 0
    failed_count = 0
    
    try:
        # 收集所有支持的文件
        supported_files = []
        
        if recursive:
            for root, _, filenames in os.walk(folder_path):
                for filename in filenames:
                    file_path = os.path.join(root, filename)
                    file_ext = Path(file_path).suffix.lower()
                    
                    # 检查文件格式
                    if any(file_ext in formats for formats in SUPPORTED_FORMATS.values()):
                        # 检查包含和排除模式
                        if include_patterns:
                            if not any(pattern in filename for pattern in include_patterns):
                                continue
                        
                        if exclude_patterns:
                            if any(pattern in filename for pattern in exclude_patterns):
                                continue
                        
                        supported_files.append(file_path)
        else:
            # 只扫描当前文件夹
            for filename in os.listdir(folder_path):
                file_path = os.path.join(folder_path, filename)
                if os.path.isfile(file_path):
                    file_ext = Path(file_path).suffix.lower()
                    
                    # 检查文件格式
                    if any(file_ext in formats for formats in SUPPORTED_FORMATS.values()):
                        # 检查包含和排除模式
                        if include_patterns:
                            if not any(pattern in filename for pattern in include_patterns):
                                continue
                        
                        if exclude_patterns:
                            if any(pattern in filename for pattern in exclude_patterns):
                                continue
                        
                        supported_files.append(file_path)
        
        total_files = len(supported_files)
        
        # 处理所有支持的文件
        for file_path in supported_files:
            try:
                # 生成唯一文件名
                file_id = str(uuid.uuid4())
                original_name = os.path.basename(file_path)
                file_size = os.path.getsize(file_path)
                
                # 检查文件大小（限制为100MB）
                if file_size > 100 * 1024 * 1024:
                    result = UploadResult(
                        file_id=file_id,
                        file_name=original_name,
                        original_name=original_name,
                        file_type=Path(file_path).suffix.lower(),
                        file_size=file_size,
                        status="failed",
                        error="文件大小超过限制（100MB）"
                    )
                    failed_count += 1
                else:
                    # 处理文件
                    result = await process_training_file(str(file_path), file_id, original_name, file_size)
                    
                    if result.status == "success":
                        success_count += 1
                    else:
                        failed_count += 1
                
                results.append(result)
                
            except Exception as e:
                logger.error(f"处理文件失败 {file_path}: {e}")
                result = UploadResult(
                    file_id=str(uuid.uuid4()),
                    file_name=os.path.basename(file_path),
                    original_name=os.path.basename(file_path),
                    file_type=Path(file_path).suffix.lower(),
                    file_size=0,
                    status="failed",
                    error=str(e)
                )
                results.append(result)
                failed_count += 1
        
        processing_time = round(time.time() - start_time, 2)
        
        return FolderImportResponse(
            folder_path=folder_path,
            total_files=total_files,
            success_count=success_count,
            failed_count=failed_count,
            results=results,
            processing_time=processing_time
        )
        
    except Exception as e:
        logger.error(f"导入文件夹失败: {e}")
        raise HTTPException(status_code=500, detail=f"导入文件夹失败: {str(e)}")


@router.post("/import-folder/stream")
async def import_folder_stream(request: FolderScanRequest):
    """流式导入文件夹内的文件，提供实时进度反馈"""
    folder_path = request.folder_path
    recursive = request.recursive
    include_patterns = request.include_patterns
    exclude_patterns = request.exclude_patterns
    
    # 验证文件夹路径
    if not os.path.exists(folder_path):
        raise HTTPException(status_code=400, detail=f"文件夹路径不存在: {folder_path}")
    
    if not os.path.isdir(folder_path):
        raise HTTPException(status_code=400, detail=f"指定路径不是文件夹: {folder_path}")
    
    try:
        # 收集所有支持的文件
        supported_files = []
        
        if recursive:
            for root, _, filenames in os.walk(folder_path):
                for filename in filenames:
                    file_path = os.path.join(root, filename)
                    file_ext = Path(file_path).suffix.lower()
                    
                    # 检查文件格式
                    if any(file_ext in formats for formats in SUPPORTED_FORMATS.values()):
                        # 检查包含和排除模式
                        if include_patterns:
                            if not any(pattern in filename for pattern in include_patterns):
                                continue
                        
                        if exclude_patterns:
                            if any(pattern in filename for pattern in exclude_patterns):
                                continue
                        
                        supported_files.append(file_path)
        else:
            # 只扫描当前文件夹
            for filename in os.listdir(folder_path):
                file_path = os.path.join(folder_path, filename)
                if os.path.isfile(file_path):
                    file_ext = Path(file_path).suffix.lower()
                    
                    # 检查文件格式
                    if any(file_ext in formats for formats in SUPPORTED_FORMATS.values()):
                        # 检查包含和排除模式
                        if include_patterns:
                            if not any(pattern in filename for pattern in include_patterns):
                                continue
                        
                        if exclude_patterns:
                            if any(pattern in filename for pattern in exclude_patterns):
                                continue
                        
                        supported_files.append(file_path)
        
        total_files = len(supported_files)
        processed_files = 0
        success_count = 0
        failed_count = 0
        
        # 发送初始信息
        yield {"type": "info", "message": f"开始导入文件夹: {folder_path}"}
        yield {"type": "info", "message": f"发现 {total_files} 个支持的文件"}
        
        # 处理所有支持的文件
        for file_path in supported_files:
            processed_files += 1
            progress = (processed_files / total_files) * 100
            
            try:
                # 生成唯一文件名
                file_id = str(uuid.uuid4())
                original_name = os.path.basename(file_path)
                file_size = os.path.getsize(file_path)
                
                # 发送进度信息
                yield {
                    "type": "progress",
                    "current": processed_files,
                    "total": total_files,
                    "percent": round(progress, 1),
                    "message": f"处理文件: {original_name}"
                }
                
                # 检查文件大小（限制为100MB）
                if file_size > 100 * 1024 * 1024:
                    result = UploadResult(
                        file_id=file_id,
                        file_name=original_name,
                        original_name=original_name,
                        file_type=Path(file_path).suffix.lower(),
                        file_size=file_size,
                        status="failed",
                        error="文件大小超过限制（100MB）"
                    )
                    failed_count += 1
                else:
                    # 处理文件
                    result = await process_training_file(str(file_path), file_id, original_name, file_size)
                    
                    if result.status == "success":
                        success_count += 1
                    else:
                        failed_count += 1
                
                # 发送处理结果
                yield {
                    "type": "result",
                    "file_name": original_name,
                    "status": result.status,
                    "error": result.error
                }
                
            except Exception as e:
                logger.error(f"处理文件失败 {file_path}: {e}")
                failed_count += 1
                
                # 发送错误信息
                yield {
                    "type": "error",
                    "file_name": os.path.basename(file_path),
                    "error": str(e)
                }
            
            # 短暂休眠，避免阻塞
            await asyncio.sleep(0.01)
        
        # 发送完成信息
        yield {
            "type": "complete",
            "total_files": total_files,
            "success_count": success_count,
            "failed_count": failed_count,
            "message": f"文件夹导入完成，成功: {success_count}, 失败: {failed_count}"
        }
        
    except Exception as e:
        logger.error(f"流式导入文件夹失败: {e}")
        yield {"type": "error", "message": f"导入失败: {str(e)}"}
