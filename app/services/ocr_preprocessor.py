"""
图像预处理管道
提供倾斜校正、噪声去除、对比度增强等预处理功能
"""

import io
import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps
from typing import Tuple, Optional
import cv2

from app.core.logger import logger


class ImagePreprocessor:
    """图像预处理器"""
    
    def __init__(self):
        self.default_params = {
            "deskew": True,           # 倾斜校正
            "denoise": True,          # 降噪
            "enhance_contrast": True, # 对比度增强
            "enhance_sharpness": True, # 锐化
            "binarize": False,        # 二值化
            "remove_border": True,    # 去除边框
            "remove_noise": True      # 去除噪点
        }
    
    def process(
        self,
        image: Image.Image,
        params: dict = None
    ) -> Image.Image:
        """
        处理图像
        
        Args:
            image: PIL Image对象
            params: 处理参数
            
        Returns:
            处理后的PIL Image对象
        """
        if params is None:
            params = self.default_params
        
        logger.debug(f"开始图像预处理，参数: {params}")
        
        try:
            # 转换为可处理格式
            img = image.copy()
            
            # 1. 倾斜校正
            if params.get("deskew", True):
                img = self.deskew(img)
            
            # 2. 去除边框
            if params.get("remove_border", True):
                img = self.remove_border(img)
            
            # 3. 降噪
            if params.get("denoise", True):
                img = self.denoise(img)
            
            # 4. 对比度增强
            if params.get("enhance_contrast", True):
                img = self.enhance_contrast(img)
            
            # 5. 锐化
            if params.get("enhance_sharpness", True):
                img = self.enhance_sharpness(img)
            
            # 6. 去除噪点
            if params.get("remove_noise", True):
                img = self.remove_noise(img)
            
            # 7. 可选：二值化
            if params.get("binarize", False):
                img = self.binarize(img)
            
            logger.debug("图像预处理完成")
            return img
            
        except Exception as e:
            logger.error(f"图像预处理失败: {e}")
            return image
    
    def deskew(self, image: Image.Image) -> Image.Image:
        """
        倾斜校正
        
        使用霍夫变换检测图像中的直线，计算倾斜角度并进行校正
        """
        try:
            # 转换为OpenCV格式
            img_array = np.array(image)
            
            # 转换为灰度图
            if len(img_array.shape) == 3:
                gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
            else:
                gray = img_array
            
            # 使用Canny边缘检测
            edges = cv2.Canny(gray, 50, 150, apertureSize=3)
            
            # 霍夫变换检测直线
            lines = cv2.HoughLines(edges, 1, np.pi / 180, 200)
            
            if lines is not None and len(lines) > 0:
                # 计算平均角度
                angles = []
                for line in lines[:10]:  # 只取前10条
                    rho, theta = line[0]
                    angle = np.degrees(theta) - 90
                    angles.append(angle)
                
                median_angle = np.median(angles)
                
                # 旋转校正
                if abs(median_angle) > 0.5:
                    (h, w) = gray.shape[:2]
                    center = (w // 2, h // 2)
                    M = cv2.getRotationMatrix2D(center, median_angle, 1.0)
                    img_array = cv2.warpAffine(
                        img_array, M, (w, h),
                        flags=cv2.INTER_CUBIC,
                        borderMode=cv2.BORDER_REPLICATE
                    )
                    logger.debug(f"倾斜校正: {median_angle:.2f}度")
                
                return Image.fromarray(img_array)
            else:
                logger.debug("未检测到明显的倾斜角度")
                return image
                
        except Exception as e:
            logger.warning(f"倾斜校正失败: {e}")
            return image
    
    def remove_border(self, image: Image.Image, threshold: int = 20) -> Image.Image:
        """
        去除图像边框
        
        检测并去除图像边缘的黑色或白色边框
        """
        try:
            img_array = np.array(image)
            
            if len(img_array.shape) == 3:
                gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
            else:
                gray = img_array
            
            # 计算边缘像素
            h, w = gray.shape
            top = 0
            bottom = h - 1
            left = 0
            right = w - 1
            
            # 查找顶部边界
            for i in range(h):
                if np.mean(gray[i, :]) < 255 - threshold:
                    top = i
                    break
            
            # 查找底部边界
            for i in range(h - 1, -1, -1):
                if np.mean(gray[i, :]) < 255 - threshold:
                    bottom = i
                    break
            
            # 查找左侧边界
            for j in range(w):
                if np.mean(gray[:, j]) < 255 - threshold:
                    left = j
                    break
            
            # 查找右侧边界
            for j in range(w - 1, -1, -1):
                if np.mean(gray[:, j]) < 255 - threshold:
                    right = j
                    break
            
            # 裁剪
            if top < bottom and left < right:
                img_array = img_array[top:bottom, left:right]
                logger.debug(f"去除边框: ({top}, {bottom}, {left}, {right})")
            
            return Image.fromarray(img_array)
            
        except Exception as e:
            logger.warning(f"去除边框失败: {e}")
            return image
    
    def denoise(self, image: Image.Image) -> Image.Image:
        """
        降噪处理
        
        使用非局部均值去噪算法
        """
        try:
            img_array = np.array(image)
            
            # 检查是否为彩色图
            if len(img_array.shape) == 3:
                # 彩色图像去噪
                img_array = cv2.fastNlMeansDenoisingColored(
                    img_array, None, 10, 10, 7, 21
                )
            else:
                # 灰度图像去噪
                img_array = cv2.fastNlMeansDenoising(
                    img_array, None, 10, 7, 21
                )
            
            return Image.fromarray(img_array)
            
        except Exception as e:
            logger.warning(f"降噪失败: {e}")
            # 使用PIL降噪作为备选
            return image.filter(ImageFilter.MedianFilter(size=3))
    
    def enhance_contrast(
        self,
        image: Image.Image,
        factor: float = 1.5
    ) -> Image.Image:
        """
        对比度增强
        """
        try:
            enhancer = ImageEnhance.Contrast(image)
            return enhancer.enhance(factor)
        except Exception as e:
            logger.warning(f"对比度增强失败: {e}")
            return image
    
    def enhance_sharpness(
        self,
        image: Image.Image,
        factor: float = 1.5
    ) -> Image.Image:
        """
        锐化处理
        """
        try:
            enhancer = ImageEnhance.Sharpness(image)
            return enhancer.enhance(factor)
        except Exception as e:
            logger.warning(f"锐化失败: {e}")
            return image
    
    def remove_noise(self, image: Image.Image) -> Image.Image:
        """
        去除小的噪点
        """
        try:
            # 使用形态学操作去除噪点
            img_array = np.array(image)
            
            if len(img_array.shape) == 3:
                gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
            else:
                gray = img_array
            
            # 定义核
            kernel = np.ones((2, 2), np.uint8)
            
            # 闭运算去除小黑洞
            processed = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, kernel)
            
            # 开运算去除小噪点
            processed = cv2.morphologyEx(processed, cv2.MORPH_OPEN, kernel)
            
            if len(img_array.shape) == 3:
                return Image.fromArray(cv2.cvtColor(processed, cv2.COLOR_GRAY2RGB))
            else:
                return Image.fromarray(processed)
                
        except Exception as e:
            logger.warning(f"去除噪点失败: {e}")
            return image
    
    def binarize(
        self,
        image: Image.Image,
        threshold: int = 128,
        method: str = "otsu"
    ) -> Image.Image:
        """
        二值化处理
        
        Args:
            image: 输入图像
            threshold: 手动阈值
            method: 'otsu'自动阈值 或 'manual'手动阈值
        """
        try:
            img_array = np.array(image)
            
            if len(img_array.shape) == 3:
                gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
            else:
                gray = img_array
            
            if method == "otsu":
                # Otsu自动阈值
                _, binary = cv2.threshold(
                    gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
                )
            else:
                # 手动阈值
                _, binary = cv2.threshold(gray, threshold, 255, cv2.THRESH_BINARY)
            
            return Image.fromarray(binary)
            
        except Exception as e:
            logger.warning(f"二值化失败: {e}")
            return image
    
    def remove_watermark(self, image: Image.Image) -> Image.Image:
        """
        去除水印（实验性功能）
        
        使用图像修复技术去除水印
        """
        try:
            img_array = np.array(image)
            
            # 创建水印掩码
            mask = np.zeros(img_array.shape[:2], dtype=np.uint8)
            
            # 简单的水印检测（基于颜色和位置）
            # 实际应用中需要更复杂的检测算法
            
            # 使用INPAINT_TELEA算法修复
            result = cv2.inpaint(img_array, mask, 3, cv2.INPAINT_TELEA)
            
            return Image.fromarray(result)
            
        except Exception as e:
            logger.warning(f"去水印失败: {e}")
            return image


