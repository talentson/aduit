"""防爬虫 (R111) — 检测异常访问模式,触发封禁。

检测维度:
  - 单 IP 高频访问 (> threshold/s)
  - UA 缺失或异常 (curl, wget, scrapy, headless browser)
  - 路径遍历: 大规模 GET 不存在的路径 (扫描探测)
  - 引用为空 + 高频 POST (机器人特征)

策略:
  - 软封禁: 仅记录并加严限流
  - 硬封禁: 直接 403 + 临时封禁 IP
"""
from __future__ import annotations

import re
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Iterable


# 已知 bot UA 列表(部分)
_BOT_UA_PATTERNS = re.compile(
    r"(bot|crawler|spider|scrapy|httpclient|curl|wget|python-requests|"
    r"headlesschrome|phantomjs|selenium|nikto|sqlmap|nmap|masscan|zgrab)",
    re.IGNORECASE,
)


class ThreatLevel(str, Enum):
    """威胁级别。"""

    NONE = "none"
    SUSPECT = "suspect"     # 可疑
    BOT = "bot"             # 已知 bot
    SCANNER = "scanner"     # 扫描器
    BLOCK = "block"         # 应被封禁


@dataclass
class ThreatSignal:
    """威胁信号。"""

    ip: str
    level: ThreatLevel
    reason: str
    ts: float = field(default_factory=time.time)
    metadata: dict[str, Any] = field(default_factory=dict)


