"""撮合与账户的性质测试（design §8.4）。

随机生成订单、逐笔成交、订单簿增量、撤单的序列，在每一步之后检查：

1. 每张订单的成交量 ≤ 委托量，且等于其各笔成交之和；
2. 买入成交价 ≤ 限价，卖出成交价 ≥ 限价；
3. 现金与持仓守恒：cash_0 − Σfee = cash_t + Σ(side × px × sz)，整数精确相等，并与逐笔重算的结果一致；
4. 价格优先：一笔行情让某个买单（卖单）成交时，此前已挂着的、价格更优的同方向挂单在这一步结束时已全部成交；
5. 时间优先：同价位的挂单，后到的有成交时，先到的在这一步结束时已全部成交；
6. 同一笔逐笔成交在某价位产生的 QUEUE 成交总量不超过该笔成交量；
7. 全部撤单后冻结全部释放。
"""

from __future__ import annotations

from dataclasses import dataclass

from hypothesis import event, given, settings
from hypothesis import strategies as st

from ticktrace.backtest.account import Account
from ticktrace.backtest.daily import LOT, DailyMatcher, DailyMatcherConfig
from ticktrace.backtest.events import BarEvent, BookEvent, TradeEvent
from ticktrace.backtest.matcher import CryptoMatcherConfig, Matcher
from ticktrace.backtest.orders import Fill, FillReason, Order, OrderStatus, OrderType, TimeInForce
from ticktrace.backtest.units import BPS_DEN, ceil_div
from ticktrace.core import SCALE, Side, to_scaled
from tests.backtest_helpers import INST, bar, book_msg, order, snapshot, trade

BUY, SELL = Side.BUY, Side.SELL


@dataclass(frozen=True)
class NewOrder:
    side: Side
    px: int
    qty: int
    ioc: bool


@dataclass(frozen=True)
class Print:
    px: int
    sz: int
    side: Side


@dataclass(frozen=True)
class Level:
    side: Side
    px: int
    sz: int


@dataclass(frozen=True)
class Cancel:
    idx: int


sides = st.sampled_from([BUY, SELL])
# 价格集中在初始盘口（买 97、98，卖 101、102）附近，才能频繁触发排队、穿价和盘口穿过
prices = st.integers(96, 103)
actions = st.one_of(
    st.builds(NewOrder, sides, prices, st.integers(1, 20), st.integers(0, 3).map(lambda x: x == 0)),
    st.builds(Print, prices, st.integers(1, 25), sides),
    st.builds(Level, sides, prices, st.integers(0, 30)),
    st.builds(Cancel, st.integers(0, 50)),
)
fee_bps = st.sampled_from(["0", "2.5", "8", "10"])


def _scaled(levels: dict[int, int]) -> list[tuple[int, int]]:
    return [(p * 10**6, s) for p, s in levels.items()]


def _best(levels: dict[int, int], side: Side) -> int | None:
    live = [p for p, s in levels.items() if s > 0]
    if not live:
        return None
    return max(live) if side is BUY else min(live)


