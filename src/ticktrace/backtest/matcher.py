"""加密货币撮合：逐笔成交 + L2 订单簿（design §8.2）。

参考 hftbacktest 的风险厌恶排队模型（RiskAdverseQueueModel），代码自己实现：

1. **主动成交（TAKER）**：买单限价 ≥ 卖一时，从卖一开始逐档吃单，每档不超过“该档挂单量 − 我方已吃掉的量”，
   直到达到限价或委托量用完；成交价为对手价加可配置滑点（向不利方向，且不劣于限价）。剩余部分挂单，IOC 撤单。
2. **挂单**：``queue_ahead`` = 挂单时本方该价位的挂单量 + 同价位我方更早挂单的剩余量（我方订单不在行情里，
   但时间优先要求更早的我方订单排在前面）。
3. **价格被穿过（CROSSED）**：任意方向的逐笔成交价严格优于我方限价（买单遇到成交价 < 限价），
   剩余全部以限价成交。
4. **价格相等（QUEUE）**：对手方主动的逐笔成交价等于限价时，``queue_ahead`` 减去成交量；减到负数后，
   超出部分成交给我方（不超过剩余量）。
5. **撤单的影响**：每条订单簿推送之后 ``queue_ahead = min(queue_ahead, 当前挂单量 + 我方更早同价挂单剩余)``，
   只截断、不前移（风险厌恶：假设撤单都发生在我方之后）。
6. **盘口穿过（BOOK_CROSS）**：订单簿推送后对手方最优价（扣除我方已吃掉的量）触及或穿过我方挂单价，
   说明真实盘口里我方挂单不可能还在，剩余全部以限价成交。这是对设计 §8.2 的补充，见 design 中的说明。
7. 撤单在 OrderEvent(cancel) 到达时生效，已成交部分保留。

我方订单不改变行情里的订单簿（无市场冲击）。为了不重复使用同一份流动性，主动成交吃掉的量记在
``taken[(方向, 价格)]`` 中，直到该价位出现新的订单簿推送为止。
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field

from ticktrace.backtest.account import Account
from ticktrace.backtest.events import BarEvent, BookEvent, MarketEvent, TradeEvent
from ticktrace.backtest.orders import (
    Fill,
    FillReason,
    Order,
    OrderStatus,
    OrderType,
    OrderUpdate,
    Reason,
    TimeInForce,
)
from ticktrace.backtest.units import BPS_DEN, bps_fee, ceil_div
from ticktrace.book.l2 import OrderBook
from ticktrace.core import BookAction, Level, Side, Trade


@dataclass(frozen=True, slots=True)
class CryptoMatcherConfig:
    """费率与滑点以“基点 × 1e8”的整数给出；tick_size、min_size 为 1e-8 定点整数，0 表示不检查。"""

    maker_fee_bps_e8: int = 0
    taker_fee_bps_e8: int = 0
    slippage_bps_e8: int = 0
    tick_size: int = 0
    min_size: int = 0


@dataclass(slots=True)
class _Market:
    book: OrderBook
    # 我方挂单，按到达顺序插入（dict 保持插入顺序 = 时间优先）
    resting: dict[int, Order] = field(default_factory=dict)
    # 主动成交吃掉的量：(方向, 价格) → 数量，该价位下一次推送时清除
    taken: dict[tuple[Side, int], int] = field(default_factory=dict)
    last_trade_px: int | None = None


Notice = Fill | OrderUpdate


class Matcher:
    """多标的加密货币撮合器。行情驱动订单簿重建，订单在到达时撮合。"""

    def __init__(self, insts: Iterable[str], account: Account, cfg: CryptoMatcherConfig) -> None:
        self.account = account
        self.cfg = cfg
        self.markets: dict[str, _Market] = {i: _Market(OrderBook(i)) for i in insts}
        self.out: list[Notice] = []
        self._fill_seq = 0
        self._arrive_seq = 0
        # 统计：订单簿推送的检查结果、被忽略的撤单
        self.book_status: dict[str, int] = {}
        self.cancel_ignored = 0
        # 订单簿失去同步时的通知 (标的, 状态)。回测不设置；实时模拟盘用它请求重新订阅（design §8.7），
        # 回调不改变撮合状态，回放时不设置也得到同样的成交
        self.on_unsynced: Callable[[str, str], None] | None = None
        self._max_fee = max(cfg.maker_fee_bps_e8, cfg.taker_fee_bps_e8, 0)

    # ---- 查询 ----

    def book(self, inst: str) -> OrderBook:
        return self.markets[inst].book

    def mark_price(self, inst: str) -> int | None:
        """标记价格：订单簿同步时取买一卖一中间价（向下取整到 1e-8），否则取最近成交价。"""
        mk = self.markets.get(inst)
        if mk is None:
            return None
        if mk.book.synced:
            bid, ask = mk.book.best_bid(), mk.book.best_ask()
            if bid is not None and ask is not None:
                return (bid.px + ask.px) // 2
        return mk.last_trade_px

    def drain(self) -> list[Notice]:
        out, self.out = self.out, []
        return out

    # ---- 行情 ----

    def on_market(self, ev: MarketEvent, now: int) -> None:
        if isinstance(ev, TradeEvent):
            mk = self.markets.get(ev.trade.inst_id)
            if mk is not None:
                mk.last_trade_px = ev.trade.px
                self._on_trade(mk, ev.trade, now)
        elif isinstance(ev, BookEvent):
            mk = self.markets.get(ev.msg.inst_id)
            if mk is not None:
                self._on_book(mk, ev, now)
        elif isinstance(ev, BarEvent):
            return

    def _on_book(self, mk: _Market, ev: BookEvent, now: int) -> None:
        msg = ev.msg
        result = mk.book.apply(msg)
        key = result.status.value
        self.book_status[key] = self.book_status.get(key, 0) + 1
        if not result.healthy and self.on_unsynced is not None:
            self.on_unsynced(msg.inst_id, key)
        if msg.action is BookAction.SNAPSHOT:
            mk.taken.clear()
        else:
            for lv in msg.bids:
                mk.taken.pop((Side.BUY, lv.px), None)
            for lv in msg.asks:
                mk.taken.pop((Side.SELL, lv.px), None)
        if not result.healthy or not mk.resting:
            return
        # 风险厌恶截断：queue_ahead 不超过“当前挂单量 + 我方更早同价挂单的剩余量”
        own_ahead: dict[tuple[Side, int], int] = {}
        for o in mk.resting.values():
            px = _px(o)
            size = mk.book.bid_size(px) if o.side is Side.BUY else mk.book.ask_size(px)
            k = (o.side, px)
            ahead = own_ahead.get(k, 0)
            o.queue_ahead = min(o.queue_ahead, size + ahead)
            own_ahead[k] = ahead + o.remaining
        # 盘口穿过：对手方最优可用价触及我方挂单价
        best_ask = self._best_available(mk, Side.SELL)
        best_bid = self._best_available(mk, Side.BUY)
        for o in self._by_priority(mk):
            px = _px(o)
            if o.side is Side.BUY:
                crossed = best_ask is not None and best_ask <= px
            else:
                crossed = best_bid is not None and best_bid >= px
            if crossed:
                self._fill(mk, o, px, o.remaining, FillReason.BOOK_CROSS, False, now)

    def _best_available(self, mk: _Market, side: Side) -> int | None:
        """某一侧扣除我方已吃掉的量后仍有挂单的最优价。"""
        if not mk.taken:
            best = mk.book.best_bid() if side is Side.BUY else mk.book.best_ask()
            return best.px if best is not None else None
        for lv in _from_best(mk.book, side):
            if lv.sz > mk.taken.get((side, lv.px), 0):
                return lv.px
        return None

    def _on_trade(self, mk: _Market, t: Trade, now: int) -> None:
        if not mk.resting:
            return
        for o in self._by_priority(mk):
            px = _px(o)
            if o.side is Side.BUY:
                crossed, at_level = t.px < px, t.px == px and t.side is Side.SELL
            else:
                crossed, at_level = t.px > px, t.px == px and t.side is Side.BUY
            if crossed:
                self._fill(mk, o, px, o.remaining, FillReason.CROSSED, False, now)
            elif at_level:
                o.queue_ahead -= t.sz
                if o.queue_ahead < 0:
                    qty = min(-o.queue_ahead, o.remaining)
                    o.queue_ahead = 0
                    self._fill(mk, o, px, qty, FillReason.QUEUE, False, now)

    @staticmethod
    def _by_priority(mk: _Market) -> list[Order]:
        """价格优先、时间优先：买单价高者先，卖单价低者先，同价按到达先后。"""
        return sorted(
            mk.resting.values(),
            key=lambda o: (int(o.side), -_px(o) * int(o.side), o.arrive_seq),
        )

    # ---- 订单 ----

    def on_new(self, o: Order, now: int) -> None:
        mk = self.markets.get(o.inst)
        if mk is None:
            self._reject(o, Reason.UNKNOWN_INST, now)
            return
        reason = self._validate(mk, o)
        if reason is not None:
            self._reject(o, reason, now)
            return
        o.status = OrderStatus.OPEN
        o.arrive_ns = now
        o.arrive_seq = self._arrive_seq
        self._arrive_seq += 1
        self._reserve(o)
        self._take(mk, o, now)
        if o.is_done:
            return
        if o.tif is TimeInForce.IOC:
            self._finish(o, OrderStatus.CANCELLED, Reason.IOC_REMAINDER, now)
            return
        px = _px(o)
        side_size = mk.book.bid_size(px) if o.side is Side.BUY else mk.book.ask_size(px)
        visible = max(0, side_size - mk.taken.get((o.side, px), 0))
        own = sum(r.remaining for r in mk.resting.values() if r.side is o.side and _px(r) == px)
        o.queue_ahead = visible + own
        mk.resting[o.order_id] = o

    def on_cancel(self, o: Order, now: int) -> None:
        mk = self.markets.get(o.inst)
        if mk is None or o.order_id not in mk.resting:
            # 已成交、已撤或尚未到达的订单：撤单无效，只计数
            self.cancel_ignored += 1
            return
        del mk.resting[o.order_id]
        self._finish(o, OrderStatus.CANCELLED, Reason.USER_CANCEL, now)

    def _validate(self, mk: _Market, o: Order) -> Reason | None:
        if o.order_type is not OrderType.LIMIT:
            return Reason.MARKET_NOT_SUPPORTED
        if o.qty <= 0:
            return Reason.INVALID_QTY
        if o.px is None or o.px <= 0:
            return Reason.INVALID_PRICE
        if self.cfg.tick_size and o.px % self.cfg.tick_size:
            return Reason.INVALID_TICK
        if o.qty < self.cfg.min_size:
            return Reason.BELOW_MIN_SIZE
        if not mk.book.synced:
            return Reason.BOOK_NOT_SYNCED
        if o.side is Side.BUY:
            if self._cash_needed(o.px, o.qty) > self.account.available_cash():
                return Reason.INSUFFICIENT_CASH
        elif o.qty > self.account.available_qty(o.inst):
            return Reason.INSUFFICIENT_POSITION
        return None

    def _cash_needed(self, px: int, qty: int) -> int:
        notional = px * qty
        return notional + bps_fee(notional, self._max_fee)

    def _reserve(self, o: Order) -> None:
        if o.side is Side.BUY:
            self.account.reserve(o.order_id, self._cash_needed(_px(o), o.remaining), o.inst, 0)
        else:
            self.account.reserve(o.order_id, 0, o.inst, o.remaining)

    def _take(self, mk: _Market, o: Order, now: int) -> None:
        """主动成交部分：逐档吃对手盘直到限价。"""
        limit = _px(o)
        opp = Side.SELL if o.side is Side.BUY else Side.BUY
        for lv in _from_best(mk.book, opp):
            if (o.side is Side.BUY and lv.px > limit) or (o.side is Side.SELL and lv.px < limit):
                break
            k = (opp, lv.px)
            avail = lv.sz - mk.taken.get(k, 0)
            if avail <= 0:
                continue
            qty = min(avail, o.remaining)
            mk.taken[k] = mk.taken.get(k, 0) + qty
            self._fill(mk, o, self._slipped(lv.px, o.side, limit), qty, FillReason.TAKER, True, now)
            if o.is_done:
                return

    def _slipped(self, px: int, side: Side, limit: int) -> int:
        """主动成交价加滑点（向不利方向取整到 1e-8），且不劣于限价。"""
        s = self.cfg.slippage_bps_e8
        if not s:
            return px
        if side is Side.BUY:
            return min(ceil_div(px * (BPS_DEN + s), BPS_DEN), limit)
        return max(px * (BPS_DEN - s) // BPS_DEN, limit)

    def _fill(
        self, mk: _Market, o: Order, px: int, qty: int, reason: FillReason, taker: bool, now: int
    ) -> None:
        rate = self.cfg.taker_fee_bps_e8 if taker else self.cfg.maker_fee_bps_e8
        fill = Fill(
            fill_id=self._fill_seq,
            ts_ns=now,
            order_id=o.order_id,
            inst=o.inst,
            side=o.side,
            px=px,
            sz=qty,
            fee=bps_fee(px * qty, rate),
            liquidity="taker" if taker else "maker",
            reason=reason,
        )
        self._fill_seq += 1
        self.account.apply_fill(fill)
        o.filled += qty
        self.out.append(fill)
        if o.remaining == 0:
            o.status = OrderStatus.FILLED
            o.done_ns = now
            mk.resting.pop(o.order_id, None)
            self.account.release(o.order_id)
        else:
            self._reserve(o)

    def _reject(self, o: Order, reason: Reason, now: int) -> None:
        o.arrive_ns = now
        self._finish(o, OrderStatus.REJECTED, reason, now)

    def _finish(self, o: Order, status: OrderStatus, reason: Reason, now: int) -> None:
        o.status = status
        o.reason = reason.value
        o.done_ns = now
        self.account.release(o.order_id)
        self.out.append(OrderUpdate(now, o.order_id, status, reason.value))


def _from_best(book: OrderBook, side: Side) -> Iterator[Level]:
    """从最优价开始逐档产出某一侧的价位。按 8、32、128……档分批取，避免每次复制整侧 400 档。"""
    n, done = 8, 0
    while True:
        bids, asks = book.top(n)
        levels = bids if side is Side.BUY else asks
        yield from levels[done:]
        if len(levels) < n:
            return
        done, n = len(levels), n * 4


def _px(o: Order) -> int:
    # 撮合器只接受限价单（_validate 保证 px 不为空）
    assert o.px is not None
    return o.px
