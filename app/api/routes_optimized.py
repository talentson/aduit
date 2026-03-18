from fastapi import APIRouter, UploadFile, File, Form, BackgroundTasks
from fastapi.responses import JSONResponse, HTMLResponse
from typing import List, Optional, Dict, Any
import os
from pathlib import Path
import asyncio
import time

from app.services.document_parser_optimized import OptimizedDocumentParser, create_parser
from app.services.audit_analyzer_optimized import OptimizedAuditAnalyzer, create_analyzer
from app.services.report_generator import ReportGenerator
from app.services.llm_service import llm_manager
from app.services.vector_model import vector_store_manager
from app.services.rerank_model import rerank_manager
from app.services.document_generator import document_manager
from app.schemas.audit import AuditReportResponse

router = APIRouter()

UPLOAD_DIR = Path(__file__).resolve().parent.parent.parent / "uploads"
OUTPUT_DIR = Path(__file__).resolve().parent.parent.parent / "outputs"

UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

parser = create_parser(enable_ocr=True)
analyzer = create_analyzer(max_workers=4)

progress_store = {}
upload_progress = {}

@router.post("/upload/start")
async def start_upload():
    """开始上传，获取上传任务ID"""
    import time
    task_id = f"upload_{int(time.time())}_{os.urandom(8).hex()}"
    upload_progress[task_id] = {
        "status": "pending",
        "progress": 0,
        "total_files": 0,
        "current_file": 0,
        "current_file_name": "",
        "current_file_progress": 0
    }
    return {"success": True, "task_id": task_id}

@router.post("/upload")
async def upload_files(
    files: List[UploadFile] = File(...),
    task_id: str = Form(None)
):
    """上传审计资料（支持图片）"""
    try:
        if len(files) > 50:
            return {"success": False, "error": "最多支持上传50个文件"}
        
        if task_id and task_id in upload_progress:
            upload_progress[task_id].update({
                "status": "uploading",
                "total_files": len(files),
                "current_file": 0
            })
        
        saved_files = []
        max_file_size = 1024 * 1024 * 1024  # 1GB
        
        for i, file in enumerate(files):
            if task_id and task_id in upload_progress:
                upload_progress[task_id].update({
                    "current_file": i + 1,
                    "current_file_name": file.filename,
                    "current_file_progress": 0
                })
            
            file_path = UPLOAD_DIR / file.filename
            # 使用流式上传，避免内存溢出
            file_size = 0
            total_size = None
            
            # 尝试获取文件大小
            if hasattr(file.file, 'seek') and hasattr(file.file, 'tell'):
                try:
                    file.file.seek(0, 2)  # 移动到文件末尾
                    total_size = file.file.tell()
                    file.file.seek(0)  # 移回文件开头
                    
                    # 检查文件大小是否超过限制
                    if total_size > max_file_size:
                        if task_id and task_id in upload_progress:
                            upload_progress[task_id].update({
                                "status": "error",
                                "error": f"文件 {file.filename} 超过大小限制（1GB）"
                            })
                        return {"success": False, "error": f"文件 {file.filename} 超过大小限制（1GB）"}
                except:
                    pass
            
            try:
                with open(file_path, "wb") as f:
                    while chunk := await file.read(1024 * 1024):  # 1MB chunks
                        file_size += len(chunk)
                        
                        # 检查文件大小是否超过限制
                        if file_size > max_file_size:
                            f.close()
                            os.remove(file_path)
                            if task_id and task_id in upload_progress:
                                upload_progress[task_id].update({
                                    "status": "error",
                                    "error": f"文件 {file.filename} 超过大小限制（1GB）"
                                })
                            return {"success": False, "error": f"文件 {file.filename} 超过大小限制（1GB）"}
                        
                        f.write(chunk)
                        
                        # 更新上传进度
                        if task_id and task_id in upload_progress and total_size:
                            current_progress = min(100, int(file_size / total_size * 100))
                            upload_progress[task_id]["current_file_progress"] = current_progress
                            overall_progress = min(100, int((i + current_progress/100) / len(files) * 100))
                            upload_progress[task_id]["progress"] = overall_progress
            except Exception as e:
                # 清理上传失败的文件
                if os.path.exists(file_path):
                    try:
                        os.remove(file_path)
                    except:
                        pass
                if task_id and task_id in upload_progress:
                    upload_progress[task_id].update({
                        "status": "error",
                        "error": f"上传文件 {file.filename} 失败: {str(e)}"
                    })
                return {"success": False, "error": f"上传文件 {file.filename} 失败: {str(e)}"}
            
            saved_files.append({
                "filename": file.filename, 
                "path": str(file_path),
                "size": file_size
            })
        
        if task_id and task_id in upload_progress:
            upload_progress[task_id].update({
                "status": "completed",
                "progress": 100
            })
        
        return {"success": True, "message": "上传成功", "files": saved_files, "total": len(saved_files)}
    except Exception as e:
        if task_id and task_id in upload_progress:
            upload_progress[task_id].update({
                "status": "error",
                "error": f"上传失败: {str(e)}"
            })
        return {"success": False, "error": f"上传失败: {str(e)}"}

