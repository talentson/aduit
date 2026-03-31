"""
增强版知识库批量导入导出服务
支持多种文件格式、断点续传、进度反馈和数据校验
"""

import os
import json
import hashlib
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Callable, Iterator
from dataclasses import dataclass, field, asdict
from enum import Enum
from datetime import datetime
import zipfile
import tempfile

from app.core.logger import logger
from app.services.document_parser import DocumentParser


class ImportStatus(str, Enum):
    """导入状态"""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL = "partial"
    CANCELLED = "cancelled"
    RESUMED = "resumed"


class ExportFormat(str, Enum):
    """导出格式"""
    JSON = "json"
    JSONL = "jsonl"
    ZIP_JSON = "zip_json"
    ZIP_MARKDOWN = "zip_markdown"
    CSV = "csv"


@dataclass
class ImportTask:
    """导入任务"""
    task_id: str
    file_path: str
    file_name: str
    file_size: int
    file_hash: Optional[str] = None
    status: ImportStatus = ImportStatus.PENDING
    progress: float = 0.0
    extracted_text: str = ""
    extracted_tables: List[Dict] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    retry_count: int = 0
    created_at: str = ""
    updated_at: str = ""
    completed_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "file_path": self.file_path,
            "file_name": self.file_name,
            "file_size": self.file_size,
            "file_hash": self.file_hash,
            "status": self.status.value,
            "progress": self.progress,
            "extracted_text": self.extracted_text[:500] + "..." if len(self.extracted_text) > 500 else self.extracted_text,
            "metadata": self.metadata,
            "error": self.error,
            "retry_count": self.retry_count,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "completed_at": self.completed_at
        }


@dataclass
class ImportSession:
    """导入会话"""
    session_id: str
    total_files: int = 0
    processed_files: int = 0
    success_count: int = 0
    failed_count: int = 0
    status: ImportStatus = ImportStatus.PENDING
    tasks: List[ImportTask] = field(default_factory=list)
    checkpoint_data: Dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""
    completed_at: Optional[str] = None

    def get_progress(self) -> float:
        if self.total_files == 0:
            return 0.0
        return (self.processed_files / self.total_files) * 100

    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "total_files": self.total_files,
            "processed_files": self.processed_files,
            "success_count": self.success_count,
            "failed_count": self.failed_count,
            "progress": self.get_progress(),
            "status": self.status.value,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "completed_at": self.completed_at
        }


@dataclass
class ExportTask:
    """导出任务"""
    task_id: str
    export_format: ExportFormat
    total_items: int = 0
    processed_items: int = 0
    status: ImportStatus = ImportStatus.PENDING
    progress: float = 0.0
    output_path: Optional[str] = None
    file_size: int = 0
    error: Optional[str] = None
    created_at: str = ""
    completed_at: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "export_format": self.export_format.value,
            "total_items": self.total_items,
            "processed_items": self.processed_items,
            "progress": self.progress,
            "status": self.status.value,
            "output_path": self.output_path,
            "file_size": self.file_size,
            "error": self.error,
            "created_at": self.created_at,
            "completed_at": self.completed_at
        }


