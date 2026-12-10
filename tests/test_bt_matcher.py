"""加密货币撮合规则的逐条单测（design §8.2）。默认盘口：买 100×5、99×3；卖 101×2、102×7。"""

from __future__ import annotations

import pytest

from tests.backtest_helpers import INST, BookSim, bar, book_msg, order, snapshot, trade
from ticktrace.backtest.account import Account
from ticktrace.backtest.events import BarEvent, BookEvent, TradeEvent
from ticktrace.backtest.matcher import CryptoMatcherConfig, Matcher
from ticktrace.backtest.orders import (
    Fill,
    FillReason,
    OrderStatus,
    OrderType,
    OrderUpdate,
    Reason,
    TimeInForce,
)
from ticktrace.backtest.units import BPS_DEN
from ticktrace.core import Side, to_scaled

BUY, SELL = Side.BUY, Side.SELL


def fills(sim: BookSim) -> list[Fill]:
    return [n for n in sim.m.drain() if isinstance(n, Fill)]


def test_taker_walks_levels_until_done() -> None:
    sim = BookSim()
    o = sim.new(order(1, BUY, 5, 102))
    fs = fills(sim)
    assert [(f.px, f.sz, f.reason, f.liquidity) for f in fs] == [
        (101, 2, FillReason.TAKER, "taker"),
        (102, 3, FillReason.TAKER, "taker"),
    ]
    assert o.status is OrderStatus.FILLED
    assert sim.account.position(INST) == 1005


def test_taker_stops_at_limit_and_rests_remainder() -> None:
    sim = BookSim()
    o = sim.new(order(1, BUY, 10, 101))
    assert [(f.px, f.sz) for f in fills(sim)] == [(101, 2)]
    assert o.status is OrderStatus.OPEN
    assert o.remaining == 8
    # 买方 101 价位行情里没有挂单，排在最前
    assert o.queue_ahead == 0


def test_sell_taker_walks_bids() -> None:
    sim = BookSim()
    o = sim.new(order(1, SELL, 6, 99))
    assert [(f.px, f.sz) for f in fills(sim)] == [(100, 5), (99, 1)]
    assert o.status is OrderStatus.FILLED


def test_ioc_remainder_cancelled() -> None:
    sim = BookSim()
    o = sim.new(order(1, BUY, 4, 101, TimeInForce.IOC))
    notices = sim.m.drain()
    assert isinstance(notices[0], Fill)
    assert notices[0].sz == 2
    assert notices[1] == OrderUpdate(sim.now, 1, OrderStatus.CANCELLED, Reason.IOC_REMAINDER.value)
    assert o.status is OrderStatus.CANCELLED
    assert o.filled == 2


def test_taken_liquidity_not_reused_until_level_updates() -> None:
    sim = BookSim()
    sim.new(order(1, BUY, 2, 101, TimeInForce.IOC))
    assert sum(f.sz for f in fills(sim)) == 2
    o2 = sim.new(order(2, BUY, 2, 101, TimeInForce.IOC))
    assert fills(sim) == []
    assert o2.reason == Reason.IOC_REMAINDER.value
    # 该价位有新推送后，吃掉的量记录清除
    sim.update(asks=[(101, 2)])
    sim.new(order(3, BUY, 2, 101, TimeInForce.IOC))
    assert sum(f.sz for f in fills(sim)) == 2


def test_taker_slippage_unfavorable_and_capped_by_limit() -> None:
    # 滑点 100 个基点 = 1%
    cfg = CryptoMatcherConfig(slippage_bps_e8=to_scaled("100"))
    sim = BookSim(cfg=cfg, bids=[(10000, 5)], asks=[(10100, 2), (10200, 7)])
    sim.new(order(1, BUY, 3, 10400))
    # 10100 × 1.01 = 10201；10200 × 1.01 = 10302
    assert [(f.px, f.sz) for f in fills(sim)] == [(10201, 2), (10302, 1)]
    sim.new(order(2, BUY, 1, 10250))
    # 10200 × 1.01 = 10302 超过限价，按限价 10250 成交
    assert [f.px for f in fills(sim)] == [10250]
    sim.new(order(3, SELL, 1, 9950))
    # 10000 × 0.99 = 9900 低于限价，按限价 9950
    assert [f.px for f in fills(sim)] == [9950]


