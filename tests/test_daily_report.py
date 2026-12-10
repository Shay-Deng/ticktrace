"""日报的纯函数部分：交易日时间窗与缺失区间文字。"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime

from ticktrace.ops.daily_report import _ranges, day_window


def test_day_window_is_utc8_calendar_day() -> None:
    a, b = day_window(date(2026, 12, 11))
    assert a == datetime(2026, 12, 10, 16, 0, tzinfo=UTC)
    assert b == datetime(2026, 12, 11, 15, 59, 59, 999000, tzinfo=UTC)


def test_ranges_text_truncates() -> None:
    info = {"count": 12, "ranges": [[i * 10, i * 10 + (i % 2)] for i in range(12)]}
    text = _ranges(json.dumps(info), limit=3)
    assert text == "0, 10–11, 20 等，另有 9 段"
    assert _ranges(json.dumps({"count": 0, "ranges": []})) == ""
