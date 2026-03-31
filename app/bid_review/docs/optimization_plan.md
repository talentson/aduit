# 招投标文件智能审查系统 - 优化方案

## 一、现状评估

### 1.1 系统架构概览

```
BidReviewSystem
├── DocumentParser       # 文档解析
├── RequirementExtractor  # 招标要求提取
├── ComplianceChecker    # 符合性审查
│   └── SemanticMatcher  # 语义匹配
├── CollusionDetector    # 串标检测（八维度）
├── ReportGenerator      # 报告生成
└── RiskAssessor         # 风险评估
```

### 1.2 已识别问题

| 类别 | 问题 | 严重程度 | 影响 |
|------|------|---------|------|
| **性能** | `CollusionDetector._find_common_substrings` O(n²)复杂度 | 高 | 大文件处理极慢 |
| **性能** | `SemanticMatcher` 无向量缓存，重复计算 | 中 | 多次匹配效率低 |
| **性能** | 串标检测重复拼接文档文本 | 中 | 内存和时间浪费 |
| **代码** | 中文函数名 `_check_price规律性` | 低 | PEP8规范 |
| **代码** | 正则表达式每次重新编译 | 中 | 可预编译优化 |
| **功能** | 没有缓存机制 | 中 | 重复处理耗时 |
| **功能** | 不支持JSON格式报告 | 中 | 集成不便 |
| **功能** | 进度无取消机制 | 低 | 无法中断长任务 |
| **扩展** | 检测维度硬编码 | 中 | 难以扩展新维度 |
| **扩展** | 风险阈值硬编码 | 低 | 不支持自定义阈值 |

---

## 二、优化方案

### 2.1 性能优化

#### P1: 修复 `_find_common_substrings` 算法

**问题**: 当前使用嵌套循环，复杂度 O(n²)，处理大文档极慢

**方案**: 使用滑动窗口 + 哈希集合优化

```python
# 优化前: O(n²) 嵌套循环
for i in range(len(words1) - window):
    phrase1 = " ".join(words1[i:i + window])
    if phrase1 in text2:
        ...

# 优化后: O(n) 滑动窗口 + 哈希
def _find_common_substrings_optimized(self, text1: str, text2: str, min_length: int = 100) -> List[str]:
    words1 = text1.split()
    words2 = set(text2.split())  # O(1) 查找
    common = []
    window = 20
    for i in range(len(words1) - window):
        phrase = " ".join(words1[i:i + window])
        if phrase in words2 and len(phrase) >= min_length:
            common.append(phrase)
    return list(set(common))
```

#### P2: 添加语义匹配缓存

**问题**: 相同文本重复计算向量

**方案**: 使用 LRU 缓存

```python
from functools import lru_cache

class SemanticMatcher:
    @lru_cache(maxsize=1000)
    def _text_to_vector(self, text: str) -> Tuple[str, float]:
        ...

    def calculate_similarity(self, text1: str, text2: str) -> float:
        # 使用缓存的向量
        ...
```

#### P3: 优化文档文本拼接

**问题**: 每次检测都重复拼接 `"\n".join([p.text for p in doc.content])`

**方案**: 解析时预计算并缓存

```python
class Document:
    @cached_property
    def full_text(self) -> str:
        return "\n".join([p.text for p in self.content])
```

### 2.2 代码质量优化

#### P4: 修复正则提取逻辑

**问题**: `re.search()` 只返回第一个匹配，应使用 `findall()`

```python
# 优化前: 只找第一个
for pattern in self.personnel_patterns:
    match = pattern.search(text)
    if match:
        info[key] = match.group(1) if match.groups() else ""

# 优化后: 找所有匹配
for pattern in self.personnel_patterns:
    matches = pattern.findall(text)
    if matches:
        info[key] = matches  # 返回列表，支持多个
```

#### P5: 统一命名规范

```python
# 优化前
def _check_price规律性(self, prices: List[float]) -> bool:

# 优化后
def _check_price_regularity(self, prices: List[float]) -> bool:
```

#### P6: 预编译正则表达式

```python
class CollusionDetector:
    # 类级别预编译
    PRICE_PATTERN = re.compile(r"(?:¥|RMB|元|rmb)?\s*(\d+(?:,\d{3})*(?:\.\d{2})?)\s*(?:元|万)?")

    def _extract_prices(self, text: str) -> List[float]:
        return [float(m.replace(",", ""))
                for m in self.PRICE_PATTERN.findall(text)
                if self._is_valid_price(float(m.replace(",", "")))]
```

