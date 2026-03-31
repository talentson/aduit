"""
OCR服务
支持图片和PDF的文本识别
"""

import os
from typing import Optional, Dict, Any
from pathlib import Path

from app.core.logger import logger


class OCRError(Exception):
    """OCR异常"""
    pass


class OCRService:
    """OCR服务"""
    
    def __init__(
        self,
        tesseract_cmd: Optional[str] = None,
        language: str = "chi_sim+eng"
    ):
        """
        初始化OCR服务
        
        Args:
            tesseract_cmd: Tesseract命令路径
            language: OCR语言(默认中文+英文)
        """
        self.tesseract_cmd = tesseract_cmd
        self.language = language
        
        # 设置Tesseract路径
        if tesseract_cmd:
            os.environ['TESSERACT_CMD'] = tesseract_cmd
    
    async def recognize(
        self,
        file_path: str,
        language: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        识别文件中的文本
        
        Args:
            file_path: 文件路径
            language: OCR语言
            
        Returns:
            识别结果
        """
        logger.info(f"开始OCR识别: {file_path}")
        
        path = Path(file_path)
        
        if not path.exists():
            raise OCRError(f"文件不存在: {file_path}")
        
        # 根据文件类型选择识别方法
        suffix = path.suffix.lower()
        
        if suffix in [".png", ".jpg", ".jpeg"]:
            result = await self._recognize_image(file_path, language)
        elif suffix == ".pdf":
            result = await self._recognize_pdf(file_path, language)
        else:
            raise OCRError(f"不支持的文件格式: {suffix}")
        
        logger.info(f"OCR识别完成: {file_path}, 识别字符数: {len(result.get('text', ''))}")
        
        return result
    
    async def _recognize_image(
        self,
        image_path: str,
        language: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        识别图片中的文本
        
        Args:
            image_path: 图片路径
            language: OCR语言
            
        Returns:
            识别结果
        """
        try:
            import pytesseract
            from PIL import Image
            
            # 打开图片
            image = Image.open(image_path)
            
            # 执行OCR
            text = pytesseract.image_to_string(
                image,
                lang=language or self.language
            )
            
            # 获取置信度
            data = pytesseract.image_to_data(
                image,
                lang=language or self.language,
                output_type=pytesseract.Output.DICT
            )
            
            # 计算平均置信度
            confidences = [int(conf) for conf in data['conf'] if int(conf) > 0]
            avg_confidence = sum(confidences) / len(confidences) if confidences else 0
            
            return {
                "text": text.strip(),
                "confidence": avg_confidence,
                "method": "tesseract",
                "language": language or self.language
            }
        
        except ImportError:
            logger.warning("pytesseract未安装,使用模拟OCR")
            return await self._mock_ocr(image_path)
        
        except Exception as e:
            logger.error(f"图片OCR失败: {e}")
            raise OCRError(f"图片OCR失败: {e}")
    
    async def _recognize_pdf(
        self,
        pdf_path: str,
        language: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        识别PDF中的文本
        
        Args:
            pdf_path: PDF路径
            language: OCR语言
            
        Returns:
            识别结果
        """
        try:
            import fitz  # PyMuPDF
            
            # 打开PDF
            doc = fitz.open(pdf_path)
            
            all_text = []
            total_confidence = 0
            page_count = 0
            
            # 逐页提取文本
            for page_num in range(len(doc)):
                page = doc[page_num]
                
                # 提取文本
                text = page.get_text()
                
                if text.strip():
                    all_text.append(text)
                    total_confidence += 100  # PDF文本提取置信度设为100
                    page_count += 1
                else:
                    # 如果没有文本,尝试OCR图片
                    # 将页面转换为图片
                    pix = page.get_pixmap()
                    img_data = pix.tobytes("png")
                    
                    # 保存临时图片
                    temp_img = f"/tmp/pdf_page_{page_num}.png"
                    with open(temp_img, "wb") as f:
                        f.write(img_data)
                    
                    # OCR识别
                    try:
                        result = await self._recognize_image(temp_img, language)
                        all_text.append(result["text"])
                        total_confidence += result.get("confidence", 0)
                        page_count += 1
                        
                        # 删除临时文件
                        os.remove(temp_img)
                    except Exception as e:
                        logger.warning(f"PDF页面 {page_num} OCR失败: {e}")
            
            doc.close()
            
            # 合并所有文本
            full_text = "\n\n".join(all_text)
            
            # 计算平均置信度
            avg_confidence = total_confidence / page_count if page_count > 0 else 0
            
            return {
                "text": full_text.strip(),
                "confidence": avg_confidence,
                "method": "pdf_extract+ocr",
                "language": language or self.language,
                "pages": len(all_text)
            }
        
        except ImportError:
            logger.warning("PyMuPDF未安装,使用模拟OCR")
            return await self._mock_ocr(pdf_path)
        
        except Exception as e:
            logger.error(f"PDF OCR失败: {e}")
            raise OCRError(f"PDF OCR失败: {e}")
    
    async def _mock_ocr(self, file_path: str) -> Dict[str, Any]:
        """
        模拟OCR(用于测试)
        
        Args:
            file_path: 文件路径
            
        Returns:
            模拟结果
        """
        return {
            "text": f"[模拟OCR结果] 文件: {file_path}",
            "confidence": 50,
            "method": "mock",
            "language": self.language
        }
    
    def get_supported_languages(self) -> list:
        """
        获取支持的语言列表
        
        Returns:
            语言列表
        """
        try:
            import pytesseract
            return pytesseract.get_languages()
        except Exception:
            return ["chi_sim", "eng", "chi_sim+eng"]
    
    def is_available(self) -> bool:
        """
        检查OCR服务是否可用
        
        Returns:
            是否可用
        """
        try:
            import pytesseract
            return True
        except ImportError:
            return False
