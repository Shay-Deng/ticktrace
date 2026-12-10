"""core 数据契约：定点数转换与版本号（design §4.2、§5.4）。"""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from ticktrace.core import (
    PrecisionError,
    Side,
    Source,
    from_scaled,
    row_version,
    to_scaled,
    to_scaled_lenient,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("47613.7", 4_761_370_000_000),
        ("1.1e-05", 1100),
        ("0.00000001", 1),
        ("0", 0),
        ("1E+2", 10_000_000_000),
    ],
)
def test_to_scaled_exact(text: str, expected: int) -> None:
    assert to_scaled(text) == expected


@pytest.mark.parametrize("text", ["0.000000001", "1.123456789"])
def test_to_scaled_rejects_precision_loss(text: str) -> None:
    with pytest.raises(PrecisionError):
        to_scaled(text)


@pytest.mark.parametrize("text", ["abc", "NaN", "Infinity", ""])
def test_to_scaled_rejects_garbage(text: str) -> None:
    with pytest.raises(ValueError, match="数"):
        to_scaled(text)


@given(st.integers(min_value=-(10**17), max_value=10**17))
def test_scaled_roundtrip(v: int) -> None:
    assert to_scaled(from_scaled(v)) == v
    assert to_scaled(str(from_scaled(v))) == v


def test_side() -> None:
    assert Side.parse("buy") is Side.BUY
    assert Side.parse("sell").label == "sell"
    assert int(Side.SELL) == -1
    with pytest.raises(ValueError, match="方向"):
        Side.parse("x")


def test_row_version_prefers_live_then_earliest() -> None:
    t = 1_796_923_279_501_000_000
    assert row_version(Source.WS, t) > row_version(Source.REST, t)
    assert row_version(Source.REST, t) > row_version(Source.ARCHIVE, t)
    # 同一来源，更早收到的版本号更大，会被 ReplacingMergeTree 保留
    assert row_version(Source.WS, t) > row_version(Source.WS, t + 1_000_000)
    with pytest.raises(ValueError, match="超出"):
        row_version(Source.WS, -1)


def test_lenient_accepts_float_artifacts_only() -> None:
    assert to_scaled_lenient("0.0021595299999999998") == (215_953, True)
    assert to_scaled_lenient("0.00017852999999999999") == (17_853, True)
    assert to_scaled_lenient("1.5") == (150_000_000, False)
    # 差异远大于浮点误差的，仍按精度丢失处理
    with pytest.raises(PrecisionError):
        to_scaled_lenient("1.123456789")
    with pytest.raises(PrecisionError):
        to_scaled_lenient("0.000000001")