def test_slippage_rounds_against_us() -> None:
    cfg = CryptoMatcherConfig(slippage_bps_e8=to_scaled("1"))
    sim = BookSim(cfg=cfg, bids=[(1001, 5)], asks=[(1003, 2)])
    sim.new(order(1, BUY, 1, 2000))
    sim.new(order(2, SELL, 1, 1))
    # 1003 × 1.0001 = 1003.1003 → 向上 1004；1001 × 0.9999 = 1000.8999 → 向下 1000
    assert [f.px for f in fills(sim)] == [1004, 1000]


def test_queue_position_and_partial_queue_fill() -> None:
    sim = BookSim()
    o = sim.new(order(1, BUY, 3, 100))
    assert o.queue_ahead == 5
    sim.trade(100, 4, SELL)
    assert fills(sim) == []
    assert o.queue_ahead == 1
    sim.trade(100, 3, SELL)
    fs = fills(sim)
    assert [(f.px, f.sz, f.reason) for f in fs] == [(100, 2, FillReason.QUEUE)]
    assert o.queue_ahead == 0
    assert o.remaining == 1
    # 主动买方向的成交不消耗买方排队
    sim.trade(100, 10, BUY)
    assert fills(sim) == []
    sim.trade(100, 1, SELL)
    assert [(f.sz, f.reason) for f in fills(sim)] == [(1, FillReason.QUEUE)]
    assert o.status is OrderStatus.FILLED


@pytest.mark.parametrize("aggressor", [BUY, SELL])
def test_crossed_trade_fills_all_at_limit(aggressor: Side) -> None:
    sim = BookSim()
    o = sim.new(order(1, BUY, 3, 100))
    sim.trade(99, 1, aggressor)
    assert [(f.px, f.sz, f.reason, f.liquidity) for f in fills(sim)] == [
        (100, 3, FillReason.CROSSED, "maker")
    ]
    assert o.status is OrderStatus.FILLED


def test_crossed_sell() -> None:
    sim = BookSim()
    o = sim.new(order(1, SELL, 3, 102))
    assert o.queue_ahead == 7
    sim.trade(103, 1, BUY)
    assert [(f.px, f.sz, f.reason) for f in fills(sim)] == [(102, 3, FillReason.CROSSED)]


def test_queue_truncated_not_advanced() -> None:
    sim = BookSim()
    o = sim.new(order(1, BUY, 3, 100))
    sim.update(bids=[(100, 2)])
    assert o.queue_ahead == 2
    sim.update(bids=[(100, 4)])
    assert o.queue_ahead == 2
    # 价位被删除：排在最前
    sim.update(bids=[(100, 0)])
    assert o.queue_ahead == 0
    sim.trade(100, 1, SELL)
    assert [(f.sz, f.reason) for f in fills(sim)] == [(1, FillReason.QUEUE)]


def test_book_cross_fills_resting_order() -> None:
    sim = BookSim()
    o = sim.new(order(1, SELL, 3, 101))
    assert o.queue_ahead == 2
    # 卖一 101 被吃光，买方挂到 101：我方卖单不可能还在
    sim.update(bids=[(101, 1)], asks=[(101, 0)])
    assert [(f.px, f.sz, f.reason, f.liquidity) for f in fills(sim)] == [
        (101, 3, FillReason.BOOK_CROSS, "maker")
    ]
    assert o.status is OrderStatus.FILLED


