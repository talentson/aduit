"""用户满意度调查数据模型。"""
from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(UTC)


class NPSSurvey(Base):
    """NPS 用户满意度调查记录。"""

    __tablename__ = "nps_surveys"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    score: Mapped[int] = mapped_column(Integer, nullable=False, index=True)  # 0-10
    reason: Mapped[str] = mapped_column(Text, nullable=True)
    feature_satisfaction: Mapped[str] = mapped_column(Text, nullable=True)  # JSON string
    suggestions: Mapped[str] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)

    def get_feature_satisfaction(self) -> dict | None:
        """解析 feature_satisfaction JSON 字符串。"""
        if not self.feature_satisfaction:
            return None
        try:
            return json.loads(self.feature_satisfaction)
        except (json.JSONDecodeError, TypeError):
            return None
