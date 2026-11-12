"""用户满意度调查数据模型。"""
from __future__ import annotations

import json
import threading
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


_STAMP_LOCK = threading.Lock()
_LAST_STAMP: datetime | None = None


def _utcnow() -> datetime:
    """进程内**严格递增**的 UTC 时间戳。

    为什么不用裸 `datetime.now(UTC)`：同一进程连续写多条时，两条可能落在同一微秒
    （测试里 5 条连发尤其容易），而 `NPSSurvey.created_at` 是列表端点唯一的排序键
    （`nps_stats.list_surveys` 的 `order_by(created_at.desc())`）。并列时"最新在前"
    就退化成未定义顺序 —— 实测在干净检出整套跑时，`[10,9,8,7,6]` 偶发成 `[9,7,8]`，
    而单跑该文件 8 次全绿（同一缺陷只在特定时序下露头）。

    处置：在同一把锁里保证 `now` 严格大于上一次返回值（并列则 +1µs）。
    代价：多线程下取时间戳串行化（每次一条 INSERT，量级可忽略）；
    边界：只保证**本进程内**递增，跨进程/跨机器仍可能并列 —— 那时应改用数据库序列，
    不是在这里继续加逻辑。
    """
    now = datetime.now(UTC)
    global _LAST_STAMP
    with _STAMP_LOCK:
        if _LAST_STAMP is not None and now <= _LAST_STAMP:
            now = _LAST_STAMP + timedelta(microseconds=1)
        _LAST_STAMP = now
    return now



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
