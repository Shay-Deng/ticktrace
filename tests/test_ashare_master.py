"""证券主表、指数成分、交易日历：拉取参数、采样日、原始段切分、在市判断（design §6.7）。

SQL 语义（版本、时点查询、检查）由 tests/integration/test_security_master.py 在真实 ClickHouse 上验证。
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from tests.test_ashare_fetch import FakeApi, FakeResult
from ticktrace.ashare.fetch import BaostockFetcher, Response
from ticktrace.ashare.ingest import response_records
from ticktrace.ashare.master import GROUP_INDEX, iter_query_batches, known_from_ns, load_any, sample_days
from ticktrace.ashare.pit import is_listed
from ticktrace.ashare.rawlog import SegmentWriter

T0 = 1_796_925_412_887_039_000


def _fetcher(api: FakeApi) -> BaostockFetcher:
    return BaostockFetcher(api, max_attempts=2, backoff_s=0.0, sleep=lambda _: None, clock_ns=lambda: T0)


def test_fetch_queries_recorded() -> None:
    basic = FakeResult([["sh.600000", "浦发银行", "1999-11-10", "", "1", "1"]], ["code", "code_name"])
    cal = FakeResult([["2024-06-03", "1"]], ["calendar_date", "is_trading_day"])
    idx = FakeResult([["2024-06-03", "sh.600000", "浦发银行"]], ["updateDate", "code", "code_name"])
    api = FakeApi([basic, cal, idx])
    with _fetcher(api) as f:
        r1 = f.stock_basic()
        r2 = f.trade_dates("1990-12-19", "2024-12-31")
        r3 = f.index_members("hs300", "2024-06-05")
    assert r1.query == {"api": "query_stock_basic"}
    assert r2.query == {"api": "query_trade_dates", "start_date": "1990-12-19", "end_date": "2024-12-31"}
    assert r3.query == {"api": "query_hs300_stocks", "index": "hs300", "date": "2024-06-05"}
    assert [c[0] for c in api.calls[1:-1]] == ["stock_basic", "trade_dates", "hs300"]
    assert api.calls[3] == ("hs300", ("2024-06-05",))


def test_unknown_index_rejected() -> None:
    with pytest.raises(KeyError):
        _fetcher(FakeApi([])).index_members("csi1000", "2024-06-05")


def test_sample_days_always_includes_end() -> None:
    assert sample_days(date(2024, 1, 1), date(2024, 1, 20), 7) == [
        date(2024, 1, 1),
        date(2024, 1, 8),
        date(2024, 1, 15),
        date(2024, 1, 20),
    ]
    assert sample_days(date(2024, 1, 5), date(2024, 1, 5), 7) == [date(2024, 1, 5)]
    with pytest.raises(ValueError, match="every_days"):
        sample_days(date(2024, 1, 1), date(2024, 1, 2), 0)


def test_is_listed_boundaries() -> None:
    d = date(2024, 6, 3)
    assert is_listed(d, None, d)
    assert not is_listed(date(2024, 6, 4), None, d)
    # 退市日当天不再在市
    assert not is_listed(date(2020, 1, 1), d, d)
    assert is_listed(date(2020, 1, 1), date(2024, 6, 4), d)
    assert not is_listed(None, None, d)


def test_known_from_is_millisecond_utc() -> None:
    k = known_from_ns(T0)
    assert k.tzinfo is not None
    assert k.microsecond % 1000 == 0
    assert int(k.timestamp() * 1000) == T0 // 1_000_000


def test_query_batches_split_by_query(tmp_path: Path) -> None:
    fields = ("updateDate", "code", "code_name")
    resps = [
        Response({"api": "query_hs300_stocks", "index": "hs300", "date": d}, fields, rows, T0)
        for d, rows in (
            (
                "2024-06-05",
                (("2024-06-03", "sh.600000", "浦发银行"), ("2024-06-03", "sh.600036", "招商银行")),
            ),
            ("2024-06-12", (("2024-06-03", "sh.600000", "浦发银行"),)),
        )
    ]
    w = SegmentWriter(tmp_path, GROUP_INDEX, T0)
    for r in resps:
        for rec in response_records(r):
            w.append(rec)
    seg = w.seal()
    assert seg is not None
    batches = list(iter_query_batches(tmp_path, seg.raw_file))
    assert [len(b.records) for b in batches] == [2, 1]
    assert batches[0].offset_to == batches[1].offset_from
    assert len({b.batch_id for b in batches}) == 2


def test_load_any_rejects_other_groups(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="不是主表"):
        load_any(object(), tmp_path, "baostock/k_daily/2024-06-03/1.jsonl.gz", datetime.now(UTC))
