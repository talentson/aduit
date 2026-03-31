import os
import io
import hashlib
from typing import List, Optional, Dict, Any, Callable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from abc import ABC, abstractmethod

import numpy as np


class DocumentFormat(str, Enum):
    PDF = "pdf"
    WORD = "docx"
    EXCEL = "xlsx"
    POWERPOINT = "pptx"
    TEXT = "txt"
    IMAGE = "image"
    UNKNOWN = "unknown"


@dataclass
class ImportResult:
    file_path: str
    file_name: str
    format: DocumentFormat
    success: bool
    content: Optional[str] = None
    error_message: Optional[str] = None
    page_count: Optional[int] = None
    file_size: Optional[int] = None
    checksum: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class BatchImportProgress:
    total_files: int
    processed_files: int
    successful_files: int
    failed_files: int
    current_file: Optional[str] = None
    progress_percentage: float = 0.0


class DocumentImporter(ABC):
    @abstractmethod
    def import_document(self, file_path: str, options: Dict[str, Any] = None) -> ImportResult:
        pass

    @abstractmethod
    def get_format(self) -> DocumentFormat:
        pass

    def validate_file(self, file_path: str) -> bool:
        if not os.path.exists(file_path):
            return False
        if os.path.getsize(file_path) > 1024 * 1024 * 1024:
            return False
        return True


class PDFImporter(DocumentImporter):
    def __init__(self, ocr_engine=None):
        self.ocr_engine = ocr_engine

    def get_format(self) -> DocumentFormat:
        return DocumentFormat.PDF

    def import_document(self, file_path: str, options: Dict[str, Any] = None) -> ImportResult:
        options = options or {}
        result = ImportResult(
            file_path=file_path,
            file_name=os.path.basename(file_path),
            format=self.get_format(),
            success=False
        )

        try:
            if not self.validate_file(file_path):
                result.error_message = "File validation failed"
                return result

            file_size = os.path.getsize(file_path)
            result.file_size = file_size
            result.checksum = self._calculate_checksum(file_path)

            import fitz
            doc = fitz.open(file_path)
            result.page_count = len(doc)

            text_content = []
            for page_num in range(len(doc)):
                page = doc[page_num]
                text = page.get_text()

                if not text.strip() and self.ocr_engine:
                    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
                    img_data = pix.tobytes("png")
                    img = self._png_to_numpy(img_data)
                    ocr_result = self.ocr_engine.recognize(img)
                    text = ocr_result.text

                text_content.append(text)

            doc.close()

            result.content = "\n".join(text_content)
            result.success = True
            result.metadata = {
                'title': self._extract_title(doc),
                'author': self._extract_author(doc),
                'creation_date': self._extract_creation_date(doc)
            }

        except Exception as e:
            result.error_message = str(e)

        return result

    def _calculate_checksum(self, file_path: str) -> str:
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()

    def _png_to_numpy(self, png_data: bytes) -> np.ndarray:
        import cv2
        from PIL import Image
        import io
        img = Image.open(io.BytesIO(png_data))
        return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

    def _extract_title(self, doc: Any) -> Optional[str]:
        try:
            return doc.metadata.get('title', '')
        except Exception:
            return None

    def _extract_author(self, doc: Any) -> Optional[str]:
        try:
            return doc.metadata.get('author', '')
        except Exception:
            return None

    def _extract_creation_date(self, doc: Any) -> Optional[str]:
        try:
            return doc.metadata.get('creationDate', '')
        except Exception:
            return None


class WordImporter(DocumentImporter):
    def get_format(self) -> DocumentFormat:
        return DocumentFormat.WORD

    def import_document(self, file_path: str, options: Dict[str, Any] = None) -> ImportResult:
        options = options or {}
        result = ImportResult(
            file_path=file_path,
            file_name=os.path.basename(file_path),
            format=self.get_format(),
            success=False
        )

        try:
            if not self.validate_file(file_path):
                result.error_message = "File validation failed"
                return result

            result.file_size = os.path.getsize(file_path)
            result.checksum = self._calculate_checksum(file_path)
            
            ext = os.path.splitext(file_path)[1].lower()
            
            if ext == '.docx':
                from docx import Document
                doc = Document(file_path)
                full_text = []
                for para in doc.paragraphs:
                    if para.text.strip():
                        full_text.append(para.text)
                for table in doc.tables:
                    for row in table.rows:
                        row_text = []
                        for cell in row.cells:
                            if cell.text.strip():
                                row_text.append(cell.text.strip())
                        if row_text:
                            full_text.append(" | ".join(row_text))
                result.content = "\n".join(full_text)
                result.success = True
                result.metadata = {
                    'paragraph_count': len(doc.paragraphs),
                    'table_count': len(doc.tables)
                }
            elif ext == '.doc':
                try:
                    import textract
                    full_text = textract.process(file_path).decode('utf-8', errors='ignore')
                    result.content = full_text
                    result.success = True
                except ImportError:
                    try:
                        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                            full_text = f.read()
                        result.content = full_text
                        result.success = True
                    except Exception as e:
                        result.error_message = f"Cannot parse .doc file: {str(e)}. Install textract for better .doc support."
                except Exception as e:
                    result.error_message = f".doc file parsing failed: {str(e)}"
            else:
                result.error_message = f"Unsupported Word format: {ext}"

        except Exception as e:
            result.error_message = str(e)

        return result

    def _calculate_checksum(self, file_path: str) -> str:
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()


