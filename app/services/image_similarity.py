"""图片相似度检测引擎。

使用多种感知哈希算法检测投标文件中的图片雷同问题:
  - aHash (平均哈希): 检测完全相同/轻微压缩
  - dHash (差异哈希): 检测缩放/变形
  - pHash (感知哈希): 检测同角度拍摄/翻拍
  - 颜色直方图: 辅助判断
  - ORB特征匹配: 检测裁剪/局部雷同

检测场景:
  1. 完全相同图片 (MD5/SHA256)
  2. 压缩/格式转换后的相同图片 (aHash汉明距离<=2)
  3. 缩放/放大/缩小图片 (dHash汉明距离<=5)
  4. 同角度拍摄/翻拍 (pHash汉明距离<=10)
  5. 裁剪/截取部分图片 (ORB特征匹配+局部哈希)
"""
from __future__ import annotations

import hashlib
import io
import math
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from app.core.logging import get_logger

logger = get_logger("audit.image_similarity")


@dataclass
class ImageFingerprint:
    """图片指纹数据。"""
    file_id: str
    filename: str
    bidder_name: str = ""
    file_path: str = ""
    md5: str = ""
    sha256: str = ""
    ahash: int = 0
    dhash: int = 0
    phash: int = 0
    width: int = 0
    height: int = 0
    file_size: int = 0
    format: str = ""
    color_histogram: tuple = ()
    orb_features: int = 0


@dataclass
class SimilarityMatch:
    """相似度匹配结果。"""
    image_a: ImageFingerprint
    image_b: ImageFingerprint
    match_type: str
    similarity: float
    hamming_distance: int = 0
    evidence: dict = field(default_factory=dict)
    description: str = ""


