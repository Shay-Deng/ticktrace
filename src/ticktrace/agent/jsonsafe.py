"""工具输出转成 JSON 安全的值，并限制大小（design §14.2）。"""

from __future__ import annotations

import json
import math
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID


def jsonable(v: Any) -> Any:
    """Decimal 转定点字符串（不经过浮点），时间转 UTC ISO，非有限浮点转字符串。"""
    if v is None or isinstance(v, (bool, int, str)):
        return v
    if isinstance(v, float):
        return v if math.isfinite(v) else str(v)
    if isinstance(v, Decimal):
        return format(v, "f")
    if isinstance(v, datetime):
        v = v.astimezone(UTC) if v.tzinfo else v.replace(tzinfo=UTC)
        return v.isoformat().replace("+00:00", "Z")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, (UUID, bytes)):
        return v.decode(errors="replace") if isinstance(v, bytes) else str(v)
    if isinstance(v, dict):
        return {str(k): jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, set, frozenset)):
        return [jsonable(x) for x in v]
    return str(v)


def size_of(payload: Any) -> int:
    """按 MCP SDK 序列化工具结果的方式（缩进 2、UTF-8）估算字节数。"""
    return len(json.dumps(payload, ensure_ascii=False, indent=2).encode())


def fit(payload: dict[str, Any], key: str, max_bytes: int) -> dict[str, Any]:
    """payload[key] 是列表时，从尾部去掉元素直到整体不超过 max_bytes，并标 truncated。"""
    items = payload.get(key)
    if not isinstance(items, list) or size_of(payload) <= max_bytes:
        return payload

    def build(n: int) -> dict[str, Any]:
        note = f"输出超过 {max_bytes // 1024} KiB，{key} 只保留前 {n} 个；请缩小范围或减少 max_rows"
        return {
            **payload,
            key: items[:n],
            f"{key}_shown": n,
            "truncated": True,
            "output_limited": True,
            "note": note,
        }

    # 二分找能放下的最多元素数
    lo, hi = 0, len(items)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if size_of(build(mid)) <= max_bytes:
            lo = mid
        else:
            hi = mid - 1
    return build(lo)
