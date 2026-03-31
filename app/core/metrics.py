"""Prometheus-compatible metrics endpoint for monitoring."""

import time
from functools import wraps
from typing import Callable

from fastapi import APIRouter, Response

router = APIRouter()


# In-memory counters (no prometheus_client dependency required)
_metrics = {
    "http_requests_total": {},
    "http_request_duration_seconds_sum": {},
    "http_request_duration_seconds_count": {},
}


def record_request(method: str, endpoint: str, status: int, duration: float):
    key = f"{method}:{endpoint}:{status}"
    _metrics["http_requests_total"][key] = _metrics["http_requests_total"].get(key, 0) + 1
    _metrics["http_request_duration_seconds_sum"][key] = _metrics["http_request_duration_seconds_sum"].get(key, 0) + duration
    _metrics["http_request_duration_seconds_count"][key] = _metrics["http_request_duration_seconds_count"].get(key, 0) + 1


def track_endpoint(func: Callable) -> Callable:
    @wraps(func)
    async def wrapper(*args, **kwargs):
        start = time.time()
        try:
            result = await func(*args, **kwargs)
            duration = time.time() - start
            record_request("GET", func.__name__, 200, duration)
            return result
        except Exception as e:
            duration = time.time() - start
            record_request("GET", func.__name__, 500, duration)
            raise
    return wrapper


@router.get("/metrics")
def metrics_endpoint():
    lines = []
    for key, count in _metrics["http_requests_total"].items():
        method, endpoint, status = key.split(":")
        lines.append(f'http_requests_total{{method="{method}",endpoint="{endpoint}",status="{status}"}} {count}')

    for key, total in _metrics["http_request_duration_seconds_sum"].items():
        method, endpoint, status = key.split(":")
        lines.append(f'http_request_duration_seconds_sum{{method="{method}",endpoint="{endpoint}",status="{status}"}} {total:.6f}')
        count = _metrics["http_request_duration_seconds_count"].get(key, 0)
        lines.append(f'http_request_duration_seconds_count{{method="{method}",endpoint="{endpoint}",status="{status}"}} {count}')

    return Response("\n".join(lines), media_type="text/plain")