### 2.3 功能扩展

#### P7: 支持JSON格式报告

```python
def generate_compliance_report(self, report, output_path: str, format: str = "markdown") -> str:
    if format == "json":
        return self._generate_json_report(report, output_path)
    elif format == "markdown":
        return self._generate_markdown_report(report, output_path)
    elif format == "html":
        return self._generate_html_report(report, output_path)
```

#### P8: 添加进度取消支持

```python
from abc import ABC, abstractmethod

class CancellationToken:
    def __init__(self):
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    @property
    def is_cancelled(self) -> bool:
        return self._cancelled

class CollusionDetector:
    def detect(self, documents, progress_callback=None, cancellation_token: CancellationToken = None):
        for i in range(len(documents)):
            if cancellation_token and cancellation_token.is_cancelled:
                raise OperationCancelledException("Operation was cancelled")
            ...
```

#### P9: 添加缓存机制

```python
from functools import cached_property
from typing import Optional
import hashlib

class CachedDocumentParser:
    def __init__(self, cache_dir: Optional[str] = None):
        self.cache_dir = cache_dir

    def parse_with_cache(self, file_path: str) -> Document:
        cache_key = self._compute_cache_key(file_path)
        cached_path = os.path.join(self.cache_dir, f"{cache_key}.json") if self.cache_dir else None

        if cached_path and os.path.exists(cached_path):
            return Document.parse_file(cached_path)

        doc = self.parse(file_path)

        if cached_path:
            doc.save_to_file(cached_path)

        return doc
```

### 2.4 扩展性增强

#### P10: 插件化检测维度

```python
from abc import ABC, abstractmethod

class DetectionPlugin(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        pass

    @property
    @abstractmethod
    def dimension(self) -> DetectionDimension:
        pass

    @property
    @abstractmethod
    def evidence_level(self) -> EvidenceLevel:
        pass

    @abstractmethod
    def detect(self, doc1: Document, doc2: Document) -> List[DetectionEvidence]:
        pass

class CollusionDetector:
    def __init__(self):
        self._plugins: List[DetectionPlugin] = []

    def register_plugin(self, plugin: DetectionPlugin):
        self._plugins.append(plugin)

    def detect(self, documents, progress_callback=None) -> CollusionDetectionReport:
        # 调用所有注册插件
        for plugin in self._plugins:
            evidences.extend(plugin.detect(doc1, doc2))
```

#### P11: 可配置风险阈值

```python
class RiskAssessor:
    DEFAULT_THRESHOLDS = {
        RiskLevel.HIGH: 0.7,
        RiskLevel.MEDIUM: 0.3,
        RiskLevel.LOW: 0.0
    }

    def __init__(self, custom_thresholds: Optional[Dict[RiskLevel, float]] = None):
        self.thresholds = {**self.DEFAULT_THRESHOLDS, **(custom_thresholds or {})}

    def set_threshold(self, level: RiskLevel, value: float):
        self.thresholds[level] = value
```

---

## 三、实施计划

### Phase 1: 关键性能修复 (优先级: P1-P3)
1. 修复 `_find_common_substrings` 算法
2. 添加语义匹配缓存
3. 优化文档文本拼接

### Phase 2: 代码质量 (优先级: P4-P6)
1. 修复正则提取逻辑
2. 统一命名规范
3. 预编译正则表达式

### Phase 3: 功能增强 (优先级: P7-P9)
1. 添加JSON格式报告
2. 添加进度取消支持
3. 添加缓存机制

### Phase 4: 扩展性 (优先级: P10-P11)
1. 实现插件化检测维度
2. 实现可配置风险阈值

---

## 四、预期效果

| 优化项 | 优化前 | 优化后 | 提升 |
|-------|-------|-------|------|
| `_find_common_substrings` | O(n²) | O(n) | 100x+ |
| 语义匹配缓存 | 无缓存 | LRU缓存 | 5-10x |
| 正则预编译 | 每次编译 | 一次编译 | 2-3x |
| 报告格式 | 仅MD/HTML | MD/HTML/JSON | 功能+2 |

---

## 五、兼容性保证

1. **API兼容**: 所有公开接口保持签名不变
2. **数据兼容**: 数据模型添加新字段时使用 Optional
3. **配置兼容**: 新增配置项提供默认值，不影响现有配置
4. **测试兼容**: 现有测试必须全部通过