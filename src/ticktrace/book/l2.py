"""L2 订单簿：快照加增量重建，以及 seqId 链和盘口交叉检查（design §6.3）。

这是纯计算组件，不做任何 I/O。采集器、book_l1 衍生和回测撮合共用同一份实现。
"""

from __future__ import annotations

import bisect
import enum
from dataclasses import dataclass

from ticktrace.core import BookAction, BookMsg, Level


class BookStatus(enum.StrEnum):
    """一次 apply 的结果分类。OK 类可继续使用；其余要求调用方重同步。"""

    OK = "ok"
    HEARTBEAT = "heartbeat"
    SEQ_RESET = "seq_reset"
    NOT_SYNCED = "not_synced"
    SEQ_GAP = "seq_gap"
    BAD_SNAPSHOT = "bad_snapshot"
    CROSSED = "crossed"


HEALTHY = frozenset({BookStatus.OK, BookStatus.HEARTBEAT, BookStatus.SEQ_RESET})


@dataclass(frozen=True, slots=True)
class ApplyResult:
    status: BookStatus
    # 本条增量里删除了本地不存在的价位的次数（400 档边界附近可能发生，不触发重同步）
    deleted_missing: int = 0

    @property
    def healthy(self) -> bool:
        return self.status in HEALTHY


class _Side:
    """一侧盘口：价格到 (数量, 订单数) 的映射，加一个升序价格数组。"""

    __slots__ = ("levels", "prices")

    def __init__(self) -> None:
        self.levels: dict[int, tuple[int, int]] = {}
        self.prices: list[int] = []

    def clear(self) -> None:
        self.levels.clear()
        self.prices.clear()

    def set(self, px: int, sz: int, orders: int) -> bool:
        """设置价位；sz 为 0 表示删除。返回 False 表示删除了不存在的价位。"""
        if sz == 0:
            if px not in self.levels:
                return False
            del self.levels[px]
            idx = bisect.bisect_left(self.prices, px)
            del self.prices[idx]
            return True
        if px not in self.levels:
            bisect.insort(self.prices, px)
        self.levels[px] = (sz, orders)
        return True


class OrderBook:
    """单个交易对的 L2 订单簿。

    价格与数量都是定点整数（core.SCALE）。seq_id 为最近一次成功应用的推送序号；
    synced 为 False 时说明需要新快照，调用方应重订阅。
    """

    def __init__(self, inst_id: str) -> None:
        self.inst_id = inst_id
        self._bids = _Side()
        self._asks = _Side()
        self.seq_id: int = -1
        self.exch_ts_ms: int = 0
        self.synced: bool = False

    def reset(self) -> None:
        self._bids.clear()
        self._asks.clear()
        self.seq_id = -1
        self.synced = False

    def apply(self, msg: BookMsg) -> ApplyResult:
        """应用一条 books 频道推送，返回检查结果。不健康时簿状态置为未同步。"""
        if msg.action is BookAction.SNAPSHOT:
            if msg.prev_seq_id != -1:
                self.reset()
                return ApplyResult(BookStatus.BAD_SNAPSHOT)
            self._bids.clear()
            self._asks.clear()
            missing = self._apply_levels(msg)
            return self._finish(msg, BookStatus.OK, missing)

        if not self.synced:
            return ApplyResult(BookStatus.NOT_SYNCED)
        # prevSeqId 必须接上本地最后一个 seqId，否则中间有推送丢失
        if msg.prev_seq_id != self.seq_id:
            self.synced = False
            return ApplyResult(BookStatus.SEQ_GAP)
        # 无变化心跳：seqId 不变，两侧为空
        if msg.seq_id == msg.prev_seq_id and not msg.bids and not msg.asks:
            self.exch_ts_ms = msg.exch_ts_ms
            return ApplyResult(BookStatus.HEARTBEAT)
        status = BookStatus.SEQ_RESET if msg.seq_id < msg.prev_seq_id else BookStatus.OK
        missing = self._apply_levels(msg)
        return self._finish(msg, status, missing)

    def _apply_levels(self, msg: BookMsg) -> int:
        missing = 0
        for lv in msg.bids:
            if not self._bids.set(lv.px, lv.sz, lv.orders):
                missing += 1
        for lv in msg.asks:
            if not self._asks.set(lv.px, lv.sz, lv.orders):
                missing += 1
        return missing

    def _finish(self, msg: BookMsg, status: BookStatus, missing: int) -> ApplyResult:
        self.seq_id = msg.seq_id
        self.exch_ts_ms = msg.exch_ts_ms
        bid, ask = self.best_bid(), self.best_ask()
        # 7×24 连续交易的现货盘口不应交叉（design §6.3 第 2 条）
        if bid is not None and ask is not None and bid.px >= ask.px:
            self.synced = False
            return ApplyResult(BookStatus.CROSSED, missing)
        self.synced = True
        return ApplyResult(status, missing)

    def best_bid(self) -> Level | None:
        if not self._bids.prices:
            return None
        px = self._bids.prices[-1]
        sz, n = self._bids.levels[px]
        return Level(px, sz, n)

    def best_ask(self) -> Level | None:
        if not self._asks.prices:
            return None
        px = self._asks.prices[0]
        sz, n = self._asks.levels[px]
        return Level(px, sz, n)

    def bid_size(self, px: int) -> int:
        return self._bids.levels.get(px, (0, 0))[0]

    def ask_size(self, px: int) -> int:
        return self._asks.levels.get(px, (0, 0))[0]

    def top(self, n: int) -> tuple[tuple[Level, ...], tuple[Level, ...]]:
        """前 n 档：买盘价格从高到低，卖盘从低到高。"""
        bids = tuple(
            Level(px, *self._bids.levels[px]) for px in reversed(self._bids.prices[-n:] if n else [])
        )
        asks = tuple(Level(px, *self._asks.levels[px]) for px in self._asks.prices[:n])
        return bids, asks

    def asks_from_best(self) -> list[Level]:
        """卖盘全部价位，从低到高（撮合吃单使用）。"""
        return [Level(px, *self._asks.levels[px]) for px in self._asks.prices]

    def bids_from_best(self) -> list[Level]:
        """买盘全部价位，从高到低。"""
        return [Level(px, *self._bids.levels[px]) for px in reversed(self._bids.prices)]

    def depth(self) -> tuple[int, int]:
        return len(self._bids.prices), len(self._asks.prices)
