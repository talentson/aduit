"""
增强版OCR服务模块
支持多种OCR服务：腾讯云、阿里云、百度云、本地Tesseract
提供OCR预处理管道和表格识别能力
"""

import base64
import hashlib
import io
import os
import time
from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from PIL import Image
import numpy as np

from app.core.logger import logger


class OCRServiceType(Enum):
    """OCR服务类型"""
    TESSERACT = "tesseract"       # 本地Tesseract
    TENCENT = "tencent"           # 腾讯云OCR
    ALIBABA = "alibaba"          # 阿里云OCR
    BAIDU = "baidu"              # 百度OCR


@dataclass
class OCRResult:
    """OCR识别结果"""
    text: str                      # 识别文本
    confidence: float              # 置信度
    boxes: List[Dict] = field(default_factory=list)  # 文本框位置
    tables: List[Dict] = field(default_factory=list)  # 表格结构
    service_type: str = ""         # 使用的服务类型
    processing_time: float = 0.0   # 处理耗时


@dataclass
class OCRConfig:
    """OCR配置"""
    service_type: OCRServiceType = OCRServiceType.TESSERACT
    
    # Tesseract配置
    tesseract_lang: str = "chi_sim+eng"
    tesseract_path: str = ""
    
    # 腾讯云配置
    tencent_secret_id: str = ""
    tencent_secret_key: str = ""
    tencent_region: str = "ap-guangzhou"
    
    # 阿里云配置
    alibaba_access_key_id: str = ""
    alibaba_access_key_secret: str = ""
    alibaba_endpoint: str = "ocr.cn-hangzhou.aliyuncs.com"
    
    # 百度OCR配置
    baidu_api_key: str = ""
    baidu_secret_key: str = ""
    
    # 通用配置
    enable_preprocessing: bool = True
    enable_table_detection: bool = True
    timeout: int = 30


class OCRService(ABC):
    """OCR服务抽象基类"""
    
    def __init__(self, config: OCRConfig):
        self.config = config
    
    @abstractmethod
    def recognize(self, image_data: bytes) -> OCRResult:
        """识别图像中的文字"""
        pass
    
    @abstractmethod
    def recognize_table(self, image_data: bytes) -> OCRResult:
        """识别表格"""
        pass
    
    def preprocess(self, image: Image.Image) -> Image.Image:
        """图像预处理"""
        if not self.config.enable_preprocessing:
            return image
        
        # 转换为RGB
        if image.mode != 'RGB':
            image = image.convert('RGB')
        
        # 使用预处理管道
        from app.services.ocr_preprocessor import ImagePreprocessor
        preprocessor = ImagePreprocessor()
        return preprocessor.process(image)