class ExcelImporter(DocumentImporter):
    def get_format(self) -> DocumentFormat:
        return DocumentFormat.EXCEL

    def import_document(self, file_path: str, options: Dict[str, Any] = None) -> ImportResult:
        options = options or {}
        result = ImportResult(
            file_path=file_path,
            file_name=os.path.basename(file_path),
            format=self.get_format(),
            success=False
        )

        try:
            if not self.validate_file(file_path):
                result.error_message = "File validation failed"
                return result

            result.file_size = os.path.getsize(file_path)
            result.checksum = self._calculate_checksum(file_path)

            from openpyxl import load_workbook

            wb = load_workbook(file_path, data_only=True)
            result.page_count = len(wb.sheetnames)

            all_content = []
            for sheet_name in wb.sheetnames:
                sheet = wb[sheet_name]
                sheet_content = [f"[Sheet: {sheet_name}]"]

                for row in sheet.iter_rows(values_only=True):
                    row_values = [str(cell) if cell is not None else "" for cell in row]
                    if any(v.strip() for v in row_values):
                        sheet_content.append(" | ".join(row_values))

                all_content.append("\n".join(sheet_content))

            result.content = "\n\n".join(all_content)
            result.success = True
            result.metadata = {
                'sheet_count': len(wb.sheetnames),
                'sheet_names': wb.sheetnames
            }

            wb.close()

        except Exception as e:
            result.error_message = str(e)

        return result

    def _calculate_checksum(self, file_path: str) -> str:
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()


class PowerPointImporter(DocumentImporter):
    def get_format(self) -> DocumentFormat:
        return DocumentFormat.POWERPOINT

    def import_document(self, file_path: str, options: Dict[str, Any] = None) -> ImportResult:
        options = options or {}
        result = ImportResult(
            file_path=file_path,
            file_name=os.path.basename(file_path),
            format=self.get_format(),
            success=False
        )

        try:
            if not self.validate_file(file_path):
                result.error_message = "File validation failed"
                return result

            result.file_size = os.path.getsize(file_path)
            result.checksum = self._calculate_checksum(file_path)

            from pptx import Presentation

            prs = Presentation(file_path)
            result.page_count = len(prs.slides)

            all_content = []
            for slide_num, slide in enumerate(prs.slides, 1):
                slide_content = [f"[Slide {slide_num}]"]

                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text.strip():
                        slide_content.append(shape.text.strip())

                all_content.append("\n".join(slide_content))

            result.content = "\n\n".join(all_content)
            result.success = True
            result.metadata = {
                'slide_count': len(prs.slides)
            }

        except Exception as e:
            result.error_message = str(e)

        return result

    def _calculate_checksum(self, file_path: str) -> str:
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()


class TextImporter(DocumentImporter):
    def get_format(self) -> DocumentFormat:
        return DocumentFormat.TEXT

    def import_document(self, file_path: str, options: Dict[str, Any] = None) -> ImportResult:
        options = options or {}
        result = ImportResult(
            file_path=file_path,
            file_name=os.path.basename(file_path),
            format=self.get_format(),
            success=False
        )

        try:
            if not self.validate_file(file_path):
                result.error_message = "File validation failed"
                return result

            result.file_size = os.path.getsize(file_path)
            result.checksum = self._calculate_checksum(file_path)

            encodings = ['utf-8', 'gbk', 'gb2312', 'latin1']
            content = None

            for encoding in encodings:
                try:
                    with open(file_path, 'r', encoding=encoding) as f:
                        content = f.read()
                    break
                except UnicodeDecodeError:
                    continue

            if content is None:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()

            result.content = content
            result.success = True

        except Exception as e:
            result.error_message = str(e)

        return result

    def _calculate_checksum(self, file_path: str) -> str:
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()


class ImageImporter(DocumentImporter):
    def __init__(self, ocr_engine=None):
        self.ocr_engine = ocr_engine

    def get_format(self) -> DocumentFormat:
        return DocumentFormat.IMAGE

    def import_document(self, file_path: str, options: Dict[str, Any] = None) -> ImportResult:
        options = options or {}
        result = ImportResult(
            file_path=file_path,
            file_name=os.path.basename(file_path),
            format=self.get_format(),
            success=False
        )

        try:
            if not self.validate_file(file_path):
                result.error_message = "File validation failed"
                return result

            result.file_size = os.path.getsize(file_path)
            result.checksum = self._calculate_checksum(file_path)

            if not self.ocr_engine:
                result.error_message = "OCR engine not available"
                return result

            from PIL import Image
            import cv2

            pil_image = Image.open(file_path)
            if pil_image.mode != 'RGB':
                pil_image = pil_image.convert('RGB')

            image_array = np.array(pil_image)
            image_bgr = cv2.cvtColor(image_array, cv2.COLOR_RGB2BGR)

            ocr_result = self.ocr_engine.recognize(image_bgr, options)

            result.content = ocr_result.text
            result.success = True
            result.metadata = {
                'ocr_confidence': ocr_result.confidence,
                'ocr_engine': ocr_result.engine.value,
                'image_size': pil_image.size
            }

        except Exception as e:
            result.error_message = str(e)

        return result

    def _calculate_checksum(self, file_path: str) -> str:
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()


