"""订单簿参照校验：用交易所独立推送的全量快照，按相同 seqId 比对本地重建结果（design §6.3，G3）。

OKX 已废弃 books 频道的 checksum（恒为 0），因此改用 books5 快照逐条比对前 5 档、
REST 快照定期比对前若干档。找不到相同 seqId 的状态记为 unmatched，不算失败。
"""

from __future__ import annotations

import enum
from collections import OrderedDict

from ticktrace.book.l2 import OrderBook
from ticktrace.core import BookMsg, Level


class RefResult(enum.StrEnum):
    PASS = "pass"
    FAIL = "fail"
    UNMATCHED = "unmatched"


Top = tuple[tuple[Level, ...], tuple[Level, ...]]


class BookVerifier:
    """保存最近 history 个 seqId 的前 levels 档，供参照快照按 seqId 查找比对。"""

    def __init__(self, inst_id: str, *, history: int = 600, levels: int = 50) -> None:
        self.inst_id = inst_id
        self.history = history
        self.levels = levels
        self._states: OrderedDict[int, Top] = OrderedDict()
        self.last_diff = ""

    def record(self, book: OrderBook) -> None:
        """在每次健康的 apply 之后调用。"""
        self._states[book.seq_id] = book.top(self.levels)
        self._states.move_to_end(book.seq_id)
        while len(self._states) > self.history:
            self._states.popitem(last=False)

    def clear(self) -> None:
        """重同步后清空：旧状态与新快照之后的序列不再连续。"""
        self._states.clear()

    def check(self, ref: BookMsg, n: int) -> RefResult:
        """比对参照快照的前 n 档（价格、数量、订单数）。"""
        state = self._states.get(ref.seq_id)
        if state is None:
            return RefResult.UNMATCHED
        bids, asks = state
        want_b, want_a = ref.bids[:n], ref.asks[:n]
        got_b, got_a = bids[: len(want_b)], asks[: len(want_a)]
        if got_b == want_b and got_a == want_a:
            return RefResult.PASS
        self.last_diff = (
            f"seq={ref.seq_id} local_bids={got_b[:3]} ref_bids={want_b[:3]} "
            f"local_asks={got_a[:3]} ref_asks={want_a[:3]}"
        )
        return RefResult.FAIL