class TesseractOCRService(OCRService):
    """Tesseract本地OCR服务"""
    
    def __init__(self, config: OCRConfig):
        super().__init__(config)
        self._client = None
    
    def _get_client(self):
        """获取Tesseract客户端"""
        if self._client is None:
            try:
                import pytesseract
                if self.config.tesseract_path:
                    pytesseract.pytesseract.tesseract_cmd = self.config.tesseract_path
                self._client = pytesseract
            except ImportError:
                logger.error("pytesseract未安装")
                raise
        return self._client
    
    def recognize(self, image_data: bytes) -> OCRResult:
        """识别文字"""
        start_time = time.time()
        
        try:
            image = Image.open(io.BytesIO(image_data))
            image = self.preprocess(image)
            
            client = self._get_client()
            
            # 获取所有文本
            text = client.image_to_string(
                image,
                lang=self.config.tesseract_lang
            )
            
            # 获取置信度
            data = client.image_to_data(
                image,
                lang=self.config.tesseract_lang,
                output_type=client.Output.DICT
            )
            
            confidences = [int(conf) for conf in data['conf'] if conf != '-1']
            avg_confidence = sum(confidences) / len(confidences) / 100.0 if confidences else 0
            
            # 获取文本框位置
            boxes = []
            for i, txt in enumerate(data['text']):
                if txt.strip():
                    boxes.append({
                        'text': txt,
                        'x': data['left'][i],
                        'y': data['top'][i],
                        'width': data['width'][i],
                        'height': data['height'][i],
                        'confidence': data['conf'][i] / 100.0
                    })
            
            return OCRResult(
                text=text.strip(),
                confidence=avg_confidence,
                boxes=boxes,
                service_type=OCRServiceType.TESSERACT.value,
                processing_time=time.time() - start_time
            )
            
        except Exception as e:
            logger.error(f"Tesseract识别失败: {e}")
            return OCRResult(
                text="",
                confidence=0.0,
                error=str(e),
                service_type=OCRServiceType.TESSERACT.value,
                processing_time=time.time() - start_time
            )
    
    def recognize_table(self, image_data: bytes) -> OCRResult:
        """识别表格"""
        start_time = time.time()
        
        try:
            image = Image.open(io.BytesIO(image_data))
            image = self.preprocess(image)
            
            client = self._get_client()
            
            # 尝试表格识别
            tables = []
            
            # 使用Tesseract的表格检测
            try:
                # 获取结构化数据
                data = client.image_to_data(
                    image,
                    lang=self.config.tesseract_lang,
                    output_type=client.Output.DICT
                )
                
                # 简单表格检测：按行分组
                lines = {}
                for i, txt in enumerate(data['text']):
                    if txt.strip():
                        y = data['top'][i] // 20  # 按20像素行高分组
                        if y not in lines:
                            lines[y] = []
                        lines[y].append({
                            'text': txt,
                            'x': data['left'][i]
                        })
                
                # 构建表格
                table_data = []
                for y in sorted(lines.keys()):
                    row = sorted(lines[y], key=lambda x: x['x'])
                    table_data.append([cell['text'] for cell in row])
                
                if table_data:
                    tables.append({
                        'rows': table_data,
                        'type': 'detected'
                    })
                    
            except Exception as e:
                logger.warning(f"表格检测失败: {e}")
            
            return OCRResult(
                text="",
                confidence=0.8,
                tables=tables,
                service_type=OCRServiceType.TESSERACT.value,
                processing_time=time.time() - start_time
            )
            
        except Exception as e:
            logger.error(f"Tesseract表格识别失败: {e}")
            return OCRResult(
                text="",
                confidence=0.0,
                error=str(e),
                service_type=OCRServiceType.TESSERACT.value,
                processing_time=time.time() - start_time
            )


class TencentCloudOCRService(OCRService):
    """腾讯云OCR服务"""
    
    def __init__(self, config: OCRConfig):
        super().__init__(config)
        self._client = None
    
    def _get_client(self):
        """获取腾讯云客户端"""
        if self._client is None:
            try:
                from tencentcloud.ocr.v20190619 import ocr_client, models
                from tencentcloud.common import credential
                from tencentcloud.common.profile.client_profile import ClientProfile
                from tencentcloud.common.profile.http_profile import HttpProfile
                
                cred = credential.Credential(
                    self.config.tencent_secret_id,
                    self.config.tencent_secret_key
                )
                
                httpProfile = HttpProfile()
                httpProfile.endpoint = "ocr.tencentcloudapi.com"
                
                clientProfile = ClientProfile()
                clientProfile.httpProfile = httpProfile
                
                self._client = ocr_client.OcrClient(cred, self.config.tencent_region, clientProfile)
                self._models = models
            except ImportError:
                logger.error("tencentcloud-sdk-python-v3未安装")
                raise
        return self._client
    
    def recognize(self, image_data: bytes) -> OCRResult:
        """通用OCR识别"""
        start_time = time.time()
        
        try:
            client = self._get_client()
            
            req = self._models.RecognizeTextRequest()
            req.ImageBase64 = base64.b64encode(image_data).decode('utf-8')
            req.LanguageType = "zh-CN"
            req.IsWords = True
            
            resp = client.RecognizeText(req)
            
            text_parts = []
            boxes = []
            
            for item in resp.TextDetections:
                text_parts.append(item.DetectedText)
                boxes.append({
                    'text': item.DetectedText,
                    'x': item.DetectedBox,
                    'confidence': item.Confidence / 100.0
                })
            
            return OCRResult(
                text="\n".join(text_parts),
                confidence=resp.Angle / 90.0 if hasattr(resp, 'Angle') else 0.9,
                boxes=boxes,
                service_type=OCRServiceType.TENCENT.value,
                processing_time=time.time() - start_time
            )
            
        except Exception as e:
            logger.error(f"腾讯云OCR识别失败: {e}")
            return OCRResult(
                text="",
                confidence=0.0,
                error=str(e),
                service_type=OCRServiceType.TENCENT.value,
                processing_time=time.time() - start_time
            )
    
    def recognize_table(self, image_data: bytes) -> OCRResult:
        """表格OCR识别"""
        start_time = time.time()
        
        try:
            client = self._get_client()
            
            req = self._models.RecognizeTableOCRRequest()
            req.ImageBase64 = base64.b64encode(image_data).decode('utf-8')
            req.IsReturnText = True
            req CoordType = "pixel"
            
            resp = client.RecognizeTableOCR(req)
            
            tables = []
            for table in resp.TableDetections:
                tables.append({
                    'rows': table.Rows,
                    'cols': table.Cols,
                    'type': table.Type,
                    'confidence': table.Confidence / 100.0
                })
            
            return OCRResult(
                text="",
                confidence=0.95,
                tables=tables,
                service_type=OCRServiceType.TENCENT.value,
                processing_time=time.time() - start_time
            )
            
        except Exception as e:
            logger.error(f"腾讯云表格OCR识别失败: {e}")
            return OCRResult(
                text="",
                confidence=0.0,
                error=str(e),
                service_type=OCRServiceType.TENCENT.value,
                processing_time=time.time() - start_time
            )


