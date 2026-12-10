"""归档 CSV 读取与字节偏移（design §2.2、§6.4）。"""

from __future__ import annotations

import zipfile
from datetime import date
from pathlib import Path

import pytest

from ticktrace.pipeline.load_archive import batch_id_for, trade_date_cn
from ticktrace.sources.okx.archive import archive_rel_path, archive_url, iter_csv_rows, read_row_at

HEADER = "instrument_name,trade_id,side,price,size,created_time,source"


def write_zip(path: Path, body: str, name: str = "X-trades.csv") -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(name, body)
    return path


def test_url_and_path() -> None:
    d = date(2026, 12, 8)
    assert archive_url("BTC-USDT", d) == (
        "https://static.okx.com/cdn/okex/traderecords/trades/daily/20261208/BTC-USDT-trades-2026-12-08.zip"
    )
    assert archive_rel_path("BTC-USDT", d) == "okx/archive/trades/BTC-USDT/2026-12-08.zip"


def test_rows_offsets_roundtrip(tmp_path: Path) -> None:
    body = HEADER + "\nA,1,buy,1,1,1,0\r\nA,2,sell,2,2,2,0\n\nA,3,buy,3,3,3,0\n"
    z = write_zip(tmp_path / "a.zip", "﻿" + body)
    rows = list(iter_csv_rows(z))
    assert [r[1] for _, r in rows] == ["1", "2", "3"]
    for offset, row in rows:
        assert read_row_at(z, offset) == row


def test_bad_header_and_members(tmp_path: Path) -> None:
    z = write_zip(tmp_path / "a.zip", "交易对,id\nA,1\n")
    with pytest.raises(ValueError, match="表头"):
        list(iter_csv_rows(z))
    z2 = tmp_path / "b.zip"
    with zipfile.ZipFile(z2, "w") as zf:
        zf.writestr("a.csv", HEADER)
        zf.writestr("b.csv", HEADER)
    with pytest.raises(ValueError, match="恰好"):
        list(iter_csv_rows(z2))


def test_batch_id_deterministic_and_trade_date() -> None:
    assert batch_id_for("f", 1, 2) == batch_id_for("f", 1, 2)
    assert batch_id_for("f", 1, 2) != batch_id_for("f", 1, 3)
    # 2026-12-07 16:00:00 UTC == 2026-12-08 00:00:00 UTC+8
    assert trade_date_cn(1796659200113) == date(2026, 12, 8)
    assert trade_date_cn(1796659199999) == date(2026, 12, 7)
