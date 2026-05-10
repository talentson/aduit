from typing import Dict
from app.services.notification.base import BaseChannel
from app.core.logger import logger


class ChannelRegistry:
    def __init__(self):
        self._channels: Dict[str, BaseChannel] = {}

    def register(self, channel: BaseChannel):
        self._channels[channel.channel_name] = channel
        logger.info(f"Registered notification channel: {channel.channel_name}")

    def get(self, name: str) -> BaseChannel:
        if name not in self._channels:
            raise KeyError(f"Channel not found: {name}. Available: {list(self._channels.keys())}")
        return self._channels[name]

    def get_available(self):
        return list(self._channels.keys())


_registry = ChannelRegistry()