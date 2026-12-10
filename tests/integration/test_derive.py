"""派生层 1 分钟 K 线（design §5.3）：由合成归档导入的成交生成，核对 OHLC、笔数与成交量，重算幂等。"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from ticktrace.pipeline.derive import build_candles_day
from ticktrace.pipeline.load_archive import load_day
from ticktrace.pipeline.rebuild import drop_day
from ticktrace.raw.store import store_blob
from ticktrace.sources.okx.archive import archive_rel_path
from ticktrace.store.clickhouse import connect, migrate

from .test_archive_load import DAY, INST, make_archive

pytestmark = pytest.mark.integration


@pytest.fixture
def client() -> Any:
    migrate()
    c = connect()
    drop_day(c, INST, DAY)
    c.command("DELETE FROM candles_1m WHERE inst_id = {i:String}", parameters={"i": INST})
    return c


def test_candles_from_trades(client: Any, tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    store_blob(raw, archive_rel_path(INST, DAY), make_archive(tmp_path, 100), {"recv_ns": 1})
    load_day(client, raw, INST, DAY)
    rep = build_candles_day(client, INST, DAY)
    assert (rep.candles, rep.trades_in_candles, rep.trades_in_day) == (2, 100, 100)
    assert rep.consistent
    rows = client.query(
        "SELECT open, high, low, close, volume, trades, first_id, last_id FROM candles_1m FINAL "
        "WHERE inst_id = {i:String} ORDER BY ts",
        parameters={"i": INST},
    ).result_rows
    # 价格规则 100 + i % 7 + 0.5：第 0 笔 100.5，第 59 笔 103.5，第 60 笔 104.5，第 99 笔 101.5
    assert rows[0][:4] == (Decimal("100.5"), Decimal("106.5"), Decimal("100.5"), Decimal("103.5"))
    assert rows[0][4:] == (Decimal(30), 60, 1000, 1059)
    assert rows[1][0] == Decimal("104.5")
    assert rows[1][3] == Decimal("101.5")
    assert rows[1][5:] == (40, 1060, 1099)
    # 重算一次，FINAL 下仍是 2 根
    assert build_candles_day(client, INST, DAY).candles == 2
