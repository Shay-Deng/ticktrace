"""证券主表与时点正确的查询，在真实 ClickHouse 上验证（design §6.7、§10 "时点正确"）。

每个测试用随机的代码前缀或指数名，只看自己写入的数据，避免与测试库里其他数据混在一起。
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from ticktrace.ashare.fetch import Response
from ticktrace.ashare.ingest import response_records
from ticktrace.ashare.master import (
    GROUP_INDEX,
    GROUP_MASTER,
    MASTER_COLUMNS,
    known_from_ns,
    load_index_segment,
    load_master_segment,
    run_checks,
)
from ticktrace.ashare.pit import index_codes_since, index_members_asof, is_listed, listed_universe
from ticktrace.ashare.rawlog import SegmentWriter
from ticktrace.store.clickhouse import connect, migrate

pytestmark = pytest.mark.integration

BASIC_FIELDS = ("code", "code_name", "ipoDate", "outDate", "type", "status")
INDEX_FIELDS = ("updateDate", "code", "code_name")
T0 = 1_796_925_412_887_039_000
HOUR = 3_600 * 10**9


@pytest.fixture(scope="module")
def client() -> Any:
    migrate()
    return connect()


def _segment(root: Path, group: str, responses: Sequence[Response]) -> str:
    """段名按当前时间取（与正式流程一样每个段唯一）；记录的 recv_ns 来自各 Response。"""
    w = SegmentWriter(root, group, time.time_ns())
    for r in responses:
        for rec in response_records(r):
            w.append(rec)
    seg = w.seal()
    assert seg is not None
    return seg.raw_file


def _basic(rows: Sequence[tuple[str, ...]], recv_ns: int) -> Response:
    return Response({"api": "query_stock_basic"}, BASIC_FIELDS, tuple(rows), recv_ns)


def _mine(codes: list[str], prefix: str) -> set[str]:
    return {c for c in codes if c.startswith(prefix)}


def test_master_versions_and_point_in_time(client: Any, tmp_path: Path) -> None:
    p = f"t{uuid.uuid4().hex[:8]}."
    a, b, c, d, e = (p + x for x in "abcde")
    now = datetime.now(UTC)
    v1 = [
        (a, "甲", "2020-01-10", "", "1", "1"),
        (b, "乙", "2018-03-01", "2022-05-01", "1", "0"),
        (c, "丙", "2025-01-01", "", "1", "1"),
        # 先被错误地标成退市，下一版更正为在市：退市日从有值变为空
        (e, "戊", "2019-01-01", "2023-01-01", "1", "0"),
        (p + "idx", "某指数", "2010-01-01", "", "2", "1"),
    ]
    v2 = [
        (a, "甲改名", "2020-01-10", "", "1", "1"),
        v1[1],
        v1[2],
        (d, "丁", "2021-06-01", "", "1", "1"),
        (e, "戊", "2019-01-01", "", "1", "1"),
        v1[4],
    ]
    t1 = T0 + 24 * HOUR
    f1 = _segment(tmp_path, GROUP_MASTER, [_basic(v1, T0)])
    f2 = _segment(tmp_path, GROUP_MASTER, [_basic(v2, t1)])
    s1 = load_master_segment(client, tmp_path, f1, now)
    s2 = load_master_segment(client, tmp_path, f2, now)
    assert (s1.inserted, s1.unchanged) == (5, 0)
    # 测试库里没有这些代码的旧版本：第二版只为 a（改名）、d（新增）、e（更正）追加
    assert (s2.inserted, s2.unchanged) == (3, 3)
    again = load_master_segment(client, tmp_path, f2, now)
    assert (again.skipped, again.inserted) == (1, 0)

    assert _mine(listed_universe(client, date(2021, 1, 4)), p) == {a, b, e}
    assert _mine(listed_universe(client, date(2022, 5, 1)), p) == {a, d, e}
    # e 在第二版中更正为在市：逐列 argMax 会错误地沿用旧版本的退市日
    assert _mine(listed_universe(client, date(2024, 1, 2)), p) == {a, d, e}
    assert _mine(listed_universe(client, date(2025, 1, 2)), p) == {a, c, d, e}
    # 只用第一版时（第二版之前已知的信息）：d 还不知道，e 仍是退市
    between = known_from_ns(T0) + timedelta(hours=1)
    assert _mine(listed_universe(client, date(2024, 1, 2), between), p) == {a}
    # 第一版之前什么都不知道
    assert (
        _mine(listed_universe(client, date(2024, 1, 2), known_from_ns(T0) - timedelta(seconds=1)), p) == set()
    )


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
    stocks=st.lists(
        st.tuples(
            st.one_of(st.none(), st.dates(date(2015, 1, 1), date(2026, 12, 31))),
            st.one_of(st.none(), st.dates(date(2015, 1, 1), date(2026, 12, 31))),
            st.integers(min_value=0, max_value=3),
        ),
        min_size=1,
        max_size=12,
    ),
    as_of=st.dates(date(2014, 1, 1), date(2027, 6, 30)),
    known_step=st.integers(min_value=-1, max_value=4),
)
def test_listed_universe_never_looks_ahead(
    client: Any, stocks: list[tuple[date | None, date | None, int]], as_of: date, known_step: int
) -> None:
    """性质测试：任意主表历史、任意查询日和已知时刻，结果都等于只用当时已知版本按定义算出的集合。"""
    p = f"h{uuid.uuid4().hex[:10]}."
    base = datetime(2026, 1, 1, tzinfo=UTC)
    rows: list[list[Any]] = []
    # 每只股票有 n_versions+1 个版本，第 k 版在 base+k 小时得知；第 k 版的日期在给定值上平移 k*30 天
    truth: dict[str, tuple[date | None, date | None]] = {}
    known_at = base + timedelta(hours=known_step)
    for i, (ipo, out, n_versions) in enumerate(stocks):
        code = f"{p}{i:02d}"
        for k in range(n_versions + 1):
            shift = timedelta(days=30 * k)
            v_ipo = ipo + shift if ipo else None
            v_out = out + shift if out else None
            known = base + timedelta(hours=k)
            rows.append([code, "x", 1, v_ipo, v_out, 0 if v_out else 1, known, "b", "r", 0])
            if known <= known_at:
                truth[code] = (v_ipo, v_out)
    client.insert("security_master_hist", rows, column_names=list(MASTER_COLUMNS))
    got = _mine(listed_universe(client, as_of, known_at), p)
    want = {code for code, (ipo, out) in truth.items() if is_listed(ipo, out, as_of)}
    assert got == want


def _index_resp(index: str, day: str, version: str, codes: Sequence[str]) -> Response:
    return Response(
        {"api": "query_hs300_stocks", "index": index, "date": day},
        INDEX_FIELDS,
        tuple((version, c, "名") for c in codes),
        T0,
    )


def test_index_versions_as_of(client: Any, tmp_path: Path) -> None:
    index = f"t{uuid.uuid4().hex[:8]}"
    x, y, z = "sh.600000", "sh.600036", "sh.601318"
    resps = [
        _index_resp(index, "2024-01-05", "2023-12-11", [x, y]),
        # 同一版名单再次查到：不再写入，observed_on 保留第一次
        _index_resp(index, "2024-01-12", "2023-12-11", [x, y]),
        _index_resp(index, "2024-06-21", "2024-06-17", [y, z]),
    ]
    f = _segment(tmp_path, GROUP_INDEX, resps)
    stats = load_index_segment(client, tmp_path, f, datetime.now(UTC))
    assert (stats.batches, stats.inserted, stats.unchanged) == (3, 4, 2)
    assert index_members_asof(client, index, date(2023, 12, 10)) == (None, [])
    assert index_members_asof(client, index, date(2023, 12, 11)) == (date(2023, 12, 11), [x, y])
    assert index_members_asof(client, index, date(2024, 6, 16)) == (date(2023, 12, 11), [x, y])
    assert index_members_asof(client, index, date(2024, 7, 1)) == (date(2024, 6, 17), [y, z])
    assert index_codes_since(client, index, date(2024, 1, 2)) == [x, y, z]
    assert index_codes_since(client, index, date(2024, 7, 1)) == [y, z]
    (observed,) = client.query(
        "SELECT min(observed_on) FROM index_members FINAL WHERE index_code = {i:String}",
        parameters={"i": index},
    ).result_rows[0]
    assert observed == date(2024, 1, 5)


def test_checks_count_injected_problems(client: Any, tmp_path: Path) -> None:
    before = {c.rule: c.failed for c in run_checks(client)}
    p = f"q{uuid.uuid4().hex[:8]}."
    bad = [
        # 退市日早于上市日
        (p + "a", "甲", "2020-01-10", "2019-01-01", "1", "0"),
        # 退市状态但没有退市日
        (p + "b", "乙", "2020-01-10", "", "1", "0"),
        # 正常股票，下面作为成分股时尚未上市
        (p + "c", "丙", "2024-03-01", "", "1", "1"),
    ]
    load_master_segment(
        client, tmp_path, _segment(tmp_path, GROUP_MASTER, [_basic(bad, T0)]), datetime.now(UTC)
    )
    # hs300 的一版名单只有 2 只（规模不对），一只不在主表，一只在名单日期尚未上市。
    # 版本日期每次随机取，保证是测试库里没有的新版本（已有的版本不会再写入）
    version = (date(1971, 1, 1) + timedelta(days=uuid.uuid4().int % 10_000)).isoformat()
    index_resp = Response(
        {"api": "query_hs300_stocks", "index": "hs300", "date": version},
        INDEX_FIELDS,
        ((version, p + "c", "丙"), (version, p + "zzz", "无")),
        T0,
    )
    load_index_segment(client, tmp_path, _segment(tmp_path, GROUP_INDEX, [index_resp]), datetime.now(UTC))
    after = {c.rule: c.failed for c in run_checks(client)}
    delta = {k: after[k] - before[k] for k in after}
    assert delta == {
        "master.out_before_ipo": 1,
        "master.delisted_without_out_date": 1,
        "index.snapshot_size": 1,
        "index.member_unknown": 1,
        "index.member_not_listed": 1,
    }


def test_refresh_and_snapshot_end_to_end(client: Any, tmp_path: Path) -> None:
    """拉取 → 原始层 → 入库 → 检查的编排，baostock 用假接口，ClickHouse 用测试库。"""
    from tests.test_ashare_fetch import FakeApi, FakeResult
    from ticktrace.ashare.fetch import BaostockFetcher
    from ticktrace.ashare.master import refresh_master, sample_days, snapshot_indexes

    p = f"r{uuid.uuid4().hex[:8]}."
    basic = FakeResult(
        [
            [p + "a", "甲", "2020-01-10", "", "1", "1"],
            [p + "b", "乙", "2018-03-01", "2022-05-01", "1", "0"],
            # 结构不合格：类型不是数字，进隔离表
            [p + "c", "丙", "2018-03-01", "", "x", "1"],
            [p + "i", "某指数", "2010-01-01", "", "2", "1"],
        ],
        list(BASIC_FIELDS),
    )
    cal = FakeResult([["2024-06-03", "1"], ["2024-06-08", "0"]], ["calendar_date", "is_trading_day"])
    version = (date(1971, 1, 1) + timedelta(days=uuid.uuid4().int % 10_000)).isoformat()
    idx = FakeResult([[version, p + "a", "甲"]], list(INDEX_FIELDS))
    api = FakeApi([basic, cal, OSError("断开"), OSError("断开"), idx])
    fetcher = BaostockFetcher(api, max_attempts=2, backoff_s=0.0, sleep=lambda _: None)
    with fetcher:
        m = refresh_master(client, fetcher, tmp_path, date(2024, 6, 10))
        days = sample_days(date(2024, 6, 3), date(2024, 6, 10), 7)
        r = snapshot_indexes(client, fetcher, tmp_path, ["sz50"], days)
    assert (m.securities, m.stocks_listed, m.stocks_delisted) == (4, 1, 1)
    assert (m.calendar_days, m.trading_days) == (2, 1)
    assert (m.master.inserted, m.master.quarantined) == (3, 1)
    assert {c.rule for c in m.checks} >= {"master.out_before_ipo", "index.member_not_listed"}
    # 第一个采样日重试 2 次都失败，记入 failed；第二个采样日成功
    assert r.failed == ["sz50:2024-06-03"]
    assert (r.queries, r.load.inserted) == (2, 1)
    assert r.versions["sz50"] >= 1
    assert (len(m.segments), len(r.segments)) == (2, 1)
