import httpx
from app.services.notification.base import BaseChannel, Message, SendResult
from app.core.logger import logger


class WebhookChannel(BaseChannel):
    @property
    def channel_name(self) -> str:
        return "webhook"

    async def send(self, message: Message) -> SendResult:
        from app.services.notification.config import NotificationConfig
        config = NotificationConfig()
        if not config.webhook_urls:
            return SendResult(success=False, channel="webhook", error="No webhook URLs configured")
        try:
            payload = {"msgtype": "markdown", "markdown": {"title": message.title, "text": f"## {message.title}\n\n{message.content}"}}
            async with httpx.AsyncClient(timeout=30) as client:
                for name, url in config.webhook_urls.items():
                    await client.post(url, json=payload)
            return SendResult(success=True, channel="webhook")
        except Exception as e:
            logger.error(f"Webhook send failed: {e}")
            return SendResult(success=False, channel="webhook", error=str(e))

    async def is_available(self) -> bool:
        from app.services.notification.config import NotificationConfig
        config = NotificationConfig()
        return bool(config.webhook_urls)