from app.services.notification.base import BaseChannel, Message, SendResult
from app.core.logger import logger


class InAppChannel(BaseChannel):
    @property
    def channel_name(self) -> str:
        return "inapp"

    async def send(self, message: Message) -> SendResult:
        try:
            from app.services.notification.models import NotificationRecord
            from app.database.config import get_async_session
            record = NotificationRecord(
                title=message.title, content=message.content, recipients=message.recipients,
                priority=message.priority.value, channel="inapp", status="sent",
                template=message.template, template_vars=message.template_vars, metadata=message.metadata,
            )
            async with get_async_session() as session:
                session.add(record)
                await session.commit()
            return SendResult(success=True, channel="inapp", message_id=str(record.id))
        except Exception as e:
            logger.warning(f"InApp channel fallback: {e}")
            return SendResult(success=True, channel="inapp", message_id="log")

    async def is_available(self) -> bool:
        return True