# 招投标文件智能审查系统 - 功能增强方案

## 一、需求概述

### 1.1 新增功能需求

| 序号 | 功能需求 | 优先级 | 预估工作量 |
|-----|---------|-------|----------|
| 1 | OCR识别精度优化（95%+） | 高 | 中 |
| 2 | 批量导入（PDF/Word/Excel/PPT） | 高 | 大 |
| 3 | 大文件上传（1GB+断点续传） | 高 | 大 |
| 4 | 性能优化（30%提速） | 高 | 中 |
| 5 | 法律法规数据库 | 中 | 中 |
| 6 | 新增10+种围串标规则 | 高 | 中 |

## 二、技术方案

### 2.1 OCR识别增强

**方案**: 集成 PaddleOCR + 多引擎融合

```python
class EnhancedOCREngine:
    def __init__(self):
        self.paddle_ocr = PaddleOCR(
            use_angle_cls=True,
            lang='chinese_cht',
            use_gpu=False,
            show_log=False
        )
        self.tesseract_ocr = TesseractOCR()

    def recognize(self, image, options=None) -> OCRResult:
        # 1. 图像预处理
        preprocessed = self._preprocess(image)

        # 2. PaddleOCR 识别
        paddle_result = self.paddle_ocr.ocr(preprocessed)

        # 3. Tesseract 备用
        if paddle_result.confidence < 0.9:
            tesseract_result = self.tesseract_ocr.recognize(preprocessed)
            return self._merge_results(paddle_result, tesseract_result)

        # 4. 后处理（排版还原）
        return self._postprocess(paddle_result, options)

    def _preprocess(self, image):
        # 去噪、锐化、倾斜校正、灰度化
        ...

    def _postprocess(self, result, options):
        # 保留原始排版格式
        # 段落重组
        # 表格结构化
        ...
```

### 2.2 批量导入架构

```
BatchImporter
├── PDFImporter      # PyMuPDF + OCR
├── WordImporter     # python-docx
├── ExcelImporter    # openpyxl
├── PPTImporter     # python-pptx
└── FileValidator   # 格式校验
```

### 2.3 断点续传机制

```python
class ChunkedUploader:
    CHUNK_SIZE = 5 * 1024 * 1024  # 5MB chunks

    def __init__(self, upload_dir):
        self.upload_dir = upload_dir
        self.temp_dir = os.path.join(upload_dir, ".temp")

    def upload_chunk(self, file_id, chunk_index, chunk_data):
        chunk_path = os.path.join(self.temp_dir, f"{file_id}.{chunk_index}")
        with open(chunk_path, 'wb') as f:
            f.write(chunk_data)

    def merge_chunks(self, file_id, total_chunks):
        output_path = os.path.join(self.upload_dir, file_id)
        with open(output_path, 'wb') as out:
            for i in range(total_chunks):
                chunk_path = os.path.join(self.temp_dir, f"{file_id}.{i}")
                with open(chunk_path, 'rb') as chunk:
                    out.write(chunk.read())
                os.remove(chunk_path)
        return output_path

    def get_upload_progress(self, file_id, total_chunks):
        uploaded = 0
        for i in range(total_chunks):
            if os.path.exists(os.path.join(self.temp_dir, f"{file_id}.{i}")):
                uploaded += 1
        return uploaded / total_chunks * 100
```

### 2.4 性能优化策略

| 优化项 | 当前 | 目标 | 方案 |
|-------|-----|-----|------|
| PDF解析 | PyMuPDF | 提升50% | 并行页解析 |
| 文本向量化 | 实时计算 | 缓存+增量 | Redis缓存 |
| 相似度计算 | CPU单线程 | GPU加速 | Numba JIT |
| 批量处理 | 串行 | 并行 | ProcessPoolExecutor |

### 2.5 法律法规数据库

```python
class LegalRegulationDB:
    def __init__(self, db_path):
        self.conn = sqlite3.connect(db_path)
        self._init_schema()

    def search(self, query, category=None) -> List[Regulation]:
        # 全文检索 + 分类过滤
        ...

    def get_related(self, regulation_id) -> List[Regulation]:
        # 关联法规推荐
        ...

REGULATION_CATEGORIES = [
    "招标投标法",
    "政府采购法",
    "合同法",
    "行政处罚法",
    "招投标实施条例",
    "政府采购法实施条例"
]
```

### 2.6 围串标规则扩展

新增10+检测规则：

| 规则ID | 规则名称 | 证据等级 | 检测维度 |
|-------|---------|---------|---------|
| R11 | IP地址关联 | 一级 | 电子投标特征 |
| R12 | MAC地址关联 | 一级 | 电子投标特征 |
| R13 | 硬盘序列号关联 | 一级 | 电子投标特征 |
| R14 | 投标保证金关联 | 一级 | 资金特征 |
| R15 | 控制关系检测 | 一级 | 企业关联 |
| R16 | 投标报价规律性 | 二级 | 报价分析 |
| R17 | 技术方案异常相似 | 二级 | 文档内容 |
| R18 | 人员资质异常重叠 | 二级 | 人员配置 |
| R19 | 文本相似度异常 | 二级 | 文档语义 |
| R20 | 标书编辑时间异常 | 三级 | 元数据 |
| R21 | 错误格式雷同 | 三级 | 格式特征 |
| R22 | 章节结构雷同 | 三级 | 格式特征 |

## 三、文件结构

```
src/
├── core/
│   ├── enhanced_ocr.py      # 增强OCR引擎
│   ├── batch_importer.py    # 批量导入
│   ├── chunked_uploader.py  # 断点续传
│   ├── performance.py       # 性能优化
│   └── legal_db.py          # 法规数据库
├── detectors/
│   └── extended_rules.py    # 扩展围串标规则
└── enhanced.py             # 增强功能入口
```

## 四、实施计划

### Phase 1: 基础增强（1-2周）
1. OCR引擎升级
2. 批量导入基础实现
3. 断点续传基础实现

### Phase 2: 性能优化（1周）
1. 并行处理架构
2. 缓存机制优化
3. 算法优化

### Phase 3: 规则扩展（1周）
1. 新规则实现
2. 规则引擎框架
3. 规则测试验证

### Phase 4: 法规库（1周）
1. 数据库设计
2. 数据导入
3. 检索功能

## 五、验收标准

| 指标 | 标准 |
|-----|------|
| OCR准确率 | ≥95% |
| 支持格式 | PDF/Word/Excel/PPT |
| 单文件限制 | 1GB |
| 断点续传 | 支持 |
| 处理速度提升 | ≥30% |
| 新增规则 | ≥10种 |