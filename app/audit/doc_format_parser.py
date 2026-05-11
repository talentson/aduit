import os
from pathlib import Path
from typing import Any, Dict


def parse_excel(file_path: str) -> Dict[str, Any]:
    """解析Excel文件（优化版）"""
    result = {"tables": [], "financial_data": {}}

    try:
        import pandas as pd

        file_size = os.path.getsize(file_path)

        if file_size > 50 * 1024 * 1024:
            chunk_size = 2000
            max_chunks = 5
            max_rows = 5000
        elif file_size > 20 * 1024 * 1024:
            chunk_size = 1500
            max_chunks = 8
            max_rows = 8000
        else:
            chunk_size = 1000
            max_chunks = 10
            max_rows = 10000

        xls = pd.ExcelFile(file_path)

        for sheet_name in xls.sheet_names:
            chunks = pd.read_excel(xls, sheet_name=sheet_name, chunksize=chunk_size)

            all_records = []
            chunk_count = 0
            total_rows = 0

            for chunk in chunks:
                chunk_records = chunk.to_dict(orient="records")
                remaining = max_rows - len(all_records)
                if remaining > 0:
                    all_records.extend(chunk_records[:remaining])
                total_rows += len(chunk)
                chunk_count += 1

                if chunk_count >= max_chunks or len(all_records) >= max_rows:
                    break

            try:
                df = pd.read_excel(xls, sheet_name=sheet_name, nrows=max_rows)
                numeric_cols = df.select_dtypes(include=["number"]).columns

                for col in numeric_cols:
                    if df[col].count() > 0:
                        result["financial_data"][f"{sheet_name}_{col}"] = {
                            "sum": float(df[col].sum()),
                            "mean": float(df[col].mean()),
                            "count": int(df[col].count()),
                        }

                result["tables"].append(
                    {
                        "sheet_name": sheet_name,
                        "data": all_records,
                        "columns": list(df.columns),
                        "row_count": total_rows,
                        "col_count": len(df.columns),
                        "processed_rows": len(all_records),
                    }
                )
            except Exception as sheet_error:
                logger.warning(f"[audit.doc_format_parser] Silent Exception: {exc}", exc_info=True)
                continue
    except Exception as e:
        result["error"] = str(e)

    return result


def parse_word(file_path: str) -> Dict[str, Any]:
    """解析Word文件（优化版）"""
    result = {"documents": [], "texts": []}

    try:
        from docx import Document

        doc = Document(file_path)

        text_content = []
        for para in doc.paragraphs:
            if para.text.strip():
                text_content.append(para.text)

        result["documents"].append(
            {
                "file_path": file_path,
                "text": "\n".join(text_content),
                "paragraph_count": len(text_content),
            }
        )

        tables = []
        for table in doc.tables:
            table_data = []
            for row in table.rows:
                row_data = [cell.text for cell in row.cells]
                table_data.append(row_data)
            tables.append(table_data)

        if tables:
            result["tables"] = tables

    except Exception as e:
        result["error"] = str(e)

    return result


def parse_pdf(file_path: str) -> Dict[str, Any]:
    """解析PDF文件（优化版）"""
    result = {"texts": []}

    try:
        from pypdf import PdfReader

        file_size = os.path.getsize(file_path)

        if file_size > 100 * 1024 * 1024:
            max_pages = 50
            max_text_per_page = 30000
        elif file_size > 50 * 1024 * 1024:
            max_pages = 80
            max_text_per_page = 40000
        else:
            max_pages = 100
            max_text_per_page = 50000

        reader = PdfReader(file_path)

        text_content = []
        all_text = []
        processed_pages = 0
        total_text_size = 0
        max_total_text = 1000000

        for page_num, page in enumerate(reader.pages):
            if processed_pages >= max_pages:
                break

            try:
                text = page.extract_text()
                if text:
                    page_text = text[:max_text_per_page]

                    if total_text_size + len(page_text) > max_total_text:
                        remaining = max_total_text - total_text_size
                        if remaining > 0:
                            page_text = page_text[:remaining]
                            text_content.append(
                                {"page": page_num + 1, "text": page_text, "truncated": True}
                            )
                            all_text.append(page_text)
                            total_text_size = max_total_text
                        break

                    text_content.append({"page": page_num + 1, "text": page_text})
                    all_text.append(page_text)
                    total_text_size += len(page_text)
                    processed_pages += 1
            except Exception as page_error:
                logger.warning(f"[audit.doc_format_parser] Silent Exception: {exc}", exc_info=True)
                continue

        result["texts"].append(
            {
                "file_path": file_path,
                "pages": text_content,
                "page_count": len(reader.pages),
                "processed_pages": processed_pages,
                "text": "\n".join(all_text),
                "file_size": file_size,
                "truncated": total_text_size >= max_total_text,
            }
        )

    except Exception as e:
        result["error"] = str(e)

    return result


def parse_text(file_path: str) -> Dict[str, Any]:
    """解析文本文件"""
    result = {"texts": []}

    try:
        max_chars = 1000000
        read_chars = 0
        content_lines = []
        line_count = 0

        def read_file_with_encoding(encoding):
            nonlocal read_chars, content_lines, line_count
            with open(file_path, "r", encoding=encoding) as f:
                while read_chars < max_chars:
                    line = f.readline()
                    if not line:
                        break
                    line_count += 1
                    line_length = len(line)
                    if read_chars + line_length <= max_chars:
                        content_lines.append(line)
                        read_chars += line_length
                    else:
                        remaining = max_chars - read_chars
                        content_lines.append(line[:remaining])
                        read_chars = max_chars
                        break

        try:
            read_file_with_encoding("utf-8")
        except UnicodeDecodeError:
            read_chars = 0
            content_lines = []
            line_count = 0
            read_file_with_encoding("gbk")

        content = "".join(content_lines)

        result["texts"].append(
            {
                "file_path": file_path,
                "text": content,
                "line_count": line_count,
                "truncated": read_chars >= max_chars,
            }
        )
    except Exception as e:
        result["error"] = str(e)

    return result


def parse_csv(file_path: str) -> Dict[str, Any]:
    """解析CSV文件"""
    result = {"tables": [], "texts": []}

    try:
        import pandas as pd
from app.core.logger import logger
# logger migrated to app.core.logger
        chunks = pd.read_csv(file_path, chunksize=1000)

        all_records = []
        chunk_count = 0
        total_rows = 0
        columns = None

        for chunk in chunks:
            if columns is None:
                columns = list(chunk.columns)

            chunk_records = chunk.to_dict(orient="records")
            all_records.extend(chunk_records[:1000])
            total_rows += len(chunk)
            chunk_count += 1

            if chunk_count >= 10:
                break

        result["tables"].append(
            {"data": all_records, "columns": columns or [], "row_count": total_rows}
        )

        text_summary = f"CSV文件: {file_path}\n"
        text_summary += f"列数: {len(columns or [])}\n"
        text_summary += f"行数: {total_rows}\n"
        if columns:
            text_summary += (
                f"列名: {', '.join(columns[:10])}{'...' if len(columns) > 10 else ''}\n"
            )

        result["texts"].append({"file_path": file_path, "text": text_summary})

    except Exception as e:
        result["error"] = str(e)

    return result