class KnowledgeImportExportManager:
    """知识库导入导出管理器"""

    SUPPORTED_IMPORT_FORMATS = {
        ".pdf": "PDF文档",
        ".docx": "Word文档",
        ".doc": "Word文档(旧版)",
        ".md": "Markdown文档",
        ".txt": "纯文本",
        ".xlsx": "Excel表格",
        ".xls": "Excel表格(旧版)",
        ".json": "JSON数据",
        ".jsonl": "JSONL数据",
        ".csv": "CSV数据"
    }

    SUPPORTED_EXPORT_FORMATS = [
        ExportFormat.JSON,
        ExportFormat.JSONL,
        ExportFormat.ZIP_JSON,
        ExportFormat.ZIP_MARKDOWN,
        ExportFormat.CSV
    ]

    def __init__(self, checkpoint_dir: Optional[str] = None):
        self.checkpoint_dir = Path(checkpoint_dir) if checkpoint_dir else Path(tempfile.gettempdir()) / "audit_knowledge_checkpoint"
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)

        self.sessions: Dict[str, ImportSession] = {}
        self.export_tasks: Dict[str, ExportTask] = {}
        self.parser = DocumentParser(enable_ocr=True)
        self._lock = threading.Lock()

        self._load_checkpoints()

    def _load_checkpoints(self):
        """加载保存的检查点"""
        try:
            for checkpoint_file in self.checkpoint_dir.glob("*.json"):
                session_id = checkpoint_file.stem
                with open(checkpoint_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    tasks = [ImportTask(**t) for t in data.get("tasks", [])]
                    session = ImportSession(
                        session_id=session_id,
                        total_files=data.get("total_files", 0),
                        processed_files=data.get("processed_files", 0),
                        success_count=data.get("success_count", 0),
                        failed_count=data.get("failed_count", 0),
                        status=ImportStatus(data.get("status", "pending")),
                        tasks=tasks,
                        checkpoint_data=data.get("checkpoint_data", {}),
                        created_at=data.get("created_at", ""),
                        updated_at=data.get("updated_at", "")
                    )
                    self.sessions[session_id] = session
            logger.info(f"加载了 {len(self.sessions)} 个导入会话检查点")
        except Exception as e:
            logger.error(f"加载检查点失败: {e}")

    def _save_checkpoint(self, session: ImportSession):
        """保存检查点"""
        try:
            checkpoint_file = self.checkpoint_dir / f"{session.session_id}.json"
            data = {
                "session_id": session.session_id,
                "total_files": session.total_files,
                "processed_files": session.processed_files,
                "success_count": session.success_count,
                "failed_count": session.failed_count,
                "status": session.status.value,
                "tasks": [asdict(t) for t in session.tasks],
                "checkpoint_data": session.checkpoint_data,
                "created_at": session.created_at,
                "updated_at": session.updated_at
            }
            with open(checkpoint_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"保存检查点失败: {e}")

    def _delete_checkpoint(self, session_id: str):
        """删除检查点"""
        try:
            checkpoint_file = self.checkpoint_dir / f"{session_id}.json"
            if checkpoint_file.exists():
                checkpoint_file.unlink()
        except Exception as e:
            logger.error(f"删除检查点失败: {e}")

    def _calculate_file_hash(self, file_path: str) -> str:
        """计算文件哈希"""
        hash_md5 = hashlib.md5()
        try:
            with open(file_path, "rb") as f:
                for chunk in iter(lambda: f.read(8192), b""):
                    hash_md5.update(chunk)
            return hash_md5.hexdigest()
        except Exception:
            return ""

    def _create_import_task(self, file_path: str) -> ImportTask:
        """创建导入任务"""
        stat = os.stat(file_path)
        return ImportTask(
            task_id=hashlib.md5(f"{file_path}{time.time()}".encode()).hexdigest()[:12],
            file_path=file_path,
            file_name=os.path.basename(file_path),
            file_size=stat.st_size,
            file_hash=self._calculate_file_hash(file_path),
            created_at=datetime.now().isoformat(),
            updated_at=datetime.now().isoformat()
        )

    def create_import_session(
        self,
        file_paths: List[str],
        session_id: Optional[str] = None
    ) -> ImportSession:
        """创建导入会话"""
        session_id = session_id or hashlib.md5(str(time.time()).encode()).hexdigest()[:12]

        tasks = []
        for file_path in file_paths:
            if os.path.exists(file_path):
                tasks.append(self._create_import_task(file_path))

        session = ImportSession(
            session_id=session_id,
            total_files=len(tasks),
            tasks=tasks,
            created_at=datetime.now().isoformat(),
            updated_at=datetime.now().isoformat()
        )

        with self._lock:
            self.sessions[session_id] = session

        self._save_checkpoint(session)
        return session

    def resume_import_session(self, session_id: str) -> Optional[ImportSession]:
        """恢复导入会话"""
        session = self.sessions.get(session_id)
        if not session:
            return None

        session.status = ImportStatus.RESUMED
        session.updated_at = datetime.now().isoformat()

        for task in session.tasks:
            if task.status in [ImportStatus.PENDING, ImportStatus.FAILED]:
                task.status = ImportStatus.PENDING
                task.updated_at = datetime.now().isoformat()

        self._save_checkpoint(session)
        return session

    def get_session(self, session_id: str) -> Optional[ImportSession]:
        """获取会话"""
        return self.sessions.get(session_id)

    def get_task(self, session_id: str, task_id: str) -> Optional[ImportTask]:
        """获取任务"""
        session = self.sessions.get(session_id)
        if session:
            for task in session.tasks:
                if task.task_id == task_id:
                    return task
        return None

    def update_task_status(
        self,
        session_id: str,
        task_id: str,
        status: ImportStatus,
        progress: float = 0.0,
        extracted_text: str = "",
        extracted_tables: Optional[List[Dict]] = None,
        metadata: Optional[Dict] = None,
        error: Optional[str] = None
    ):
        """更新任务状态"""
        session = self.sessions.get(session_id)
        if not session:
            return

        for task in session.tasks:
            if task.task_id == task_id:
                task.status = status
                task.progress = progress
                task.updated_at = datetime.now().isoformat()

                if extracted_text:
                    task.extracted_text = extracted_text
                if extracted_tables is not None:
                    task.extracted_tables = extracted_tables
                if metadata:
                    task.metadata.update(metadata)
                if error:
                    task.error = error
                    task.retry_count += 1

                if status in [ImportStatus.COMPLETED, ImportStatus.FAILED, ImportStatus.PARTIAL]:
                    session.processed_files += 1
                    if status == ImportStatus.COMPLETED:
                        session.success_count += 1
                    else:
                        session.failed_count += 1

                session.updated_at = datetime.now().isoformat()
                self._save_checkpoint(session)
                break

    def import_single_file(
        self,
        file_path: str,
        progress_callback: Optional[Callable[[float, str], None]] = None
    ) -> Dict[str, Any]:
        """导入单个文件"""
        try:
            if progress_callback:
                progress_callback(10.0, "开始解析文件")

            ext = Path(file_path).suffix.lower()
            if ext not in self.parser.SUPPORTED_FORMATS:
                return {
                    "success": False,
                    "error": f"不支持的格式: {ext}"
                }

            if progress_callback:
                progress_callback(30.0, "解析文档内容")

            result = self.parser.parse(file_path)

            if progress_callback:
                progress_callback(70.0, "提取文本和表格")

            extracted_text = result.get("content", "")
            extracted_tables = result.get("tables", [])

            if progress_callback:
                progress_callback(90.0, "数据清洗和校验")

            cleaned_text = self._clean_extracted_text(extracted_text)
            cleaned_tables = self._clean_extracted_tables(extracted_tables)

            if progress_callback:
                progress_callback(100.0, "导入完成")

            return {
                "success": True,
                "file_name": os.path.basename(file_path),
                "file_size": os.path.getsize(file_path),
                "text_length": len(cleaned_text),
                "table_count": len(cleaned_tables),
                "extracted_text": cleaned_text,
                "extracted_tables": cleaned_tables,
                "metadata": result.get("metadata", {}),
                "format": ext
            }

        except Exception as e:
            logger.error(f"导入文件失败: {file_path}, error: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    def _clean_extracted_text(self, text: str) -> str:
        """清洗提取的文本"""
        import re
        text = re.sub(r'\s+', ' ', text)
        text = re.sub(r'[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f]', '', text)
        text = text.strip()
        return text

    def _clean_extracted_tables(self, tables: List[Dict]) -> List[Dict]:
        """清洗提取的表格"""
        cleaned = []
        for table in tables:
            cleaned_table = {
                "headers": table.get("headers", []),
                "rows": [row for row in table.get("rows", []) if any(cell.strip() for cell in row)],
                "source": table.get("source", table.get("sheet_name", "unknown"))
            }
            if cleaned_table["headers"] or cleaned_table["rows"]:
                cleaned.append(cleaned_table)
        return cleaned

    def validate_import_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """验证导入数据"""
        issues = []
        warnings = []

        if not data.get("extracted_text") and not data.get("extracted_tables"):
            issues.append("文本和表格数据均为空")

        if data.get("text_length", 0) < 10:
            warnings.append("文本内容过短，可能解析失败")

        if data.get("table_count", 0) > 50:
            warnings.append("表格数量过多，可能包含无关数据")

        return {
            "valid": len(issues) == 0,
            "issues": issues,
            "warnings": warnings,
            "data_quality_score": self._calculate_data_quality_score(data)
        }

    def _calculate_data_quality_score(self, data: Dict[str, Any]) -> float:
        """计算数据质量分数"""
        score = 100.0

        text_length = data.get("text_length", 0)
        if text_length < 100:
            score -= 20
        elif text_length < 500:
            score -= 10

        table_count = data.get("table_count", 0)
        if table_count == 0:
            score -= 10

        error = data.get("error")
        if error:
            score -= 30

        return max(0.0, score)

    def export_knowledge(
        self,
        knowledge_data: List[Dict[str, Any]],
        export_format: ExportFormat,
        output_dir: Optional[str] = None,
        progress_callback: Optional[Callable[[float, str], None]] = None
    ) -> Dict[str, Any]:
        """导出知识库"""
        try:
            output_dir = output_dir or tempfile.gettempdir()
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            total_items = len(knowledge_data)

            if progress_callback:
                progress_callback(10.0, f"准备导出 {total_items} 条数据")

            if export_format == ExportFormat.JSON:
                return self._export_json(knowledge_data, output_dir, timestamp, progress_callback)
            elif export_format == ExportFormat.JSONL:
                return self._export_jsonl(knowledge_data, output_dir, timestamp, progress_callback)
            elif export_format == ExportFormat.ZIP_JSON:
                return self._export_zip_json(knowledge_data, output_dir, timestamp, progress_callback)
            elif export_format == ExportFormat.ZIP_MARKDOWN:
                return self._export_zip_markdown(knowledge_data, output_dir, timestamp, progress_callback)
            elif export_format == ExportFormat.CSV:
                return self._export_csv(knowledge_data, output_dir, timestamp, progress_callback)
            else:
                return {"success": False, "error": f"不支持的导出格式: {export_format}"}

        except Exception as e:
            logger.error(f"导出失败: {e}")
            return {"success": False, "error": str(e)}

    def _export_json(
        self,
        data: List[Dict],
        output_dir: str,
        timestamp: str,
        callback: Optional[Callable]
    ) -> Dict[str, Any]:
        """导出为JSON"""
        if callback:
            callback(50.0, "写入JSON文件")

        output_path = os.path.join(output_dir, f"knowledge_export_{timestamp}.json")
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        if callback:
            callback(100.0, "导出完成")

        return {
            "success": True,
            "output_path": output_path,
            "file_size": os.path.getsize(output_path),
            "item_count": len(data),
            "format": "json"
        }

    def _export_jsonl(
        self,
        data: List[Dict],
        output_dir: str,
        timestamp: str,
        callback: Optional[Callable]
    ) -> Dict[str, Any]:
        """导出为JSONL"""
        if callback:
            callback(50.0, "写入JSONL文件")

        output_path = os.path.join(output_dir, f"knowledge_export_{timestamp}.jsonl")
        with open(output_path, 'w', encoding='utf-8') as f:
            for item in data:
                f.write(json.dumps(item, ensure_ascii=False) + '\n')

        if callback:
            callback(100.0, "导出完成")

        return {
            "success": True,
            "output_path": output_path,
            "file_size": os.path.getsize(output_path),
            "item_count": len(data),
            "format": "jsonl"
        }

    def _export_zip_json(
        self,
        data: List[Dict],
        output_dir: str,
        timestamp: str,
        callback: Optional[Callable]
    ) -> Dict[str, Any]:
        """导出为ZIP(JSON格式)"""
        if callback:
            callback(30.0, "创建ZIP文件")

        output_path = os.path.join(output_dir, f"knowledge_export_{timestamp}.zip")
        with zipfile.ZipFile(output_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for i, item in enumerate(data):
                zf.writestr(f"item_{i:04d}.json", json.dumps(item, ensure_ascii=False, indent=2))
                if callback and i % 100 == 0:
                    callback(30.0 + (i / len(data)) * 40.0, f"打包文件 {i}/{len(data)}")

            manifest = {
                "export_time": timestamp,
                "total_items": len(data),
                "format": "json",
                "version": "1.0"
            }
            zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))

        if callback:
            callback(100.0, "导出完成")

        return {
            "success": True,
            "output_path": output_path,
            "file_size": os.path.getsize(output_path),
            "item_count": len(data),
            "format": "zip_json"
        }

    def _export_zip_markdown(
        self,
        data: List[Dict],
        output_dir: str,
        timestamp: str,
        callback: Optional[Callable]
    ) -> Dict[str, Any]:
        """导出为ZIP(Markdown格式)"""
        if callback:
            callback(30.0, "创建ZIP文件")

        output_path = os.path.join(output_dir, f"knowledge_export_{timestamp}.zip")
        with zipfile.ZipFile(output_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for i, item in enumerate(data):
                md_content = self._convert_to_markdown(item)
                title = item.get("title", item.get("name", f"item_{i}"))
                safe_title = "".join(c for c in title if c.isalnum() or c in (' ', '-', '_')).strip()[:50]
                zf.writestr(f"{safe_title}_{i:04d}.md", md_content)
                if callback and i % 100 == 0:
                    callback(30.0 + (i / len(data)) * 40.0, f"打包文件 {i}/{len(data)}")

            manifest = {
                "export_time": timestamp,
                "total_items": len(data),
                "format": "markdown",
                "version": "1.0"
            }
            zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))

        if callback:
            callback(100.0, "导出完成")

        return {
            "success": True,
            "output_path": output_path,
            "file_size": os.path.getsize(output_path),
            "item_count": len(data),
            "format": "zip_markdown"
        }

    def _export_csv(
        self,
        data: List[Dict],
        output_dir: str,
        timestamp: str,
        callback: Optional[Callable]
    ) -> Dict[str, Any]:
        """导出为CSV"""
        if callback:
            callback(50.0, "写入CSV文件")

        output_path = os.path.join(output_dir, f"knowledge_export_{timestamp}.csv")

        if not data:
            return {"success": False, "error": "没有数据可导出"}

        all_keys = set()
        for item in data:
            all_keys.update(item.keys())

        headers = sorted(list(all_keys))

        try:
            import csv
            with open(output_path, 'w', encoding='utf-8-sig', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=headers)
                writer.writeheader()
                for item in data:
                    row = {k: item.get(k, "") for k in headers}
                    writer.writerow(row)
        except Exception as e:
            return {"success": False, "error": f"CSV写入失败: {e}"}

        if callback:
            callback(100.0, "导出完成")

        return {
            "success": True,
            "output_path": output_path,
            "file_size": os.path.getsize(output_path),
            "item_count": len(data),
            "format": "csv"
        }

    def _convert_to_markdown(self, item: Dict[str, Any]) -> str:
        """将字典转换为Markdown格式"""
        lines = []

        title = item.get("title", item.get("name", "未命名"))
        lines.append(f"# {title}\n")

        for key, value in item.items():
            if key in ["title", "name"]:
                continue

            if isinstance(value, str) and value:
                lines.append(f"## {key}\n")
                lines.append(f"{value}\n")
            elif isinstance(value, list) and value:
                lines.append(f"## {key}\n")
                for v in value:
                    lines.append(f"- {v}")
                lines.append("")
            elif isinstance(value, dict) and value:
                lines.append(f"## {key}\n")
                for k, v in value.items():
                    lines.append(f"- **{k}**: {v}")
                lines.append("")

        return "\n".join(lines)

    def get_import_session_stream(
        self,
        file_paths: List[str],
        session_id: Optional[str] = None
    ) -> Iterator[Dict[str, Any]]:
        """流式导入，返回进度信息"""
        session = self.create_import_session(file_paths, session_id)

        yield {
            "type": "session_start",
            "session_id": session.session_id,
            "total_files": session.total_files
        }

        for task in session.tasks:
            yield {
                "type": "task_start",
                "task_id": task.task_id,
                "file_name": task.file_name
            }

            result = self.import_single_file(task.file_path)

            if result["success"]:
                self.update_task_status(
                    session.session_id,
                    task.task_id,
                    ImportStatus.COMPLETED,
                    progress=100.0,
                    extracted_text=result.get("extracted_text", ""),
                    extracted_tables=result.get("extracted_tables", []),
                    metadata=result.get("metadata", {})
                )

                yield {
                    "type": "task_complete",
                    "task_id": task.task_id,
                    "result": result
                }
            else:
                self.update_task_status(
                    session.session_id,
                    task.task_id,
                    ImportStatus.FAILED,
                    error=result.get("error", "未知错误")
                )

                yield {
                    "type": "task_failed",
                    "task_id": task.task_id,
                    "error": result.get("error")
                }

            yield {
                "type": "progress",
                "session_id": session.session_id,
                "processed_files": session.processed_files,
                "total_files": session.total_files,
                "progress": session.get_progress()
            }

        session.status = ImportStatus.COMPLETED
        session.completed_at = datetime.now().isoformat()
        self._save_checkpoint(session)

        yield {
            "type": "session_complete",
            "session_id": session.session_id,
            "success_count": session.success_count,
            "failed_count": session.failed_count
        }

    def cancel_session(self, session_id: str) -> bool:
        """取消导入会话"""
        session = self.sessions.get(session_id)
        if not session:
            return False

        session.status = ImportStatus.CANCELLED
        session.completed_at = datetime.now().isoformat()
        self._save_checkpoint(session)
        return True

    def delete_session(self, session_id: str) -> bool:
        """删除导入会话"""
        if session_id in self.sessions:
            del self.sessions[session_id]
            self._delete_checkpoint(session_id)
            return True
        return False

    def get_all_sessions(self) -> List[Dict[str, Any]]:
        """获取所有会话"""
        return [session.to_dict() for session in self.sessions.values()]


_import_export_manager: Optional[KnowledgeImportExportManager] = None


def get_import_export_manager() -> KnowledgeImportExportManager:
    """获取导入导出管理器单例"""
    global _import_export_manager
    if _import_export_manager is None:
        _import_export_manager = KnowledgeImportExportManager()
    return _import_export_manager