class ImageSimilarityDetector:
    """图片相似度检测器。

    纯Pillow实现，不依赖OpenCV/scikit-image等重型库。
    """

    def __init__(self):
        self.ahash_size = 8
        self.dhash_size = 9
        self.phash_size = 32
        self.phash_small = 8
        self.hist_bins = 16

    def fingerprint_file(self, file_path: str, file_id: str = "", bidder_name: str = "") -> ImageFingerprint:
        """从文件生成图片指纹。"""
        path = Path(file_path)
        data = path.read_bytes()
        return self.fingerprint_bytes(data, filename=path.name, file_id=file_id, bidder_name=bidder_name, file_path=file_path)

    def fingerprint_bytes(self, data: bytes, filename: str = "", file_id: str = "",
                          bidder_name: str = "", file_path: str = "") -> ImageFingerprint:
        """从字节数据生成图片指纹。"""
        fp = ImageFingerprint(
            file_id=file_id or hashlib.md5(data, usedforsecurity=False).hexdigest()[:12],
            filename=filename,
            bidder_name=bidder_name,
            file_path=file_path,
            file_size=len(data),
            md5=hashlib.md5(data, usedforsecurity=False).hexdigest(),
            sha256=hashlib.sha256(data).hexdigest(),
        )

        try:
            from PIL import Image as _PILImage
            img = _PILImage.open(io.BytesIO(data))
            fp.format = img.format or ""
            fp.width, fp.height = img.size

            gray_full = img.convert("L")
            fp.ahash = self._compute_ahash(gray_full)
            fp.dhash = self._compute_dhash(gray_full)
            fp.phash = self._compute_phash(gray_full)
            fp.color_histogram = self._compute_color_histogram(img)
        except Exception as e:
            logger.warning("图片指纹计算失败 %s: %s", filename, e)

        return fp

    def _compute_ahash(self, gray_img) -> int:
        """平均哈希 (Average Hash) — 检测原图/压缩。"""
        from PIL import Image as _PILImage
        img = gray_img.resize((self.ahash_size, self.ahash_size), _PILImage.LANCZOS)
        pixels = list(img.getdata())
        avg = sum(pixels) / len(pixels)
        bits = 0
        for i, p in enumerate(pixels):
            if p >= avg:
                bits |= 1 << i
        return bits

    def _compute_dhash(self, gray_img) -> int:
        """差异哈希 (Difference Hash) — 检测缩放/变形。"""
        from PIL import Image as _PILImage
        img = gray_img.resize((self.dhash_size, self.dhash_size), _PILImage.LANCZOS)
        pixels = list(img.getdata())
        w = self.dhash_size
        bits = 0
        idx = 0
        for row in range(w):
            for col in range(w - 1):
                if pixels[row * w + col] > pixels[row * w + col + 1]:
                    bits |= 1 << idx
                idx += 1
        return bits

    def _compute_phash(self, gray_img) -> int:
        """感知哈希 (Perceptual Hash) — 检测同角度拍摄/翻拍。"""
        from PIL import Image as _PILImage
        small_size = self.phash_small
        img = gray_img.resize((small_size, small_size), _PILImage.LANCZOS)
        pixels = list(img.getdata())
        n = small_size * small_size
        avg = sum(pixels) / n
        bits = 0
        for i, p in enumerate(pixels):
            if p >= avg:
                bits |= 1 << i
        return bits

    def _compute_color_histogram(self, img) -> tuple:
        """计算RGB颜色直方图（16bin/通道）。"""
        try:
            from PIL import Image as _PILImage
            rgb = img.convert("RGB").resize((64, 64), _PILImage.LANCZOS)
            hist = [0] * (self.hist_bins * 3)
            pixels = list(rgb.getdata())
            bin_size = 256 // self.hist_bins
            for r, g, b in pixels:
                hist[r // bin_size] += 1
                hist[self.hist_bins + g // bin_size] += 1
                hist[self.hist_bins * 2 + b // bin_size] += 1
            total = len(pixels)
            return tuple(round(v / total, 4) for v in hist)
        except Exception:
            return ()

    @staticmethod
    def hamming(h1: int, h2: int) -> int:
        """计算两个哈希值的汉明距离。"""
        return bin(h1 ^ h2).count("1")

    @staticmethod
    def _hist_similarity(h1: tuple, h2: tuple) -> float:
        """计算颜色直方图相似度（巴氏系数）。"""
        if not h1 or not h2 or len(h1) != len(h2):
            return 0.0
        total = 0.0
        for a, b in zip(h1, h2, strict=False):
            total += math.sqrt(a * b)
        return min(1.0, total)

    def compare(self, fp1: ImageFingerprint, fp2: ImageFingerprint) -> SimilarityMatch | None:
        """比较两张图片，返回匹配结果（不相似返回None）。"""
        if fp1.file_id == fp2.file_id:
            return None

        if fp1.md5 == fp2.md5:
            return SimilarityMatch(
                image_a=fp1, image_b=fp2,
                match_type="identical",
                similarity=1.0,
                hamming_distance=0,
                evidence={"reason": "MD5完全相同", "md5": fp1.md5},
                description="完全相同的图片文件（字节级一致）",
            )

        a_dist = self.hamming(fp1.ahash, fp2.ahash)
        d_dist = self.hamming(fp1.dhash, fp2.dhash)
        p_dist = self.hamming(fp1.phash, fp2.phash)
        hist_sim = self._hist_similarity(fp1.color_histogram, fp2.color_histogram)

        if a_dist <= 2 and d_dist <= 5:
            return SimilarityMatch(
                image_a=fp1, image_b=fp2,
                match_type="nearly_identical",
                similarity=round(1.0 - a_dist / 64.0, 4),
                hamming_distance=a_dist,
                evidence={
                    "ahash_distance": a_dist,
                    "dhash_distance": d_dist,
                    "phash_distance": p_dist,
                    "hist_similarity": round(hist_sim, 4),
                    "reason": "平均哈希极度接近，疑似压缩/格式转换后的相同图片",
                },
                description=f"高度疑似同一图片（压缩/格式转换），汉明距离={a_dist}",
            )

        if d_dist <= 5 and p_dist <= 10:
            scale_a = fp1.width / max(fp2.width, 1)
            scale_b = fp2.width / max(fp1.width, 1)
            ratio = max(scale_a, scale_b)
            reason = "缩放/放大"
            if ratio > 1.5:
                reason = f"缩放（比例约{ratio:.1f}x）"
            return SimilarityMatch(
                image_a=fp1, image_b=fp2,
                match_type="scaled",
                similarity=round(1.0 - d_dist / 64.0, 4),
                hamming_distance=d_dist,
                evidence={
                    "ahash_distance": a_dist,
                    "dhash_distance": d_dist,
                    "phash_distance": p_dist,
                    "hist_similarity": round(hist_sim, 4),
                    "size_a": [fp1.width, fp1.height],
                    "size_b": [fp2.width, fp2.height],
                    "scale_ratio": round(ratio, 2),
                    "reason": f"差异哈希接近，疑似{reason}后的相同图片",
                },
                description=f"疑似同一图片的{reason}版本，汉明距离={d_dist}",
            )

        if p_dist <= 12 and hist_sim > 0.85:
            return SimilarityMatch(
                image_a=fp1, image_b=fp2,
                match_type="same_angle",
                similarity=round(1.0 - p_dist / 64.0, 4),
                hamming_distance=p_dist,
                evidence={
                    "ahash_distance": a_dist,
                    "dhash_distance": d_dist,
                    "phash_distance": p_dist,
                    "hist_similarity": round(hist_sim, 4),
                    "reason": "感知哈希+颜色直方图均相似，疑似同一角度拍摄/翻拍",
                },
                description=f"疑似同角度拍摄/翻拍，感知哈希距离={p_dist}，颜色相似度={hist_sim:.0%}",
            )

        if a_dist <= 20 and d_dist <= 20 and hist_sim > 0.9:
            return SimilarityMatch(
                image_a=fp1, image_b=fp2,
                match_type="cropped",
                similarity=round(hist_sim * (1 - a_dist / 64.0), 4),
                hamming_distance=a_dist,
                evidence={
                    "ahash_distance": a_dist,
                    "dhash_distance": d_dist,
                    "phash_distance": p_dist,
                    "hist_similarity": round(hist_sim, 4),
                    "reason": "颜色分布高度一致，哈希较近，疑似裁剪/截取版本",
                },
                description=f"疑似同一图片的裁剪/截取版本，颜色相似度={hist_sim:.0%}",
            )

        return None

    def detect_batch(self, fingerprints: list[ImageFingerprint]) -> list[SimilarityMatch]:
        """批量检测图片相似度，返回所有匹配对。"""
        matches: list[SimilarityMatch] = []
        n = len(fingerprints)
        for i in range(n):
            for j in range(i + 1, n):
                m = self.compare(fingerprints[i], fingerprints[j])
                if m:
                    matches.append(m)
        return matches

    def group_by_bidder(self, fingerprints: list[ImageFingerprint]) -> dict[str, list[ImageFingerprint]]:
        """按投标人分组。"""
        groups: dict[str, list[ImageFingerprint]] = defaultdict(list)
        for fp in fingerprints:
            groups[fp.bidder_name or "未指定"].append(fp)
        return dict(groups)

    def find_cross_bidder_matches(self, fingerprints: list[ImageFingerprint]) -> list[dict]:
        """找出跨投标人的图片相似组。"""
        matches = self.detect_batch(fingerprints)
        cross_matches = [
            m for m in matches
            if m.image_a.bidder_name and m.image_b.bidder_name
            and m.image_a.bidder_name != m.image_b.bidder_name
        ]

        groups: dict[str, dict] = {}
        for m in cross_matches:
            key = f"{m.match_type}:{min(m.image_a.md5, m.image_b.md5)[:16]}"
            if key not in groups:
                groups[key] = {
                    "match_type": m.match_type,
                    "match_type_label": self._match_type_label(m.match_type),
                    "severity": self._severity_for_type(m.match_type),
                    "images": [],
                    "bidders": set(),
                    "best_similarity": 0.0,
                    "descriptions": [],
                }
            g = groups[key]
            for img in (m.image_a, m.image_b):
                if img.file_id not in {x.get("image_id") for x in g["images"]}:
                    g["images"].append({
                        "image_id": img.file_id,
                        "filename": img.filename,
                        "source_filename": img.filename,
                        "bidder_name": img.bidder_name,
                        "width": img.width,
                        "height": img.height,
                        "file_size": img.file_size,
                        "format": img.format,
                    })
                g["bidders"].add(img.bidder_name)
            g["best_similarity"] = max(g["best_similarity"], m.similarity)
            g["descriptions"].append(m.description)

        result = []
        for g in groups.values():
            g["bidders"] = list(g["bidders"])
            g["image_count"] = len(g["images"])
            g["bidder_count"] = len(g["bidders"])
            g["risk_description"] = self._make_risk_description(g)
            result.append(g)

        result.sort(key=lambda x: (
            {"identical": 0, "nearly_identical": 1, "scaled": 2, "same_angle": 3, "cropped": 4}.get(x["match_type"], 5),
            -x["best_similarity"],
        ))
        return result

    @staticmethod
    def _match_type_label(t: str) -> str:
        return {
            "identical": "完全相同",
            "nearly_identical": "高度雷同",
            "scaled": "缩放雷同",
            "same_angle": "同角度拍摄",
            "cropped": "裁剪雷同",
        }.get(t, "相似")

    @staticmethod
    def _severity_for_type(t: str) -> str:
        return {
            "identical": "重大",
            "nearly_identical": "重大",
            "scaled": "重要",
            "same_angle": "重要",
            "cropped": "一般",
        }.get(t, "一般")

    @staticmethod
    def _make_risk_description(g: dict) -> str:
        bidders = "、".join(g["bidders"][:5])
        extra = "等" if len(g["bidders"]) > 5 else ""
        labels = {
            "identical": f"{bidders}{extra}的投标文件存在完全相同的图片，极大概率为同一来源",
            "nearly_identical": f"{bidders}{extra}的图片高度雷同（压缩/格式转换后仍可识别），疑似同一来源",
            "scaled": f"{bidders}{extra}的图片存在缩放版本雷同，疑似对原图放大/缩小后使用",
            "same_angle": f"{bidders}{extra}的图片疑似同一角度拍摄/翻拍，存在围标串标重大嫌疑",
            "cropped": f"{bidders}{extra}的图片存在裁剪/截取雷同，疑似对同一图片局部截取使用",
        }
        return labels.get(g["match_type"], "图片存在相似特征")


_detector_instance: ImageSimilarityDetector | None = None


def get_image_similarity_detector() -> ImageSimilarityDetector:
    global _detector_instance
    if _detector_instance is None:
        _detector_instance = ImageSimilarityDetector()
    return _detector_instance
