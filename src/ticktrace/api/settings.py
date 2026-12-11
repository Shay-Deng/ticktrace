"""查询服务的运行参数，全部来自环境变量（design §13.4、§13.5）。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _float(name: str, default: float) -> float:
    return float(os.environ.get(name, str(default)))


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, str(default)))


@dataclass(frozen=True, slots=True)
class ApiConfig:
    # 缓存：TTL 秒数（0 关闭）、最多条数、单条响应体上限
    cache_ttl: float = field(default_factory=lambda: _float("TICKTRACE_API_CACHE_TTL", 5.0))
    cache_entries: int = field(default_factory=lambda: _int("TICKTRACE_API_CACHE_ENTRIES", 512))
    cache_max_bytes: int = field(default_factory=lambda: _int("TICKTRACE_API_CACHE_MAX_BYTES", 4 << 20))
    # 对 ClickHouse 的保护：同时执行的查询数、排队等待秒数、单个查询的时间和内存上限
    max_inflight: int = field(default_factory=lambda: _int("TICKTRACE_API_MAX_INFLIGHT", 8))
    queue_timeout: float = field(default_factory=lambda: _float("TICKTRACE_API_QUEUE_TIMEOUT", 2.0))
    query_timeout: int = field(default_factory=lambda: _int("TICKTRACE_API_QUERY_TIMEOUT", 10))
    max_memory: int = field(default_factory=lambda: _int("TICKTRACE_API_MAX_MEMORY", 1 << 30))
