from datetime import datetime
from sqlalchemy import Column, String, Text, DateTime, JSON
from app.database.config import Base
import uuid


class NotificationRecord(Base):
    __tablename__ = "notification_records"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title = Column(String(255), nullable=False)
    content = Column(Text)
    recipients = Column(JSON)
    priority = Column(String(20), default="normal")
    channel = Column(String(50))
    status = Column(String(20), default="pending")
    template = Column(String(100))
    template_vars = Column(JSON)
    extra_data = Column(JSON)
    sent_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    error_message = Column(Text, nullable=True)