@router.get("/upload/progress/{task_id}")
async def get_upload_progress(task_id: str):
    """获取上传进度"""
    if task_id not in upload_progress:
        return {"success": False, "error": "任务不存在"}
    return {"success": True, "progress": upload_progress[task_id]}

# 断点续传相关功能
chunk_uploads = {}

@router.post("/upload/chunk/init")
async def init_chunk_upload(
    filename: str = Form(...),
    total_size: int = Form(...),
    chunk_size: int = Form(...)
):
    """初始化分块上传"""
    import time
    upload_id = f"chunk_{int(time.time())}_{os.urandom(8).hex()}"
    
    # 计算总块数
    total_chunks = (total_size + chunk_size - 1) // chunk_size
    
    chunk_uploads[upload_id] = {
        "filename": filename,
        "total_size": total_size,
        "chunk_size": chunk_size,
        "total_chunks": total_chunks,
        "uploaded_chunks": set(),
        "status": "initiated",
        "temp_dir": str(UPLOAD_DIR / f"temp_{upload_id}")
    }
    
    # 创建临时目录
    temp_dir = Path(chunk_uploads[upload_id]["temp_dir"])
    temp_dir.mkdir(exist_ok=True, parents=True)
    
    return {
        "success": True,
        "upload_id": upload_id,
        "total_chunks": total_chunks,
        "chunk_size": chunk_size
    }

@router.post("/upload/chunk")
async def upload_chunk(
    upload_id: str = Form(...),
    chunk_index: int = Form(...),
    file: UploadFile = File(...)
):
    """上传文件块"""
    if upload_id not in chunk_uploads:
        return {"success": False, "error": "上传任务不存在"}
    
    upload_info = chunk_uploads[upload_id]
    temp_dir = Path(upload_info["temp_dir"])
    chunk_path = temp_dir / f"chunk_{chunk_index}"
    
    try:
        # 保存文件块
        with open(chunk_path, "wb") as f:
            content = await file.read()
            f.write(content)
        
        # 记录已上传的块
        upload_info["uploaded_chunks"].add(chunk_index)
        upload_info["status"] = "uploading"
        
        # 计算上传进度
        progress = len(upload_info["uploaded_chunks"]) / upload_info["total_chunks"] * 100
        
        return {
            "success": True,
            "chunk_index": chunk_index,
            "progress": round(progress, 2),
            "uploaded_chunks": len(upload_info["uploaded_chunks"]),
            "total_chunks": upload_info["total_chunks"]
        }
    except Exception as e:
        return {"success": False, "error": str(e)}

@router.post("/upload/chunk/merge")
async def merge_chunks(upload_id: str = Form(...)):
    """合并文件块"""
    if upload_id not in chunk_uploads:
        return {"success": False, "error": "上传任务不存在"}
    
    upload_info = chunk_uploads[upload_id]
    
    # 检查是否所有块都已上传
    if len(upload_info["uploaded_chunks"]) != upload_info["total_chunks"]:
        return {
            "success": False, 
            "error": "部分文件块未上传",
            "uploaded_chunks": len(upload_info["uploaded_chunks"]),
            "total_chunks": upload_info["total_chunks"]
        }
    
    try:
        # 合并文件块
        output_path = UPLOAD_DIR / upload_info["filename"]
        temp_dir = Path(upload_info["temp_dir"])
        
        with open(output_path, "wb") as output_file:
            for i in range(upload_info["total_chunks"]):
                chunk_path = temp_dir / f"chunk_{i}"
                if chunk_path.exists():
                    with open(chunk_path, "rb") as chunk_file:
                        output_file.write(chunk_file.read())
        
        # 清理临时文件
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)
        
        upload_info["status"] = "completed"
        upload_info["output_path"] = str(output_path)
        
        return {
            "success": True,
            "filename": upload_info["filename"],
            "path": str(output_path),
            "size": upload_info["total_size"]
        }
    except Exception as e:
        return {"success": False, "error": str(e)}

