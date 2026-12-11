"""键集分页的游标（design §13.2）：base64url 编码的 `{"e": 端点, "k": [排序键文本]}`。"""

from __future__ import annotations

import base64
import binascii
import json

from ticktrace.api.errors import ApiError


def encode_cursor(endpoint: str, keys: list[str]) -> str:
    raw = json.dumps({"e": endpoint, "k": keys}, separators=(",", ":"), ensure_ascii=False).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str, endpoint: str, n_keys: int) -> list[str]:
    bad = ApiError(400, "invalid_cursor", "游标无效或不属于这个端点")
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
        doc = json.loads(raw)
    except (binascii.Error, ValueError, UnicodeDecodeError):
        raise bad from None
    if not isinstance(doc, dict) or doc.get("e") != endpoint:
        raise bad
    keys = doc.get("k")
    if not isinstance(keys, list) or len(keys) != n_keys or not all(isinstance(k, str) for k in keys):
        raise bad
    return keys
