"""复权计算（design §7.2）：衍生层 `ashare_daily_adj`。

规则：复权价 = 不复权价 × 当日已生效（除权除息日 ≤ 当日）的最近一个因子。全部用 Decimal 精确计算；
结果列是 Decimal(24, 10)，乘积超过 10 位小数时按“四舍六入五成双”舍入并计数（实测 baostock 价格 4 位、
因子 6 位小数，乘积正好 10 位，不会舍入）。没有可用因子时取 1，并计数（质量规则 adj_factor_missing）。

计算结果和厂商复权收盘价比较：相对误差超过 1e-6 计入 adj_mismatch。
"""

from __future__ import annotations

import bisect
import time
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

ADJ_DECIMALS = 10
_Q = Decimal(1).scaleb(-ADJ_DECIMALS)
ONE = Decimal(1)
MISMATCH_REL_TOL = Decimal("1e-6")

ADJ_COLUMNS = (
    "code",
    "trade_date",
    "fore_factor",
    "back_factor",
    "qfq_open",
    "qfq_high",
    "qfq_low",
    "qfq_close",
    "hfq_open",
    "hfq_high",
    "hfq_low",
    "hfq_close",
)


@dataclass(frozen=True, slots=True)
class Bar:
    code: str
    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    vendor_qfq_close: Decimal | None = None
    vendor_hfq_close: Decimal | None = None


@dataclass(frozen=True, slots=True)
class Factor:
    ex_date: date
    fore: Decimal
    back: Decimal


class FactorTable:
    """一个代码的因子序列，按除权日查找当日生效的因子。"""

    def __init__(self, factors: Sequence[Factor]) -> None:
        ordered = sorted(factors, key=lambda f: f.ex_date)
        self._dates = [f.ex_date for f in ordered]
        self._factors = ordered

    def effective(self, day: date) -> Factor | None:
        """除权日 ≤ day 的最近一个因子；同一天有多条时取最后一条。"""
        i = bisect.bisect_right(self._dates, day)
        return self._factors[i - 1] if i > 0 else None


@dataclass(frozen=True, slots=True)
class AdjRow:
    code: str
    trade_date: date
    fore: Decimal
    back: Decimal
    qfq: tuple[Decimal, Decimal, Decimal, Decimal]
    hfq: tuple[Decimal, Decimal, Decimal, Decimal]

    def as_tuple(self) -> tuple[Any, ...]:
        return (self.code, self.trade_date, self.fore, self.back, *self.qfq, *self.hfq)


@dataclass(slots=True)
class AdjustStats:
    rows: int = 0
    factor_missing: int = 0
    rounded: int = 0
    compared_qfq: int = 0
    compared_hfq: int = 0
    mismatch_qfq: int = 0
    mismatch_hfq: int = 0
    max_rel_err_qfq: Decimal = Decimal(0)
    max_rel_err_hfq: Decimal = Decimal(0)
    seconds: float = 0.0
    worst: dict[str, str] = field(default_factory=dict)


def _mul(price: Decimal, factor: Decimal, stats: AdjustStats) -> Decimal:
    exact = price * factor
    rounded = exact.quantize(_Q, rounding=ROUND_HALF_EVEN)
    if rounded != exact:
        stats.rounded += 1
    return rounded


def rel_err(ours: Decimal, vendor: Decimal) -> Decimal:
    """相对误差 |ours − vendor| / |vendor|；vendor 为 0 时两者相等记 0，否则记 1。"""
    if vendor == 0:
        return Decimal(0) if ours == 0 else ONE
    return abs(ours - vendor) / abs(vendor)


def adjust_code(bars: Sequence[Bar], factors: Sequence[Factor], stats: AdjustStats) -> list[AdjRow]:
    """计算一个代码的全部复权行，同时与厂商复权收盘价交叉验证。"""
    table = FactorTable(factors)
    out: list[AdjRow] = []
    for bar in bars:
        f = table.effective(bar.trade_date)
        if f is None:
            stats.factor_missing += 1
            fore = back = ONE
        else:
            fore, back = f.fore, f.back
        o, h, lo, c = bar.open, bar.high, bar.low, bar.close
        qfq = (_mul(o, fore, stats), _mul(h, fore, stats), _mul(lo, fore, stats), _mul(c, fore, stats))
        hfq = (_mul(o, back, stats), _mul(h, back, stats), _mul(lo, back, stats), _mul(c, back, stats))
        row = AdjRow(bar.code, bar.trade_date, fore, back, qfq, hfq)
        out.append(row)
        stats.rows += 1
        if bar.vendor_qfq_close is not None:
            stats.compared_qfq += 1
            err = rel_err(row.qfq[3], bar.vendor_qfq_close)
            if err > MISMATCH_REL_TOL:
                stats.mismatch_qfq += 1
            if err > stats.max_rel_err_qfq:
                stats.max_rel_err_qfq = err
                stats.worst["qfq"] = (
                    f"{bar.code} {bar.trade_date} ours={row.qfq[3]} vendor={bar.vendor_qfq_close}"
                )
        if bar.vendor_hfq_close is not None:
            stats.compared_hfq += 1
            err = rel_err(row.hfq[3], bar.vendor_hfq_close)
            if err > MISMATCH_REL_TOL:
                stats.mismatch_hfq += 1
            if err > stats.max_rel_err_hfq:
                stats.max_rel_err_hfq = err
                stats.worst["hfq"] = (
                    f"{bar.code} {bar.trade_date} ours={row.hfq[3]} vendor={bar.vendor_hfq_close}"
                )
    return out


def load_inputs(
    client: Any, codes: Sequence[str] | None
) -> tuple[dict[str, list[Bar]], dict[str, list[Factor]]]:
    where = "WHERE code IN {codes:Array(String)}" if codes else ""
    params = {"codes": list(codes)} if codes else None
    bars: dict[str, list[Bar]] = defaultdict(list)
    for r in client.query(
        "SELECT code, trade_date, open, high, low, close, vendor_qfq_close, vendor_hfq_close "
        f"FROM ashare_daily FINAL {where} ORDER BY code, trade_date",
        parameters=params,
    ).result_rows:
        bars[r[0]].append(Bar(*r))
    factors: dict[str, list[Factor]] = defaultdict(list)
    for r in client.query(
        f"SELECT code, ex_date, fore_factor, back_factor FROM ashare_adj_factor FINAL {where}",
        parameters=params,
    ).result_rows:
        factors[r[0]].append(Factor(r[1], r[2], r[3]))
    return bars, factors


def run_adjust(client: Any, codes: Sequence[str] | None = None, batch_rows: int = 50_000) -> AdjustStats:
    """整表重算（每个代码几千行，重算比增量更简单，也自然处理前复权因子的整体变化）。

    `ashare_daily_adj` 是 ReplacingMergeTree(built_at)，重算的行覆盖旧行。
    """
    t0 = time.perf_counter()
    stats = AdjustStats()
    bars, factors = load_inputs(client, codes)
    pending: list[tuple[Any, ...]] = []
    for code in sorted(bars):
        for row in adjust_code(bars[code], factors.get(code, []), stats):
            pending.append(row.as_tuple())
            if len(pending) >= batch_rows:
                client.insert("ashare_daily_adj", pending, column_names=list(ADJ_COLUMNS))
                pending = []
    if pending:
        client.insert("ashare_daily_adj", pending, column_names=list(ADJ_COLUMNS))
    stats.seconds = time.perf_counter() - t0
    return stats
