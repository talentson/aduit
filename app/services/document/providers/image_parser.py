import os
from typing import List, Optional
from app.services.document.base import DocumentParser, ParseOptions, ParseResult
from app.core.logger import logger


class ImageParser(DocumentParser):
    def supported_formats(self) -> List[str]:
        return ["png", "jpg", "jpeg", "tiff", "tif", "bmp"]

    async def parse(self, file_path: str, options: Optional[ParseOptions] = None) -> ParseResult:
        opts = options or ParseOptions()
        try:
            text = await self._ocr_extract(file_path, opts)
            metadata = await self.extract_metadata(file_path)
            return ParseResult(
                success=True, format="image", text=text,
                metadata=metadata, pages=1,
            )
        except Exception as e:
            logger.error(f"Image parse failed: {file_path} - {e}")
            return ParseResult(success=False, format="image", text="", error=str(e))

    async def extract_text(self, file_path: str) -> str:
        return await self._ocr_extract(file_path, ParseOptions(ocr_enabled=True))

    async def _ocr_extract(self, file_path: str, options: ParseOptions) -> str:
        try:
            from app.services.ocr_service import ocr_service
            result = await ocr_service.extract_text(file_path)
            return result or ""
        except ImportError:
            pass
        try:
            import pytesseract
            from PIL import Image
            img = Image.open(file_path)
            lang = options.ocr_language if options.ocr_language else "chi_sim+eng"
            return pytesseract.image_to_string(img, lang=lang)
        except ImportError:
            logger.warning("No OCR engine available, returning empty text for image")
            return ""

    async def extract_metadata(self, file_path: str) -> dict:
        metadata = {"filename": os.path.basename(file_path), "size": os.path.getsize(file_path)}
        try:
            from PIL import Image
            with Image.open(file_path) as img:
                metadata["width"] = img.width
                metadata["height"] = img.height
                metadata["format"] = img.format
        except Exception:
            pass
        return metadata