"""复权计算与交叉验证（design §7.2）。数值取自 M0 和本里程碑实测的 baostock 数据。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from tests.fake_ch import FakeClient
from ticktrace.ashare.adjust import (
    AdjustStats,
    Bar,
    Factor,
    FactorTable,
    adjust_code,
    rel_err,
    run_adjust,
)

D = Decimal
# sh.601012 实测：2020-10-26 与 2021-06-23（每 10 股转增 4 股）两个除权日
FACTORS = [
    Factor(date(2020, 10, 26), D("0.494520"), D("9.755002")),
    Factor(date(2021, 6, 23), D("0.693897"), D("13.687946")),
]


def bar(day: date, close: str, qfq: str | None = None, hfq: str | None = None) -> Bar:
    c = D(close)
    return Bar("sh.601012", day, c, c, c, c, D(qfq) if qfq else None, D(hfq) if hfq else None)


def test_effective_factor_lookup() -> None:
    t = FactorTable(list(reversed(FACTORS)))
    assert t.effective(date(2020, 10, 25)) is None
    assert t.effective(date(2020, 10, 26)) == FACTORS[0]
    assert t.effective(date(2021, 6, 22)) == FACTORS[0]
    assert t.effective(date(2021, 6, 23)) == FACTORS[1]


def test_adjust_matches_vendor_exactly() -> None:
    stats = AdjustStats()
    # 2021-05-25 实测：收盘 98.00，厂商前复权 48.46296、后复权 955.990196
    rows = adjust_code([bar(date(2021, 5, 25), "98.00", "48.4629600000", "955.9901960000")], FACTORS, stats)
    assert rows[0].qfq[3] == D("48.46296")
    assert rows[0].hfq[3] == D("955.990196")
    assert (stats.mismatch_qfq, stats.mismatch_hfq, stats.rounded, stats.factor_missing) == (0, 0, 0, 0)
    assert stats.max_rel_err_qfq == 0
    assert stats.max_rel_err_hfq == 0


def test_injected_mismatch_missing_factor_and_rounding_counted() -> None:
    stats = AdjustStats()
    bars = [
        # 没有已生效因子：因子取 1，计 1 次缺失
        bar(date(2020, 1, 2), "50.00", "50.0000000000", "50.0000000000"),
        # 厂商价偏离 1e-5（> 1e-6）：前复权、后复权各计 1 次不一致
        bar(date(2021, 5, 25), "98.00", "48.4634446296", "956.0"),
        # 厂商价偏离 1e-7（< 1e-6）：不计
        bar(date(2021, 5, 26), "98.00", "48.4629648463", None),
    ]
    rows = adjust_code(bars, FACTORS, stats)
    assert rows[0].fore == 1
    assert rows[0].qfq[3] == D("50.00")
    assert (stats.factor_missing, stats.mismatch_qfq, stats.mismatch_hfq) == (1, 1, 1)
    assert (stats.compared_qfq, stats.compared_hfq) == (3, 2)
    assert "2021-05-25" in stats.worst["qfq"]
    # 价格 9 位小数 × 因子：超出 10 位小数，舍入并计数（4 个价格 × 2 种复权）
    stats2 = AdjustStats()
    adjust_code([bar(date(2021, 7, 1), "1.123456789")], FACTORS, stats2)
    assert stats2.rounded == 8


def test_rel_err_zero_vendor() -> None:
    assert rel_err(D(0), D(0)) == 0
    assert rel_err(D(1), D(0)) == 1
    assert rel_err(D("1.000001"), D(1)) == D("0.000001")


def test_run_adjust_writes_all_rows() -> None:
    client = FakeClient(
        [
            (
                "FROM ashare_daily FINAL",
                [("sh.601012", date(2021, 5, 25), D(98), D(98), D(98), D(98), None, D("955.990196"))],
            ),
            ("FROM ashare_adj_factor FINAL", [("sh.601012", f.ex_date, f.fore, f.back) for f in FACTORS]),
        ]
    )
    stats = run_adjust(client, ["sh.601012"], batch_rows=1)
    assert stats.rows == 1
    assert len(client.inserts["ashare_daily_adj"]) == 1
    assert client.inserts["ashare_daily_adj"][0][11] == D("955.990196")
