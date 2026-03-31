import os
import io
from typing import List, Optional, Tuple, Dict, Any
from dataclasses import dataclass
from enum import Enum
import numpy as np


class OCREngine(str, Enum):
    PADDLE = "paddle"
    TESSERACT = "tesseract"
    EASY_OCR = "easyocr"
    FALLBACK = "fallback"


@dataclass
class OCRResult:
    text: str
    confidence: float
    bounding_boxes: List[Dict[str, Any]]
    language: str
    engine: OCREngine
    page_num: Optional[int] = None


@dataclass
class DocumentBlock:
    block_type: str
    text: str
    bbox: Tuple[int, int, int, int]
    children: List['DocumentBlock']
    metadata: Dict[str, Any]


class EnhancedOCREngine:
    DEFAULT_CONFIDENCE_THRESHOLD = 0.95

    def __init__(
        self,
        use_gpu: bool = False,
        languages: List[str] = None,
        confidence_threshold: float = None
    ):
        self.use_gpu = use_gpu
        self.languages = languages or ['chinese', 'english']
        self.confidence_threshold = confidence_threshold or self.DEFAULT_CONFIDENCE_THRESHOLD
        self._engines = {}
        self._init_engines()

    def _init_engines(self):
        self._engines[OCREngine.PADDLE] = self._init_paddleocr()
        self._engines[OCREngine.TESSERACT] = self._init_tesseract()
        self._engines[OCREngine.EASY_OCR] = self._init_easyocr()

    def _init_paddleocr(self) -> Optional[Any]:
        try:
            from paddleocr import PaddleOCR
            return PaddleOCR(
                use_angle_cls=True,
                lang='chinese_cht',
                use_gpu=self.use_gpu,
                show_log=False,
                det_db_thresh=0.3,
                det_db_box_thresh=0.5,
                rec_batch_num=16
            )
        except ImportError:
            return None

    def _init_tesseract(self) -> Optional[Any]:
        try:
            import pytesseract
            from PIL import Image
            return {"pytesseract": pytesseract, "PIL": Image}
        except ImportError:
            return None

    def _init_easyocr(self) -> Optional[Any]:
        try:
            import easyocr
            return easyocr.Reader(
                self.languages,
                gpu=self.use_gpu,
                model_storage_directory='./models/easyocr'
            )
        except ImportError:
            return None

    def recognize(
        self,
        image_source: Any,
        options: Dict[str, Any] = None
    ) -> OCRResult:
        options = options or {}

        if isinstance(image_source, str):
            image = self._load_image(image_source)
        elif isinstance(image_source, np.ndarray):
            image = image_source
        else:
            image = image_source

        preprocessed = self._preprocess_image(image)

        primary_result = self._recognize_with_paddle(preprocessed)
        if primary_result and primary_result.confidence >= self.confidence_threshold:
            return self._postprocess_result(primary_result, options)

        secondary_result = self._recognize_with_easyocr(preprocessed)
        if secondary_result and secondary_result.confidence >= self.confidence_threshold:
            return self._postprocess_result(secondary_result, options)

        if primary_result and secondary_result:
            return self._merge_results(primary_result, secondary_result, options)

        return primary_result or secondary_result or self._create_empty_result()

    def _load_image(self, image_path: str) -> np.ndarray:
        try:
            from PIL import Image
            import cv2
            pil_image = Image.open(image_path)
            return cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2BGR)
        except Exception:
            from PIL import Image
            return np.array(Image.open(image_path))

    def _preprocess_image(self, image: np.ndarray) -> np.ndarray:
        import cv2

        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image

        denoised = cv2.fastNlMeansDenoising(gray, None, 10, 7, 21)

        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(denoised)

        edges = cv2.Canny(enhanced, 50, 150)
        lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=100, minLineLength=50, maxLineGap=10)

        angle = 0.0
        if lines is not None and len(lines) > 0:
            angles = []
            for line in lines:
                x1, y1, x2, y2 = line[0]
                angle = np.arctan2(y2 - y1, x2 - x1) * 180 / np.pi
                angles.append(angle)
            angle = np.median(angles)

        if abs(angle) > 0.5:
            h, w = enhanced.shape
            center = (w // 2, h // 2)
            M = cv2.getRotationMatrix2D(center, angle, 1.0)
            rotated = cv2.warpAffine(enhanced, M, (w, h), flags=cv2.INTER_CUBIC, borderValue=255)
        else:
            rotated = enhanced

        binary = cv2.adaptiveThreshold(
            rotated, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY, 11, 2
        )

        kernel = np.ones((1, 1), np.uint8)
        cleaned = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)

        return cleaned

    def _recognize_with_paddle(self, image: np.ndarray) -> Optional[OCRResult]:
        engine = self._engines.get(OCREngine.PADDLE)
        if not engine:
            return None

        try:
            import cv2
            result = engine.ocr(image, cls=True)

            if not result or not result[0]:
                return None

            texts = []
            boxes = []
            confidences = []

            for line in result[0]:
                if line:
                    box = line[0]
                    text = line[1][0]
                    confidence = line[1][1]

                    texts.append(text)
                    boxes.append({
                        'x1': int(box[0][0]),
                        'y1': int(box[0][1]),
                        'x2': int(box[2][0]),
                        'y2': int(box[2][1])
                    })
                    confidences.append(confidence)

            full_text = '\n'.join(texts)
            avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0

            return OCRResult(
                text=full_text,
                confidence=avg_confidence,
                bounding_boxes=boxes,
                language='chinese+english',
                engine=OCREngine.PADDLE
            )
        except Exception:
            return None

    def _recognize_with_easyocr(self, image: np.ndarray) -> Optional[OCRResult]:
        engine = self._engines.get(OCREngine.EASY_OCR)
        if not engine:
            return None

        try:
            import cv2
            rgb_image = cv2.cvtColor(image, cv2.COLOR_GRAY2RGB) if len(image.shape) == 2 else image
            result = engine.readtext(rgb_image)

            texts = []
            boxes = []
            confidences = []

            for detection in result:
                box = detection[0]
                text = detection[1]
                confidence = detection[2]

                if confidence > 0.3:
                    texts.append(text)
                    boxes.append({
                        'x1': int(min(p[0] for p in box)),
                        'y1': int(min(p[1] for p in box)),
                        'x2': int(max(p[0] for p in box)),
                        'y2': int(max(p[1] for p in box))
                    })
                    confidences.append(confidence)

            full_text = ' '.join(texts)
            avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0

            return OCRResult(
                text=full_text,
                confidence=avg_confidence,
                bounding_boxes=boxes,
                language='chinese+english',
                engine=OCREngine.EASY_OCR
            )
        except Exception:
            return None

    def _merge_results(
        self,
        result1: OCRResult,
        result2: OCRResult,
        options: Dict[str, Any]
    ) -> OCRResult:
        combined_text = result1.text + '\n' + result2.text
        avg_confidence = (result1.confidence + result2.confidence) / 2
        combined_boxes = result1.bounding_boxes + result2.bounding_boxes

        return OCRResult(
            text=combined_text,
            confidence=avg_confidence,
            bounding_boxes=combined_boxes,
            language='chinese+english',
            engine=OCREngine.FALLBACK
        )

    def _postprocess_result(self, result: OCRResult, options: Dict[str, Any]) -> OCRResult:
        preserve_layout = options.get('preserve_layout', True)

        if preserve_layout:
            result.text = self._restore_layout(result)

        result.text = self._clean_text(result.text)

        return result

    def _restore_layout(self, result: OCRResult) -> str:
        if not result.bounding_boxes:
            return result.text

        boxes = sorted(result.bounding_boxes, key=lambda x: (x['y1'], x['x1']))

        lines = []
        current_line = []
        current_y = None
        line_height_threshold = 20

        for box in boxes:
            y1 = box['y1']

            if current_y is None:
                current_y = y1
                current_line.append(box)
            elif abs(y1 - current_y) <= line_height_threshold:
                current_line.append(box)
            else:
                current_line.sort(key=lambda x: x['x1'])
                lines.append(current_line)
                current_line = [box]
                current_y = y1

        if current_line:
            current_line.sort(key=lambda x: x['x1'])
            lines.append(current_line)

        return '\n'.join([' '.join([b.get('text', '') for b in line]) for line in lines])

    def _clean_text(self, text: str) -> str:
        lines = text.split('\n')
        cleaned_lines = []

        for line in lines:
            line = line.strip()
            if line:
                cleaned_lines.append(line)

        return '\n'.join(cleaned_lines)

    def _create_empty_result(self) -> OCRResult:
        return OCRResult(
            text="",
            confidence=0.0,
            bounding_boxes=[],
            language="unknown",
            engine=OCREngine.FALLBACK
        )

    def recognize_pdf_pages(
        self,
        pdf_path: str,
        options: Dict[str, Any] = None
    ) -> List[OCRResult]:
        results = []

        try:
            import fitz
        except ImportError:
            try:
                import PyMuPDF as fitz
            except ImportError:
                return results

        doc = fitz.open(pdf_path)

        for page_num in range(len(doc)):
            page = doc[page_num]

            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
            img_data = pix.tobytes("png")
            img = self._png_to_numpy(img_data)

            result = self.recognize(img, options)
            result.page_num = page_num + 1
            results.append(result)

        doc.close()
        return results

    def _png_to_numpy(self, png_data: bytes) -> np.ndarray:
        import cv2
        import numpy as np
        from PIL import Image
        import io

        img = Image.open(io.BytesIO(png_data))
        return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

    def extract_tables(self, image: np.ndarray) -> List[List[str]]:
        try:
            import cv2
            import numpy as np

            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image

            edges = cv2.Canny(gray, 50, 150)
            contours, _ = cv2.findContours(edges, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)

            table_cells = []
            for contour in contours:
                x, y, w, h = cv2.boundingRect(contour)
                if w > 50 and h > 20:
                    table_cells.append((x, y, w, h))

            if not table_cells:
                return []

            table_cells.sort(key=lambda x: (x[1], x[0]))

            rows = []
            current_row = []
            last_y = None

            for cell in table_cells:
                x, y, w, h = cell
                if last_y is None or abs(y - last_y) <= 10:
                    current_row.append(cell)
                    last_y = y
                else:
                    current_row.sort(key=lambda x: x[0])
                    rows.append(current_row)
                    current_row = [cell]
                    last_y = y

            if current_row:
                current_row.sort(key=lambda x: x[0])
                rows.append(current_row)

            table_data = []
            for row in rows:
                row_data = []
                for x, y, w, h in row:
                    cell_image = gray[y:y+h, x:x+w]
                    text = self.recognize(cell_image).text
                    row_data.append(text.strip())
                table_data.append(row_data)

            return table_data

        except Exception:
            return []

    def get_supported_formats(self) -> List[str]:
        return ['.png', '.jpg', '.jpeg', '.bmp', '.tiff', '.pdf']

    def is_engine_available(self, engine: OCREngine) -> bool:
        return self._engines.get(engine) is not None

    def get_accuracy_report(self, test_images: List[str]) -> Dict[str, float]:
        total_confidence = 0.0
        count = 0

        for img_path in test_images:
            result = self.recognize(img_path)
            if result.confidence > 0:
                total_confidence += result.confidence
                count += 1

        avg_confidence = total_confidence / count if count > 0 else 0.0

        return {
            'average_confidence': avg_confidence,
            'accuracy_percentage': avg_confidence * 100,
            'images_processed': count,
            'meets_threshold': avg_confidence >= self.confidence_threshold
        }