"""顺序类检查的纯计算部分（design §7.1）：检出数必须精确等于注入数。"""

from __future__ import annotations

from decimal import Decimal

import pytest

from ticktrace.quality.detect import PriceJump, SeqGap, TsDisorder, VolumeJump

D = Decimal


def test_seq_gap_counts_injected_gaps() -> None:
    det = SeqGap()
    # 两个交易对交错输入；A 删除了 3、7、8（两次断档、缺 3 个编号），B 无断档
    a = [1, 2, 4, 5, 6, 9, 10]
    b = [100, 101, 102]
    gaps = [det.feed("A", s) for s in a] + [det.feed("B", s) for s in b]
    assert sum(1 for g in gaps if g) == 2
    assert sum(gaps) == 3


def test_seq_gap_clean_and_duplicate() -> None:
    det = SeqGap()
    assert [det.feed("A", s) for s in [5, 6, 6, 7]] == [0, 0, 0, 0]


def test_ts_disorder_counts_backward_steps() -> None:
    det = TsDisorder()
    seq = [10, 11, 11, 9, 12, 13, 5, 14]
    out = [det.feed("c1", t) for t in seq]
    # 注入 2 次倒退：9（上一行 11）、5（上一行 13）
    assert [o for o in out if o is not None] == [11, 13]
    assert det.feed("c2", 1) is None


def test_price_jump_vs_prev_and_ref() -> None:
    det = PriceJump(D("0.05"))
    prices = ["100", "101", "110", "109", "109.5"]
    out = [det.feed("X", D(p)) for p in prices]
    # 101→110 涨 8.9%，其余都在 5% 以内
    assert sum(1 for o in out if o is not None) == 1
    ref = PriceJump(D("0.11"))
    # 相对前收盘价：11.2% 超限，10% 不超限，参照价为 0 不判断
    assert ref.feed("Y", D("11.12"), D("10")) == D("0.112")
    assert ref.feed("Y", D("11.00"), D("10")) is None
    assert ref.feed("Y", D("11.00"), D("0")) is None


def test_volume_jump_rolling_median() -> None:
    det = VolumeJump(window=5, k=D(10), min_periods=3)
    vols = ["10", "12", "0", "11", "500", "13", "9", "200", "120"]
    out = [det.feed("Z", D(v)) for v in vols]
    # 0 被跳过；11 时窗口不足 3 行；500 > 10×11（窗口 10,12,11）计 1 次；
    # 200 > 10×12（窗口 12,11,500,13,9）计 1 次；120 不超过 10×13（窗口 11,500,13,9,200）
    flagged = [v for v, o in zip(vols, out, strict=True) if o is not None]
    assert flagged == ["500", "200"]


def test_volume_jump_validates_params() -> None:
    with pytest.raises(ValueError, match="min_periods"):
        VolumeJump(window=3, k=D(2), min_periods=4)