class AlibabaCloudOCRService(OCRService):
    """阿里云OCR服务"""
    
    def __init__(self, config: OCRConfig):
        super().__init__(config)
    
    def _sign(self, params: Dict, access_secret: str) -> str:
        """生成签名"""
        import hmac
        import hashlib
        
        sorted_params = sorted(params.items())
        query_string = "&".join([
            f"{k}={v}" for k, v in sorted_params
        ])
        
        string_to_sign = f"POST&%2F&{query_string}"
        signature = hmac.new(
            (access_secret + "&").encode('utf-8'),
            string_to_sign.encode('utf-8'),
            hashlib.sha1
        ).digest()
        
        return base64.b64encode(signature).decode('utf-8')
    
    def recognize(self, image_data: bytes) -> OCRResult:
        """通用OCR识别"""
        start_time = time.time()
        
        try:
            import requests
            
            params = {
                'Format': 'JSON',
                'Version': '2021-11-11',
                'AccessKeyId': self.config.alibaba_access_key_id,
                'SignatureMethod': 'HMAC-SHA1',
                'Timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                'SignatureVersion': '1.0',
                'SignatureNonce': str(time.time()),
                'Action': 'RecognizeText',
                'ImageType': 'base64',
                'ImageURL': '',
                'ImageBase64': base64.b64encode(image_data).decode('utf-8'),
                'ServiceType': 'advanced'
            }
            
            params['Signature'] = self._sign(params, self.config.alibaba_access_key_secret)
            
            response = requests.post(
                f"https://{self.config.alibaba_endpoint}/",
                data=params,
                timeout=self.config.timeout
            )
            
            result = response.json()
            
            if 'Data' in result:
                text_parts = []
                for item in result['Data'].get('TextDetections', []):
                    text_parts.append(item['DetectedText'])
                
                return OCRResult(
                    text="\n".join(text_parts),
                    confidence=0.9,
                    service_type=OCRServiceType.ALIBABA.value,
                    processing_time=time.time() - start_time
                )
            
            return OCRResult(
                text="",
                confidence=0.0,
                error="OCR识别失败",
                service_type=OCRServiceType.ALIBABA.value,
                processing_time=time.time() - start_time
            )
            
        except Exception as e:
            logger.error(f"阿里云OCR识别失败: {e}")
            return OCRResult(
                text="",
                confidence=0.0,
                error=str(e),
                service_type=OCRServiceType.ALIBABA.value,
                processing_time=time.time() - start_time
            )
    
    def recognize_table(self, image_data: bytes) -> OCRResult:
        """表格OCR识别"""
        start_time = time.time()
        
        try:
            import requests
            
            params = {
                'Format': 'JSON',
                'Version': '2021-11-11',
                'AccessKeyId': self.config.alibaba_access_key_id,
                'SignatureMethod': 'HMAC-SHA1',
                'Timestamp': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                'SignatureVersion': '1.0',
                'SignatureNonce': str(time.time()),
                'Action': 'RecognizeTable',
                'ImageType': 'base64',
                'ImageBase64': base64.b64encode(image_data).decode('utf-8')
            }
            
            params['Signature'] = self._sign(params, self.config.alibaba_access_key_secret)
            
            response = requests.post(
                f"https://{self.config.alibaba_endpoint}/",
                data=params,
                timeout=self.config.timeout
            )
            
            result = response.json()
            
            return OCRResult(
                text="",
                confidence=0.9,
                tables=result.get('Data', {}).get('Tables', []),
                service_type=OCRServiceType.ALIBABA.value,
                processing_time=time.time() - start_time
            )
            
        except Exception as e:
            logger.error(f"阿里云表格OCR识别失败: {e}")
            return OCRResult(
                text="",
                confidence=0.0,
                error=str(e),
                service_type=OCRServiceType.ALIBABA.value,
                processing_time=time.time() - start_time
            )