class BatchImporter:
    SUPPORTED_EXTENSIONS = {
        '.pdf': DocumentFormat.PDF,
        '.docx': DocumentFormat.WORD,
        '.doc': DocumentFormat.WORD,
        '.xlsx': DocumentFormat.EXCEL,
        '.xls': DocumentFormat.EXCEL,
        '.pptx': DocumentFormat.POWERPOINT,
        '.ppt': DocumentFormat.POWERPOINT,
        '.txt': DocumentFormat.TEXT,
        '.png': DocumentFormat.IMAGE,
        '.jpg': DocumentFormat.IMAGE,
        '.jpeg': DocumentFormat.IMAGE,
        '.bmp': DocumentFormat.IMAGE,
        '.tiff': DocumentFormat.IMAGE,
    }

    MAX_FILE_SIZE = 1024 * 1024 * 1024

    def __init__(self, ocr_engine=None, max_workers: int = 4):
        self.ocr_engine = ocr_engine
        self.max_workers = max_workers
        self._init_importers()

    def _init_importers(self):
        self.importers = {
            DocumentFormat.PDF: PDFImporter(self.ocr_engine),
            DocumentFormat.WORD: WordImporter(),
            DocumentFormat.EXCEL: ExcelImporter(),
            DocumentFormat.POWERPOINT: PowerPointImporter(),
            DocumentFormat.TEXT: TextImporter(),
            DocumentFormat.IMAGE: ImageImporter(self.ocr_engine),
        }

    def import_batch(
        self,
        file_paths: List[str],
        progress_callback: Optional[Callable[[BatchImportProgress], None]] = None,
        options: Dict[str, Any] = None
    ) -> List[ImportResult]:
        options = options or {}
        results = []
        total = len(file_paths)
        progress = BatchImportProgress(
            total_files=total,
            processed_files=0,
            successful_files=0,
            failed_files=0
        )

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            future_to_path = {
                executor.submit(self._import_single, fp, options): fp
                for fp in file_paths
            }

            for future in as_completed(future_to_path):
                file_path = future_to_path[future]
                progress.current_file = os.path.basename(file_path)

                try:
                    result = future.result()
                    results.append(result)

                    progress.processed_files += 1
                    if result.success:
                        progress.successful_files += 1
                    else:
                        progress.failed_files += 1

                    progress.progress_percentage = (progress.processed_files / progress.total_files) * 100

                    if progress_callback:
                        progress_callback(progress)

                except Exception as e:
                    results.append(ImportResult(
                        file_path=file_path,
                        file_name=os.path.basename(file_path),
                        format=DocumentFormat.UNKNOWN,
                        success=False,
                        error_message=str(e)
                    ))
                    progress.processed_files += 1
                    progress.failed_files += 1

        return results

    def _import_single(self, file_path: str, options: Dict[str, Any]) -> ImportResult:
        ext = Path(file_path).suffix.lower()
        doc_format = self.SUPPORTED_EXTENSIONS.get(ext, DocumentFormat.UNKNOWN)

        importer = self.importers.get(doc_format)
        if importer:
            return importer.import_document(file_path, options)

        return ImportResult(
            file_path=file_path,
            file_name=os.path.basename(file_path),
            format=doc_format,
            success=False,
            error_message=f"No importer available for format: {ext}"
        )

    def get_format_from_extension(self, extension: str) -> DocumentFormat:
        return self.SUPPORTED_EXTENSIONS.get(extension.lower(), DocumentFormat.UNKNOWN)

    def is_supported(self, file_path: str) -> bool:
        ext = Path(file_path).suffix.lower()
        if ext not in self.SUPPORTED_EXTENSIONS:
            return False
        if os.path.exists(file_path):
            return os.path.getsize(file_path) <= self.MAX_FILE_SIZE
        return True

    def validate_batch(self, file_paths: List[str]) -> Dict[str, Any]:
        valid_files = []
        invalid_files = []

        for fp in file_paths:
            if self.is_supported(fp):
                valid_files.append(fp)
            else:
                invalid_files.append({
                    'path': fp,
                    'reason': 'Unsupported format or exceeds 1GB limit'
                })

        return {
            'valid_count': len(valid_files),
            'invalid_count': len(invalid_files),
            'valid_files': valid_files,
            'invalid_files': invalid_files
        }

    def get_supported_formats(self) -> List[str]:
        return list(self.SUPPORTED_EXTENSIONS.keys())