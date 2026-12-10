"""需要顺序状态的检查（design §7.1）：纯计算，按分组逐行输入，不依赖数据库。

输入必须已经按 (分组, 顺序键) 排好序；每个分组独立维护状态。
"""

from __future__ import annotations

import bisect
from collections import deque
from collections.abc import Hashable
from decimal import Decimal
from typing import Any


class SeqGap:
    """编号断档：同一分组内编号应逐一递增。返回本行之前缺失的编号个数。"""

    def __init__(self) -> None:
        self._last: dict[Hashable, int] = {}

    def feed(self, group: Hashable, seq: int) -> int:
        last = self._last.get(group)
        self._last[group] = seq
        if last is None or seq <= last + 1:
            return 0
        return seq - last - 1


class TsDisorder:
    """时间倒退：同一分组（如同一连接）内，本行时间早于上一行。倒退时返回上一行的时间，否则返回 None。"""

    def __init__(self) -> None:
        self._last: dict[Hashable, Any] = {}

    def feed(self, group: Hashable, ts: Any) -> Any | None:
        last = self._last.get(group)
        self._last[group] = ts
        return last if last is not None and ts < last else None


class PriceJump:
    """价格跳变：相对参照价的涨跌幅绝对值超过阈值。

    参照价为 None 时使用同一分组上一行的价格；参照价为 0 时不判断。返回涨跌幅，未超过阈值返回 None。
    """

    def __init__(self, threshold: Decimal) -> None:
        self.threshold = threshold
        self._last: dict[Hashable, Decimal] = {}

    def feed(self, group: Hashable, price: Decimal, ref: Decimal | None = None) -> Decimal | None:
        base = self._last.get(group) if ref is None else ref
        self._last[group] = price
        if base is None or base == 0:
            return None
        change = price / base - 1
        return change if abs(change) > self.threshold else None


class VolumeJump:
    """成交量跳变：本行成交量超过同一分组前 window 行成交量中位数的 k 倍。

    前面不足 min_periods 行时不判断；skip_zero 时成交量为 0 的行（如停牌日）既不判断也不进入窗口。
    返回当时的中位数，未超过阈值返回 None。
    """

    def __init__(self, window: int, k: Decimal, min_periods: int, skip_zero: bool = True) -> None:
        if window < 1 or min_periods < 1 or min_periods > window:
            raise ValueError("需要 1 ≤ min_periods ≤ window")
        self.window = window
        self.k = k
        self.min_periods = min_periods
        self.skip_zero = skip_zero
        self._fifo: dict[Hashable, deque[Decimal]] = {}
        self._sorted: dict[Hashable, list[Decimal]] = {}

    @staticmethod
    def _median(values: list[Decimal]) -> Decimal:
        n = len(values)
        mid = n // 2
        if n % 2:
            return values[mid]
        return (values[mid - 1] + values[mid]) / 2

    def feed(self, group: Hashable, volume: Decimal) -> Decimal | None:
        if self.skip_zero and volume == 0:
            return None
        fifo = self._fifo.setdefault(group, deque())
        ordered = self._sorted.setdefault(group, [])
        result: Decimal | None = None
        if len(ordered) >= self.min_periods:
            med = self._median(ordered)
            if med > 0 and volume > self.k * med:
                result = med
        fifo.append(volume)
        bisect.insort(ordered, volume)
        if len(fifo) > self.window:
            old = fifo.popleft()
            del ordered[bisect.bisect_left(ordered, old)]
        return result