@router.get("/upload/chunk/status/{upload_id}")
async def get_chunk_status(upload_id: str):
    """获取分块上传状态"""
    if upload_id not in chunk_uploads:
        return {"success": False, "error": "上传任务不存在"}
    
    upload_info = chunk_uploads[upload_id]
    progress = len(upload_info["uploaded_chunks"]) / upload_info["total_chunks"] * 100
    
    return {
        "success": True,
        "status": upload_info["status"],
        "progress": round(progress, 2),
        "uploaded_chunks": len(upload_info["uploaded_chunks"]),
        "total_chunks": upload_info["total_chunks"],
        "filename": upload_info["filename"],
        "total_size": upload_info["total_size"]
    }

@router.post("/upload/chunk/cancel")
async def cancel_chunk_upload(upload_id: str = Form(...)):
    """取消分块上传"""
    if upload_id not in chunk_uploads:
        return {"success": False, "error": "上传任务不存在"}
    
    try:
        # 清理临时文件
        upload_info = chunk_uploads[upload_id]
        temp_dir = Path(upload_info["temp_dir"])
        if temp_dir.exists():
            import shutil
            shutil.rmtree(temp_dir, ignore_errors=True)
        
        # 移除上传信息
        del chunk_uploads[upload_id]
        
        return {"success": True, "message": "上传已取消"}
    except Exception as e:
        return {"success": False, "error": str(e)}

@router.post("/analyze")
async def analyze_audit(
    project_name: str = Form(...),
    audit_target: str = Form(...),
    audit_period: str = Form(...),
    files: List[UploadFile] = File(...)
):
    """分析审计资料，查找问题（优化版）"""
    try:
        if len(files) > 50:
            return {"success": False, "error": "最多支持上传50个文件"}
        
        start_time = time.time()
        max_processing_time = 3600  # 1小时超时
        max_file_size = 1024 * 1024 * 1024  # 1GB
        
        saved_files = []
        for file in files:
            file_path = UPLOAD_DIR / file.filename
            # 使用流式上传，避免内存溢出
            file_size = 0
            try:
                with open(file_path, "wb") as f:
                    while chunk := await file.read(1024 * 1024):  # 1MB chunks
                        file_size += len(chunk)
                        
                        # 检查文件大小是否超过限制
                        if file_size > max_file_size:
                            f.close()
                            os.remove(file_path)
                            return {"success": False, "error": f"文件 {file.filename} 超过大小限制（1GB）"}
                        
                        f.write(chunk)
                saved_files.append(str(file_path))
            except Exception as e:
                # 清理上传失败的文件
                if os.path.exists(file_path):
                    try:
                        os.remove(file_path)
                    except:
                        pass
                return {"success": False, "error": f"上传文件 {file.filename} 失败: {str(e)}"}
        
        def progress_callback(info):
            progress_store[project_name] = info
        
        parser.set_progress_callback(progress_callback)
        analyzer.set_progress_callback(progress_callback)
        
        # 设置处理超时
        import asyncio
        
        async def parse_and_analyze():
            parsed_data = parser.parse_files(saved_files)
            result = analyzer.analyze(parsed_data, project_name, audit_target, audit_period)
            return parsed_data, result
        
        try:
            parsed_data, result = await asyncio.wait_for(
                parse_and_analyze(),
                timeout=max_processing_time
            )
        except asyncio.TimeoutError:
            # 清理临时文件
            for file_path in saved_files:
                if os.path.exists(file_path):
                    try:
                        os.remove(file_path)
                    except:
                        pass
            return {"success": False, "error": "分析超时，请尝试上传较小的文件或使用异步分析"}
        
        # 集成大模型进行综合判断
        if "issues" in result:
            issues = result["issues"]
            if issues:
                # 构建大模型分析提示
                prompt = f"""请对以下审计问题进行综合分析，判断实际存在的审计问题数量：

审计项目：{project_name}
审计对象：{audit_target}
审计期间：{audit_period}

发现的问题：
"""
                
                # 限制问题数量，避免提示词过长
                limited_issues = issues[:20]
                for i, issue in enumerate(limited_issues, 1):
                    prompt += f"{i}. {issue.get('title', '问题')}: {issue.get('description', '无')}\n"
                
                if len(issues) > 20:
                    prompt += f"... 等共{len(issues)}个问题\n"
                
                prompt += "\n请分析这些问题是否存在重复或关联，给出实际存在的审计问题数量，并简要说明理由。"
                
                try:
                    # 使用大模型进行分析
                    llm_result = await llm_manager.generate(
                        model="ollama",  # 默认使用ollama模型
                        prompt=prompt,
                        temperature=0.3,
                        max_tokens=1000
                    )
                    result["llm_analysis"] = llm_result
                except Exception as e:
                    result["llm_analysis_error"] = str(e)
        
        processing_time = time.time() - start_time
        
        result["processing_time"] = round(processing_time, 2)
        result["parsed_stats"] = {
            "documents": len(parsed_data.get("documents", [])),
            "tables": len(parsed_data.get("tables", [])),
            "texts": len(parsed_data.get("texts", [])),
            "ocr_results": len(parsed_data.get("ocr_results", [])),
            "errors": len(parsed_data.get("errors", []))
        }
        
        return result
    except Exception as e:
        # 清理临时文件
        try:
            for file_path in saved_files:
                if os.path.exists(file_path):
                    os.remove(file_path)
        except:
            pass
        return {"success": False, "error": f"分析失败: {str(e)}"}

