"""网络搜索服务。

通过 DuckDuckGo HTML 接口提供免费网络搜索,支持缓存、限流、降级。
无需 API Key,适合内部审计系统低频使用场景。
"""
from __future__ import annotations

import asyncio
import html as html_lib
import logging
import re
import time
from dataclasses import dataclass, field, replace
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

logger = logging.getLogger(__name__)

_DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/125.0.0.0 Safari/537.36"
)

_DDG_HTML_URL = "https://html.duckduckgo.com/html/"
_BING_SEARCH_URL = "https://www.bing.com/search"

_RESULT_RE = re.compile(
    r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>.*?'
    r'<a[^>]*class="result__snippet"[^>]*>(.*?)</a>',
    re.DOTALL,
)

_BING_RESULT_RE = re.compile(
    r'<li class="b_algo"[^>]*>(.*?)</li>',
    re.DOTALL,
)
_BING_H2_RE = re.compile(r'<h2[^>]*><a[^>]*href="(https?://[^"]+)"[^>]*>(.*?)</a>', re.DOTALL)
_BING_SNIPPET_RE = re.compile(r'<(?:p|div|span)[^>]*class="b_caption[^"]*"[^>]*>(.*?)</(?:p|div)>', re.DOTALL)
_BING_P_RE = re.compile(r'<p[^>]*>(.*?)</p>', re.DOTALL)

_HTML_TAG_RE = re.compile(r"<[^>]+>")


@dataclass
class WebSearchResult:
    """单条网络搜索结果。"""

    title: str
    url: str
    snippet: str


@dataclass
class WebSearchResponse:
    """搜索响应。"""

    query: str
    results: list[WebSearchResult] = field(default_factory=list)
    took_ms: int = 0
    from_cache: bool = False
    error: str = ""


class _TTLCache:
    """简单的TTL+LRU缓存。"""

    def __init__(self, max_size: int = 200, ttl: float = 3600.0):
        self._cache: dict[str, tuple[float, Any]] = {}
        self._max_size = max_size
        self._ttl = ttl

    def get(self, key: str) -> Any | None:
        item = self._cache.get(key)
        if item is None:
            return None
        ts, value = item
        if time.time() - ts > self._ttl:
            self._cache.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any) -> None:
        if len(self._cache) >= self._max_size:
            oldest_key = next(iter(self._cache))
            self._cache.pop(oldest_key, None)
        self._cache[key] = (time.time(), value)

    def clear(self) -> None:
        self._cache.clear()

    def __len__(self) -> int:
        return len(self._cache)