@settings(max_examples=300, deadline=None)
@given(
    steps=st.lists(actions, min_size=20, max_size=80),
    maker=fee_bps,
    taker=fee_bps,
    slip=st.sampled_from(["0", "5", "100"]),
    cash=st.integers(0, 20000),
    pos=st.integers(0, 60),
)
def test_crypto_matcher_properties(
    steps: list[NewOrder | Print | Level | Cancel], maker: str, taker: str, slip: str, cash: int, pos: int
) -> None:
    cfg = CryptoMatcherConfig(to_scaled(maker), to_scaled(taker), to_scaled(slip))
    # 价格约 1e8 单位、数量 1~20：现金上限约能买 25 张满额订单，足以触发资金不足
    cash0 = cash * 10**7
    acct = Account.open(cash0, {INST: pos})
    m = Matcher([INST], acct, cfg)
    bids = {98: 5, 97: 10}
    asks = {101: 5, 102: 10}
    m.on_market(BookEvent(0, snapshot(_scaled(bids), _scaled(asks))), 0)
    seq = 1
    orders: list[Order] = []
    all_fills: list[Fill] = []
    for now, action in enumerate(steps, start=1):
        resting_before = [o for o in orders if o.status is OrderStatus.OPEN]
        if isinstance(action, NewOrder):
            tif = TimeInForce.IOC if action.ioc else TimeInForce.GTC
            o = order(len(orders) + 1, action.side, action.qty, action.px * 10**6, tif)
            orders.append(o)
            m.on_new(o, now)
        elif isinstance(action, Print):
            m.on_market(TradeEvent(now, trade(action.px * 10**6, action.sz, action.side)), now)
        elif isinstance(action, Level):
            book = bids if action.side is BUY else asks
            trial = dict(book)
            trial[action.px] = action.sz
            nb = _best(trial if action.side is BUY else bids, BUY)
            na = _best(trial if action.side is SELL else asks, SELL)
            # 只推送不会让行情盘口交叉的增量（OKX 现货盘口不交叉，§6.3）
            if (nb is not None and na is not None and nb >= na) or (action.sz == 0 and action.px not in book):
                continue
            book[action.px] = action.sz
            lv = [(action.px * 10**6, action.sz)]
            msg = book_msg(
                seq + 1,
                seq,
                bids=lv if action.side is BUY else None,
                asks=lv if action.side is SELL else None,
            )
            seq += 1
            m.on_market(BookEvent(now, msg), now)
            assert m.book(INST).synced
        elif orders:
            m.on_cancel(orders[action.idx % len(orders)], now)
        new_fills = [n for n in m.drain() if isinstance(n, Fill)]
        all_fills.extend(new_fills)
        _check_step(action, resting_before, new_fills, orders)
        _check_account(acct, all_fills, cash0, pos, cfg)
    _check_orders(orders, all_fills)
    # 覆盖统计（pytest --hypothesis-show-statistics 可见）：确认随机样例确实触发了各类成交和拒绝
    for reason in sorted({f.reason.value for f in all_fills}):
        event(f"fill:{reason}")
    for r in sorted({o.reason for o in orders if o.reason}):
        event(f"order:{r}")
    for o in orders:
        m.on_cancel(o, len(steps) + 1)
    assert acct.available_cash() == acct.cash
    assert acct.available_qty(INST) == acct.position(INST)


def _check_step(
    action: object, resting_before: list[Order], new_fills: list[Fill], orders: list[Order]
) -> None:
    by_id = {o.order_id: o for o in orders}
    filled_ids = {f.order_id for f in new_fills}
    for f in new_fills:
        o = by_id[f.order_id]
        assert o.px is not None
        assert (f.px <= o.px) if f.side is BUY else (f.px >= o.px)
        assert f.sz > 0
        assert (f.liquidity == "taker") == (f.reason is FillReason.TAKER)
    for o in resting_before:
        if o.order_id not in filled_ids:
            continue
        assert o.px is not None
        for other in resting_before:
            if other.side is not o.side or other is o:
                continue
            assert other.px is not None
            better = other.px > o.px if o.side is BUY else other.px < o.px
            earlier_same = other.px == o.px and other.arrive_seq < o.arrive_seq
            if better or earlier_same:
                assert other.status is OrderStatus.FILLED, "价格优先或时间优先被违反"
    if isinstance(action, Print):
        queue_total = sum(f.sz for f in new_fills if f.reason is FillReason.QUEUE)
        assert queue_total <= action.sz


def _check_account(acct: Account, fills: list[Fill], cash0: int, pos0: int, cfg: CryptoMatcherConfig) -> None:
    assert acct.conserved()
    assert acct.cash == cash0 - sum(int(f.side) * f.px * f.sz + f.fee for f in fills)
    assert acct.position(INST) == pos0 + sum(int(f.side) * f.sz for f in fills)
    assert acct.position(INST) >= 0
    for f in fills:
        rate = cfg.taker_fee_bps_e8 if f.liquidity == "taker" else cfg.maker_fee_bps_e8
        # 手续费只向上取整一次
        assert f.fee == ceil_div(f.notional * rate, BPS_DEN)