class BaiduOCRService(OCRService):
    """百度OCR服务"""
    
    def __init__(self, config: OCRConfig):
        super().__init__(config)
        self._token = None
        self._token_expires = 0
    
    def _get_token(self) -> str:
        """获取访问令牌"""
        if self._token and time.time() < self._token_expires:
            return self._token
        
        try:
            import requests
            
            response = requests.get(
                "https://aip.baidubce.com/oauth/2.0/token",
                params={
                    'grant_type': 'client_credentials',
                    'client_id': self.config.baidu_api_key,
                    'client_secret': self.config.baidu_secret_key
                }
            )
            
            result = response.json()
            self._token = result['access_token']
            self._token_expires = time.time() + result.get('expires_in', 2592000)
            
            return self._token
            
        except Exception as e:
            logger.error(f"获取百度OCR token失败: {e}")
            raise
    
    def recognize(self, image_data: bytes) -> OCRResult:
        """通用OCR识别"""
        start_time = time.time()
        
        try:
            import requests
            
            token = self._get_token()
            
            response = requests.post(
                "https://aip.baidubce.com/rest/2.0/ocr/v1/general_basic",
                params={'access_token': token},
                data={'image': base64.b64encode(image_data)},
                headers={'Content-Type': 'application/x-www-form-urlencoded'}
            )
            
            result = response.json()
            
            if 'words_result' in result:
                text_parts = [item['words'] for item in result['words_result']]
                
                return OCRResult(
                    text="\n".join(text_parts),
                    confidence=result.get('words_result_num', 0) / max(len(text_parts), 1),
                    service_type=OCRServiceType.BAIDU.value,
                    processing_time=time.time() - start_time
                )
            
            return OCRResult(
                text="",
                confidence=0.0,
                error="OCR识别失败",
                service_type=OCRServiceType.BAIDU.value,
                processing_time=time.time() - start_time
            )
            
        except Exception as e:
            logger.error(f"百度OCR识别失败: {e}")
            return OCRResult(
                text="",
                confidence=0.0,
                error=str(e),
                service_type=OCRServiceType.BAIDU.value,
                processing_time=time.time() - start_time
            )
    
    def recognize_table(self, image_data: bytes) -> OCRResult:
        """表格OCR识别"""
        start_time = time.time()
        
        try:
            import requests
            
            token = self._get_token()
            
            response = requests.post(
                "https://aip.baidubce.com/rest/2.0/ocr/v1/table Recognition",
                params={'access_token': token},
                data={'image': base64.b64encode(image_data)},
                headers={'Content-Type': 'application/x-www-form-urlencoded'}
            )
            
            result = response.json()
            
            return OCRResult(
                text="",
                confidence=0.9,
                tables=result.get('table_result', {}).get('body', []),
                service_type=OCRServiceType.BAIDU.value,
                processing_time=time.time() - start_time
            )
            
        except Exception as e:
            logger.error(f"百度表格OCR识别失败: {e}")
            return OCRResult(
                text="",
                confidence=0.0,
                error=str(e),
                service_type=OCRServiceType.BAIDU.value,
                processing_time=time.time() - start_time
            )


