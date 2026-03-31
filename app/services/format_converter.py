"""
格式转换器
将各种格式转换为docx
"""

import os
import subprocess
from typing import Optional, Dict, Any
from pathlib import Path

from app.core.logger import logger


class FormatConversionError(Exception):
    """格式转换异常"""
    pass


class FormatConverter:
    """格式转换器"""
    
    def __init__(self, libreoffice_path: Optional[str] = None):
        """
        初始化格式转换器
        
        Args:
            libreoffice_path: LibreOffice路径
        """
        self.libreoffice_path = libreoffice_path or self._find_libreoffice()
    
    def _find_libreoffice(self) -> Optional[str]:
        """
        查找LibreOffice路径
        
        Returns:
            LibreOffice路径
        """
        # Windows常见路径
        windows_paths = [
            r"C:\Program Files\LibreOffice\program\soffice.exe",
            r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"
        ]
        
        # Linux/Mac路径
        linux_paths = [
            "/usr/bin/libreoffice",
            "/usr/bin/soffice",
            "/Applications/LibreOffice.app/Contents/MacOS/soffice"
        ]
        
        # 检查路径是否存在
        for path in windows_paths + linux_paths:
            if os.path.exists(path):
                return path
        
        return None
    
    async def to_docx(
        self,
        file_path: str,
        output_dir: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        转换为docx格式
        
        Args:
            file_path: 源文件路径
            output_dir: 输出目录
            
        Returns:
            转换结果
        """
        logger.info(f"开始格式转换: {file_path} -> docx")
        
        path = Path(file_path)
        
        if not path.exists():
            raise FormatConversionError(f"文件不存在: {file_path}")
        
        # 如果已经是docx格式,直接返回
        if path.suffix.lower() == ".docx":
            return {
                "success": True,
                "docx_path": file_path,
                "method": "none",
                "original_format": ".docx"
            }
        
        # 设置输出目录
        if not output_dir:
            output_dir = path.parent
        
        # 根据文件类型选择转换方法
        suffix = path.suffix.lower()
        
        try:
            if suffix == ".doc":
                result = await self._convert_word_to_docx(file_path, output_dir)
            elif suffix in [".xls", ".xlsx"]:
                result = await self._convert_excel_to_docx(file_path, output_dir)
            elif suffix == ".pdf":
                result = await self._convert_pdf_to_docx(file_path, output_dir)
            elif suffix in [".png", ".jpg", ".jpeg"]:
                result = await self._convert_image_to_docx(file_path, output_dir)
            elif suffix == ".txt":
                result = await self._convert_text_to_docx(file_path, output_dir)
            else:
                # 使用LibreOffice转换
                result = await self._convert_with_libreoffice(file_path, output_dir)
            
            logger.info(f"格式转换完成: {result['docx_path']}")
            return result
        
        except Exception as e:
            logger.error(f"格式转换失败: {e}")
            raise FormatConversionError(f"格式转换失败: {e}")
    
    async def _convert_word_to_docx(
        self,
        file_path: str,
        output_dir: str
    ) -> Dict[str, Any]:
        """转换Word文档"""
        try:
            from docx import Document
            
            # 使用python-docx打开(仅支持.docx)
            # 对于.doc文件,需要使用LibreOffice
            return await self._convert_with_libreoffice(file_path, output_dir)
        
        except Exception:
            return await self._convert_with_libreoffice(file_path, output_dir)
    
    async def _convert_excel_to_docx(
        self,
        file_path: str,
        output_dir: str
    ) -> Dict[str, Any]:
        """转换Excel文档"""
        try:
            import openpyxl
            from docx import Document
            
            # 打开Excel文件
            wb = openpyxl.load_workbook(file_path)
            
            # 创建Word文档
            doc = Document()
            
            # 添加标题
            doc.add_heading(f"Excel文件: {Path(file_path).name}", level=1)
            
            # 遍历所有工作表
            for sheet_name in wb.sheetnames:
                sheet = wb[sheet_name]
                
                # 添加工作表标题
                doc.add_heading(f"工作表: {sheet_name}", level=2)
                
                # 创建表格
                if sheet.max_row > 0 and sheet.max_column > 0:
                    table = doc.add_table(
                        rows=min(sheet.max_row, 100),  # 限制行数
                        cols=min(sheet.max_column, 20)  # 限制列数
                    )
                    
                    # 填充数据
                    for i, row in enumerate(sheet.iter_rows(max_row=100)):
                        for j, cell in enumerate(row[:20]):
                            if i < len(table.rows) and j < len(table.columns):
                                table.rows[i].cells[j].text = str(cell.value) if cell.value else ""
                
                doc.add_paragraph()  # 添加空行
            
            # 保存文档
            output_path = Path(output_dir) / f"{Path(file_path).stem}.docx"
            doc.save(str(output_path))
            
            return {
                "success": True,
                "docx_path": str(output_path),
                "method": "openpyxl+python-docx",
                "original_format": Path(file_path).suffix
            }
        
        except Exception:
            return await self._convert_with_libreoffice(file_path, output_dir)
    
    async def _convert_pdf_to_docx(
        self,
        file_path: str,
        output_dir: str
    ) -> Dict[str, Any]:
        """转换PDF文档"""
        try:
            import fitz  # PyMuPDF
            from docx import Document
            
            # 打开PDF
            doc_pdf = fitz.open(file_path)
            
            # 创建Word文档
            doc_word = Document()
            
            # 添加标题
            doc_word.add_heading(f"PDF文件: {Path(file_path).name}", level=1)
            
            # 逐页提取文本
            for page_num in range(len(doc_pdf)):
                page = doc_pdf[page_num]
                text = page.get_text()
                
                if text.strip():
                    doc_word.add_heading(f"第 {page_num + 1} 页", level=2)
                    doc_word.add_paragraph(text)
            
            doc_pdf.close()
            
            # 保存文档
            output_path = Path(output_dir) / f"{Path(file_path).stem}.docx"
            doc_word.save(str(output_path))
            
            return {
                "success": True,
                "docx_path": str(output_path),
                "method": "pymupdf+python-docx",
                "original_format": ".pdf"
            }
        
        except Exception:
            return await self._convert_with_libreoffice(file_path, output_dir)
    
    async def _convert_image_to_docx(
        self,
        file_path: str,
        output_dir: str
    ) -> Dict[str, Any]:
        """转换图片"""
        try:
            from docx import Document
            from docx.shared import Inches
            
            # 创建Word文档
            doc = Document()
            
            # 添加标题
            doc.add_heading(f"图片文件: {Path(file_path).name}", level=1)
            
            # 添加图片
            doc.add_picture(file_path, width=Inches(6))
            
            # 保存文档
            output_path = Path(output_dir) / f"{Path(file_path).stem}.docx"
            doc.save(str(output_path))
            
            return {
                "success": True,
                "docx_path": str(output_path),
                "method": "python-docx",
                "original_format": Path(file_path).suffix
            }
        
        except Exception as e:
            raise FormatConversionError(f"图片转换失败: {e}")
    
    async def _convert_text_to_docx(
        self,
        file_path: str,
        output_dir: str
    ) -> Dict[str, Any]:
        """转换文本文件"""
        try:
            from docx import Document
            
            # 读取文本
            with open(file_path, 'r', encoding='utf-8') as f:
                text = f.read()
            
            # 创建Word文档
            doc = Document()
            doc.add_heading(f"文本文件: {Path(file_path).name}", level=1)
            doc.add_paragraph(text)
            
            # 保存文档
            output_path = Path(output_dir) / f"{Path(file_path).stem}.docx"
            doc.save(str(output_path))
            
            return {
                "success": True,
                "docx_path": str(output_path),
                "method": "python-docx",
                "original_format": ".txt"
            }
        
        except Exception as e:
            raise FormatConversionError(f"文本转换失败: {e}")
    
    async def _convert_with_libreoffice(
        self,
        file_path: str,
        output_dir: str
    ) -> Dict[str, Any]:
        """使用LibreOffice转换"""
        if not self.libreoffice_path:
            raise FormatConversionError("LibreOffice未安装或未找到")
        
        try:
            # 执行转换命令
            cmd = [
                self.libreoffice_path,
                "--headless",
                "--convert-to", "docx",
                "--outdir", output_dir,
                file_path
            ]
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                timeout=60
            )
            
            if result.returncode != 0:
                raise FormatConversionError(f"LibreOffice转换失败: {result.stderr.decode()}")
            
            # 获取输出文件路径
            output_path = Path(output_dir) / f"{Path(file_path).stem}.docx"
            
            return {
                "success": True,
                "docx_path": str(output_path),
                "method": "libreoffice",
                "original_format": Path(file_path).suffix
            }
        
        except subprocess.TimeoutExpired:
            raise FormatConversionError("LibreOffice转换超时")
        
        except Exception as e:
            raise FormatConversionError(f"LibreOffice转换失败: {e}")
    
    def is_available(self) -> bool:
        """
        检查转换器是否可用
        
        Returns:
            是否可用
        """
        return self.libreoffice_path is not None
