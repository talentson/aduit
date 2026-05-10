import time
from app.services.notification.base import Message, SendResult, DispatchResult
from app.services.notification.registry import _registry as channel_registry
from app.services.notification.priority import PriorityRouter
from app.core.logger import logger


class NotificationDispatcher:
    def __init__(self):
        self._ensure_channels()
        self._router = PriorityRouter()

    def _ensure_channels(self):
        from app.services.notification.channels import EmailChannel, InAppChannel, WebhookChannel, LogChannel
        existing = list(channel_registry._channels.keys())
        for cls in [EmailChannel, InAppChannel, WebhookChannel, LogChannel]:
            if cls.__name__ not in existing:
                try:
                    channel_registry.register(cls())
                except Exception as e:
                    logger.warning(f"Failed to register {cls.__name__}: {e}")

    async def dispatch(self, message: Message) -> DispatchResult:
        results = []
        channels = self._determine_channels(message)
        for ch_name in channels:
            try:
                channel = channel_registry.get(ch_name)
                if await channel.is_available():
                    start = time.time()
                    result = await channel.send(message)
                    result.latency_ms = (time.time() - start) * 1000
                    results.append(result)
                    if result.success:
                        logger.info(f"Notification sent via {ch_name}: {message.title}")
                        break
            except Exception as e:
                logger.error(f"Channel {ch_name} failed: {e}")
                results.append(SendResult(success=False, channel=ch_name, error=str(e)))
        return DispatchResult(message=message, results=results, all_success=any(r.success for r in results))

    async def broadcast(self, message: Message) -> DispatchResult:
        results = []
        for name in channel_registry.get_available():
            try:
                channel = channel_registry.get(name)
                if await channel.is_available():
                    result = await channel.send(message)
                    results.append(result)
            except Exception as e:
                results.append(SendResult(success=False, channel=name, error=str(e)))
        return DispatchResult(message=message, results=results)

    def _determine_channels(self, message: Message) -> list:
        if message.channel_hints:
            return message.channel_hints
        return self._router.get_channels(message.priority)


notification_dispatcher = NotificationDispatcher()