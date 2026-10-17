"""R153: Webhook 系统 — 事件订阅 + 异步投递。

支持的事件:
  - audit.report.created
  - audit.report.finalized
  - audit.workpaper.approved
  - audit.knowledge.added
  - user.login
  - user.action

特性:
  - 异步投递(asyncio.create_task)
  - 指数退避重试(最多 3 次)
  - HMAC-SHA256 签名(防伪造)
  - 投递日志
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

EventName = str  # e.g. "audit.report.created"
DeliveryStatus = Literal["pending", "delivered", "failed", "retry"]


@dataclass
class Webhook:
    """Webhook 订阅。"""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    url: str = ""
    secret: str = ""  # 用于 HMAC 签名
    events: list[str] = field(default_factory=list)  # 订阅的事件列表
    active: bool = True
    created_at: float = field(default_factory=time.time)
    user_id: str = ""
    description: str = ""


@dataclass
class DeliveryLog:
    """R155: 单次投递日志。"""
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    webhook_id: str = ""
    event: str = ""
    status: DeliveryStatus = "pending"
    attempts: int = 0
    response_code: int = 0
    response_body: str = ""
    duration_ms: float = 0.0
    timestamp: float = field(default_factory=time.time)
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "webhook_id": self.webhook_id,
            "event": self.event,
            "status": self.status,
            "attempts": self.attempts,
            "response_code": self.response_code,
            "duration_ms": self.duration_ms,
            "timestamp": datetime.fromtimestamp(self.timestamp, tz=UTC).isoformat(),
            "error": self.error,
        }


def sign_payload(secret: str, payload: bytes) -> str:
    """R154: HMAC-SHA256 签名。"""
    return hmac.new(
        secret.encode("utf-8"),
        payload,
        hashlib.sha256,
    ).hexdigest()


class WebhookRegistry:
    """R153: Webhook 注册表。"""

    def __init__(self):
        self._webhooks: dict[str, Webhook] = {}
        self._delivery_logs: list[DeliveryLog] = []
        self._max_logs = 1000

    def register(self, webhook: Webhook) -> None:
        self._webhooks[webhook.id] = webhook

    def unregister(self, webhook_id: str) -> bool:
        return self._webhooks.pop(webhook_id, None) is not None

    def get(self, webhook_id: str) -> Webhook | None:
        return self._webhooks.get(webhook_id)

    def find_subscribers(self, event: str) -> list[Webhook]:
        return [w for w in self._webhooks.values() if w.active and event in w.events]

    def list_for_user(self, user_id: str) -> list[Webhook]:
        return [w for w in self._webhooks.values() if w.user_id == user_id]

    def add_log(self, log: DeliveryLog) -> None:
        self._delivery_logs.append(log)
        if len(self._delivery_logs) > self._max_logs:
            self._delivery_logs = self._delivery_logs[-self._max_logs:]

    def get_logs(self, webhook_id: str | None = None, limit: int = 100) -> list[DeliveryLog]:
        logs = self._delivery_logs
        if webhook_id:
            logs = [log for log in logs if log.webhook_id == webhook_id]
        return logs[-limit:]

    def stats(self) -> dict:
        return {
            "total_webhooks": len(self._webhooks),
            "active_webhooks": sum(1 for w in self._webhooks.values() if w.active),
            "delivery_logs": len(self._delivery_logs),
            "successful_deliveries": sum(1 for log in self._delivery_logs if log.status == "delivered"),
            "failed_deliveries": sum(1 for log in self._delivery_logs if log.status == "failed"),
        }


class WebhookDispatcher:
    """R156: 异步投递器。

    用法:
        dispatcher = WebhookDispatcher(registry, max_retries=3)
        await dispatcher.dispatch("audit.report.created", {"report_id": "..."})
    """

    def __init__(self, registry: WebhookRegistry, max_retries: int = 3, base_backoff: float = 1.0):
        self.registry = registry
        self.max_retries = max_retries
        self.base_backoff = base_backoff
        self._inflight: set[asyncio.Task] = set()

    async def dispatch(self, event: str, data: dict) -> int:
        """R157: 派发事件到所有订阅者。返回成功投递数。"""
        subscribers = self.registry.find_subscribers(event)
        if not subscribers:
            return 0
        payload = json.dumps({
            "event": event,
            "data": data,
            "timestamp": time.time(),
            "delivery_id": str(uuid.uuid4()),
        }, ensure_ascii=False).encode("utf-8")

        tasks = []
        for webhook in subscribers:
            task = asyncio.create_task(self._deliver(webhook, event, payload))
            self._inflight.add(task)
            task.add_done_callback(self._inflight.discard)
            tasks.append(task)

        results = await asyncio.gather(*tasks, return_exceptions=True)
        return sum(1 for r in results if r is True)

    async def _deliver(self, webhook: Webhook, event: str, payload: bytes) -> bool:
        """R158: 单次投递(带重试)。"""
        log = DeliveryLog(webhook_id=webhook.id, event=event)
        signature = sign_payload(webhook.secret, payload) if webhook.secret else ""

        for attempt in range(1, self.max_retries + 1):
            log.attempts = attempt
            try:
                start = time.perf_counter()
                # R159: 真实场景应使用 httpx/aiohttp
                # 此处抽象为可注入的 transport
                ok = await self._send(webhook.url, payload, signature)
                log.duration_ms = (time.perf_counter() - start) * 1000
                if ok:
                    log.status = "delivered"
                    log.response_code = 200
                    self.registry.add_log(log)
                    return True
            except Exception as e:
                log.error = str(e)

            # 失败 → 退避
            if attempt < self.max_retries:
                log.status = "retry"
                await asyncio.sleep(self.base_backoff * (2 ** (attempt - 1)))

        log.status = "failed"
        self.registry.add_log(log)
        return False

    async def _send(self, url: str, payload: bytes, signature: str) -> bool:
        """R160: HTTP 投递(可被 mock)。"""
        try:
            import httpx
            headers = {"Content-Type": "application/json"}
            if signature:
                headers["X-Webhook-Signature"] = f"sha256={signature}"
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, content=payload, headers=headers)
                return 200 <= resp.status_code < 300
        except Exception:
            return False


# ─── 全局单例 ───
_registry: WebhookRegistry | None = None
_dispatcher: WebhookDispatcher | None = None


def get_webhook_registry() -> WebhookRegistry:
    global _registry
    if _registry is None:
        _registry = WebhookRegistry()
    return _registry


def get_webhook_dispatcher() -> WebhookDispatcher:
    global _dispatcher
    if _dispatcher is None:
        _dispatcher = WebhookDispatcher(get_webhook_registry())
    return _dispatcher


__all__ = [
    "Webhook",
    "DeliveryLog",
    "WebhookRegistry",
    "WebhookDispatcher",
    "get_webhook_registry",
    "get_webhook_dispatcher",
    "sign_payload",
]
