"""统一服务层数据类 - 服务间传递的标准化数据结构"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


# === 枚举类型 ===

class SearchType(str, Enum):
    VECTOR = "VECTOR"
    GRAPH = "GRAPH"
    HYBRID = "HYBRID"
    KEYWORD = "KEYWORD"


class AnalysisStrategy(str, Enum):
    RULE_BASED = "RULE_BASED"
    SEMANTIC = "SEMANTIC"
    CONTEXT_AWARE = "CONTEXT_AWARE"
    HYBRID = "HYBRID"
    ENHANCED = "ENHANCED"


class ComponentStatus(str, Enum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"


class IndexStatus(str, Enum):
    INDEXED = "INDEXED"
    PENDING = "PENDING"
    FAILED = "FAILED"


# === LLM服务数据类 ===

@dataclass
class LLMResponse:
    """LLM调用统一响应"""
    content: str
    model: str
    provider: str
    is_degraded: bool = False
    latency_ms: int = 0
    token_count: int = 0


# === 知识库服务数据类 ===

@dataclass
class KnowledgeSearchResult:
    """知识库检索统一结果"""
    items: List[Any] = field(default_factory=list)
    total: int = 0
    search_type: SearchType = SearchType.HYBRID
    is_degraded: bool = False
    degraded_components: List[str] = field(default_factory=list)


# === 审计分析服务数据类 ===

@dataclass
class AuditIssue:
    """审计问题"""
    issue_id: str = ""
    title: str = ""
    severity: str = "MEDIUM"
    category: str = ""
    content: str = ""
    evidence: str = ""
    violated_regulations: List[str] = field(default_factory=list)
    is_verified: bool = False
    confidence: float = 0.0
    detection_method: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AnalysisResult:
    """审计分析统一结果"""
    issues: List[AuditIssue] = field(default_factory=list)
    strategy: AnalysisStrategy = AnalysisStrategy.HYBRID
    is_degraded: bool = False
    degraded_components: List[str] = field(default_factory=list)
    error: Optional[str] = None
    analysis_time_ms: int = 0


# === RAG问答服务数据类 ===

@dataclass
class Citation:
    """RAG答案引用来源"""
    item_id: str = ""
    title: str = ""
    source: str = ""
    relevance_score: float = 0.0
    snippet: str = ""


@dataclass
class RAGResult:
    """RAG问答统一结果"""
    answer: str = ""
    citations: List[Citation] = field(default_factory=list)
    session_id: str = ""
    is_degraded: bool = False


# === 深度学习模型服务数据类 ===

@dataclass
class Entity:
    """实体"""
    text: str = ""
    label: str = ""
    start: int = 0
    end: int = 0


@dataclass
class ModelPrediction:
    """深度学习模型预测结果"""
    is_issue: bool = False
    category: str = ""
    severity: float = 0.0
    sentiment: str = ""
    entities: List[Entity] = field(default_factory=list)
    confidence: float = 0.0


# === 通用数据类 ===

@dataclass
class ComponentHealth:
    """组件健康状态"""
    name: str = ""
    healthy: bool = True
    status: ComponentStatus = ComponentStatus.HEALTHY
    message: Optional[str] = None
    latency_ms: int = 0
