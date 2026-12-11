"""进程内 LRU + TTL 响应缓存（design §13.5）。

只按 TTL 失效，不做写入时主动失效：写入方是别的进程，本服务看不到写入事件；
一条数据最多晚 TTL 秒被看到。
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

    def __len__(self) -> int:
        return len(self._items)
