"""事件类型与优先级（design §8.1）。

事件按 ``(ts_ns, kind_priority, seq)`` 排序：同一时刻先处理行情，再处理订单到达，再处理回报，最后是定时器。
``seq`` 由事件循环全局自增分配，保证同一时刻、同一优先级的事件按产生顺序处理。
"""

from __future__ import annotations

import enum
from dataclasses import dataclass

from ticktrace.backtest.orders import Fill, Order, OrderUpdate
from ticktrace.core import BookMsg, DailyBar, Trade


class Priority(enum.IntEnum):
    MARKET = 0
    ORDER = 1
    # 成交与撤单回报：设计中未单列，放在订单到达之后、定时器之前（见 design §8.1 的说明）
    REPORT = 2
    TIMER = 3


@dataclass(frozen=True, slots=True)
class TradeEvent:
    ts_ns: int
    trade: Trade
    kind = "trade"
    priority = Priority.MARKET


@dataclass(frozen=True, slots=True)
class BookEvent:
    ts_ns: int
    msg: BookMsg
    kind = "book"
    priority = Priority.MARKET


@dataclass(frozen=True, slots=True)
class BarEvent:
    ts_ns: int
    bar: DailyBar
    kind = "bar"
    priority = Priority.MARKET


class OrderAction(enum.StrEnum):
    NEW = "new"
    CANCEL = "cancel"


@dataclass(frozen=True, slots=True)
class OrderEvent:
    """下单或撤单在 ``提交时间 + order_latency_ns`` 到达撮合。"""

    ts_ns: int
    action: OrderAction
    order: Order
    kind = "order"
    priority = Priority.ORDER


@dataclass(frozen=True, slots=True)
class FillEvent:
    ts_ns: int
    fill: Fill
    kind = "fill"
    priority = Priority.REPORT


@dataclass(frozen=True, slots=True)
class OrderUpdateEvent:
    ts_ns: int
    update: OrderUpdate
    kind = "update"
    priority = Priority.REPORT


@dataclass(frozen=True, slots=True)
class TimerEvent:
    ts_ns: int
    tag: str
    kind = "timer"
    priority = Priority.TIMER


MarketEvent = TradeEvent | BookEvent | BarEvent
Event = TradeEvent | BookEvent | BarEvent | OrderEvent | FillEvent | OrderUpdateEvent | TimerEvent
