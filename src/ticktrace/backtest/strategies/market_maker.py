"""加密货币做市示例：在买一、卖一挂单，带库存上限（只用于演示撮合规则，不做策略研究）。

- 每隔 ``requote_ns``（由定时器驱动，时间来自事件）检查一次：报价不在当前买一/卖一就撤单重挂。
- 库存偏离 ``target`` 超过 ``max_deviation`` 的那一侧不再挂单（现货不能卖空，卖单还要求持仓足够）。
- 库存偏离达到 ``hedge_threshold`` 时，发一张 IOC 限价单按对手价主动成交，把库存往目标拉回一个 ``size``。

挂单会因 QUEUE、CROSSED、BOOK_CROSS 成交，对冲单为 TAKER 成交。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ticktrace.backtest.orders import TimeInForce
from ticktrace.backtest.strategy import BaseStrategy, Context
from ticktrace.backtest.units import parse_decimal
from ticktrace.core import BookMsg, Side


@dataclass(frozen=True, slots=True)
class MarketMakerParams:
    inst: str
    size: int
    target: int
    max_deviation: int
    hedge_threshold: int
    requote_ns: int

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> MarketMakerParams:
        p = cls(
            inst=str(d["inst"]),
            size=parse_decimal(d["size"], "size"),
            target=parse_decimal(d["target"], "target"),
            max_deviation=parse_decimal(d["max_deviation"], "max_deviation"),
            hedge_threshold=parse_decimal(d["hedge_threshold"], "hedge_threshold"),
            requote_ns=int(d["requote_ns"]),
        )
        if p.size <= 0 or p.requote_ns <= 0:
            raise ValueError("size 与 requote_ns 必须为正")
        return p


class MarketMaker(BaseStrategy):
    def __init__(self, params: MarketMakerParams) -> None:
        self.p = params
        self.bid_id: int | None = None
        self.ask_id: int | None = None
        self.hedge_id: int | None = None
        self.started = False

    def on_book(self, ctx: Context, msg: BookMsg) -> None:
        # 第一次拿到同步的订单簿后启动定时器
        if not self.started and msg.inst_id == self.p.inst and ctx.book(self.p.inst).synced:
            self.started = True
            ctx.set_timer(ctx.now, "requote")

    def on_timer(self, ctx: Context, tag: str) -> None:
        if tag != "requote":
            return
        ctx.set_timer(ctx.now + self.p.requote_ns, "requote")
        book = ctx.book(self.p.inst)
        bid, ask = book.best_bid(), book.best_ask()
        if not book.synced or bid is None or ask is None:
            return
        pos = ctx.position(self.p.inst)
        dev = pos - self.p.target
        size = self.p.size
        if self._done(ctx, self.hedge_id) and abs(dev) >= self.p.hedge_threshold:
            if dev > 0:
                self.hedge_id = ctx.submit(self.p.inst, Side.SELL, size, bid.px, TimeInForce.IOC, "hedge")
            else:
                self.hedge_id = ctx.submit(self.p.inst, Side.BUY, size, ask.px, TimeInForce.IOC, "hedge")
        want_bid = bid.px if dev + size <= self.p.max_deviation else None
        want_ask = ask.px if dev - size >= -self.p.max_deviation and pos >= size else None
        self.bid_id = self._requote(ctx, self.bid_id, Side.BUY, want_bid)
        self.ask_id = self._requote(ctx, self.ask_id, Side.SELL, want_ask)

    @staticmethod
    def _done(ctx: Context, oid: int | None) -> bool:
        return oid is None or ctx.order(oid).is_done

    def _requote(self, ctx: Context, oid: int | None, side: Side, want: int | None) -> int | None:
        if oid is not None and not ctx.order(oid).is_done:
            if ctx.order(oid).px == want:
                return oid
            ctx.cancel(oid)
        if want is None:
            return None
        return ctx.submit(self.p.inst, side, self.p.size, want, TimeInForce.GTC, "quote")


def build(params: dict[str, Any]) -> MarketMaker:
    return MarketMaker(MarketMakerParams.from_dict(params))
