import asyncio
import psutil
from app.services.alerting.models import AlertContext
from app.services.alerting.engine import alert_engine
from app.core.logger import logger


class AlertEvaluator:
    def __init__(self, interval_seconds: int = 60):
        self._interval = interval_seconds
        self._running = False

    async def start(self):
        self._running = True
        logger.info(f"Alert evaluator started, interval={self._interval}s")
        while self._running:
            try:
                context = self._collect_context()
                alerts = await alert_engine.evaluate_and_notify(context)
                if alerts:
                    logger.warning(f"Triggered {len(alerts)} alerts: {[a.rule_name for a in alerts]}")
            except Exception as e:
                logger.error(f"Alert evaluation error: {e}")
            await asyncio.sleep(self._interval)

    def stop(self):
        self._running = False

    def _collect_context(self) -> AlertContext:
        return AlertContext(
            cpu_percent=psutil.cpu_percent(interval=1),
            memory_percent=psutil.virtual_memory().percent,
            disk_percent=psutil.disk_usage("/").percent,
        )


alert_evaluator = AlertEvaluator()