@router.post("/analyze-async")
async def analyze_audit_async(
    background_tasks: BackgroundTasks,
    project_name: str = Form(...),
    audit_target: str = Form(...),
    audit_period: str = Form(...),
    files: List[UploadFile] = File(...)
):
    """异步分析审计资料"""
    if len(files) > 50:
        return {"success": False, "error": "最多支持上传50个文件"}
    
    saved_files = []
    for file in files:
        file_path = UPLOAD_DIR / file.filename
        # 使用流式上传，避免内存溢出
        with open(file_path, "wb") as f:
            while chunk := await file.read(1024 * 1024):  # 1MB chunks
                f.write(chunk)
        saved_files.append(str(file_path))
    
    task_id = f"task_{int(time.time())}"
    progress_store[task_id] = {"status": "pending", "progress": 0}
    
    async def run_analysis():
        progress_store[task_id] = {"status": "processing", "progress": 10}
        
        parsed_data = parser.parse_files(saved_files)
        progress_store[task_id] = {"status": "processing", "progress": 50}
        
        result = analyzer.analyze(parsed_data, project_name, audit_target, audit_period)
        
        # 集成大模型进行综合判断
        if "issues" in result:
            issues = result["issues"]
            if issues:
                # 构建大模型分析提示
                prompt = f"""请对以下审计问题进行综合分析，判断实际存在的审计问题数量：

审计项目：{project_name}
审计对象：{audit_target}
审计期间：{audit_period}

发现的问题：
"""
                
                for i, issue in enumerate(issues, 1):
                    prompt += f"{i}. {issue.get('title', '问题')}: {issue.get('description', '无')}\n"
                
                prompt += "\n请分析这些问题是否存在重复或关联，给出实际存在的审计问题数量，并简要说明理由。"
                
                try:
                    # 使用大模型进行分析
                    llm_result = await llm_manager.generate(
                        model="ollama",  # 默认使用ollama模型
                        prompt=prompt,
                        temperature=0.3
                    )
                    result["llm_analysis"] = llm_result
                except Exception as e:
                    result["llm_analysis_error"] = str(e)
        
        progress_store[task_id] = {
            "status": "completed", 
            "progress": 100,
            "result": result
        }
    
    background_tasks.add_task(run_analysis)
    
    return {"task_id": task_id, "message": "分析任务已启动"}

@router.get("/progress/{task_id}")
async def get_progress(task_id: str):
    """获取分析进度"""
    return progress_store.get(task_id, {"status": "not_found"})

@router.post("/ocr")
async def ocr_image(files: List[UploadFile] = File(...)):
    """OCR识别图片"""
    from app.services.document_parser_optimized import OCRProcessor
    
    ocr = OCRProcessor()
    
    if not ocr.is_available():
        return {
            "success": False,
            "error": "OCR功能不可用，请安装pytesseract和Tesseract-OCR",
            "install_guide": {
                "pytesseract": "pip install pytesseract",
                "tesseract": "下载安装: https://github.com/UB-Mannheim/tesseract/wiki"
            }
        }
    
    results = []
    for file in files:
        file_path = UPLOAD_DIR / file.filename
        # 使用流式上传，避免内存溢出
        with open(file_path, "wb") as f:
            while chunk := await file.read(1024 * 1024):  # 1MB chunks
                f.write(chunk)
        
        result = ocr.process_image(str(file_path))
        result["filename"] = file.filename
        results.append(result)
    
    return {
        "success": True,
        "total": len(results),
        "results": results
    }