def _check_orders(orders: list[Order], fills: list[Fill]) -> None:
    per_order: dict[int, int] = {}
    for f in fills:
        per_order[f.order_id] = per_order.get(f.order_id, 0) + f.sz
    for o in orders:
        assert 0 <= o.filled <= o.qty
        assert per_order.get(o.order_id, 0) == o.filled
        if o.status is OrderStatus.FILLED:
            assert o.filled == o.qty
        if o.tif is TimeInForce.IOC:
            assert o.status is not OrderStatus.OPEN


bar_steps = st.lists(
    st.tuples(
        # 前收盘（分）、开盘相对前收的千分比、成交量（股）、是否停牌（约 1/10）、是否 ST
        st.integers(200, 3000),
        st.integers(-110, 110),
        st.integers(0, 200_000),
        st.integers(0, 9).map(lambda x: x == 0),
        st.booleans(),
        # 当日下单：方向、手数、限价相对开盘价的偏移（分；None 表示市价）
        st.lists(
            st.tuples(sides, st.integers(1, 30), st.one_of(st.none(), st.integers(-20, 20))), max_size=4
        ),
    ),
    min_size=3,
    max_size=25,
)


@settings(max_examples=200, deadline=None)
@given(
    days=bar_steps,
    cash=st.integers(0, 500_000),
    close_mode=st.booleans(),
    keep=st.booleans(),
    slip=st.sampled_from(["0", "5", "100"]),
)
def test_daily_matcher_properties(
    days: list[tuple[int, int, int, bool, bool, list[tuple[Side, int, int | None]]]],
    cash: int,
    close_mode: bool,
    keep: bool,
    slip: str,
) -> None:
    cfg = DailyMatcherConfig(
        price_field="close" if close_mode else "open",
        slippage_bps_e8=to_scaled(slip),
        cancel_unreached_limit=not keep,
    )
    cash0 = cash * SCALE * SCALE
    acct = Account.open(cash0, {"sh.600000": 0})
    m = DailyMatcher(acct, cfg)
    orders: list[Order] = []
    fills: list[Fill] = []
    cent = 10**6
    for i, (pre_c, permille, volume, halted, is_st, todo) in enumerate(days):
        open_c = pre_c + pre_c * permille // 1000
        date = f"2024-{1 + i // 28:02d}-{1 + i % 28:02d}"
        pos_start = acct.position("sh.600000")
        b = bar("sh.600000", date, open_c * cent, close=open_c * cent, preclose=pre_c * cent, volume=volume,
                status=0 if halted else 1, is_st=is_st)  # fmt: skip
        m.on_market(BarEvent(i * 10, b), i * 10)
        for side, lots, off in todo:
            px = (open_c + off) * cent if off is not None and open_c + off > 0 else None
            o = Order(len(orders) + 1, "sh.600000", side, lots * LOT, px,
                      OrderType.LIMIT if px else OrderType.MARKET, TimeInForce.GTC, i * 10)  # fmt: skip
            orders.append(o)
            m.on_new(o, i * 10)
        today = [n for n in m.drain() if isinstance(n, Fill)]
        fills.extend(today)
        sold = sum(f.sz for f in today if f.side is SELL)
        # T+1：当日卖出不超过当日开始时的持仓
        assert sold <= pos_start
        assert acct.cash >= 0
        assert acct.position("sh.600000") >= 0
        assert acct.conserved()
        for f in today:
            o = orders[f.order_id - 1]
            if o.px is not None:
                assert (f.px <= o.px) if f.side is BUY else (f.px >= o.px)
            # 成交量不超过当日成交量的 25%
            assert f.sz <= volume * SCALE // 4
            assert f.px % cent == 0
    _check_orders(orders, fills)
    for r in sorted({o.reason for o in orders if o.reason} | {f"fill:{len(fills) > 0}"}):
        event(r)
    assert acct.cash == cash0 - sum(int(f.side) * f.px * f.sz + f.fee for f in fills)