def preprocess_image(
    image_path: str,
    output_path: str = None,
    params: dict = None
) -> Optional[Image.Image]:
    """
    预处理图像文件的便捷函数
    
    Args:
        image_path: 输入图像路径
        output_path: 输出路径（可选）
        params: 处理参数
        
    Returns:
        处理后的图像
    """
    try:
        image = Image.open(image_path)
        preprocessor = ImagePreprocessor()
        result = preprocessor.process(image, params)
        
        if output_path:
            result.save(output_path)
            logger.info(f"预处理后的图像已保存到: {output_path}")
        
        return result
        
    except Exception as e:
        logger.error(f"图像预处理失败: {e}")
        return None


def preprocess_image_bytes(
    image_data: bytes,
    params: dict = None
) -> Optional[bytes]:
    """
    预处理图像字节数据的便捷函数
    
    Args:
        image_data: 图像字节数据
        params: 处理参数
        
    Returns:
        处理后的图像字节数据
    """
    try:
        image = Image.open(io.BytesIO(image_data))
        preprocessor = ImagePreprocessor()
        result = preprocessor.process(image, params)
        
        output = io.BytesIO()
        result.save(output, format=image.format or 'PNG')
        
        return output.getvalue()
        
    except Exception as e:
        logger.error(f"图像预处理失败: {e}")
        return None