@router.post("/generate/{doc_type}")
async def generate_document(
    doc_type: str,
    data: Dict[str, Any]
):
    """生成审计文书"""
    try:
        output_filename = f"{doc_type}_{int(time.time())}.docx"
        output_path = OUTPUT_DIR / output_filename
        
        if doc_type == "report":
            result = document_manager.create_audit_report(data, str(output_path))
        elif doc_type == "notification":
            result = document_manager.create_audit_notification(data, str(output_path))
        elif doc_type == "implementation_plan":
            result = document_manager.create_audit_implementation_plan(data, str(output_path))
        elif doc_type == "evidence":
            result = document_manager.create_audit_evidence(data, str(output_path))
        elif doc_type == "working_paper":
            result = document_manager.create_audit_working_paper(data, str(output_path))
        elif doc_type == "decision":
            result = document_manager.create_audit_decision(data, str(output_path))
        elif doc_type == "transfer":
            result = document_manager.create_audit_transfer(data, str(output_path))
        elif doc_type == "work_plan":
            result = document_manager.create_audit_work_plan(data, str(output_path))
        else:
            return {"success": False, "error": "不支持的文书类型"}
        
        return {"success": True, "message": "生成成功", "output_path": str(result), "filename": output_filename}
    except Exception as e:
        return {"success": False, "error": str(e)}

@router.get("/download/{filename}")
async def download_file(filename: str):
    """下载生成的文书"""
    file_path = OUTPUT_DIR / filename
    if file_path.exists():
        return JSONResponse({"path": str(file_path)})
    return JSONResponse({"error": "文件不存在"}, status_code=404)

@router.get("/supported-formats")
async def get_supported_formats():
    """获取支持的文件格式"""
    return {
        "documents": [".xlsx", ".xls", ".docx", ".doc", ".pdf", ".txt", ".md", ".csv"],
        "images": [".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".gif", ".webp"],
        "ocr_available": parser.ocr_processor.is_available() if parser.ocr_processor else False
    }

@router.post("/llm/chat")
async def llm_chat(
    model: str = Form(...),
    prompt: str = Form(...),
    temperature: float = Form(0.7)
):
    """大模型聊天接口"""
    try:
        result = await llm_manager.generate(
            model=model,
            prompt=prompt,
            temperature=temperature
        )
        return {"success": True, "result": result}
    except Exception as e:
        return {"success": False, "error": str(e)}

@router.post("/vector/store")
async def vector_store(
    collection_name: str = Form(...),
    documents: List[str] = Form(...)
):
    """向向量存储添加文档"""
    try:
        store = vector_store_manager.get_store(collection_name)
        if not store:
            store = vector_store_manager.create_store(collection_name)
        
        await store.add_documents(documents)
        return {"success": True, "message": f"成功添加{len(documents)}个文档到向量存储"}
    except Exception as e:
        return {"success": False, "error": str(e)}

@router.post("/vector/search")
async def vector_search(
    collection_name: str = Form(...),
    query: str = Form(...),
    top_k: int = Form(5)
):
    """向量相似度搜索"""
    try:
        store = vector_store_manager.get_store(collection_name)
        if not store:
            return {"success": False, "error": "向量存储不存在"}
        
        results = await store.search(query, top_k=top_k)
        return {"success": True, "results": results}
    except Exception as e:
        return {"success": False, "error": str(e)}

@router.post("/rerank")
async def rerank_documents(
    query: str = Form(...),
    documents: List[str] = Form(...),
    top_k: int = Form(5)
):
    """重排序文档"""
    try:
        if not rerank_manager.get_pipeline("default"):
            rerank_manager.create_pipeline("default")
        
        results = await rerank_manager.rerank("default", query, documents, top_k=top_k)
        return {"success": True, "results": results}
    except Exception as e:
        return {"success": False, "error": str(e)}

@router.post("/document/generate")
async def generate_audit_document(data: Dict[str, Any]):
    """生成符合国家公文规范的审计文档"""
    try:
        output_filename = f"audit_report_{int(time.time())}.docx"
        output_path = OUTPUT_DIR / output_filename
        
        document_manager.create_audit_report(data, str(output_path))
        
        return {"success": True, "output_path": str(output_path), "filename": output_filename}
    except Exception as e:
        return {"success": False, "error": str(e)}

@router.get("/models/list")
async def list_models():
    """获取可用模型列表"""
    return {
        "llm_models": ["openai", "azure", "ollama"],
        "vector_models": ["openai", "ollama", "sentence-transformers"],
        "rerank_models": ["cross-encoder", "openai"]
    }
