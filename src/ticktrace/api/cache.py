"""进程内 LRU + TTL 响应缓存（design §13.5）。

只按 TTL 失效，不做写入时主动失效：写入方是别的进程，本服务看不到写入事件；
一条数据最多晚 TTL 秒被看到。未命中时同一个键只算一次（请求合并），
同时到达的相同请求等第一个算完直接用它的结果，避免条目到期时一起打到 ClickHouse。
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(slots=True)
class CacheStats:
    hits: int = 0
    misses: int = 0
    stores: int = 0
    skipped_large: int = 0
    evictions: int = 0
    coalesced: int = 0


class TTLCache:
    def __init__(
        self,
        ttl: float,
        max_entries: int,
        max_bytes: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ttl = ttl
        self.max_entries = max_entries
        self.max_bytes = max_bytes
        self._clock = clock
        self._items: OrderedDict[str, tuple[float, bytes]] = OrderedDict()
        self._lock = threading.Lock()
        # 正在计算的键 → 该键的锁；同一个键的请求在这把锁上排队
        self._inflight: dict[str, threading.Lock] = {}
        self.stats = CacheStats()

    @property
    def enabled(self) -> bool:
        return self.ttl > 0 and self.max_entries > 0

    def get(self, key: str) -> bytes | None:
        if not self.enabled:
            return None
        now = self._clock()
        with self._lock:
            item = self._items.get(key)
            if item is None or item[0] <= now:
                if item is not None:
                    del self._items[key]
                self.stats.misses += 1
                return None
            self._items.move_to_end(key)
            self.stats.hits += 1
            return item[1]

    def put(self, key: str, body: bytes) -> bool:
        if not self.enabled:
            return False
        if len(body) > self.max_bytes:
            with self._lock:
                self.stats.skipped_large += 1
            return False
        expires = self._clock() + self.ttl
        with self._lock:
            self._items[key] = (expires, body)
            self._items.move_to_end(key)
            self.stats.stores += 1
            while len(self._items) > self.max_entries:
                self._items.popitem(last=False)
                self.stats.evictions += 1
        return True

    def _peek(self, key: str) -> bytes | None:
        with self._lock:
            item = self._items.get(key)
        return item[1] if item is not None and item[0] > self._clock() else None

    def get_or_compute(self, key: str, compute: Callable[[], bytes]) -> tuple[bytes, str]:
        """返回 (响应体, HIT|MISS|COALESCED)。COALESCED 表示等了同键的另一个请求算出的结果。"""
        if not self.enabled:
            return compute(), "MISS"
        body = self.get(key)
        if body is not None:
            return body, "HIT"
        with self._lock:
            key_lock = self._inflight.setdefault(key, threading.Lock())
        with key_lock:
            body = self._peek(key)
            if body is not None:
                with self._lock:
                    self.stats.coalesced += 1
                return body, "COALESCED"
            try:
                body = compute()
                self.put(key, body)
            finally:
                with self._lock:
                    if self._inflight.get(key) is key_lock:
                        del self._inflight[key]
        return body, "MISS"

    def __len__(self) -> int:
        return len(self._items)
