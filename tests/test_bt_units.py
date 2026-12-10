"""整数单位、格式化、配置校验（design §4.2、§8.5、§8.6）。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from ticktrace.backtest.account import Account
from ticktrace.backtest.orders import Fill, FillReason
from ticktrace.backtest.runner import assemble, run_config
from ticktrace.backtest.strategies import build_strategy
from ticktrace.backtest.units import bps_fee, ceil_div, fmt_cash, fmt_fixed, parse_decimal
from ticktrace.core import SCALE, Side


def test_ceil_div() -> None:
    assert ceil_div(7, 2) == 4
    assert ceil_div(-7, 2) == -3
    assert ceil_div(6, 3) == 2
    with pytest.raises(ValueError, match="除数"):
        ceil_div(1, 0)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(2, 2 * SCALE), ("2.5", 250_000_000), (2.5, 250_000_000), (0.1, 10_000_000), ("1e-8", 1)],
)
def test_parse_decimal(value: object, expected: int) -> None:
    assert parse_decimal(value, "x") == expected


@pytest.mark.parametrize("value", [True, None, [1]])
def test_parse_decimal_rejects(value: object) -> None:
    with pytest.raises(ValueError, match="x"):
        parse_decimal(value, "x")


def test_fmt_fixed() -> None:
    assert fmt_fixed(-5, 3) == "-0.005"
    assert fmt_fixed(123456, 2) == "1234.56"
    assert fmt_fixed(-7, 0) == "-7"
    assert fmt_cash(1) == "0.0000000000000001"


def test_bps_fee_negative_rebate_rounds_up() -> None:
    # maker 返佣 -0.5 个基点：向正无穷取整，保守
    assert bps_fee(3, -parse_decimal("0.5", "r")) == 0
    assert bps_fee(10**12, -parse_decimal("0.5", "r")) == -50_000_000


def test_account_conserved_detects_tampering() -> None:
    a = Account.open(10**6, {"X": 5})
    a.apply_fill(Fill(0, 1, 1, "X", Side.BUY, 10, 3, 2, "taker", FillReason.TAKER))
    assert a.conserved()
    a.positions["X"] += 1
    assert not a.conserved()
    a.positions["X"] -= 1
    a.cash += 1
    assert not a.conserved()


BASE: dict[str, Any] = {
    "kind": "ashare",
    "data": {"files": ["ashare_daily_sample.csv"]},
    "strategy": {"name": "ma_cross", "params": {"fast": 5, "slow": 20, "value": "1000"}},
}
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.mark.parametrize(
    ("patch", "match"),
    [
        ({"kind": "stocks"}, "kind"),
        ({"data": {"files": []}}, "data.files"),
        ({"data": ["x"]}, "data"),
        ({"kind": "crypto"}, "data.insts"),
        ({"strategy": {"name": "nope"}}, "未知策略"),
        ({"strategy": {"name": "ma_cross", "params": {"fast": 5, "slow": 5, "value": "1"}}}, "fast"),
        (
            {"strategy": {"name": "market_maker", "params": {"inst": "X", "size": "0", "target": "0",
                          "max_deviation": "0", "hedge_threshold": "0", "requote_ns": 1}}},
            "size",
        ),
    ],
)  # fmt: skip
def test_config_errors(patch: dict[str, Any], match: str) -> None:
    with pytest.raises(ValueError, match=match):
        assemble({**BASE, **patch}, FIXTURES)


def test_config_must_be_mapping(tmp_path: Path) -> None:
    from ticktrace.backtest.runner import load_config

    p = tmp_path / "c.yaml"
    p.write_text("- 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="映射"):
        load_config(p)


def test_run_config_minimal(tmp_path: Path) -> None:
    r = run_config(
        {**BASE, "data": {"files": ["ashare_daily_sample.csv"], "codes": ["sh.600000"]}}, FIXTURES, tmp_path
    )
    assert r.run_id.startswith("run-")
    assert r.manifest["data"]["codes"] == ["sh.600000"]
    assert r.manifest["conserved"] is True


def test_build_strategy_unknown() -> None:
    with pytest.raises(ValueError, match="未知策略"):
        build_strategy("x", {})