class OCRServiceFactory:
    """OCR服务工厂"""
    
    _services: Dict[OCRServiceType, OCRService] = {}
    _config: Optional[OCRConfig] = None
    
    @classmethod
    def initialize(cls, config: OCRConfig):
        """初始化OCR服务"""
        cls._config = config
        cls._services.clear()
        
        # 根据配置创建主服务
        service = cls._create_service(config.service_type)
        if service:
            cls._services[config.service_type] = service
        
        # 创建备用服务
        if config.service_type != OCRServiceType.TESSERACT:
            try:
                fallback_config = OCRConfig(service_type=OCRServiceType.TESSERACT)
                cls._services[OCRServiceType.TESSERACT] = TesseractOCRService(fallback_config)
            except Exception as e:
                logger.warning(f"创建备用Tesseract服务失败: {e}")
    
    @classmethod
    def _create_service(cls, service_type: OCRServiceType) -> Optional[OCRService]:
        """创建OCR服务"""
        if cls._config is None:
            cls._config = OCRConfig()
        
        try:
            if service_type == OCRServiceType.TESSERACT:
                return TesseractOCRService(cls._config)
            elif service_type == OCRServiceType.TENCENT:
                return TencentCloudOCRService(cls._config)
            elif service_type == OCRServiceType.ALIBABA:
                return AlibabaCloudOCRService(cls._config)
            elif service_type == OCRServiceType.BAIDU:
                return BaiduOCRService(cls._config)
        except Exception as e:
            logger.error(f"创建{service_type.value} OCR服务失败: {e}")
            return None
    
    @classmethod
    def get_service(cls, service_type: OCRServiceType = None) -> Optional[OCRService]:
        """获取OCR服务"""
        if service_type is None:
            if cls._config:
                service_type = cls._config.service_type
            else:
                service_type = OCRServiceType.TESSERACT
        
        # 尝试获取指定服务
        if service_type in cls._services:
            return cls._services[service_type]
        
        # 尝试创建
        service = cls._create_service(service_type)
        if service:
            cls._services[service_type] = service
            return service
        
        # 尝试备用服务
        for backup_type, backup_service in cls._services.items():
            if backup_type != service_type:
                logger.warning(f"使用备用OCR服务: {backup_type.value}")
                return backup_service
        
        return None
    
    @classmethod
    def recognize(cls, image_data: bytes, service_type: OCRServiceType = None) -> OCRResult:
        """识别文字（自动选择可用服务）"""
        service = cls.get_service(service_type)
        
        if service is None:
            return OCRResult(
                text="",
                confidence=0.0,
                error="没有可用的OCR服务"
            )
        
        return service.recognize(image_data)
    
    @classmethod
    def recognize_with_fallback(cls, image_data: bytes) -> OCRResult:
        """使用降级策略识别"""
        tried_services = set()
        
        # 尝试所有可用服务
        for service_type, service in cls._services.items():
            if service_type not in tried_services:
                tried_services.add(service_type)
                try:
                    result = service.recognize(image_data)
                    if result.confidence > 0.5:
                        return result
                except Exception as e:
                    logger.warning(f"服务{service_type.value}识别失败: {e}")
        
        # 所有服务都失败
        return OCRResult(
            text="",
            confidence=0.0,
            error="所有OCR服务均失败"
        )
    
    @classmethod
    def recognize_table(cls, image_data: bytes, service_type: OCRServiceType = None) -> OCRResult:
        """识别表格"""
        service = cls.get_service(service_type)
        
        if service is None:
            return OCRResult(
                text="",
                confidence=0.0,
                error="没有可用的OCR服务"
            )
        
        return service.recognize_table(image_data)


# 便捷函数
def recognize_text(image_data: bytes, service_type: OCRServiceType = None) -> OCRResult:
    """识别文字"""
    return OCRServiceFactory.recognize(image_data, service_type)


def recognize_table(image_data: bytes, service_type: OCRServiceType = None) -> OCRResult:
    """识别表格"""
    return OCRServiceFactory.recognize_table(image_data, service_type)


def initialize_ocr(config: OCRConfig):
    """初始化OCR服务"""
    OCRServiceFactory.initialize(config)
