from app.services.notification.base import Priority


class PriorityRouter:
    _channel_map = {
        Priority.CRITICAL: ["email", "webhook", "inapp"],
        Priority.HIGH: ["email", "inapp"],
        Priority.NORMAL: ["inapp"],
        Priority.LOW: ["inapp"],
    }

    def get_channels(self, priority: Priority) -> list:
        return self._channel_map.get(priority, ["inapp"])