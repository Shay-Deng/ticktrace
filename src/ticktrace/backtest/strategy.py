"""策略接口（design §8.1）。

策略只能通过 ``Context`` 下单、撤单、设定时器、读账户和行情；时间只来自 ``ctx.now``（当前事件时间）。
所有回调默认什么都不做，子类按需覆盖。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from ticktrace.backtest.orders import Fill, Order, OrderType, OrderUpdate, TimeInForce
from ticktrace.book.l2 import OrderBook
from ticktrace.core import BookMsg, DailyBar, Side, Trade

if TYPE_CHECKING:
    from ticktrace.backtest.engine import Engine


class Context:
    """策略看到的引擎接口。"""

    __slots__ = ("_engine",)

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    @property
    def now(self) -> int:
        """当前事件时间（纳秒）。"""
        return self._engine.now

    def submit(
        self,
        inst: str,
        side: Side,
        qty: int,
        px: int | None = None,
        tif: TimeInForce = TimeInForce.GTC,
        tag: str = "",
    ) -> int:
        """提交订单，返回订单号。``px`` 为空表示市价单（只用于 A 股）。订单在 now + 延迟 到达撮合。"""
        order_type = OrderType.MARKET if px is None else OrderType.LIMIT
        return self._engine.submit(inst, side, qty, px, order_type, tif, tag)

    def cancel(self, order_id: int) -> bool:
        """撤单请求在 now + 延迟 到达撮合。订单不存在或已终结时返回 False。"""
        return self._engine.cancel(order_id)

    def set_timer(self, ts_ns: int, tag: str = "") -> None:
        self._engine.set_timer(ts_ns, tag)

    def order(self, order_id: int) -> Order:
        return self._engine.orders[order_id]

    def open_orders(self, inst: str | None = None) -> list[Order]:
        return [o for o in self._engine.orders.values() if not o.is_done and (inst is None or o.inst == inst)]

    def position(self, inst: str) -> int:
        return self._engine.account.position(inst)

    @property
    def cash(self) -> int:
        return self._engine.account.cash

    def available_cash(self) -> int:
        return self._engine.account.available_cash()

    def book(self, inst: str) -> OrderBook:
        """加密货币的 L2 订单簿（只读）。A 股运行时没有订单簿。"""
        return self._engine.book(inst)


class Strategy(Protocol):
    def on_start(self, ctx: Context) -> None: ...
    def on_trade(self, ctx: Context, trade: Trade) -> None: ...
    def on_book(self, ctx: Context, msg: BookMsg) -> None: ...
    def on_bar(self, ctx: Context, bar: DailyBar) -> None: ...
    def on_fill(self, ctx: Context, fill: Fill) -> None: ...
    def on_order_update(self, ctx: Context, update: OrderUpdate) -> None: ...
    def on_timer(self, ctx: Context, tag: str) -> None: ...
    def on_end(self, ctx: Context) -> None: ...


class BaseStrategy:
    """所有回调都是空实现的基类。"""

    def on_start(self, ctx: Context) -> None:
        return

    def on_trade(self, ctx: Context, trade: Trade) -> None:
        return

    def on_book(self, ctx: Context, msg: BookMsg) -> None:
        return

    def on_bar(self, ctx: Context, bar: DailyBar) -> None:
        return

    def on_fill(self, ctx: Context, fill: Fill) -> None:
        return

    def on_order_update(self, ctx: Context, update: OrderUpdate) -> None:
        return

    def on_timer(self, ctx: Context, tag: str) -> None:
        return

    def on_end(self, ctx: Context) -> None:
        return
