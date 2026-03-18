import os
from pathlib import Path
from typing import List, Dict, Any
import pandas as pd
from docx import Document
from pypdf import PdfReader

class DocumentParser:
    """文档解析器 - 解析Excel、Word、PDF等审计资料"""
    
    def __init__(self):
        self.supported_formats = ['.xlsx', '.xls', '.docx', '.doc', '.pdf', '.txt']
    
    def parse_files(self, file_paths: List[str]) -> Dict[str, Any]:
        """解析所有上传的文件"""
        parsed_data = {
            "documents": [],
            "tables": [],
            "texts": [],
            "financial_data": {}
        }
        
        for file_path in file_paths:
            ext = Path(file_path).suffix.lower()
            if ext not in self.supported_formats:
                continue
                
            try:
                if ext in ['.xlsx', '.xls']:
                    data = self._parse_excel(file_path)
                    parsed_data["tables"].extend(data.get("tables", []))
                    parsed_data["financial_data"].update(data.get("financial_data", {}))
                elif ext in ['.docx', '.doc']:
                    data = self._parse_word(file_path)
                    parsed_data["documents"].append(data)
                elif ext == '.pdf':
                    data = self._parse_pdf(file_path)
                    parsed_data["texts"].append(data)
                elif ext == '.txt':
                    data = self._parse_txt(file_path)
                    parsed_data["texts"].append(data)
            except Exception as e:
                print(f"解析文件 {file_path} 失败: {e}")
        
        return parsed_data
    
    def _parse_excel(self, file_path: str) -> Dict[str, Any]:
        """解析Excel文件"""
        result = {"tables": [], "financial_data": {}}
        
        try:
            df = pd.read_excel(file_path, sheet_name=None)
            for sheet_name, data in df.items():
                result["tables"].append({
                    "sheet_name": sheet_name,
                    "data": data.to_dict(orient="records"),
                    "columns": list(data.columns)
                })
                
                numeric_cols = data.select_dtypes(include=['number']).columns
                for col in numeric_cols:
                    result["financial_data"][col] = data[col].sum()
        except Exception as e:
            print(f"Excel解析错误: {e}")
        
        return result
    
    def _parse_word(self, file_path: str) -> Dict[str, Any]:
        """解析Word文件"""
        doc = Document(file_path)
        text_content = []
        
        for para in doc.paragraphs:
            if para.text.strip():
                text_content.append(para.text)
        
        tables = []
        for table in doc.tables:
            table_data = []
            for row in table.rows:
                row_data = [cell.text for cell in row.cells]
                table_data.append(row_data)
            tables.append(table_data)
        
        return {
            "file_path": file_path,
            "text": "\n".join(text_content),
            "paragraphs": text_content,
            "tables": tables
        }
    
    def _parse_pdf(self, file_path: str) -> Dict[str, Any]:
        """解析PDF文件"""
        text_content = []
        try:
            reader = PdfReader(file_path)
            for page_num, page in enumerate(reader.pages):
                text = page.extract_text()
                text_content.append({
                    "page": page_num + 1,
                    "text": text
                })
        except Exception as e:
            print(f"PDF解析错误: {e}")
        
        return {
            "file_path": file_path,
            "pages": text_content
        }
    
    def _parse_txt(self, file_path: str) -> Dict[str, Any]:
        """解析文本文件"""
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        return {
            "file_path": file_path,
            "text": content,
            "lines": content.split('\n')
        }