class WebSearchService:
    """DuckDuckGo 网络搜索服务。

    Features:
      - 异步 httpx 请求
      - 内存 TTL 缓存(1小时,200条上限)
      - 速率限制(默认每秒最多1次请求)
      - 5秒超时
      - 失败优雅降级
    """

    def __init__(
        self,
        timeout: float = 5.0,
        rate_limit_per_sec: float = 1.0,
        cache_max_size: int = 200,
        cache_ttl: float = 3600.0,
        user_agent: str = _DEFAULT_UA,
    ):
        self._timeout = timeout
        self._min_interval = 1.0 / rate_limit_per_sec if rate_limit_per_sec > 0 else 0.0
        self._user_agent = user_agent
        self._cache = _TTLCache(max_size=cache_max_size, ttl=cache_ttl)
        self._last_request_ts: float = 0.0
        self._lock = asyncio.Lock()
        self._client: Any = None
        self._available: bool | None = None

    def _get_client(self):
        if self._client is None:
            try:
                import httpx
                self._client = httpx.AsyncClient(
                    timeout=self._timeout,
                    follow_redirects=True,
                    headers={
                        "User-Agent": self._user_agent,
                        "Accept": "text/html,application/xhtml+xml",
                        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                    },
                )
            except ImportError:
                logger.warning("httpx 未安装,网络搜索不可用")
                self._client = None
        return self._client

    @staticmethod
    def _clean_html(text: str) -> str:
        text = _HTML_TAG_RE.sub("", text)
        text = html_lib.unescape(text)
        text = text.replace("\xa0", " ").replace("\u2002", " ").replace("\u2003", " ")
        return re.sub(r"\s+", " ", text).strip()

    @staticmethod
    def _extract_real_url(ddg_url: str) -> str:
        """DuckDuckGo 重定向链接 → 真实URL。"""
        try:
            if "duckduckgo.com/l/" in ddg_url or "/l/?uddg=" in ddg_url:
                parsed = urlparse(ddg_url)
                qs = parse_qs(parsed.query)
                if "uddg" in qs:
                    return unquote(qs["uddg"][0])
            return ddg_url
        except Exception:
            return ddg_url

    def _parse_html(self, html: str) -> list[WebSearchResult]:
        results: list[WebSearchResult] = []
        for match in _RESULT_RE.finditer(html):
            raw_url, raw_title, raw_snippet = match.groups()
            url = self._extract_real_url(raw_url.strip())
            title = self._clean_html(raw_title)
            snippet = self._clean_html(raw_snippet)
            if title and url and url.startswith("http"):
                results.append(WebSearchResult(title=title, url=url, snippet=snippet))
            if len(results) >= 20:
                break
        return results

    def _parse_bing_html(self, html: str) -> list[WebSearchResult]:
        """解析Bing搜索结果页。"""
        results: list[WebSearchResult] = []
        h2_matches = list(_BING_H2_RE.finditer(html))
        for i, m in enumerate(h2_matches):
            url = m.group(1).strip()
            raw_title = m.group(2)
            title = self._clean_html(raw_title)
            start = m.end()
            end = h2_matches[i + 1].start() if i + 1 < len(h2_matches) else min(len(html), start + 2000)
            block = html[start:end]
            snippet = ""
            cap = _BING_SNIPPET_RE.search(block)
            if cap:
                snippet = self._clean_html(cap.group(1))
            else:
                p_match = _BING_P_RE.search(block)
                if p_match:
                    snippet = self._clean_html(p_match.group(1))
            if not snippet:
                text_after = self._clean_html(block[:500])
                snippet = text_after[:150]
            if title and url and url.startswith("http") and "bing.com" not in url and "microsoft.com" not in url:
                results.append(WebSearchResult(title=title, url=url, snippet=snippet))
            if len(results) >= 20:
                break
        return results

    async def _search_ddg(self, query: str, top_k: int) -> WebSearchResponse:
        """DuckDuckGo 搜索。"""
        t0 = time.perf_counter()
        client = self._get_client()
        if client is None:
            return WebSearchResponse(query=query, error="httpx not available")
        resp = await client.post(_DDG_HTML_URL, data={"q": query, "b": ""})
        if resp.status_code != 200:
            return WebSearchResponse(query=query, error=f"DDG HTTP {resp.status_code}",
                                    took_ms=int((time.perf_counter() - t0) * 1000))
        results = self._parse_html(resp.text)[:top_k]
        return WebSearchResponse(query=query, results=results,
                                 took_ms=int((time.perf_counter() - t0) * 1000))

    async def _search_bing(self, query: str, top_k: int) -> WebSearchResponse:
        """Bing 搜索(国内可访问)。"""
        t0 = time.perf_counter()
        client = self._get_client()
        if client is None:
            return WebSearchResponse(query=query, error="httpx not available")
        resp = await client.get(
            _BING_SEARCH_URL,
            params={"q": query, "setlang": "zh-CN", "cc": "CN"},
            headers={
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                "Referer": "https://www.bing.com/",
            },
        )
        if resp.status_code != 200:
            return WebSearchResponse(query=query, error=f"Bing HTTP {resp.status_code}",
                                    took_ms=int((time.perf_counter() - t0) * 1000))
        results = self._parse_bing_html(resp.text)[:top_k]
        return WebSearchResponse(query=query, results=results,
                                 took_ms=int((time.perf_counter() - t0) * 1000))

    async def search(
        self,
        query: str,
        top_k: int = 5,
    ) -> WebSearchResponse:
        """执行网络搜索。依次尝试 Bing → DuckDuckGo,失败则降级。"""
        t0 = time.perf_counter()
        query = (query or "").strip()
        if not query:
            return WebSearchResponse(query=query, took_ms=0)

        cache_key = f"{query}|{top_k}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return replace(
                cached,
                took_ms=int((time.perf_counter() - t0) * 1000),
                from_cache=True,
            )

        if self._get_client() is None:
            return WebSearchResponse(
                query=query, took_ms=int((time.perf_counter() - t0) * 1000),
                error="httpx not available",
            )

        async with self._lock:
            wait = self._last_request_ts + self._min_interval - time.time()
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_request_ts = time.time()

        engines = [self._search_bing, self._search_ddg]
        last_error = ""
        final_response: WebSearchResponse | None = None

        for engine in engines:
            try:
                resp = await engine(query, top_k)
                if resp.results:
                    resp.took_ms = int((time.perf_counter() - t0) * 1000)
                    self._cache.set(cache_key, resp)
                    if self._available is not True:
                        self._available = True
                        engine_name = engine.__name__.replace("_search_", "").upper()
                        logger.info("网络搜索可用(%s), 返回 %d 条 (query=%s)",
                                    engine_name, len(resp.results), query[:50])
                    return resp
                if resp.error:
                    last_error = resp.error
                if final_response is None:
                    final_response = resp
            except TimeoutError:
                last_error = "timeout"
                logger.debug("%s 超时", engine.__name__)
                continue
            except Exception as e:
                last_error = str(e)[:100]
                logger.debug("%s 失败: %s", engine.__name__, e)
                continue

        if final_response is None:
            final_response = WebSearchResponse(query=query, error=last_error)
        final_response.took_ms = int((time.perf_counter() - t0) * 1000)
        if self._available is not False and last_error:
            self._available = False
        return final_response

    def is_available(self) -> bool:
        """快速判断是否可能可用(不发起网络请求)。"""
        return self._get_client() is not None

    def cache_stats(self) -> dict[str, int]:
        return {"cache_size": len(self._cache)}

    async def aclose(self) -> None:
        if self._client is not None:
            try:
                await self._client.aclose()
            except Exception:
                pass
            self._client = None


_global_web_search: WebSearchService | None = None


def get_web_search_service() -> WebSearchService:
    """获取全局单例。"""
    global _global_web_search
    if _global_web_search is None:
        _global_web_search = WebSearchService()
    return _global_web_search
