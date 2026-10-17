"""R42-R45: 响应压缩 + ETag 中间件。

设计目标:
  - 大响应自动 gzip 压缩(>1KB, 文本/JSON)
  - 生成 ETag(基于内容 hash),304 节省带宽
  - 透明支持:客户端不主动 Accept-Encoding 时不压缩
  - 与现有中间件兼容(不重复加头)
"""
from __future__ import annotations

import gzip
import hashlib
import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.logging import get_logger

logger = get_logger("audit.compression")

# 可压缩的 Content-Type 前缀
_COMPRESSIBLE_TYPES = (
    "application/json",
    "application/javascript",
    "text/",
    "application/xml",
    "image/svg+xml",
)

# 压缩阈值(字节):低于此值不压缩(压缩反而变大)
MIN_COMPRESS_SIZE = 1024
# 压缩质量级别
GZIP_LEVEL = 6
# 静态资源(始终压缩,即使是 304 命中)
_STATIC_LIKE = ("/static/", "/assets/", "/favicon")


def _should_compress(content_type: str, body: bytes) -> bool:
    """判断响应是否值得压缩。"""
    if len(body) < MIN_COMPRESS_SIZE:
        return False
    ctype = (content_type or "").lower().split(";")[0].strip()
    return any(ctype.startswith(t) for t in _COMPRESSIBLE_TYPES)


def _make_etag(body: bytes) -> str:
    """基于内容生成 ETag(弱校验,W/ 前缀)。"""
    digest = hashlib.md5(body, usedforsecurity=False).hexdigest()[:16]  # 16 字符足够
    return f'W/"{digest}"'


def _client_accepts_gzip(accept_encoding: str) -> bool:
    if not accept_encoding:
        return False
    encs = [e.strip().lower() for e in accept_encoding.split(",")]
    for e in encs:
        # 接受 "gzip" 或 "gzip;q=0.x"
        if e == "gzip" or e.startswith("gzip;"):
            return True
    return False


class CompressionETagMiddleware(BaseHTTPMiddleware):
    """响应压缩 + ETag 中间件。"""

    async def dispatch(self, request: Request, call_next):
        # 仅对 GET/HEAD 启用 ETag
        method = request.method.upper()
        path = request.url.path
        any(path.startswith(p) for p in _STATIC_LIKE)

        response = await call_next(request)
        # 不处理 SSE 流式响应 / 已设置 Content-Encoding / 204/304
        # 注意: BaseHTTPMiddleware 链中所有响应都会被包装为 _StreamingResponse,
        #       不能用 isinstance(StreamingResponse) 短路(会让压缩永远不触发)。
        #       改用 Content-Type 判断真正的流式端点(SSE)。
        content_type_head = response.headers.get("Content-Type", "")
        if content_type_head.lower().startswith("text/event-stream"):
            return response
        if response.status_code in (204, 304):
            return response
        if response.headers.get("Content-Encoding"):
            return response
        # 仅处理可读取 body 的响应
        if not hasattr(response, "body_iterator"):
            return response

        # 读取 body
        body_chunks: list[bytes] = []
        async for chunk in response.body_iterator:
            if isinstance(chunk, str):
                chunk = chunk.encode("utf-8")
            body_chunks.append(chunk)
        body = b"".join(body_chunks)
        if not body:
            return response

        content_type = response.headers.get("Content-Type", "")

        # ETag (GET/HEAD)
        if method in ("GET", "HEAD") and "ETag" not in response.headers:
            etag = _make_etag(body)
            response.headers["ETag"] = etag
            # 304 命中
            if_none_match = request.headers.get("If-None-Match")
            if if_none_match and if_none_match == etag:
                return Response(
                    status_code=304,
                    headers={
                        "ETag": etag,
                        "X-Request-ID": response.headers.get("X-Request-ID", "-"),
                    },
                )

        # 压缩
        accept_encoding = request.headers.get("Accept-Encoding", "")
        if _client_accepts_gzip(accept_encoding) and _should_compress(content_type, body):
            start = time.perf_counter()
            compressed = gzip.compress(body, compresslevel=GZIP_LEVEL)
            # 仅当压缩有收益时才启用
            if len(compressed) < len(body) * 0.95:
                body = compressed
                response.headers["Content-Encoding"] = "gzip"
                response.headers["Content-Length"] = str(len(body))
                response.headers["Vary"] = "Accept-Encoding"
                logger.debug(
                    "gzipped: %s %d -> %d bytes (%.1f%% saved, %.1fms)",
                    path, len(body), len(compressed),
                    (1 - len(compressed) / max(len(body), 1)) * 100,
                    (time.perf_counter() - start) * 1000,
                )
            else:
                response.headers["Content-Length"] = str(len(body))
        else:
            response.headers["Content-Length"] = str(len(body))

        # 重新构造 response body
        # R301: 关键修复 — 不能再修改 body_iterator(必须是 async iter),
        # 应使用 Starlette Response 直接构造新对象
        from starlette.responses import Response as StarletteResponse
        new_response = StarletteResponse(
            content=body,
            status_code=response.status_code,
            headers=dict(response.headers),
            media_type=response.media_type,
            background=response.background,
        )
        return new_response


__all__ = ["CompressionETagMiddleware"]