def test_book_cross_buy_side() -> None:
    sim = BookSim()
    o = sim.new(order(1, BUY, 2, 100))
    sim.update(bids=[(100, 0)], asks=[(100, 4)])
    assert [(f.px, f.reason) for f in fills(sim)] == [(100, FillReason.BOOK_CROSS)]
    assert o.status is OrderStatus.FILLED


def test_book_cross_ignores_liquidity_we_already_took() -> None:
    sim = BookSim(bids=[(99, 3)], asks=[(101, 2), (102, 7)])
    # 吃光 101 后剩余在 101 挂买单；101 的卖单是我方吃过的量，不能再触发盘口穿过
    o = sim.new(order(1, BUY, 5, 101))
    assert sum(f.sz for f in fills(sim)) == 2
    assert o.remaining == 3
    sim.update(bids=[(98, 1)])
    assert fills(sim) == []
    assert o.status is OrderStatus.OPEN


def test_time_priority_between_own_orders() -> None:
    sim = BookSim()
    o1 = sim.new(order(1, BUY, 2, 100))
    o2 = sim.new(order(2, BUY, 2, 100))
    assert (o1.queue_ahead, o2.queue_ahead) == (5, 7)
    sim.trade(100, 6, SELL)
    assert [(f.order_id, f.sz) for f in fills(sim)] == [(1, 1)]
    sim.trade(100, 3, SELL)
    assert [(f.order_id, f.sz) for f in fills(sim)] == [(1, 1), (2, 2)]
    # 截断时也保持我方订单之间的先后
    o3 = sim.new(order(3, BUY, 2, 100))
    o4 = sim.new(order(4, BUY, 2, 100))
    sim.update(bids=[(100, 0)])
    assert (o3.queue_ahead, o4.queue_ahead) == (0, 2)


def test_price_priority_in_one_trade() -> None:
    sim = BookSim()
    low = sim.new(order(1, BUY, 2, 99))
    high = sim.new(order(2, BUY, 2, 100))
    sim.trade(99, 100, SELL)
    fs = fills(sim)
    assert [(f.order_id, f.reason) for f in fs] == [(2, FillReason.CROSSED), (1, FillReason.QUEUE)]
    assert high.status is OrderStatus.FILLED
    assert low.status is OrderStatus.FILLED


def test_cancel_releases_reservation_and_keeps_fills() -> None:
    sim = BookSim(cash=10_000)
    o = sim.new(order(1, BUY, 3, 100))
    assert sim.account.available_cash() == 10_000 - 300
    sim.trade(100, 6, SELL)
    assert o.filled == 1
    sim.m.on_cancel(o, sim.tick())
    notices = sim.m.drain()
    assert notices[-1] == OrderUpdate(sim.now, 1, OrderStatus.CANCELLED, Reason.USER_CANCEL.value)
    assert o.status is OrderStatus.CANCELLED
    assert o.filled == 1
    assert sim.account.available_cash() == sim.account.cash == 10_000 - 100
    # 已终结的订单再撤无效
    sim.m.on_cancel(o, sim.tick())
    assert sim.m.cancel_ignored == 1
    assert sim.m.drain() == []


def test_sell_reservation_blocks_double_selling() -> None:
    sim = BookSim(pos=5)
    sim.new(order(1, SELL, 4, 105))
    o2 = sim.new(order(2, SELL, 2, 105))
    assert o2.status is OrderStatus.REJECTED
    assert o2.reason == Reason.INSUFFICIENT_POSITION.value


