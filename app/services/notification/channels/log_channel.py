from app.services.notification.base import BaseChannel, Message, SendResult
from app.core.logger import logger


class LogChannel(BaseChannel):
    @property
    def channel_name(self) -> str:
        return "log"

    async def send(self, message: Message) -> SendResult:
        logger.info(f"[NOTIFICATION][{message.priority.value}] {message.title}: {message.content[:200]}")
        return SendResult(success=True, channel="log", message_id="log")

    async def is_available(self) -> bool:
        return True