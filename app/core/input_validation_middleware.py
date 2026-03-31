"""Request body validation middleware for production safety."""

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

MAX_BODY_SIZE = 10 * 1024 * 1024


class InputValidationMiddleware(BaseHTTPMiddleware):
    """Reject oversized request bodies to prevent memory exhaustion."""

    async def dispatch(self, request: Request, call_next):
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > MAX_BODY_SIZE:
            return Response(
                content='{"error": "Request body too large", "max_bytes": 10485760}',
                status_code=413,
                media_type="application/json",
            )
        return await call_next(request)