@pytest.mark.parametrize(
    ("o", "reason"),
    [
        (order(1, BUY, 1, 100, inst="Y"), Reason.UNKNOWN_INST),
        (order(1, BUY, 1, None), Reason.MARKET_NOT_SUPPORTED),
        (order(1, BUY, 0, 100), Reason.INVALID_QTY),
        (order(1, BUY, 1, 0), Reason.INVALID_PRICE),
        (order(1, BUY, 1, None, order_type=OrderType.LIMIT), Reason.INVALID_PRICE),
        (order(1, BUY, 1, 105), Reason.INVALID_TICK),
        (order(1, BUY, 1, 100), Reason.BELOW_MIN_SIZE),
        (order(1, BUY, 10**9, 100), Reason.INSUFFICIENT_CASH),
        (order(1, SELL, 10**9, 110), Reason.INSUFFICIENT_POSITION),
    ],
)
def test_rejects(o: object, reason: Reason) -> None:
    cfg = CryptoMatcherConfig(tick_size=10, min_size=1 if reason is not Reason.BELOW_MIN_SIZE else 2)
    sim = BookSim(cash=10**6, cfg=cfg, bids=[(100, 5)], asks=[(110, 5)])
    assert hasattr(o, "status")
    sim.m.on_new(o, sim.tick())  # type: ignore[arg-type]
    assert sim.m.drain() == [OrderUpdate(sim.now, 1, OrderStatus.REJECTED, reason.value)]
    assert sim.account.available_cash() == 10**6


def test_book_not_synced_rejects_and_freezes_queue() -> None:
    acct = Account.open(10**6, {INST: 10})
    m = Matcher([INST], acct, CryptoMatcherConfig())
    o = order(1, BUY, 1, 100)
    m.on_new(o, 1)
    assert o.reason == Reason.BOOK_NOT_SYNCED.value
    m.on_market(BookEvent(2, snapshot([(100, 5)], [(101, 5)], seq=10)), 2)
    o2 = order(2, BUY, 1, 100)
    m.on_new(o2, 3)
    assert o2.queue_ahead == 5
    # seqId 断链：订单簿不同步，挂单的排队量不再更新
    m.on_market(BookEvent(4, book_msg(12, 11, bids=[(100, 1)])), 4)
    assert not m.book(INST).synced
    assert o2.queue_ahead == 5
    assert m.book_status == {"ok": 1, "seq_gap": 1}


def test_fees_ceil_once() -> None:
    # maker 8 个基点，taker 10 个基点
    cfg = CryptoMatcherConfig(maker_fee_bps_e8=to_scaled("8"), taker_fee_bps_e8=to_scaled("10"))
    sim = BookSim(cash=10**24, cfg=cfg, bids=[(4758070000000, 10**8)], asks=[(4758080000000, 10**8)])
    sim.new(order(1, BUY, 12345, 4758080000000))
    f = fills(sim)[0]
    notional = 4758080000000 * 12345
    assert f.fee == -(-notional * to_scaled("10") // BPS_DEN)
    assert 0 <= f.fee * BPS_DEN - notional * to_scaled("10") < BPS_DEN
    sim.new(order(2, SELL, 1000, 4758090000000))
    sim.trade(4758090000000, 10**9, BUY)
    f2 = fills(sim)[0]
    assert f2.liquidity == "maker"
    assert f2.fee == -(-4758090000000 * 1000 * to_scaled("8") // BPS_DEN)


def test_mark_price_mid_or_last_trade() -> None:
    sim = BookSim()
    assert sim.m.mark_price(INST) == 100
    assert sim.m.mark_price("nope") is None
    acct = Account.open(0)
    m = Matcher([INST], acct, CryptoMatcherConfig())
    assert m.mark_price(INST) is None
    m.on_market(TradeEvent(1, trade(123, 1, BUY)), 1)
    assert m.mark_price(INST) == 123
    # 日线事件对加密货币撮合无影响；未知标的的行情被忽略
    m.on_market(BarEvent(2, bar("sh.600000", "2024-01-02", 100)), 2)
    m.on_market(TradeEvent(3, trade(1, 1, BUY, inst="Z")), 3)
    m.on_market(BookEvent(4, snapshot([(1, 1)], [(2, 1)], inst="Z")), 4)
    assert m.mark_price(INST) == 123