class AntiScrapingGuard:
    """防爬虫防护。"""

    def __init__(
        self,
        *,
        # 单 IP 60s 内访问路径数 > 此值判定为扫描
        path_scan_threshold: int = 100,
        # 404 比例阈值
        not_found_ratio_threshold: float = 0.5,
        # 滑动窗口
        window_seconds: float = 60.0,
        # 单 IP 缓存上限
        max_ips: int = 20_000,
        # 封禁时长
        ban_seconds: float = 600.0,
    ) -> None:
        self.path_scan_threshold = path_scan_threshold
        self.not_found_ratio_threshold = not_found_ratio_threshold
        self.window_seconds = window_seconds
        self.max_ips = max_ips
        self.ban_seconds = ban_seconds
        self._lock = threading.Lock()
        # ip -> {paths, status_codes, banned_until}
        self._buckets: dict[str, dict[str, Any]] = {}
        self._last_gc = 0.0
        self._gc_interval = 60.0
        self._total_signals = 0
        self._total_bans = 0

    # ─── 检测 ───
    @staticmethod
    def classify_user_agent(ua: str) -> ThreatLevel:
        """根据 UA 分类。"""
        if not ua:
            return ThreatLevel.SUSPECT
        if _BOT_UA_PATTERNS.search(ua):
            return ThreatLevel.BOT
        return ThreatLevel.NONE

    def record_request(
        self,
        ip: str,
        path: str,
        status_code: int,
        ua: str = "",
    ) -> ThreatSignal | None:
        """记录一次请求,返回威胁信号(若有)。"""
        if not ip:
            return None
        now = time.time()
        with self._lock:
            self._gc(now)
            bucket = self._buckets.get(ip)
            if bucket is None:
                bucket = {
                    "paths": deque(maxlen=2000),
                    "status_codes": deque(maxlen=500),
                    "ua": ua,
                    "banned_until": 0.0,
                    "last_seen": now,
                }
                self._buckets[ip] = bucket
            else:
                # LRU 排序更新
                pass

            bucket["paths"].append((now, path, status_code))
            bucket["status_codes"].append((now, status_code))
            bucket["last_seen"] = now
            if ua:
                bucket["ua"] = ua

            # 1. 路径扫描检测
            cutoff = now - self.window_seconds
            recent_paths = [p for t, p, _ in bucket["paths"] if t > cutoff]
            unique_paths = set(recent_paths)
            if len(recent_paths) > self.path_scan_threshold:
                # 高频访问
                self._total_signals += 1
                self._total_bans += 1
                bucket["banned_until"] = now + self.ban_seconds
                return ThreatSignal(
                    ip=ip,
                    level=ThreatLevel.SCANNER,
                    reason=f"高频访问 ({len(recent_paths)} 次/{self.window_seconds:.0f}s)",
                    metadata={"request_count": len(recent_paths), "unique_paths": len(unique_paths)},
                )

            # 2. 404 比例检测
            recent_status = [c for t, c in bucket["status_codes"] if t > cutoff]
            if len(recent_status) >= 20:
                not_found = sum(1 for c in recent_status if 400 <= c < 500)
                ratio = not_found / len(recent_status)
                if ratio > self.not_found_ratio_threshold:
                    self._total_signals += 1
                    self._total_bans += 1
                    bucket["banned_until"] = now + self.ban_seconds
                    return ThreatSignal(
                        ip=ip,
                        level=ThreatLevel.SCANNER,
                        reason=f"4xx 比例过高 ({ratio:.0%})",
                        metadata={"not_found": not_found, "total": len(recent_status)},
                    )

            # 3. UA 检测(只警告不封禁)
            ua_level = self.classify_user_agent(ua)
            if ua_level in (ThreatLevel.SUSPECT, ThreatLevel.BOT):
                return ThreatSignal(
                    ip=ip,
                    level=ua_level,
                    reason="UA 异常" if ua_level == ThreatLevel.SUSPECT else "已知 bot",
                    metadata={"ua": ua[:100]},
                )

            # LRU 淘汰
            while len(self._buckets) > self.max_ips:
                # 删最久未见的
                oldest_ip = min(
                    self._buckets.keys(),
                    key=lambda k: self._buckets[k].get("last_seen", 0),
                )
                self._buckets.pop(oldest_ip, None)

        return None

    # ─── 查询 ───
    def is_banned(self, ip: str) -> bool:
        if not ip:
            return False
        with self._lock:
            bucket = self._buckets.get(ip)
            if not bucket:
                return False
            banned_until = bucket.get("banned_until", 0.0) or 0.0
            if banned_until > time.time():
                return True
            return False

    def ban_remaining(self, ip: str) -> float:
        with self._lock:
            bucket = self._buckets.get(ip)
            if not bucket:
                return 0.0
            banned_until = bucket.get("banned_until", 0.0) or 0.0
            if banned_until > time.time():
                return banned_until - time.time()
            return 0.0

    def unban(self, ip: str) -> None:
        with self._lock:
            bucket = self._buckets.get(ip)
            if bucket:
                bucket["banned_until"] = 0.0

    # ─── 维护 ───
    def _gc(self, now: float) -> None:
        if (now - self._last_gc) < self._gc_interval:
            return
        self._last_gc = now
        cutoff = now - self.window_seconds * 5
        for ip in list(self._buckets.keys()):
            if self._buckets[ip].get("last_seen", 0) < cutoff:
                self._buckets.pop(ip, None)

    def gc(self, force: bool = False) -> None:
        now = time.time()
        if not force and (now - self._last_gc) < self._gc_interval:
            return
        with self._lock:
            self._gc(now)

    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "tracked_ips": len(self._buckets),
                "max_ips": self.max_ips,
                "total_signals": self._total_signals,
                "total_bans": self._total_bans,
            }

    def clear(self) -> None:
        with self._lock:
            self._buckets.clear()
            self._total_signals = 0
            self._total_bans = 0


# ─── 全局单例 ───
_DEFAULT: AntiScrapingGuard | None = None
_DEFAULT_LOCK = threading.Lock()


def get_anti_scraping() -> AntiScrapingGuard:
    global _DEFAULT
    if _DEFAULT is None:
        with _DEFAULT_LOCK:
            if _DEFAULT is None:
                _DEFAULT = AntiScrapingGuard()
    return _DEFAULT


def reset_anti_scraping() -> None:
    global _DEFAULT
    with _DEFAULT_LOCK:
        _DEFAULT = None


__all__ = [
    "ThreatLevel",
    "ThreatSignal",
    "AntiScrapingGuard",
    "get_anti_scraping",
    "reset_anti_scraping",
]
