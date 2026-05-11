"""
Document Processing Tasks
Async tasks for document parsing, OCR, and text extraction
"""

import asyncio
from typing import Dict, Any
from pathlib import Path

from app.core.logger import logger

from app.core.celery_app import celery_app
from app.services.cache_service import get_cache


@celery_app.task(
    bind=True,
    name="document.parse",
    max_retries=3,
    default_retry_delay=60,
    time_limit=600,  # 10 minutes
    soft_time_limit=540,  # 9 minutes
)
def parse_document(self, document_id: str, file_path: str, options: Dict = None):
    """
    Parse document and extract text
    
    Args:
        document_id: Document ID
        file_path: Path to document file
        options: Parsing options
    """
    logger.info(f"Starting document parsing: {document_id}")
    
    try:
        # Update task state
        self.update_state(
            state="PROCESSING",
            meta={"stage": "loading", "progress": 0.1},
        )
        
        # Load document
        # TODO: Implement document loading
        document = load_document(file_path)
        
        # Update task state
        self.update_state(
            state="PROCESSING",
            meta={"stage": "parsing", "progress": 0.3},
        )
        
        # Parse document
        # TODO: Implement document parsing
        parsed_result = parse(document, options or {})
        
        # Update task state
        self.update_state(
            state="PROCESSING",
            meta={"stage": "extracting", "progress": 0.6},
        )
        
        # Extract text
        # TODO: Implement text extraction
        extracted_text = extract_text(parsed_result)
        
        # Update task state
        self.update_state(
            state="PROCESSING",
            meta={"stage": "saving", "progress": 0.9},
        )
        
        # Save results
        # TODO: Implement result saving
        save_results(document_id, extracted_text)
        
        # Cache results
        cache = asyncio.run(get_cache())
        asyncio.run(
            cache.set(
                service="document",
                resource_type="parsed",
                resource_id=document_id,
                value=extracted_text,
                ttl=3600,
            )
        )
        
        logger.success(f"Document parsing completed: {document_id}")
        
        return {
            "document_id": document_id,
            "status": "success",
            "text_length": len(extracted_text),
        }
        
    except Exception as exc:
        logger.error(f"Document parsing failed: {document_id}, error: {exc}")
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    name="document.ocr",
    max_retries=3,
    default_retry_delay=60,
    time_limit=300,  # 5 minutes
)
def ocr_document(self, document_id: str, image_paths: list, options: Dict = None):
    """
    Perform OCR on document images
    
    Args:
        document_id: Document ID
        image_paths: List of image paths
        options: OCR options
    """
    logger.info(f"Starting OCR processing: {document_id}")
    
    try:
        results = []
        total = len(image_paths)
        
        for i, image_path in enumerate(image_paths):
            # Update progress
            self.update_state(
                state="PROCESSING",
                meta={"stage": "ocr", "progress": (i + 1) / total},
            )
            
            # Perform OCR
            # TODO: Implement OCR
            text = perform_ocr(image_path, options or {})
            results.append(text)
        
        # Combine results
        combined_text = "\n".join(results)
        
        # Cache results
        cache = asyncio.run(get_cache())
        asyncio.run(
            cache.set(
                service="ocr",
                resource_type="result",
                resource_id=document_id,
                value=combined_text,
                ttl=86400,  # 24 hours
            )
        )
        
        logger.success(f"OCR processing completed: {document_id}")
        
        return {
            "document_id": document_id,
            "status": "success",
            "text_length": len(combined_text),
            "pages_processed": total,
        }
        
    except Exception as exc:
        logger.error(f"OCR processing failed: {document_id}, error: {exc}")
        raise self.retry(exc=exc)


@celery_app.task(
    bind=True,
    name="document.batch_parse",
    max_retries=2,
)
def batch_parse_documents(self, document_ids: list, options: Dict = None):
    """
    Batch parse multiple documents in parallel
    
    Args:
        document_ids: List of document IDs
        options: Parsing options
    """
    logger.info(f"Starting batch document parsing: {len(document_ids)} documents")
    
    # Create subtasks
    tasks = [
        parse_document.s(doc_id, options)
        for doc_id in document_ids
    ]
    
    # Execute in parallel
    group_result = celery_app.group(tasks).apply_async()
    
    # Wait for all tasks to complete
    results = group_result.get()
    
    logger.success(f"Batch document parsing completed: {len(results)} documents")
    
    return {
        "total": len(document_ids),
        "successful": len([r for r in results if r["status"] == "success"]),
        "failed": len([r for r in results if r["status"] != "success"]),
    }


# Placeholder functions — backed by DocumentManager
import asyncio as _asyncio
from typing import Dict as _Dict, List as _List, Optional as _Optional


def _sync_parse(file_path: str, options: _Optional[_Dict] = None):
    from app.services.document.base import ParseOptions
    from app.services.document.manager import document_manager
    opts = ParseOptions(**(options or {}))
    return _asyncio.run(document_manager.parse(file_path, opts))


def load_document(file_path: str):
    return _sync_parse(file_path)


def parse(document, options: _Dict):
    if document is None:
        return None
    if hasattr(document, "text"):
        return {"text": document.text, "metadata": document.metadata, "tables": document.tables}
    return document


def extract_text(parsed_result):
    if parsed_result is None:
        return ""
    if isinstance(parsed_result, str):
        return parsed_result
    if hasattr(parsed_result, "text"):
        return parsed_result.text
    if isinstance(parsed_result, dict):
        return parsed_result.get("text", "")
    return str(parsed_result)


def save_results(document_id: str, text: str):
    from app.core.logger import logger
    logger.info(f"Document {document_id} parsed, text length: {len(text) if text else 0}")


def perform_ocr(image_path: str, options: _Dict):
    from app.services.document.base import ParseOptions
    from app.services.document.manager import document_manager
    opts = ParseOptions(ocr_enabled=True, **(options or {}))
    result = _asyncio.run(document_manager.parse(image_path, opts))
    return result.text if result.success else ""
