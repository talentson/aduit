from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional


class EntityCreate(BaseModel):
    name: str = Field(..., min_length=1)
    entity_type: str = Field(default="自定义")
    properties: Dict[str, Any] = Field(default_factory=dict)
    labels: List[str] = Field(default_factory=list)


class EntityUpdate(BaseModel):
    name: Optional[str] = None
    entity_type: Optional[str] = None
    properties: Optional[Dict[str, Any]] = None
    labels: Optional[List[str]] = None


class GraphBuildRequest(BaseModel):
    texts: Optional[List[str]] = None
    use_llm: bool = Field(default=True)


class PathQuery(BaseModel):
    source: str
    target: str
    max_depth: int = Field(default=3, ge=1, le=10)


class RecommendRequest(BaseModel):
    entity_name: str
    top_k: int = Field(default=5, ge=1, le=50)